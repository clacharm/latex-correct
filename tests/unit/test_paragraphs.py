"""Tests de l'assemblage des feuilles en paragraphes."""

from __future__ import annotations

import pytest

from latex_correct._internal.paragraphs import (
    _is_paragraph_break,
    collect_paragraphs,
)
from latex_correct.ast.visitor import PylatexencVisitor


def _parse(source: str) -> tuple:
    visitor = PylatexencVisitor()
    root = visitor.parse(source)
    return root, source


@pytest.mark.unit
def test_no_leaves_no_paragraphs() -> None:
    root, source = _parse(r"\begin{equation} x = 1 \end{equation}")
    assert collect_paragraphs(root, source) == []


@pytest.mark.unit
def test_single_paragraph_plain_text() -> None:
    root, source = _parse("Bonjour le monde.")
    paragraphs = collect_paragraphs(root, source)
    assert len(paragraphs) == 1
    p = paragraphs[0]
    assert p.start == 0
    assert "Bonjour" in p.source_slice
    assert len(p.leaves) >= 1


@pytest.mark.unit
def test_two_paragraphs_blank_line() -> None:
    root, source = _parse("Premier paragraphe.\n\nDeuxième paragraphe.")
    paragraphs = collect_paragraphs(root, source)
    assert len(paragraphs) == 2
    assert "Premier" in paragraphs[0].source_slice
    assert "Deuxième" in paragraphs[1].source_slice


@pytest.mark.unit
def test_inline_emph_does_not_split() -> None:
    """\\emph{mot} ne doit PAS scinder un paragraphe."""
    root, source = _parse(r"Voici un \emph{mot} important dans la phrase.")
    paragraphs = collect_paragraphs(root, source)
    assert len(paragraphs) == 1
    # Le texte protégé doit contenir un token là où était \emph{mot}
    assert "__LATEX_TOKEN_" in paragraphs[0].protected_text


@pytest.mark.unit
def test_inline_math_does_not_split() -> None:
    """$x=1$ ne doit pas scinder un paragraphe."""
    root, source = _parse(r"Soit $x=1$ une valeur fixée.")
    paragraphs = collect_paragraphs(root, source)
    assert len(paragraphs) == 1
    assert "__LATEX_TOKEN_" in paragraphs[0].protected_text


@pytest.mark.unit
def test_equation_environment_splits() -> None:
    """\\begin{equation}...\\end{equation} scinde."""
    src = "Avant.\n\\begin{equation} x = 1 \\end{equation}\nAprès."
    root, source = _parse(src)
    paragraphs = collect_paragraphs(root, source)
    assert len(paragraphs) == 2
    assert "Avant" in paragraphs[0].source_slice
    assert "Après" in paragraphs[1].source_slice


@pytest.mark.unit
def test_section_command_splits() -> None:
    """\\section{Titre} scinde le contenu autour."""
    src = "Texte avant.\n\\section{Titre}\nTexte après."
    root, source = _parse(src)
    paragraphs = collect_paragraphs(root, source)
    # Au moins 2 paragraphes : avant + après (le titre est aussi corrigeable et peut être paragraphe à part)
    assert len(paragraphs) >= 2


@pytest.mark.unit
def test_paragraph_token_map_consistent() -> None:
    """protected_text + token_map doivent permettre de restaurer le source_slice."""
    from latex_correct._internal.tokens import restore_latex_fragments

    root, source = _parse(r"Voici $x$ avec \emph{important}.")
    paragraphs = collect_paragraphs(root, source)
    p = paragraphs[0]
    restored = restore_latex_fragments(p.protected_text, p.token_map)
    assert restored == p.source_slice


@pytest.mark.unit
def test_is_paragraph_break_blank_line() -> None:
    assert _is_paragraph_break("\n\n")
    assert _is_paragraph_break("\n   \n")
    assert _is_paragraph_break("abc\n\ndef")


@pytest.mark.unit
def test_is_paragraph_break_inline() -> None:
    assert not _is_paragraph_break(" ")
    assert not _is_paragraph_break(" et ")
    assert not _is_paragraph_break("\n")  # un seul saut de ligne ne casse pas


@pytest.mark.unit
def test_is_paragraph_break_par_command() -> None:
    assert _is_paragraph_break(r"abc \par def")


@pytest.mark.unit
def test_is_paragraph_break_begin_env() -> None:
    assert _is_paragraph_break(r"abc \begin{equation}")
