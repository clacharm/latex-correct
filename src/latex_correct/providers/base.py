"""Interface des providers de correction."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Suggestion:
    """Une suggestion de correction émise par un provider."""

    start: int
    end: int
    original: str
    replacements: list[str]
    message: str
    provider: str
    confidence: float | None = None


class CorrectionProvider(Protocol):
    """Interface d'un provider de correction (LanguageTool, macOS, LLM, etc.)."""

    name: str

    def check(self, text: str, language: str) -> list[Suggestion]:
        """Retourne la liste des suggestions pour un texte donné."""
        ...
