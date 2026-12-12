"""API Python publique de latex-correct.

Utilisation typique :

    from latex_correct import Project, CorrectionSession

    project = Project.from_path("main.tex")
    session = CorrectionSession(project, providers=["languagetool"])
    for swc in session.iter_suggestions():
        print(swc.suggestion.original, "->", swc.suggestion.replacements)
"""

from __future__ import annotations

import dataclasses
import logging
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import StrEnum

from latex_correct._internal.paragraphs import Paragraph, collect_paragraphs
from latex_correct._internal.tokens import (
    TOKEN_PATTERN,
    restore_latex_fragments,
    validate_tokens,
)
from latex_correct.errors import TokenValidationError
from latex_correct.project import Project
from latex_correct.providers.base import CorrectionProvider, Suggestion
from latex_correct.providers.languagetool import LanguageToolProvider
from latex_correct.providers.llm import LLMProvider
from latex_correct.providers.macos import MacosProvider

logger = logging.getLogger(__name__)

__all__ = [
    "CorrectionMode",
    "CorrectionSession",
    "Project",
    "Suggestion",
    "SuggestionWithContext",
]


class CorrectionMode(StrEnum):
    """Modes de correction supportés en batch.

    ``orthographe`` et ``style-leger`` sont gérés par tous les providers
    (les non-LLM ignorent le mode). ``reformulation`` n'a de sens qu'avec le
    provider ``local-llm`` : il réécrit le paragraphe entier en préservant le
    sens, avec garde-fous Levenshtein assouplis côté LLM.
    """

    ORTHOGRAPHE = "orthographe"
    STYLE_LEGER = "style-leger"
    REFORMULATION = "reformulation"


@dataclass(frozen=True)
class SuggestionWithContext:
    """Suggestion enrichie du paragraphe d'origine.

    Permet de localiser et d'appliquer la correction tout en respectant la
    protection des fragments LaTeX inline.
    """

    paragraph: Paragraph
    suggestion: Suggestion


_PROVIDER_REGISTRY: dict[str, type[CorrectionProvider]] = {
    "languagetool": LanguageToolProvider,
    "macos": MacosProvider,
    "local-llm": LLMProvider,
}


def _instantiate_provider(
    name: str,
    language: str,
    allowlist: frozenset[str],
    mode: str = "orthographe",
    picky: bool = False,
    llm_model: str | None = None,
    llm_base_url: str | None = None,
) -> CorrectionProvider:
    """Crée une instance de provider par son nom court.

    Args:
        name : clé du registre (`languagetool`, `macos`, `local-llm`).
        language : langue cible (`fr`, `en`, ...).
        allowlist : termes à ne jamais corriger.
        mode : transmis uniquement au provider `local-llm` ; ignoré sinon.
        picky : transmis uniquement au provider `languagetool` ; active le
            mode strict de LanguageTool (règles supplémentaires).
        llm_model : modèle Ollama (transmis uniquement au provider
            `local-llm` ; défaut du provider si ``None``).
        llm_base_url : URL du serveur Ollama (idem ; défaut si ``None``).
    """
    try:
        cls = _PROVIDER_REGISTRY[name]
    except KeyError as exc:
        raise ValueError(f"Provider inconnu : {name!r}. Disponibles : {list(_PROVIDER_REGISTRY)}") from exc
    if name == "languagetool":
        return cls(language=language, allowlist=allowlist, picky=picky)  # type: ignore[call-arg]
    if name == "local-llm":
        # On ne passe model/base_url que s'ils sont fournis, pour laisser le
        # provider porter ses propres valeurs par défaut.
        llm_kwargs: dict[str, str] = {}
        if llm_model is not None:
            llm_kwargs["model"] = llm_model
        if llm_base_url is not None:
            llm_kwargs["base_url"] = llm_base_url
        return cls(language=language, allowlist=allowlist, mode=mode, **llm_kwargs)  # type: ignore[call-arg]
    return cls(language=language, allowlist=allowlist)  # type: ignore[call-arg]


def _log_paragraph_timing(index: int, total: int, elapsed: float, n_providers: int) -> None:
    """Log le temps d'analyse d'un paragraphe.

    Le premier paragraphe et un échantillonnage régulier (1/10) sont loggés en
    INFO pour aider à diagnostiquer la latence en prod sans noyer les logs.
    Tout le reste passe en DEBUG.

    Le 1er paragraphe inclut souvent le démarrage de la JVM LanguageTool, ce
    qui se voit immédiatement dans les logs.
    """
    sampled = index == 0 or (index + 1) % 10 == 0 or index == total - 1
    msg = "paragraphe %d/%d analysé en %.2fs (providers paralleles : %d)"
    if sampled:
        logger.info(msg, index + 1, total, elapsed, n_providers)
    else:
        logger.debug(msg, index + 1, total, elapsed, n_providers)


class CorrectionSession:
    """Session de correction sur un projet donné."""

    def __init__(
        self,
        project: Project,
        providers: list[str],
        mode: CorrectionMode = CorrectionMode.ORTHOGRAPHE,
        interactive: bool = True,
        language: str = "fr",
        allowlist: frozenset[str] | None = None,
        picky: bool = False,
        llm_model: str | None = None,
        llm_base_url: str | None = None,
    ) -> None:
        self.project = project
        self.providers_names = providers
        self.mode = mode
        self.interactive = interactive
        self.language = language
        self.allowlist = allowlist or frozenset()
        self.picky = picky
        self.llm_model = llm_model
        self.llm_base_url = llm_base_url
        self._providers: list[CorrectionProvider] = [
            _instantiate_provider(
                name,
                language,
                self.allowlist,
                mode=self.mode.value,
                picky=picky,
                llm_model=llm_model,
                llm_base_url=llm_base_url,
            )
            for name in providers
        ]
        # v0.4.3 : providers qui ont leve une exception sur leur 1er paragraphe
        # (ex. macos sans pyobjc installe). On les saute silencieusement pour
        # le reste de la session au lieu de spammer les logs.
        self._dead_providers: set[str] = set()
        self._accepted: list[SuggestionWithContext] = []
        self._rejected: list[SuggestionWithContext] = []

    @property
    def active_providers(self) -> list[CorrectionProvider]:
        """Instances de providers de la session (lecture seule).

        Permet à un appelant (ex. bookai) d'accéder aux instances — par
        exemple pour poser le callback de streaming ``on_chunk`` du provider
        LLM (M7) — sans passer par l'attribut privé.
        """
        return list(self._providers)

    @property
    def dead_providers(self) -> frozenset[str]:
        """Providers désactivés en cours de session après un échec.

        Vide tant qu'aucun provider n'a levé d'exception. Mis à jour au fil de
        ``iter_suggestions`` ; un appelant (ex. bookai) peut le consulter dans
        le callback ``on_paragraph_analyzed`` pour signaler un provider mort.
        """
        return frozenset(self._dead_providers)

    def iter_suggestions(
        self,
        paragraph_range: tuple[int, int] | None = None,
        on_paragraph_analyzed: Callable[[int, int], None] | None = None,
    ) -> Iterator[SuggestionWithContext]:
        """Itère sur les suggestions par paragraphe et par provider.

        v0.4.3 :
        - si plusieurs providers sont actifs, ils tournent en parallèle sur
          chaque paragraphe via un ThreadPoolExecutor. Le résultat reste
          ordonné par provider (ordre de ``self._providers``). Le coût d'un
          paragraphe devient ``max(t_provider)`` au lieu de ``sum(t_provider)``.
        - ``paragraph_range=(start, end)`` (0-based, end inclus) : on
          n'analyse QUE les paragraphes de cette plage. Permet aux appelants
          (bookai) d'éviter d'analyser tout le document juste pour filtrer
          les résultats à l'arrivée.
        """
        paragraphs = collect_paragraphs(self.project.root, self.project.source)
        if paragraph_range is not None:
            start, end = paragraph_range
            start = max(0, start)
            end = min(len(paragraphs) - 1, end)
            if end < start:
                logger.info("paragraph_range vide après normalisation : aucun paragraphe analysé")
                return
            paragraphs = paragraphs[start : end + 1]
        n = len(paragraphs)
        logger.info(
            "Paragraphes corrigeables : %d (providers : %s)",
            n,
            ", ".join(p.name for p in self._providers),
        )

        if len(self._providers) <= 1:
            yield from self._iter_sequential(paragraphs, on_paragraph_analyzed)
            return

        # 2+ providers : pool partagé pour toute la session
        with ThreadPoolExecutor(
            max_workers=len(self._providers),
            thread_name_prefix="lc-prov",
        ) as pool:
            yield from self._iter_parallel(paragraphs, pool, on_paragraph_analyzed)

    def _mark_provider_dead(self, name: str, exc: BaseException) -> None:
        """Désactive un provider pour le reste de la session après un échec."""
        if name in self._dead_providers:
            return
        logger.warning(
            "Provider %s désactivé pour la session (%s : %s)",
            name,
            type(exc).__name__,
            exc,
        )
        self._dead_providers.add(name)

    def _iter_sequential(
        self,
        paragraphs: list[Paragraph],
        on_paragraph_analyzed: Callable[[int, int], None] | None = None,
    ) -> Iterator[SuggestionWithContext]:
        """Chemin direct : 1 seul provider, aucune contention à orchestrer."""
        provider = self._providers[0] if self._providers else None
        total = len(paragraphs)
        for i, paragraph in enumerate(paragraphs):
            t0 = time.monotonic()
            if provider is not None and provider.name not in self._dead_providers:
                try:
                    sugs = provider.check(paragraph.protected_text, self.language)
                except Exception as exc:  # noqa: BLE001
                    self._mark_provider_dead(provider.name, exc)
                    sugs = []
                for suggestion in sugs:
                    yield SuggestionWithContext(paragraph=paragraph, suggestion=suggestion)
            _log_paragraph_timing(i, total, time.monotonic() - t0, n_providers=1)
            if on_paragraph_analyzed is not None:
                on_paragraph_analyzed(i + 1, total)

    def _iter_parallel(
        self,
        paragraphs: list[Paragraph],
        pool: ThreadPoolExecutor,
        on_paragraph_analyzed: Callable[[int, int], None] | None = None,
    ) -> Iterator[SuggestionWithContext]:
        """Lance les providers vivants en parallèle sur chaque paragraphe."""
        total = len(paragraphs)
        for i, paragraph in enumerate(paragraphs):
            t0 = time.monotonic()
            live = [p for p in self._providers if p.name not in self._dead_providers]
            if not live:
                _log_paragraph_timing(i, total, time.monotonic() - t0, n_providers=0)
                if on_paragraph_analyzed is not None:
                    on_paragraph_analyzed(i + 1, total)
                continue
            futures = [pool.submit(p.check, paragraph.protected_text, self.language) for p in live]
            for j, provider in enumerate(live):
                try:
                    sugs = futures[j].result()
                except Exception as exc:  # noqa: BLE001
                    self._mark_provider_dead(provider.name, exc)
                    sugs = []
                for suggestion in sugs:
                    yield SuggestionWithContext(paragraph=paragraph, suggestion=suggestion)
            _log_paragraph_timing(i, total, time.monotonic() - t0, n_providers=len(live))
            if on_paragraph_analyzed is not None:
                on_paragraph_analyzed(i + 1, total)

    def accept(
        self,
        swc: SuggestionWithContext,
        replacement_index: int = 0,
        custom_replacement: str | None = None,
    ) -> None:
        """Accepte une suggestion (la marque comme à appliquer).

        Args:
            swc : SuggestionWithContext à accepter.
            replacement_index : index (0-based) du replacement à utiliser parmi
                ``swc.suggestion.replacements``. Ignoré si ``custom_replacement``
                est fourni. Si hors plage, on retombe sur l'index 0.
            custom_replacement : si fourni, utilise ce texte au lieu d'un
                replacement existant. La validation tokens est faite à
                ``apply()``.
        """
        if custom_replacement is not None:
            new_suggestion = dataclasses.replace(
                swc.suggestion,
                replacements=[custom_replacement, *swc.suggestion.replacements],
            )
            swc = dataclasses.replace(swc, suggestion=new_suggestion)
        elif replacement_index != 0 and 0 <= replacement_index < len(swc.suggestion.replacements):
            reps = list(swc.suggestion.replacements)
            reps[0], reps[replacement_index] = reps[replacement_index], reps[0]
            new_suggestion = dataclasses.replace(swc.suggestion, replacements=reps)
            swc = dataclasses.replace(swc, suggestion=new_suggestion)
        self._accepted.append(swc)

    def reject(self, swc: SuggestionWithContext) -> None:
        """Rejette une suggestion."""
        self._rejected.append(swc)

    def apply(self, backup: bool = False) -> int:
        """Applique les corrections acceptées au fichier source.

        Args:
            backup: si True, crée un fichier .bak à côté du source avant écriture.

        Returns:
            Nombre de corrections effectivement appliquées.

        Raises:
            TokenValidationError: si une correction violerait la protection des tokens.
        """
        if not self._accepted:
            return 0

        # Étape 1 : grouper les suggestions par paragraphe (clé = id(paragraph))
        groups: dict[int, tuple[Paragraph, list[Suggestion]]] = {}
        for swc in self._accepted:
            key = id(swc.paragraph)
            if key not in groups:
                groups[key] = (swc.paragraph, [])
            groups[key][1].append(swc.suggestion)

        # Étape 2 : pour chaque paragraphe, appliquer en descendant et restaurer
        corrected_slices: dict[int, str] = {}  # paragraph.start -> nouveau source_slice
        applied_count = 0
        for paragraph, suggestions in groups.values():
            protected = paragraph.protected_text
            # Tri descendant par start pour éviter les décalages
            for s in sorted(suggestions, key=lambda x: x.start, reverse=True):
                if not s.replacements:
                    continue
                # Vérifier qu'aucun token n'est dans [s.start, s.end[
                window = protected[s.start : s.end]
                if TOKEN_PATTERN.search(window):
                    raise TokenValidationError(
                        f"La correction @[{s.start}:{s.end}] chevauche un token LaTeX protégé : {window!r}"
                    )
                protected = protected[: s.start] + s.replacements[0] + protected[s.end :]
                applied_count += 1
            # Valider l'intégrité des tokens après toutes les substitutions
            validate_tokens(protected, paragraph.token_map)
            # Restaurer les fragments LaTeX
            restored = restore_latex_fragments(protected, paragraph.token_map)
            corrected_slices[paragraph.start] = restored

        # Étape 3 : reconstruire Project.source en remplaçant chaque paragraphe
        # en parcourant du dernier au premier (par start décroissant)
        source = self.project.source
        for start in sorted(corrected_slices.keys(), reverse=True):
            # Retrouver le paragraphe correspondant pour obtenir son end
            paragraph = next(p for p, _ in groups.values() if p.start == start)
            source = source[: paragraph.start] + corrected_slices[start] + source[paragraph.end :]

        # Étape 4 : backup éventuel
        if backup:
            backup_path = self.project.path.with_suffix(self.project.path.suffix + ".bak")
            backup_path.write_text(self.project.source, encoding="utf-8")

        # Étape 5 : écriture atomique
        tmp_path = self.project.path.with_suffix(self.project.path.suffix + ".tmp")
        tmp_path.write_text(source, encoding="utf-8")
        tmp_path.replace(self.project.path)

        # Mettre à jour la source en mémoire
        self.project.source = source
        return applied_count

    def compile(self) -> int:
        """Recompile via latexmk. Non implémenté en v0.1."""
        raise NotImplementedError("compile() sera implémenté en v0.2")

    def close(self) -> None:
        """Libère les ressources des providers (serveur LanguageTool, etc.)."""
        for provider in self._providers:
            close = getattr(provider, "close", None)
            if callable(close):
                close()
