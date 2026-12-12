"""Tests du module _internal/tokens."""

from __future__ import annotations

import pytest

from latex_correct._internal.tokens import (
    TokenMap,
    extract_token_indices,
    protect_latex_fragments,
    restore_latex_fragments,
    validate_tokens,
)
from latex_correct.errors import TokenValidationError

# ---------------------------------------------------------------------------
# Protection
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_protect_inline_math() -> None:
    text = "La tension $u(t)$ est mesurée."
    protected, token_map = protect_latex_fragments(text)
    assert "__LATEX_TOKEN_0__" in protected
    assert token_map[0] == "$u(t)$"
    assert len(token_map) == 1


@pytest.mark.unit
def test_protect_command_with_args() -> None:
    text = "Voir \\SI{5}{\\volt}."
    protected, token_map = protect_latex_fragments(text)
    assert len(token_map) == 1
    assert token_map[0] == "\\SI{5}{\\volt}"
    assert "__LATEX_TOKEN_0__" in protected


@pytest.mark.unit
def test_protect_ref() -> None:
    text = "figure~\\ref{fig:a}"
    protected, token_map = protect_latex_fragments(text)
    assert len(token_map) == 2
    # ordre d'apparition : ~ d'abord, puis \ref{...}
    assert token_map[0] == "~"
    assert token_map[1] == "\\ref{fig:a}"
    assert protected == "figure__LATEX_TOKEN_0____LATEX_TOKEN_1__"


@pytest.mark.unit
def test_protect_multiple() -> None:
    text = "$x$ et \\(y\\) et \\alpha"
    protected, token_map = protect_latex_fragments(text)
    assert len(token_map) == 3
    assert token_map[0] == "$x$"
    assert token_map[1] == "\\(y\\)"
    assert token_map[2] == "\\alpha"
    assert "__LATEX_TOKEN_0__" in protected
    assert "__LATEX_TOKEN_1__" in protected
    assert "__LATEX_TOKEN_2__" in protected


@pytest.mark.unit
def test_protect_no_latex() -> None:
    text = "Texte sans rien."
    protected, token_map = protect_latex_fragments(text)
    assert protected == text
    assert len(token_map) == 0


@pytest.mark.unit
def test_protect_display_math() -> None:
    text = "voir $$x^2$$ ici"
    protected, token_map = protect_latex_fragments(text)
    assert len(token_map) == 1
    assert token_map[0] == "$$x^2$$"
    assert protected == "voir __LATEX_TOKEN_0__ ici"


@pytest.mark.unit
def test_protect_display_bracket() -> None:
    text = "avant \\[x = 1\\] après"
    protected, token_map = protect_latex_fragments(text)
    assert len(token_map) == 1
    assert token_map[0] == "\\[x = 1\\]"


@pytest.mark.unit
def test_protect_comment() -> None:
    text = "Texte % commentaire\nsuite"
    _protected, token_map = protect_latex_fragments(text)
    # Le commentaire doit être protégé en un seul fragment (% jusqu'à \n exclu).
    assert any(frag.startswith("%") for frag in token_map.fragments.values())


@pytest.mark.unit
def test_protect_escaped_percent() -> None:
    text = "5\\% du total"
    _protected, token_map = protect_latex_fragments(text)
    # \% est une commande simple, pas un commentaire.
    fragments = list(token_map.fragments.values())
    assert "\\%" in fragments
    # Aucun fragment ne doit absorber "% du total" comme commentaire.
    for frag in fragments:
        assert not frag.startswith("% du total")


@pytest.mark.unit
def test_protect_indices_sequential() -> None:
    text = "$a$ $b$ $c$"
    _protected, token_map = protect_latex_fragments(text)
    assert token_map.indices() == [0, 1, 2]


# ---------------------------------------------------------------------------
# Restauration
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(
    "text",
    [
        "Texte sans LaTeX.",
        "La tension $u(t)$ est mesurée.",
        "Voir figure~\\ref{fig:mesure}.",
        "$$x^2 + y^2 = 1$$ est un cercle.",
        "On a \\SI{5}{\\volt} et \\(\\alpha\\) puis \\beta.",
    ],
)
def test_restore_roundtrip(text: str) -> None:
    protected, token_map = protect_latex_fragments(text)
    restored = restore_latex_fragments(protected, token_map)
    assert restored == text


@pytest.mark.unit
def test_restore_unknown_token() -> None:
    token_map = TokenMap(fragments={0: "$x$"})
    protected_text = "voir __LATEX_TOKEN_42__ ici"
    with pytest.raises(TokenValidationError, match="42"):
        restore_latex_fragments(protected_text, token_map)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_validate_ok() -> None:
    token_map = TokenMap(fragments={0: "$x$", 1: "~", 2: "\\ref{fig:a}"})
    text = "soit __LATEX_TOKEN_0__ et figure__LATEX_TOKEN_1____LATEX_TOKEN_2__."
    validate_tokens(text, token_map)  # ne doit pas lever


@pytest.mark.unit
def test_validate_missing_token() -> None:
    token_map = TokenMap(fragments={0: "$x$", 1: "$y$"})
    text = "il manque le second : __LATEX_TOKEN_0__."
    with pytest.raises(TokenValidationError, match=r"manquant|\b1\b"):
        validate_tokens(text, token_map)


@pytest.mark.unit
def test_validate_unknown_token() -> None:
    token_map = TokenMap(fragments={0: "$x$"})
    text = "__LATEX_TOKEN_0__ et __LATEX_TOKEN_5__"
    with pytest.raises(TokenValidationError, match=r"inconnu|\b5\b"):
        validate_tokens(text, token_map)


@pytest.mark.unit
def test_validate_duplicated_token() -> None:
    token_map = TokenMap(fragments={0: "$x$", 1: "$y$"})
    text = "__LATEX_TOKEN_0__ puis __LATEX_TOKEN_1__ puis __LATEX_TOKEN_0__"
    with pytest.raises(TokenValidationError, match=r"dupliqué"):
        validate_tokens(text, token_map)


@pytest.mark.unit
def test_validate_order_violation() -> None:
    token_map = TokenMap(fragments={0: "$x$", 1: "$y$", 2: "$z$"})
    # ordre échangé : 0, 2, 1
    text = "__LATEX_TOKEN_0__ puis __LATEX_TOKEN_2__ puis __LATEX_TOKEN_1__"
    with pytest.raises(TokenValidationError, match=r"Ordre|ordre"):
        validate_tokens(text, token_map)


# ---------------------------------------------------------------------------
# Helper extract_token_indices
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_extract_indices_empty() -> None:
    assert extract_token_indices("") == []


@pytest.mark.unit
def test_extract_indices_in_order() -> None:
    text = "__LATEX_TOKEN_2__ x __LATEX_TOKEN_5__ y __LATEX_TOKEN_7__"
    assert extract_token_indices(text) == [2, 5, 7]


@pytest.mark.unit
def test_extract_indices_duplicates() -> None:
    text = "__LATEX_TOKEN_1__ et __LATEX_TOKEN_1__"
    assert extract_token_indices(text) == [1, 1]


# ---------------------------------------------------------------------------
# TokenMap
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_tokenmap_getitem_and_len() -> None:
    tm = TokenMap(fragments={0: "$a$", 1: "$b$"})
    assert tm[0] == "$a$"
    assert tm[1] == "$b$"
    assert len(tm) == 2


@pytest.mark.unit
def test_tokenmap_indices_sorted() -> None:
    tm = TokenMap(fragments={2: "c", 0: "a", 1: "b"})
    assert tm.indices() == [0, 1, 2]
