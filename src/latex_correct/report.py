"""Génération de rapports d'audit LaTeX via TeXtidote (subprocess).

TeXtidote analyse le fichier source entier et produit un rapport HTML ou JSON.
Si textidote n'est pas installé, ToolUnavailableError est levée.
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from latex_correct.errors import LatexCorrectError

logger = logging.getLogger(__name__)


class ToolUnavailableError(LatexCorrectError):
    """L'outil externe (textidote) n'est pas installé."""


class ReportFormat(StrEnum):
    HTML = "html"
    JSON = "json"


@dataclass(frozen=True)
class ReportResult:
    output_path: Path
    format: ReportFormat
    duration_seconds: float
    warnings_count: int | None


def find_textidote() -> str | None:
    """Cherche textidote dans PATH."""
    return shutil.which("textidote")


def run_textidote(
    source: Path,
    output: Path,
    format: ReportFormat = ReportFormat.HTML,
    language: str = "fr",
    timeout: int = 300,
) -> ReportResult:
    """Lance textidote en subprocess.

    Raises:
        ToolUnavailableError : si textidote absent du PATH.
        LatexCorrectError : timeout ou sortie vide.
    """
    binary = find_textidote()
    if binary is None:
        raise ToolUnavailableError(
            "textidote n'est pas installé ou introuvable dans PATH. Voir https://github.com/sylvainhalle/textidote"
        )

    cmd = [
        binary,
        "--check",
        _lang_code(language),
        "--output",
        format.value,
        str(source),
    ]
    logger.info("Lancement TeXtidote : %s", " ".join(cmd))

    start = time.monotonic()
    try:
        result = subprocess.run(  # noqa: S603
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise LatexCorrectError(f"TeXtidote a dépassé {timeout} secondes") from exc

    duration = time.monotonic() - start

    if not result.stdout:
        raise LatexCorrectError(
            f"TeXtidote n'a produit aucune sortie (exit={result.returncode}, stderr={result.stderr[:200]})"
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(result.stdout, encoding="utf-8")

    warnings_count = _parse_warnings_count(result.stderr)

    return ReportResult(
        output_path=output,
        format=format,
        duration_seconds=duration,
        warnings_count=warnings_count,
    )


def _lang_code(short: str) -> str:
    """TeXtidote utilise des codes courts (fr, en, de, es)."""
    return short.lower()


def _parse_warnings_count(stderr: str) -> int | None:
    """Tente d'extraire le nombre de warnings depuis stderr ('Found N warnings')."""
    match = re.search(r"Found\s+(\d+)\s+warning", stderr)
    return int(match.group(1)) if match else None
