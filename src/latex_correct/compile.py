"""Recompilation LaTeX post-correction via latexmk."""

from __future__ import annotations

import logging
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from latex_correct.errors import CompilationError, LatexCorrectError

logger = logging.getLogger(__name__)

DEFAULT_LATEXMK_CMD = "latexmk -pdf -interaction=nonstopmode"


@dataclass(frozen=True)
class CompileResult:
    success: bool
    duration_seconds: float
    return_code: int
    log_tail: str  # 30 dernières lignes de stdout+stderr


def latexmk_available() -> bool:
    """True si `latexmk` est dans PATH."""
    return shutil.which("latexmk") is not None


def compile_file(
    file: Path,
    command: str = DEFAULT_LATEXMK_CMD,
    timeout: int = 180,
) -> CompileResult:
    """Compile un .tex via latexmk.

    Args:
        file : fichier .tex à compiler.
        command : commande complète (avec options) — le fichier est ajouté à la fin.
        timeout : limite en secondes.

    Returns:
        CompileResult avec success, durée et log tail.

    Raises:
        LatexCorrectError : si latexmk n'est pas installé.
        CompilationError : si latexmk dépasse le timeout.
    """
    if not latexmk_available():
        raise LatexCorrectError("latexmk n'est pas installé ou introuvable dans PATH.")

    parts = command.split() + [file.name]
    workdir = file.parent
    logger.info("Compilation : %s (cwd=%s)", " ".join(parts), workdir)

    start = time.monotonic()
    try:
        result = subprocess.run(  # noqa: S603
            parts,
            cwd=workdir,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise CompilationError(f"latexmk a dépassé {timeout} secondes") from exc

    duration = time.monotonic() - start
    log_tail = "\n".join((result.stdout + "\n" + result.stderr).splitlines()[-30:])

    return CompileResult(
        success=(result.returncode == 0),
        duration_seconds=duration,
        return_code=result.returncode,
        log_tail=log_tail,
    )
