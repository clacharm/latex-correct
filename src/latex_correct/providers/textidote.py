"""Provider TeXtidote (audit global via sortie JSON)."""

from __future__ import annotations

from latex_correct.providers.base import Suggestion


class TextidoteProvider:
    """Provider basé sur l'exécutable `textidote` (sortie JSON)."""

    name = "textidote"

    def __init__(
        self,
        language: str = "fr",
        binary: str = "textidote",
        allowlist: frozenset[str] | None = None,
    ) -> None:
        self.language = language
        self.binary = binary
        self.allowlist = allowlist or frozenset()

    def check(self, text: str, language: str) -> list[Suggestion]:
        """Lance textidote sur un texte et convertit les diagnostics en suggestions."""
        raise NotImplementedError
