"""Protection et restauration des fragments LaTeX par tokens.

Ce module garantit qu'un correcteur (LanguageTool, LLM, macOS) ne touche
jamais aux fragments LaTeX d'un paragraphe : commandes, maths inline,
références, citations, tildes insécables, etc.

Le flux est :
    1. protect_latex_fragments(text) → (protected_text, token_map)
    2. correction par un provider externe → corrected_protected_text
    3. validate_tokens(corrected_protected_text, token_map) → bool/raise
    4. restore_latex_fragments(corrected_protected_text, token_map) → final_text
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from latex_correct.errors import TokenValidationError

TOKEN_PATTERN: Final[re.Pattern[str]] = re.compile(r"__LATEX_TOKEN_(\d+)__")
TOKEN_TEMPLATE: Final[str] = "__LATEX_TOKEN_{index}__"

# Regex maître pour détecter les fragments LaTeX dans un paragraphe.
# L'ordre des alternatives est crucial : du plus spécifique au plus général.
#
# Alternatives, dans l'ordre :
#   1. Maths display  : $$...$$
#   2. Maths display  : \[...\]
#   3. Maths inline   : \(...\)
#   4. Maths inline   : $...$           (interdit `$$` à l'intérieur)
#   5. Escape backslash : \\
#   6. Commentaire    : %... fin de ligne (mais pas \%)
#   7. Commande avec arguments : \macro[opt]{...}{...}...
#   8. Commande simple : \alpha, \LaTeX, \%, \&, \_ etc.
#   9. Tilde insécable : ~
_LATEX_FRAGMENT_REGEX: Final[re.Pattern[str]] = re.compile(
    r"""
    (?P<display_dollar> \$\$ .+? \$\$ )
    | (?P<display_bracket> \\\[ .+? \\\] )
    | (?P<inline_paren> \\\( .+? \\\) )
    | (?P<inline_dollar> \$ [^$]+? \$ )
    | (?P<escape_backslash> \\\\ )
    | (?P<comment> (?<!\\) % [^\n]* )
    | (?P<command_with_args>
        \\ [a-zA-Z]+ \*?
        (?: \[ [^\]]* \] )*
        (?: \{ [^{}]* \} )+
      )
    | (?P<command_simple>
        \\ (?: [a-zA-Z]+ \*? | [^a-zA-Z\s] )
      )
    | (?P<tilde> ~ )
    """,
    re.VERBOSE | re.DOTALL,
)


@dataclass(frozen=True)
class TokenMap:
    """Mapping entre indices de tokens et fragments LaTeX originaux.

    Immuable : une fois construit, ne change plus.
    """

    fragments: dict[int, str]

    def __getitem__(self, index: int) -> str:
        return self.fragments[index]

    def __len__(self) -> int:
        return len(self.fragments)

    def indices(self) -> list[int]:
        """Liste triée des indices de tokens."""
        return sorted(self.fragments.keys())


def protect_latex_fragments(text: str) -> tuple[str, TokenMap]:
    """Remplace les fragments LaTeX inline par des tokens.

    Détecte et remplace :
        - maths inline : ``$...$``, ``\\(...\\)``
        - maths display : ``$$...$$``, ``\\[...\\]``
        - commandes avec arguments : ``\\macro{...}``, ``\\macro[opt]{...}``
        - commandes sans argument : ``\\alpha``, ``\\\\``
        - tildes insécables : ``~``
        - commentaires LaTeX : ``%`` jusqu'à fin de ligne

    Args:
        text: paragraphe brut contenant éventuellement du LaTeX inline.

    Returns:
        Tuple (texte avec tokens, TokenMap). Les fragments sont indexés
        séquentiellement à partir de 0 dans l'ordre d'apparition.
    """
    fragments: dict[int, str] = {}
    counter = 0

    def _replace(match: re.Match[str]) -> str:
        nonlocal counter
        fragment = match.group(0)
        token = TOKEN_TEMPLATE.format(index=counter)
        fragments[counter] = fragment
        counter += 1
        return token

    protected = _LATEX_FRAGMENT_REGEX.sub(_replace, text)
    return protected, TokenMap(fragments=fragments)


def restore_latex_fragments(protected_text: str, token_map: TokenMap) -> str:
    """Restaure les fragments LaTeX à partir d'un texte avec tokens.

    Args:
        protected_text: texte contenant des tokens ``__LATEX_TOKEN_N__``.
        token_map: mapping retourné par :func:`protect_latex_fragments`.

    Returns:
        Texte avec tokens remplacés par les fragments originaux.

    Raises:
        TokenValidationError: si un token référencé n'existe pas dans token_map.
    """

    def _replace(match: re.Match[str]) -> str:
        index = int(match.group(1))
        if index not in token_map.fragments:
            raise TokenValidationError(
                f"Token inconnu __LATEX_TOKEN_{index}__ : absent du token_map (indices connus : {token_map.indices()})."
            )
        return token_map.fragments[index]

    return TOKEN_PATTERN.sub(_replace, protected_text)


def validate_tokens(protected_text: str, token_map: TokenMap) -> None:
    """Vérifie que le texte protégé respecte les contraintes de tokens.

    Contraintes :
        1. Tous les tokens du token_map sont présents.
        2. Aucun token inconnu (index hors du token_map).
        3. L'ordre relatif des tokens est préservé.
        4. Aucun token n'est dupliqué.

    Args:
        protected_text: texte après correction par un provider externe.
        token_map: mapping initial.

    Raises:
        TokenValidationError: avec message détaillé indiquant la violation.
    """
    found = extract_token_indices(protected_text)
    expected = set(token_map.fragments.keys())
    found_set = set(found)

    # 2. Tokens inconnus
    unknown = found_set - expected
    if unknown:
        raise TokenValidationError(
            f"Token(s) inconnu(s) détecté(s) : {sorted(unknown)} (indices attendus : {sorted(expected)})."
        )

    # 1. Tokens manquants
    missing = expected - found_set
    if missing:
        raise TokenValidationError(f"Token(s) manquant(s) après correction : {sorted(missing)}.")

    # 4. Doublons
    seen: set[int] = set()
    for idx in found:
        if idx in seen:
            raise TokenValidationError(f"Token __LATEX_TOKEN_{idx}__ dupliqué dans le texte protégé.")
        seen.add(idx)

    # 3. Ordre préservé : found doit être strictement croissant
    for previous, current in zip(found, found[1:], strict=False):
        if current < previous:
            raise TokenValidationError(
                f"Ordre violé : token __LATEX_TOKEN_{current}__ apparaît "
                f"après __LATEX_TOKEN_{previous}__ mais avait été indexé avant."
            )


def extract_token_indices(text: str) -> list[int]:
    """Extrait dans l'ordre les indices de tokens présents dans un texte.

    Helper pour :func:`validate_tokens` et les tests.

    Args:
        text: texte potentiellement protégé.

    Returns:
        Liste des indices (peut contenir des doublons si tokens dupliqués).
    """
    return [int(match.group(1)) for match in TOKEN_PATTERN.finditer(text)]
