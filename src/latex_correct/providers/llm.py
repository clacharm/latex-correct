"""Provider LLM local via Ollama (ou API compatible OpenAI).

Le LLM reçoit UN paragraphe à la fois, déjà protégé par tokens. Le provider
applique des garde-fous quantifiés sur la réponse :
    - tokens LaTeX intacts (présents, dans l'ordre, sans doublon) ;
    - distance Levenshtein normalisée ≤ seuil_mode ;
    - ratio longueur_sortie / longueur_entrée ∈ [min, max] selon mode.

En cas de violation, la réponse est rejetée (suggestion non produite).
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import httpx
from rapidfuzz.distance import Levenshtein

from latex_correct._internal.tokens import extract_token_indices
from latex_correct.errors import LatexCorrectError, ProviderError
from latex_correct.providers.base import Suggestion

logger = logging.getLogger(__name__)


class LLMMode(StrEnum):
    """Modes supportés par le provider LLM."""

    ORTHOGRAPHE = "orthographe"
    STYLE_LEGER = "style-leger"
    REFORMULATION = "reformulation"


@dataclass(frozen=True)
class GuardrailThresholds:
    """Seuils par mode pour les garde-fous LLM."""

    max_levenshtein_ratio: float | None  # None = pas de seuil (reformulation)
    min_length_ratio: float
    max_length_ratio: float


_THRESHOLDS: dict[LLMMode, GuardrailThresholds] = {
    LLMMode.ORTHOGRAPHE: GuardrailThresholds(0.25, 0.85, 1.20),
    LLMMode.STYLE_LEGER: GuardrailThresholds(0.45, 0.70, 1.40),
    LLMMode.REFORMULATION: GuardrailThresholds(None, 0.30, 3.00),
}


_TOKEN_STRIP_PATTERN: re.Pattern[str] = re.compile(r"__LATEX_TOKEN_\d+__")


def _load_system_prompt(mode: LLMMode) -> str:
    """Charge le prompt système embarqué pour le mode donné.

    Args:
        mode : mode LLM.

    Returns:
        Contenu du fichier prompt (sans whitespace trailing).

    Raises:
        LatexCorrectError : si le fichier prompt est introuvable.
    """
    prompts_dir = Path(__file__).resolve().parent.parent / "prompts"
    filename = {
        LLMMode.ORTHOGRAPHE: "system_orthographe.md",
        LLMMode.STYLE_LEGER: "system_style_leger.md",
        LLMMode.REFORMULATION: "system_reformulation.md",
    }[mode]
    path = prompts_dir / filename
    if not path.is_file():
        raise LatexCorrectError(f"Prompt système introuvable : {path}")
    return path.read_text(encoding="utf-8").strip()


class OllamaClient:
    """Client HTTP pour Ollama (ou serveur compatible OpenAI chat completions)."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "qwen2.5:7b",
        timeout: float = 120.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._client: httpx.Client | None = None

    def _ensure_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(base_url=self.base_url, timeout=self.timeout)
        return self._client

    def chat(
        self,
        system: str,
        user: str,
        on_chunk: Callable[[str], None] | None = None,
    ) -> str:
        """Appelle /api/chat. Retourne le texte généré (message.content).

        Args:
            system / user : messages.
            on_chunk : si fourni, l'appel passe en streaming (M7) et le
                callback reçoit chaque fragment de texte au fil de la
                génération. Le texte complet reste la valeur de retour.

        Raises:
            ProviderError : si la requête échoue.
        """
        client = self._ensure_client()
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": on_chunk is not None,
            "options": {"temperature": 0.2},
        }
        if on_chunk is None:
            try:
                response = client.post("/api/chat", json=payload)
                response.raise_for_status()
            except (httpx.HTTPError, httpx.TimeoutException) as exc:
                raise ProviderError(f"Ollama : appel échoué : {exc}") from exc

            try:
                data = response.json()
            except ValueError as exc:
                raise ProviderError(f"Ollama : réponse non-JSON : {exc}") from exc

            message: Any = data.get("message", {})
            content = message.get("content", "") if isinstance(message, dict) else ""
            if not isinstance(content, str) or not content:
                raise ProviderError(f"Ollama : réponse vide ou malformée : {data!r}")
            return content.strip()

        # Streaming : une ligne JSON par fragment ({message:{content}, done}).
        parts: list[str] = []
        try:
            with client.stream("POST", "/api/chat", json=payload) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except ValueError:
                        continue
                    msg: Any = data.get("message", {})
                    fragment = msg.get("content", "") if isinstance(msg, dict) else ""
                    if fragment:
                        parts.append(fragment)
                        try:
                            on_chunk(fragment)
                        except Exception:  # noqa: BLE001
                            logger.debug("on_chunk a leve, on continue le stream")
                    if data.get("done"):
                        break
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            raise ProviderError(f"Ollama : stream échoué : {exc}") from exc
        content_streamed = "".join(parts).strip()
        if not content_streamed:
            raise ProviderError("Ollama : réponse vide en streaming")
        return content_streamed

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None


class LLMProvider:
    """Provider de correction basé sur un LLM local (Ollama par défaut).

    En `check`, le LLM reçoit le paragraphe protégé entier. Si la réponse passe
    tous les garde-fous, une suggestion couvrant le paragraphe complet
    (positions 0..len) est émise. Sinon, aucune suggestion.
    """

    name = "local-llm"

    def __init__(
        self,
        language: str = "fr",
        allowlist: frozenset[str] | None = None,
        mode: str = "orthographe",
        backend: str = "ollama",
        model: str = "qwen2.5:7b",
        base_url: str = "http://localhost:11434",
        timeout: float = 120.0,
    ) -> None:
        self.language = language
        self.allowlist = allowlist or frozenset()  # non utilisé côté LLM
        self.mode = LLMMode(mode)
        self.backend = backend
        self.model = model
        self.base_url = base_url
        self.timeout = timeout
        self._client: OllamaClient | None = None
        self._system_prompt: str | None = None
        # M7 : callback de streaming optionnel, pose par l'appelant (ex.
        # bookai) pour afficher la generation au fil de l'eau. Recoit chaque
        # fragment de texte genere.
        self.on_chunk: Callable[[str], None] | None = None

    def _ensure_client(self) -> OllamaClient:
        if self._client is None:
            if self.backend != "ollama":
                raise ProviderError(f"Backend LLM non supporté en v0.3 : {self.backend}. Seul 'ollama' est implémenté.")
            self._client = OllamaClient(self.base_url, self.model, self.timeout)
        return self._client

    def _ensure_system_prompt(self) -> str:
        if self._system_prompt is None:
            self._system_prompt = _load_system_prompt(self.mode)
        return self._system_prompt

    def check(self, text: str, language: str) -> list[Suggestion]:
        """Envoie le paragraphe au LLM, retourne 0 ou 1 suggestion.

        Args:
            text : paragraphe protégé par tokens.
            language : ignoré (le prompt système porte la langue).

        Returns:
            Liste à 1 élément si la correction passe les garde-fous, sinon
            liste vide.
        """
        del language  # langue portée par le prompt système

        if not text.strip():
            return []

        try:
            client = self._ensure_client()
            prompt = self._ensure_system_prompt()
        except (ProviderError, LatexCorrectError) as exc:
            logger.warning("LLM provider : initialisation impossible : %s", exc)
            return []

        try:
            corrected = client.chat(prompt, text, on_chunk=self.on_chunk)
        except ProviderError as exc:
            logger.warning("LLM provider : appel rejeté : %s", exc)
            return []

        corrected = corrected.strip()
        if corrected == text.strip():
            return []  # aucune modification

        if not _passes_guardrails(text, corrected, self.mode):
            logger.info("LLM : réponse rejetée par les garde-fous.")
            return []

        return [
            Suggestion(
                start=0,
                end=len(text),
                original=text,
                replacements=[corrected],
                message=f"Correction LLM ({self.mode.value})",
                provider=self.name,
                confidence=None,
            )
        ]

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None


def _passes_guardrails(original: str, corrected: str, mode: LLMMode) -> bool:
    """Vérifie les garde-fous LLM (tokens, Levenshtein, ratio longueur).

    Args:
        original : paragraphe d'entrée (protégé par tokens).
        corrected : réponse LLM.
        mode : seuils appliqués selon le mode.

    Returns:
        True si tous les garde-fous passent.
    """
    # 1. Tokens intacts (présents, dans l'ordre, sans doublon)
    orig_tokens = extract_token_indices(original)
    corr_tokens = extract_token_indices(corrected)
    if orig_tokens != corr_tokens:
        logger.debug("Garde-fou tokens violé : %s != %s", orig_tokens, corr_tokens)
        return False

    # 2. Distance Levenshtein normalisée
    thresholds = _THRESHOLDS[mode]
    if thresholds.max_levenshtein_ratio is not None:
        # Calcul sur le texte SANS les tokens (sinon les tokens dilatent
        # artificiellement la distance)
        orig_clean = _strip_tokens(original)
        corr_clean = _strip_tokens(corrected)
        if orig_clean:
            distance = Levenshtein.normalized_distance(orig_clean, corr_clean)
            if distance > thresholds.max_levenshtein_ratio:
                logger.debug(
                    "Garde-fou Levenshtein violé : %.3f > %.3f",
                    distance,
                    thresholds.max_levenshtein_ratio,
                )
                return False

    # 3. Ratio longueur
    if not original:
        return True
    ratio = len(corrected) / len(original)
    if not (thresholds.min_length_ratio <= ratio <= thresholds.max_length_ratio):
        logger.debug(
            "Garde-fou ratio longueur violé : %.3f hors [%.2f, %.2f]",
            ratio,
            thresholds.min_length_ratio,
            thresholds.max_length_ratio,
        )
        return False

    return True


def _strip_tokens(text: str) -> str:
    """Supprime les tokens __LATEX_TOKEN_N__ pour calcul de distance."""
    return _TOKEN_STRIP_PATTERN.sub("", text)
