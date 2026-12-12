"""Prompts système embarqués pour le provider LLM local."""

from __future__ import annotations

from pathlib import Path

PROMPTS_DIR = Path(__file__).parent


def load_prompt(name: str) -> str:
    """Charge un prompt système depuis le dossier embarqué.

    Args:
        name: nom de base sans extension (ex. "system_orthographe").

    Returns:
        Contenu textuel du fichier Markdown.
    """
    path = PROMPTS_DIR / f"{name}.md"
    return path.read_text(encoding="utf-8")
