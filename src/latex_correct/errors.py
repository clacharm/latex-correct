"""Hiérarchie d'exceptions du paquet latex-correct."""


class LatexCorrectError(Exception):
    """Exception de base pour toutes les erreurs du paquet."""


class EncodingError(LatexCorrectError):
    """Encodage non détecté ou conversion impossible."""


class ParsingError(LatexCorrectError):
    """Erreur lors du parsing LaTeX via pylatexenc."""


class ProviderError(LatexCorrectError):
    """Erreur lors de l'appel à un provider de correction."""


class TokenValidationError(LatexCorrectError):
    """Violation des garde-fous de tokens (tokens manquants, déplacés, ajoutés)."""


class GitDirtyError(LatexCorrectError):
    """Dépôt Git non propre alors qu'une écriture est demandée."""


class CompilationError(LatexCorrectError):
    """Compilation LaTeX échouée après réinjection."""
