"""Wrapper minimal autour de la CLI `git` pour vérifier l'état du dépôt.

Aucune dépendance externe (subprocess uniquement). Le code reste simple :
on délègue tout à `git` via subprocess, on parse `git status --porcelain`.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path

from latex_correct.errors import GitDirtyError, LatexCorrectError

logger = logging.getLogger(__name__)


def git_available() -> bool:
    """True si le binaire `git` est dans PATH."""
    return shutil.which("git") is not None


def find_repo_root(path: Path) -> Path | None:
    """Remonte les parents pour trouver la racine du dépôt Git.

    Args:
        path : fichier ou répertoire de départ.

    Returns:
        Path de la racine (contient .git) ou None si pas un dépôt Git.
    """
    p = path.resolve() if path.is_dir() else path.resolve().parent
    for candidate in [p, *p.parents]:
        if (candidate / ".git").exists():
            return candidate
    return None


def is_clean(repo_root: Path) -> bool:
    """True si `git status --porcelain` ne retourne rien (pas de modifications).

    Args:
        repo_root : racine du dépôt Git.

    Raises:
        LatexCorrectError : si la commande git échoue.
    """
    if not git_available():
        raise LatexCorrectError("Le binaire `git` n'est pas installé.")
    try:
        result = subprocess.run(  # noqa: S603, S607
            ["git", "status", "--porcelain"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise LatexCorrectError(f"`git status` a échoué : {exc}") from exc
    return result.stdout.strip() == ""


def require_clean(file: Path, allow_dirty: bool) -> None:
    """Vérifie que le dépôt qui contient `file` est propre.

    Si `allow_dirty=True`, ne fait que logger un warning.
    Si le fichier n'est PAS dans un dépôt Git, ne fait rien (warning).
    Sinon, lève GitDirtyError si le dépôt a des modifications non commitées.

    Args:
        file : fichier ciblé (la racine est cherchée à partir de lui).
        allow_dirty : si True, ne lève pas d'erreur.

    Raises:
        GitDirtyError : si le dépôt est sale et allow_dirty=False.
    """
    root = find_repo_root(file)
    if root is None:
        logger.warning("Pas un dépôt Git : %s", file)
        return

    if is_clean(root):
        return

    if allow_dirty:
        logger.warning("Dépôt Git non propre (allow-dirty activé) : %s", root)
        return

    raise GitDirtyError(
        f"Le dépôt Git contient des modifications non commitées : {root}\n"
        "Faire un commit, ou passer --allow-dirty pour ignorer."
    )
