"""Provider macOS basé sur NSSpellChecker via pyobjc.

Activé uniquement sur Darwin. Sur Linux, l'instanciation lève RuntimeError
(le registry expose toujours la classe pour des messages d'erreur clairs).

Implémentation : appel direct à NSSpellChecker.sharedSpellChecker(), pas
de binaire Swift externe.
"""

from __future__ import annotations

import logging
import re
import sys
from typing import Any

from latex_correct.providers.base import Suggestion

logger = logging.getLogger(__name__)

# Pattern de détection des tokens LaTeX pour éviter de proposer des
# corrections qui chevauchent un fragment LaTeX protégé.
_TOKEN_PATTERN: re.Pattern[str] = re.compile(r"__LATEX_TOKEN_\d+__")


class MacosProvider:
    """Provider NSSpellChecker (correcteur natif macOS).

    Le shared spell checker est instancié paresseusement au premier check().
    Sur Linux, _ensure_checker lève RuntimeError.
    """

    name = "macos"

    def __init__(
        self,
        language: str = "fr",
        allowlist: frozenset[str] | None = None,
    ) -> None:
        self.language = language
        self.allowlist = allowlist or frozenset()
        self._checker: Any | None = None

    def _macos_language_code(self) -> str:
        """Convertit un code court ('fr') en code macOS ('fr_FR')."""
        mapping = {"fr": "fr_FR", "en": "en_US", "de": "de_DE", "es": "es_ES"}
        return mapping.get(self.language, self.language)

    def _ensure_checker(self) -> Any:
        if sys.platform != "darwin":
            raise RuntimeError(
                f"Le provider macos n'est disponible que sur macOS. Plateforme courante : {sys.platform}."
            )
        if self._checker is None:
            try:
                from AppKit import NSSpellChecker  # type: ignore[import-untyped,import-not-found,unused-ignore]
            except ImportError as exc:
                raise RuntimeError(
                    "pyobjc-framework-Cocoa n'est pas installé. Installer avec : pip install 'latex-correct[macos]'"
                ) from exc
            logger.info(
                "Initialisation NSSpellChecker (langue=%s)",
                self._macos_language_code(),
            )
            self._checker = NSSpellChecker.sharedSpellChecker()
        return self._checker

    def check(self, text: str, language: str) -> list[Suggestion]:
        """Analyse le texte et retourne les suggestions.

        Args:
            text : texte à analyser (typiquement déjà protégé par tokens).
            language : code court (ignoré, on utilise self.language).

        Returns:
            Liste de Suggestion. Positions relatives à `text`.
        """
        checker = self._ensure_checker()
        lang = self._macos_language_code()

        suggestions: list[Suggestion] = []
        start = 0
        text_length = len(text)
        # Garde-fou anti-boucle infinie (au cas où l'API retourne un range invalide)
        max_iterations = text_length + 100
        iteration = 0

        # Les noms des méthodes ObjC sont longs : on les capture localement
        # pour éviter de dépasser la longueur de ligne.
        check_spelling = checker.checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_
        guesses_for_word = checker.guessesForWordRange_inString_language_inSpellDocumentWithTag_

        while start < text_length and iteration < max_iterations:
            iteration += 1
            range_, _word_count = check_spelling(text, start, lang, False, 0, None)
            location = int(range_.location)
            length = int(range_.length)
            if length == 0:
                # Plus de fautes
                break

            # Garde-fou : avancer même si l'API ne le fait pas
            next_start = max(location + length, start + 1)

            segment = text[location : location + length]

            # Filtrer chevauchement avec un token LaTeX
            if _token_overlaps(text, location, location + length):
                logger.debug("Suggestion macOS ignorée (chevauche un token): %s", segment)
                start = next_start
                continue

            # Filtrer allowlist
            if segment in self.allowlist:
                logger.debug("Suggestion macOS ignorée (allowlist): %s", segment)
                start = next_start
                continue

            # Récupérer les guesses
            guesses_ns = guesses_for_word(range_, text, lang, 0)
            replacements = [str(g) for g in guesses_ns] if guesses_ns else []
            if not replacements:
                start = next_start
                continue

            suggestions.append(
                Suggestion(
                    start=location,
                    end=location + length,
                    original=segment,
                    replacements=replacements,
                    message="Mot possiblement mal orthographié",
                    provider=self.name,
                    confidence=None,
                )
            )
            start = next_start

        return suggestions

    def close(self) -> None:
        """Libère la référence au shared spell checker."""
        # NSSpellChecker est un singleton géré par AppKit, on relâche juste
        # notre référence locale.
        self._checker = None


def _token_overlaps(text: str, start: int, end: int) -> bool:
    """True si l'intervalle [start, end) chevauche un __LATEX_TOKEN_*__."""
    return any(m.start() < end and m.end() > start for m in _TOKEN_PATTERN.finditer(text))
