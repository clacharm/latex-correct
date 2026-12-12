"""Génération d'un rapport HTML auto-suffisant par session de correction.

Produit un .html dans .latex-correct/sessions/ (ou tout chemin choisi) avec :
    - métadonnées de session (date, fichier(s), providers utilisés)
    - statistiques (accepted/rejected/ignored, par provider, par type)
    - liste détaillée des suggestions acceptées et rejetées
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from latex_correct.api import SuggestionWithContext
from latex_correct.interactive import InteractiveStats

_HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>latex-correct — session {timestamp}</title>
<style>
body {{ font-family: -apple-system, system-ui, sans-serif; max-width: 900px;
        margin: 2em auto; padding: 0 1em; color: #222; }}
h1 {{ border-bottom: 2px solid #4a90e2; padding-bottom: .3em; }}
h2 {{ margin-top: 1.5em; color: #2c5282; }}
table {{ border-collapse: collapse; margin: 1em 0; }}
th, td {{ border: 1px solid #ddd; padding: .4em .8em; text-align: left; }}
th {{ background: #f7fafc; }}
.ok {{ color: #2f855a; }}
.ko {{ color: #c53030; }}
.dim {{ color: #718096; font-size: .9em; }}
pre {{ background: #f7fafc; padding: .5em; overflow-x: auto; font-size: .85em; }}
code {{ background: #f7fafc; padding: 0 .2em; }}
</style>
</head>
<body>
<h1>Session latex-correct — {timestamp}</h1>

<h2>Métadonnées</h2>
<ul>
  <li>Date : <code>{iso_date}</code></li>
  <li>Fichier(s) traité(s) : <code>{files}</code></li>
  <li>Providers : <code>{providers}</code></li>
  <li>Total vues : <strong>{total}</strong></li>
</ul>

<h2>Statistiques</h2>
<table>
  <tr><th>Action</th><th>Compteur</th></tr>
  <tr><td class="ok">Acceptées</td><td>{accepted}</td></tr>
  <tr><td class="ko">Rejetées</td><td>{rejected}</td></tr>
  <tr><td>Ignorées</td><td>{ignored}</td></tr>
  <tr><td class="dim">Auto-skip</td><td>{auto_skipped}</td></tr>
</table>

<h3>Par provider</h3>
<table>
  <tr><th>Provider</th><th>Suggestions</th></tr>
  {by_provider_rows}
</table>

<h3>Top types de message</h3>
<table>
  <tr><th>Préfixe</th><th>Occurrences</th></tr>
  {by_message_rows}
</table>

<h2>Suggestions acceptées ({n_accepted})</h2>
{accepted_block}

<h2>Suggestions rejetées ({n_rejected})</h2>
{rejected_block}

</body>
</html>
"""


@dataclass
class SessionReport:
    """Données nécessaires pour générer le rapport HTML."""

    files: list[Path]
    providers: list[str]
    stats: InteractiveStats
    accepted: list[SuggestionWithContext] = field(default_factory=list)
    rejected: list[SuggestionWithContext] = field(default_factory=list)


def write_session_report(
    output: Path,
    report: SessionReport,
) -> Path:
    """Génère le rapport HTML et retourne le chemin écrit."""
    now = datetime.now(UTC)
    timestamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    by_provider_rows = (
        "".join(f"<tr><td>{html.escape(p)}</td><td>{c}</td></tr>" for p, c in sorted(report.stats.by_provider.items()))
        or "<tr><td colspan='2' class='dim'>(aucun)</td></tr>"
    )

    by_message_rows = (
        "".join(
            f"<tr><td>{html.escape(m)}</td><td>{c}</td></tr>" for m, c in report.stats.by_message_type.most_common(10)
        )
        or "<tr><td colspan='2' class='dim'>(aucun)</td></tr>"
    )

    accepted_block = _render_suggestions(report.accepted)
    rejected_block = _render_suggestions(report.rejected)

    content = _HTML_TEMPLATE.format(
        timestamp=timestamp,
        iso_date=now.isoformat(timespec="seconds"),
        files=", ".join(str(f) for f in report.files),
        providers=", ".join(report.providers),
        total=report.stats.total_seen,
        accepted=report.stats.accepted,
        rejected=report.stats.rejected,
        ignored=report.stats.ignored,
        auto_skipped=report.stats.auto_skipped,
        by_provider_rows=by_provider_rows,
        by_message_rows=by_message_rows,
        n_accepted=len(report.accepted),
        n_rejected=len(report.rejected),
        accepted_block=accepted_block,
        rejected_block=rejected_block,
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf-8")
    return output


def _render_suggestions(items: list[SuggestionWithContext]) -> str:
    if not items:
        return "<p class='dim'>(aucune)</p>"
    rows = []
    for swc in items[:200]:  # cap pour éviter HTML géant
        s = swc.suggestion
        replacements = ", ".join(s.replacements[:3])
        rows.append(
            f"<tr><td>@{swc.paragraph.start}</td>"
            f"<td>{html.escape(s.provider)}</td>"
            f"<td><code>{html.escape(s.original)}</code></td>"
            f"<td><code>{html.escape(replacements)}</code></td>"
            f"<td class='dim'>{html.escape(s.message)}</td></tr>"
        )
    table = (
        "<table>"
        "<tr><th>Pos</th><th>Provider</th><th>Avant</th><th>Après</th><th>Message</th></tr>"
        + "".join(rows)
        + "</table>"
    )
    if len(items) > 200:
        table += f"<p class='dim'>... et {len(items) - 200} autres non listées.</p>"
    return table
