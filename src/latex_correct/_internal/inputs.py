"""Détection des fichiers inclus via \\input{...} et \\include{...}.

Approche : regex sur le source brut (le visiteur pylatexenc ne nous donne
pas facilement les targets car ce sont des commandes protégées).
Résolution : chemin relatif au répertoire du fichier appelant, extension
.tex ajoutée si absente. Récursion limitée pour éviter les boucles.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)

# \input{path}, \include{path}, \subfile{path} (sans %{})
# Capture le contenu de l'argument
_INPUT_RE: re.Pattern[str] = re.compile(r"\\(?:input|include|subfile)\s*\{\s*([^}]+?)\s*\}")

MAX_DEPTH = 10  # protection contre les cycles


def find_input_files(
    main_file: Path,
    *,
    visited: set[Path] | None = None,
    depth: int = 0,
) -> list[Path]:
    """Retourne main_file + tous les fichiers inclus, récursivement.

    Args:
        main_file : fichier racine.
        visited : set interne pour casser les cycles.
        depth : limite récursive.

    Returns:
        Liste de Path triée dans l'ordre d'apparition. main_file en tête.
        Doublons éliminés.
    """
    main_file = main_file.resolve()
    visited = visited if visited is not None else set()

    if main_file in visited:
        return []
    if depth > MAX_DEPTH:
        logger.warning("Profondeur max atteinte sur %s", main_file)
        return []
    if not main_file.is_file():
        logger.warning("Fichier introuvable : %s", main_file)
        return []

    visited.add(main_file)
    result: list[Path] = [main_file]

    try:
        source = main_file.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        # Encoding détecté plus tard côté Project ; pour la résolution
        # statique des \input, on tolère
        source = main_file.read_bytes().decode("utf-8", errors="ignore")

    base_dir = main_file.parent

    for m in _INPUT_RE.finditer(source):
        target = m.group(1).strip()
        candidate = _resolve(base_dir, target)
        if candidate is None:
            logger.warning("\\input cible introuvable : %s (depuis %s)", target, main_file)
            continue
        # Recurse
        for nested in find_input_files(candidate, visited=visited, depth=depth + 1):
            if nested not in result:
                result.append(nested)

    return result


def _resolve(base_dir: Path, target: str) -> Path | None:
    """Résout `target` (relatif à base_dir) en ajoutant .tex si nécessaire."""
    candidates = [base_dir / target]
    if not target.endswith(".tex"):
        candidates.append(base_dir / f"{target}.tex")
    for c in candidates:
        if c.is_file():
            return c.resolve()
    return None
