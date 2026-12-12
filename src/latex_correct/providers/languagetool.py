"""Provider LanguageTool local pour la correction orthographique/grammaticale."""

from __future__ import annotations

import logging
from typing import Any

from latex_correct._internal.tokens import TOKEN_PATTERN
from latex_correct.providers.base import Suggestion

logger = logging.getLogger(__name__)


class LanguageToolProvider:
    """Provider basé sur language-tool-python.

    Le serveur LanguageTool (Java) est démarré paresseusement au premier appel
    à `check()`. Il est réutilisé entre paragraphes pour éviter le coût de
    démarrage répété.
    """

    name = "languagetool"

    def __init__(
        self,
        language: str = "fr",
        allowlist: frozenset[str] | None = None,
        picky: bool = False,
    ) -> None:
        self.language = language
        self.allowlist = allowlist or frozenset()
        self.picky = picky
        self._tool: Any | None = None  # type non importé statiquement

    def _ensure_tool(self) -> Any:
        """Démarre LanguageTool si nécessaire et retourne l'instance."""
        if self._tool is None:
            # Import lazy pour éviter le coût d'initialisation à l'import du module
            import language_tool_python

            logger.info(
                "Démarrage du serveur LanguageTool (langue=%s, picky=%s)",
                self.language,
                self.picky,
            )
            self._tool = language_tool_python.LanguageTool(self._lt_language_code())
            if self.picky:
                self._tool.picky = True
        return self._tool

    @staticmethod
    def _extract_error_length(match: Any) -> int:
        """Récupère la longueur de l'erreur quelle que soit la casse de l'attribut."""
        # On essaie la version camelCase d'abord car nos tests utilisent un
        # MagicMock qui définit `errorLength` explicitement et accepte aussi
        # n'importe quelle requête d'attribut.
        try:
            value = match.errorLength
            if isinstance(value, int):
                return value
        except AttributeError:
            pass
        return int(match.error_length)

    def _lt_language_code(self) -> str:
        """Convertit un code court ('fr') en code LanguageTool ('fr-FR')."""
        mapping = {"fr": "fr-FR", "en": "en-US", "de": "de-DE", "es": "es-ES"}
        return mapping.get(self.language, self.language)

    @staticmethod
    def _is_midword_single_letter(text: str, start: int, end: int) -> bool:
        """Detecte un faux positif typique du mode picky.

        LanguageTool en mode picky signale parfois une lettre isolee (souvent
        « a ») alors qu'elle n'est en realite qu'un fragment colle a un mot
        (ex : la sequence accentuee mal decodee). On considere que c'est un
        faux positif quand le segment fait exactement une lettre et qu'un
        caractere alphabetique le jouxte immediatement (a gauche ou a droite).
        """
        if end - start != 1 or not text[start:end].isalpha():
            return False
        before = text[start - 1] if start > 0 else ""
        after = text[end] if end < len(text) else ""
        return before.isalpha() or after.isalpha()

    def check(self, text: str, language: str) -> list[Suggestion]:
        """Analyse un texte et retourne les suggestions de correction.

        Args:
            text: texte à analyser (typiquement déjà protégé par tokens).
            language: code court de langue (ignoré si différent de self.language
                en v0.1, à étendre plus tard pour multilingue).

        Returns:
            Liste de Suggestion. Les positions start/end sont relatives au
            texte d'entrée.
        """
        tool = self._ensure_tool()
        matches = tool.check(text)
        # Pré-calcul des intervalles des tokens présents dans le texte
        token_spans = [(m.start(), m.end()) for m in TOKEN_PATTERN.finditer(text)]
        suggestions: list[Suggestion] = []
        for match in matches:
            # language-tool-python expose `error_length` (snake_case).
            # Les tests utilisent `errorLength` (camelCase d'origine) ; on
            # accepte les deux pour rester compatible.
            error_length = self._extract_error_length(match)
            start = match.offset
            end = match.offset + error_length
            segment = text[start:end]
            # Filtrer : on ne propose pas de suggestion qui chevauche un token,
            # même partiellement (ex : "__LAT" est un préfixe d'un token).
            if any(start < t_end and end > t_start for t_start, t_end in token_spans):
                logger.debug("Suggestion ignorée car chevauche un token LaTeX: %s", segment)
                continue
            if "__LATEX_TOKEN_" in segment:
                logger.debug("Suggestion ignorée car touche un token LaTeX: %s", segment)
                continue
            # Filtrage allowlist : si le terme original est dans l'allowlist, on ignore
            if segment in self.allowlist:
                logger.debug("Suggestion ignorée (allowlist) : %s", segment)
                continue
            # F4 : en mode picky, ignorer les lettres isolées collées à un mot
            # (faux positifs qui polluaient decisions.json, ex : « a » mid-mot).
            if self.picky and self._is_midword_single_letter(text, start, end):
                logger.debug("Suggestion picky ignorée (lettre isolée mid-mot) : %s", segment)
                continue
            replacements = list(match.replacements) if match.replacements else []
            if not replacements:
                # Pas de réécriture proposée → on ne génère pas de suggestion exploitable
                continue
            suggestions.append(
                Suggestion(
                    start=start,
                    end=end,
                    original=segment,
                    replacements=replacements,
                    message=str(match.message),
                    provider=self.name,
                    confidence=None,
                )
            )
        return suggestions

    def close(self) -> None:
        """Ferme le serveur LanguageTool (libère les ressources Java)."""
        if self._tool is not None:
            self._tool.close()
            self._tool = None
