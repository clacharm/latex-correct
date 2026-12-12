"""Point d'entrée CLI de latex-correct."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

if TYPE_CHECKING:
    from latex_correct.interactive import InteractiveStats

app = typer.Typer(
    name="latex-correct",
    help="Correcteur local intelligent pour documents LaTeX.",
    no_args_is_help=True,
)
console = Console()


@app.callback()
def main(
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="Logs INFO")] = False,
    debug: Annotated[bool, typer.Option("--debug", help="Logs DEBUG")] = False,
) -> None:
    """latex-correct : correcteur LaTeX local."""
    level = logging.WARNING
    if verbose:
        level = logging.INFO
    if debug:
        level = logging.DEBUG
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


@app.command()
def check(
    file: Path = typer.Argument(..., exists=True, help="Fichier .tex à analyser"),
    lang: str = typer.Option("fr", "--lang", help="Langue cible"),
    providers: str = typer.Option(
        "languagetool",
        "--providers",
        help="Providers séparés par virgules (ex: languagetool,macos).",
    ),
    config: Path | None = typer.Option(
        None,
        "--config",
        help="Chemin vers latex-correct.toml (sinon auto-détection).",
    ),
    limit: int = typer.Option(
        20,
        "--limit",
        help="Nombre maximum de suggestions à afficher (0 = pas de limite).",
    ),
    follow_input: bool = typer.Option(
        False,
        "--follow-input",
        help="Traverse récursivement les \\input{...} et \\include{...} depuis le fichier racine.",
    ),
    picky: bool = typer.Option(
        False,
        "--picky",
        help="Active le mode 'picky' de LanguageTool (détecte plus de fautes : a/à, ce/se, etc.).",
    ),
) -> None:
    """Analyse un fichier LaTeX sans le modifier et liste les suggestions."""
    from latex_correct import CorrectionSession, Project
    from latex_correct._internal.inputs import find_input_files
    from latex_correct.api import SuggestionWithContext
    from latex_correct.config import find_config, load_config

    config_path = config or find_config(file)
    cfg = load_config(config_path)
    base_dir = config_path.parent if config_path else file.parent
    allowlist = frozenset(cfg.resolve_allowlist(base_dir))
    if config_path:
        console.print(f"[dim]Config : {config_path}[/dim]")
    if allowlist:
        console.print(f"[dim]Allowlist : {len(allowlist)} terme(s)[/dim]")

    files_to_process: list[Path] = [file]
    if follow_input:
        files_to_process = find_input_files(file)
        if len(files_to_process) > 1:
            console.print(f"[dim]Suivi des inclusions : {len(files_to_process)} fichier(s) à traiter.[/dim]")

    provider_names = [p.strip() for p in providers.split(",") if p.strip()]
    total_count = 0
    all_swcs: list[SuggestionWithContext] = []
    for target_file in files_to_process:
        if len(files_to_process) > 1:
            console.print(f"\n[bold cyan]>>> {target_file}[/bold cyan]\n")

        project = Project.from_path(target_file)
        session = CorrectionSession(
            project=project,
            providers=provider_names,
            interactive=False,
            language=lang,
            allowlist=allowlist,
            picky=picky,
        )
        count = 0
        try:
            for swc in session.iter_suggestions():
                s = swc.suggestion
                console.print(
                    f"[cyan]@{swc.paragraph.start}[/cyan] "
                    f"[yellow]{s.provider}[/yellow] "
                    f"[red]{s.original!r}[/red] → "
                    f"[green]{', '.join(s.replacements[:3])}[/green]  "
                    f"[dim]({s.message})[/dim]"
                )
                all_swcs.append(swc)
                count += 1
                total_count += 1
                if limit and count >= limit:
                    console.print(f"[dim]... (limité à {limit} suggestions)[/dim]")
                    break
        finally:
            session.close()

    if total_count == 0:
        console.print("[green]Aucune suggestion trouvée.[/green]")
    else:
        by_provider: dict[str, int] = {}
        for s_with_ctx in all_swcs:
            p_name = s_with_ctx.suggestion.provider
            by_provider[p_name] = by_provider.get(p_name, 0) + 1
        table = Table(title="Résumé", show_header=True)
        table.add_column("Provider", style="cyan")
        table.add_column("Suggestions", justify="right", style="yellow")
        for p_name, n in sorted(by_provider.items()):
            table.add_row(p_name, str(n))
        table.add_row("[bold]TOTAL[/bold]", f"[bold]{total_count}[/bold]")
        console.print(table)
    raise typer.Exit(code=0 if total_count == 0 else 1)


def _render_stats(stats: InteractiveStats) -> None:
    """Affiche les statistiques d'une session sous forme de tables Rich."""
    table = Table(title="Résumé de session", show_header=True)
    table.add_column("Action", style="cyan")
    table.add_column("Compteur", justify="right", style="yellow")
    table.add_row("Acceptées", str(stats.accepted))
    table.add_row("Rejetées", str(stats.rejected))
    table.add_row("Ignorées", str(stats.ignored))
    table.add_row("Auto-skip", str(stats.auto_skipped))
    table.add_row("[bold]Total vues[/bold]", f"[bold]{stats.total_seen}[/bold]")
    console.print(table)

    if stats.by_provider:
        ptable = Table(title="Par provider", show_header=True)
        ptable.add_column("Provider", style="cyan")
        ptable.add_column("Suggestions", justify="right", style="yellow")
        for prov, count in sorted(stats.by_provider.items()):
            ptable.add_row(prov, str(count))
        console.print(ptable)

    if stats.by_message_type:
        mtable = Table(title="Top 5 types de message", show_header=True)
        mtable.add_column("Préfixe message", style="cyan")
        mtable.add_column("Occurrences", justify="right", style="yellow")
        for msg, count in stats.by_message_type.most_common(5):
            mtable.add_row(msg, str(count))
        console.print(mtable)


@app.command()
def fix(
    file: Path = typer.Argument(..., exists=True, help="Fichier .tex à corriger."),
    interactive: bool = typer.Option(
        True,
        "--interactive/--non-interactive",
        help="Active la validation suggestion par suggestion.",
    ),
    providers: str = typer.Option("languagetool", "--providers"),
    lang: str = typer.Option("fr", "--lang"),
    config: Path | None = typer.Option(None, "--config"),
    backup: bool = typer.Option(False, "--backup", help="Garde un .bak avant écriture."),
    dry_run: bool = typer.Option(False, "--dry-run", help="N'écrit pas, affiche seulement."),
    allow_dirty: bool = typer.Option(
        False,
        "--allow-dirty",
        help="Autoriser l'exécution même si le dépôt Git n'est pas propre.",
    ),
    no_git_check: bool = typer.Option(
        False,
        "--no-git-check",
        help="Désactiver complètement la vérification Git.",
    ),
    compile_at_end: bool = typer.Option(
        False,
        "--compile-at-end",
        help="Recompile le fichier avec latexmk après écriture.",
    ),
    follow_input: bool = typer.Option(
        False,
        "--follow-input",
        help="Traverse récursivement les \\input{...} et \\include{...} depuis le fichier racine.",
    ),
    session_report: Path | None = typer.Option(
        None,
        "--session-report",
        help="Génère un rapport HTML de la session à ce chemin.",
    ),
    picky: bool = typer.Option(
        False,
        "--picky",
        help="Active le mode 'picky' de LanguageTool (détecte plus de fautes : a/à, ce/se, etc.).",
    ),
) -> None:
    """Corrige un fichier LaTeX (interactif par défaut)."""
    from latex_correct import CorrectionSession, Project
    from latex_correct._internal.inputs import find_input_files
    from latex_correct.config import find_config, load_config
    from latex_correct.errors import GitDirtyError, LatexCorrectError
    from latex_correct.git import require_clean
    from latex_correct.interactive import (
        InteractiveOptions,
        InteractiveStats,
        run_interactive_fix_loop,
    )

    if not interactive:
        console.print("[red]--non-interactive non encore supporté pour fix.[/red]")
        raise typer.Exit(code=2)

    if not no_git_check:
        try:
            require_clean(file, allow_dirty=allow_dirty)
        except GitDirtyError as exc:
            console.print(f"[red]{exc}[/red]")
            raise typer.Exit(code=4) from exc

    config_path = config or find_config(file)
    cfg = load_config(config_path)
    base_dir = config_path.parent if config_path else file.parent
    allowlist = frozenset(cfg.resolve_allowlist(base_dir))

    files_to_process: list[Path] = [file]
    if follow_input:
        files_to_process = find_input_files(file)
        if len(files_to_process) > 1:
            console.print(f"[dim]Suivi des inclusions : {len(files_to_process)} fichier(s) à traiter.[/dim]")

    provider_names = [p.strip() for p in providers.split(",") if p.strip()]
    collect = session_report is not None
    total_stats = InteractiveStats()
    total_applied = 0

    for target_file in files_to_process:
        if len(files_to_process) > 1:
            console.print(f"\n[bold cyan]>>> {target_file}[/bold cyan]\n")

        project = Project.from_path(target_file)
        project_root = target_file.parent

        session = CorrectionSession(
            project=project,
            providers=provider_names,
            language=lang,
            interactive=True,
            allowlist=allowlist,
            picky=picky,
        )

        try:
            stats = run_interactive_fix_loop(
                session,
                console=console,
                options=InteractiveOptions(
                    persist_decisions=True,
                    project_root_for_decisions=project_root,
                    collect_decisions=collect,
                ),
            )

            # Cumul des stats sur l'ensemble des fichiers
            total_stats.accepted += stats.accepted
            total_stats.rejected += stats.rejected
            total_stats.ignored += stats.ignored
            total_stats.auto_skipped += stats.auto_skipped
            total_stats.by_provider.update(stats.by_provider)
            total_stats.by_message_type.update(stats.by_message_type)
            if collect:
                total_stats.accepted_swcs.extend(stats.accepted_swcs)
                total_stats.rejected_swcs.extend(stats.rejected_swcs)

            if stats.accepted > 0 and not dry_run:
                n = session.apply(backup=backup)
                total_applied += n
                console.print(f"[green]{n} correction(s) écrite(s) dans {target_file}.[/green]")
            elif stats.accepted > 0 and dry_run:
                console.print("[dim]Dry-run : aucune écriture.[/dim]")

            if compile_at_end and stats.accepted > 0 and not dry_run:
                from latex_correct.compile import compile_file
                from latex_correct.errors import CompilationError

                console.print("[dim]Recompilation…[/dim]")
                try:
                    cresult = compile_file(target_file)
                except (CompilationError, LatexCorrectError) as exc:
                    console.print(f"[red]Compilation échouée : {exc}[/red]")
                    raise typer.Exit(code=5) from exc

                if cresult.success:
                    console.print(f"[green]Compilation OK ({cresult.duration_seconds:.1f}s)[/green]")
                else:
                    console.print(
                        f"[red]Compilation échouée (exit={cresult.return_code}, {cresult.duration_seconds:.1f}s).[/red]"
                    )
                    console.print("[dim]Dernières lignes du log :[/dim]")
                    console.print(cresult.log_tail)
                    raise typer.Exit(code=5)
        finally:
            session.close()

    console.print()
    _render_stats(total_stats)

    if session_report is not None:
        from latex_correct.report_session import SessionReport, write_session_report

        report = SessionReport(
            files=files_to_process,
            providers=provider_names,
            stats=total_stats,
            accepted=total_stats.accepted_swcs,
            rejected=total_stats.rejected_swcs,
        )
        out = write_session_report(session_report, report)
        console.print(f"[green]Rapport session : {out}[/green]")

    raise typer.Exit(code=0)


@app.command()
def reformulate(
    file: Path = typer.Argument(..., exists=True, help="Fichier .tex"),
    paragraph: int = typer.Option(
        ...,
        "--paragraph",
        "-p",
        help="Index du paragraphe corrigeable (0-indexé).",
    ),
    model: str = typer.Option("qwen2.5:7b", "--model", help="Modèle Ollama."),
    base_url: str = typer.Option("http://localhost:11434", "--base-url"),
    interactive: bool = typer.Option(
        True,
        "--interactive/--non-interactive",
        help="Validation humaine (obligatoire pour reformulation).",
    ),
    config: Path | None = typer.Option(None, "--config"),
) -> None:
    """Reformule UN paragraphe (commande non-batch, validation obligatoire)."""
    from datetime import UTC, datetime

    from latex_correct import Project
    from latex_correct._internal.paragraphs import collect_paragraphs
    from latex_correct._internal.tokens import restore_latex_fragments
    from latex_correct.config import find_config, load_config
    from latex_correct.providers.llm import LLMProvider

    if not interactive:
        console.print(
            "[red]La commande reformulate exige une validation humaine (option --interactive obligatoire).[/red]"
        )
        raise typer.Exit(code=2)

    config_path = config or find_config(file)
    cfg = load_config(config_path)

    project = Project.from_path(file)
    paragraphs = collect_paragraphs(project.root, project.source)

    if not paragraphs:
        console.print("[yellow]Aucun paragraphe corrigeable détecté.[/yellow]")
        raise typer.Exit(code=0)

    if paragraph < 0 or paragraph >= len(paragraphs):
        console.print(f"[red]Index hors plage : {paragraph} (disponibles : 0..{len(paragraphs) - 1}).[/red]")
        raise typer.Exit(code=2)

    p = paragraphs[paragraph]

    provider = LLMProvider(
        mode="reformulation",
        model=model,
        base_url=base_url,
        language=cfg.language.default,
    )
    try:
        suggestions = provider.check(p.protected_text, cfg.language.default)
    finally:
        provider.close()

    if not suggestions:
        console.print("[yellow]Aucune reformulation proposée (ou rejetée par garde-fous).[/yellow]")
        raise typer.Exit(code=0)

    sug = suggestions[0]
    original_restored = restore_latex_fragments(p.protected_text, p.token_map)
    corrected_restored = restore_latex_fragments(sug.replacements[0], p.token_map)

    console.print(Panel(original_restored, title="AVANT", border_style="red"))
    console.print(Panel(corrected_restored, title="APRÈS", border_style="green"))

    raw_choice = typer.prompt("[a]ccepter / [r]ejeter / [q]uitter", default="r")
    choice = str(raw_choice).strip().lower()

    if choice and choice[0] == "a":
        out_dir = file.parent / "reports" / "reformulations"
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        log_file = out_dir / f"{ts}_p{paragraph}.md"
        log_file.write_text(
            f"# Reformulation paragraphe {paragraph} de {file.name}\n\n"
            f"**Modèle** : {model}\n\n"
            "## Avant\n\n```\n" + original_restored + "\n```\n\n"
            "## Après\n\n```\n" + corrected_restored + "\n```\n",
            encoding="utf-8",
        )
        console.print(f"[green]Reformulation enregistrée : {log_file}[/green]")
        console.print(
            "[dim]Note : la reformulation est consignée pour relecture ; "
            "elle n'est PAS écrite dans le fichier source. "
            "Copier/coller manuellement après validation.[/dim]"
        )
        raise typer.Exit(code=0)

    console.print("[yellow]Reformulation refusée.[/yellow]")
    raise typer.Exit(code=0)


@app.command()
def normalize(
    file: Path = typer.Argument(..., exists=True),
    utf8: bool = typer.Option(False, "--utf8"),
) -> None:
    """Normalise l'encodage d'un fichier LaTeX."""
    console.print(f"[yellow]normalize[/yellow] : à implémenter (file={file}, utf8={utf8})")
    raise typer.Exit(code=1)


@app.command()
def report(
    file: Path = typer.Argument(..., exists=True, help="Fichier .tex à analyser"),
    output: Path = typer.Option(
        Path("rapport.html"),
        "--output",
        "-o",
        help="Chemin du fichier de sortie.",
    ),
    format: str = typer.Option(
        "html",
        "--format",
        "-f",
        help="Format du rapport : html ou json.",
    ),
    tool: str = typer.Option(
        "textidote",
        "--tool",
        help="Outil d'audit (seul textidote est supporté en v0.2).",
    ),
    lang: str = typer.Option("fr", "--lang"),
) -> None:
    """Génère un rapport d'audit LaTeX (HTML ou JSON) via TeXtidote."""
    from latex_correct.report import (
        ReportFormat,
        ToolUnavailableError,
        run_textidote,
    )

    if tool != "textidote":
        console.print(f"[red]Outil non supporté : {tool}[/red]")
        raise typer.Exit(code=2)

    try:
        fmt = ReportFormat(format)
    except ValueError as exc:
        console.print(f"[red]Format inconnu : {format}. Valeurs : html, json[/red]")
        raise typer.Exit(code=2) from exc

    try:
        result = run_textidote(file, output, fmt, lang)
    except ToolUnavailableError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from exc

    msg = f"[green]Rapport écrit : {result.output_path}[/green] [dim]({result.duration_seconds:.1f}s"
    if result.warnings_count is not None:
        msg += f", {result.warnings_count} warnings"
    msg += ")[/dim]"
    console.print(msg)
    raise typer.Exit(code=0)


decisions_app = typer.Typer(help="Gestion des décisions humaines persistées.")
app.add_typer(decisions_app, name="decisions")


@decisions_app.command("list")
def decisions_list() -> None:
    """Liste les décisions enregistrées."""
    console.print("[yellow]decisions list[/yellow] : à implémenter")
    raise typer.Exit(code=1)


@decisions_app.command("clear")
def decisions_clear() -> None:
    """Efface le fichier .latex-correct/decisions.json."""
    console.print("[yellow]decisions clear[/yellow] : à implémenter")
    raise typer.Exit(code=1)


config_app = typer.Typer(help="Gestion de la configuration latex-correct.toml.")
app.add_typer(config_app, name="config")


@config_app.command("init")
def config_init(
    force: bool = typer.Option(False, "--force", help="Écrase si existe."),
) -> None:
    """Génère un latex-correct.toml par défaut dans le répertoire courant."""
    target = Path.cwd() / "latex-correct.toml"
    if target.exists() and not force:
        console.print(f"[red]{target} existe déjà. Utiliser --force.[/red]")
        raise typer.Exit(code=1)
    template = """\
[language]
default = "fr"

[encoding]
normalize_utf8 = true

[providers]
default = ["languagetool"]

[terms]
# Liste inline de termes à ne JAMAIS corriger (acronymes techniques, noms propres, etc.)
allow = [
    # "GEII",
    # "Nyquist",
    # "Sallen-Key",
]

# Fichiers externes (un terme par ligne, # = commentaire) :
allow_files = [
    # "vocabulaire.txt",
]

[latex]
compile = "latexmk -pdf -interaction=nonstopmode main.tex"
"""
    target.write_text(template, encoding="utf-8")
    console.print(f"[green]Créé : {target}[/green]")
    raise typer.Exit(code=0)


if __name__ == "__main__":
    app()
