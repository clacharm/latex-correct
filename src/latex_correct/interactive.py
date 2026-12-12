"""Helpers réutilisables pour la boucle interactive de validation.

Expose `run_interactive_fix_loop` utilisable par bookai (ou tout autre outil)
sans dupliquer la logique CLI de latex-correct.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import typer
from rich.console import Console
from rich.panel import Panel

from latex_correct._internal.tokens import extract_token_indices, restore_latex_fragments
from latex_correct.api import CorrectionSession, SuggestionWithContext
from latex_correct.decisions import DecisionLog

__all__ = [
    "Choice",
    "InteractiveOptions",
    "InteractiveStats",
    "PromptResult",
    "display_suggestion",
    "prompt_choice",
    "prompt_user",
    "run_interactive_fix_loop",
]

# Choix utilisateur :
#  - "a" : accepter la suggestion principale (index 0)
#  - "r" : rejeter (mémorisé dans decisions.json)
#  - "i" : ignorer (juste cette fois, pas mémorisé)
#  - "q" : quitter la boucle
#  - "e" : édition manuelle (text fourni séparément)
#  - int >= 1 : accepter le replacement numéroté (1-based)
Choice = Literal["a", "r", "i", "q", "e"]


@dataclass(frozen=True)
class PromptResult:
    """Résultat d'un prompt utilisateur.

    Attributs :
        kind : "a" (accept default), "r", "i", "q", "e" (edit manuel) ou
            "index" (replacement numéroté).
        index : index 0-based du replacement choisi si kind == "index".
        edited_text : texte saisi par l'utilisateur si kind == "e".
    """

    kind: Choice | Literal["index"]
    index: int = 0
    edited_text: str = ""


def _first_word(s: str, max_words: int = 3) -> str:
    """Extrait les premiers mots d'un message pour classification grossière."""
    words = s.split()[:max_words]
    return " ".join(words) if words else "n/a"


@dataclass
class InteractiveStats:
    """Statistiques d'une session interactive."""

    accepted: int = 0
    rejected: int = 0
    ignored: int = 0
    auto_skipped: int = 0
    # Nouveaux compteurs v0.4
    by_provider: Counter[str] = field(default_factory=Counter)
    # Type = premiers mots du message (heuristique simple)
    by_message_type: Counter[str] = field(default_factory=Counter)
    # Suggestions collectées si InteractiveOptions.collect_decisions=True
    accepted_swcs: list[SuggestionWithContext] = field(default_factory=list)
    rejected_swcs: list[SuggestionWithContext] = field(default_factory=list)

    @property
    def total_seen(self) -> int:
        """Nombre total de suggestions traitées (toutes décisions confondues)."""
        return self.accepted + self.rejected + self.ignored + self.auto_skipped


@dataclass
class InteractiveOptions:
    """Configuration de l'affichage et de la persistance."""

    persist_decisions: bool = True
    project_root_for_decisions: Path | None = None  # racine pour .latex-correct/
    show_panel: bool = True
    collect_decisions: bool = False  # collecter les swcs acceptés/rejetés dans stats


def display_suggestion(console: Console, swc: SuggestionWithContext) -> None:
    """Affiche une suggestion dans un Panel Rich avec replacements numérotés."""
    s = swc.suggestion
    restored = restore_latex_fragments(swc.paragraph.protected_text, swc.paragraph.token_map)
    idx = restored.find(s.original)
    if idx >= 0:
        highlighted = (
            restored[:idx] + f"[bold red on white]{s.original}[/bold red on white]" + restored[idx + len(s.original) :]
        )
    else:
        highlighted = restored

    # Replacements numérotés (max 9 pour rester clavier-friendly)
    reps = s.replacements[:9]
    if reps:
        replacements_block = "\n".join(
            f"  [bold cyan][{i + 1}][/bold cyan] [green]{r}[/green]" for i, r in enumerate(reps)
        )
    else:
        replacements_block = "  [dim](aucune suggestion automatique)[/dim]"

    body = (
        f"{highlighted[:400]}{'...' if len(highlighted) > 400 else ''}\n\n"
        f"[red]Avant :[/red] [red]{s.original!r}[/red]\n"
        f"[green]Suggestions :[/green]\n{replacements_block}\n\n"
        f"[dim]{s.message}[/dim]"
    )
    console.print(
        Panel(
            body,
            title=f"@{swc.paragraph.start}  provider={s.provider}",
            border_style="cyan",
        )
    )


def prompt_user(console: Console, n_replacements: int) -> PromptResult:
    """Prompt utilisateur avec choix numérotés et édition manuelle.

    Retourne ``PromptResult`` avec :
        - kind "a" : accepter la suggestion par défaut [1] ;
        - kind "index" + index=N : accepter le replacement [N+1] ;
        - kind "e" + edited_text : remplacement custom ;
        - kind "r" / "i" / "q" : usuels.
    """
    max_idx = min(n_replacements, 9)
    nums_hint = f"[1-{max_idx}]" if max_idx > 1 else "[1]"
    prompt_text = f"[a]ccept(1) {nums_hint} [e]dit [r]eject [i]gnore [q]uit"
    while True:
        raw = typer.prompt(prompt_text, default="i")
        ch = str(raw).strip().lower()
        if not ch:
            continue
        first = ch[0]
        if first == "a":
            return PromptResult(kind="a")
        if first == "r":
            return PromptResult(kind="r")
        if first == "i":
            return PromptResult(kind="i")
        if first == "q":
            return PromptResult(kind="q")
        if first == "e":
            edited = typer.prompt("Votre correction", default="")
            if not str(edited).strip():
                console.print("[yellow]Édition annulée (vide).[/yellow]")
                continue
            return PromptResult(kind="e", edited_text=str(edited))
        if ch.isdigit():
            idx_1based = int(ch)
            if 1 <= idx_1based <= max_idx:
                return PromptResult(kind="index", index=idx_1based - 1)
            console.print(f"[red]Index hors plage (1..{max_idx}).[/red]")
            continue
        console.print("[red]Choix invalide.[/red]")


def prompt_choice(console: Console) -> Choice:
    """Déprécié : utiliser :func:`prompt_user`. Conservé pour compat."""
    while True:
        raw = typer.prompt("[a]ccept / [r]eject / [i]gnore / [q]uit", default="i")
        ch = str(raw).strip().lower()
        if ch and ch[0] in ("a", "r", "i", "q"):
            return ch[0]  # type: ignore[return-value]
        console.print("[red]Choix invalide.[/red]")


def _validate_custom_replacement(
    original_protected: str,
    edited: str,
) -> tuple[bool, str]:
    """Vérifie qu'un texte édité préserve l'ensemble des tokens présents.

    Returns:
        (ok, message_si_erreur)
    """
    orig_tokens = sorted(extract_token_indices(original_protected))
    edited_tokens = sorted(extract_token_indices(edited))
    if orig_tokens != edited_tokens:
        return False, (
            f"Tokens LaTeX différents : entrée={orig_tokens}, édition={edited_tokens}. "
            "Garder tous les __LATEX_TOKEN_N__ tels quels."
        )
    return True, ""


def run_interactive_fix_loop(
    session: CorrectionSession,
    console: Console | None = None,
    options: InteractiveOptions | None = None,
) -> InteractiveStats:
    """Lance la boucle interactive de validation des suggestions.

    Pour chaque suggestion :
        - skip auto si déjà rejetée auparavant (decisions.json) ;
        - affiche la suggestion avec replacements numérotés ;
        - prompte ;
        - accept/reject/ignore/quit/edit/index selon la réponse ;
        - persiste les rejets si ``persist_decisions=True``.

    Touches :
        - ``[a]`` accepte la suggestion ``[1]`` par défaut.
        - ``[1-9]`` accepte le replacement numéroté correspondant.
        - ``[e]`` permet de taper sa propre correction (validation tokens LaTeX).
        - ``[r]`` rejette (mémorisé).
        - ``[i]`` ignore (pas mémorisé).
        - ``[q]`` quitte la boucle.

    Args:
        session : session prête à itérer (instanciée par l'appelant).
        console : Console Rich. Si None, en crée une.
        options : configuration optionnelle (persistance, affichage).

    Returns:
        InteractiveStats avec les compteurs.
    """
    console = console or Console()
    options = options or InteractiveOptions()

    decisions: DecisionLog | None = None
    if options.persist_decisions and options.project_root_for_decisions is not None:
        decisions = DecisionLog.load(options.project_root_for_decisions)

    stats = InteractiveStats()
    quit_loop = False

    for swc in session.iter_suggestions():
        if quit_loop:
            break

        first_replacement = swc.suggestion.replacements[0] if swc.suggestion.replacements else ""

        if decisions is not None and decisions.is_ignored(
            swc.paragraph.source_slice,
            swc.suggestion.original,
            first_replacement,
            swc.suggestion.provider,
        ):
            stats.auto_skipped += 1
            continue

        # Comptage par provider et type de message (v0.4)
        stats.by_provider[swc.suggestion.provider] += 1
        stats.by_message_type[_first_word(swc.suggestion.message)] += 1

        if options.show_panel:
            display_suggestion(console, swc)

        result = prompt_user(console, n_replacements=len(swc.suggestion.replacements))

        if result.kind == "a":
            session.accept(swc)
            stats.accepted += 1
            if options.collect_decisions:
                stats.accepted_swcs.append(swc)
        elif result.kind == "index":
            session.accept(swc, replacement_index=result.index)
            stats.accepted += 1
            if options.collect_decisions:
                stats.accepted_swcs.append(swc)
        elif result.kind == "e":
            ok, err = _validate_custom_replacement(swc.suggestion.original, result.edited_text)
            if not ok:
                console.print(f"[red]Édition refusée : {err}[/red]")
                stats.ignored += 1
                continue
            session.accept(swc, custom_replacement=result.edited_text)
            stats.accepted += 1
            if options.collect_decisions:
                stats.accepted_swcs.append(swc)
        elif result.kind == "r":
            session.reject(swc)
            if decisions is not None:
                decisions.record_ignored(
                    swc.paragraph.source_slice,
                    swc.suggestion.original,
                    first_replacement,
                    swc.suggestion.provider,
                )
            stats.rejected += 1
            if options.collect_decisions:
                stats.rejected_swcs.append(swc)
        elif result.kind == "i":
            stats.ignored += 1
        elif result.kind == "q":
            quit_loop = True

    if decisions is not None and options.project_root_for_decisions is not None:
        decisions.save(options.project_root_for_decisions)

    return stats
