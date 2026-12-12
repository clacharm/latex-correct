"""Test d'intégration : assemblage de paragraphes sur le vrai chapitre."""

from __future__ import annotations

from pathlib import Path

import pytest

from latex_correct import Project
from latex_correct._internal.paragraphs import collect_paragraphs


@pytest.mark.integration
def test_real_chapter_paragraph_count(fixtures_dir: Path) -> None:
    """Sur 1250 lignes : on doit obtenir un nombre raisonnable de paragraphes,
    bien inférieur au nombre de TEXT_LEAFs."""
    f = fixtures_dir / "latex" / "10_real_book_excerpt.tex"
    project = Project.from_path(f)
    paragraphs = collect_paragraphs(project.root, project.source)
    # On veut au moins 20 paragraphes (le chapitre en contient des dizaines)
    assert len(paragraphs) >= 20
    # Et chaque paragraphe doit faire au moins 30 caractères (sinon c'est suspect)
    short = [p for p in paragraphs if len(p.source_slice) < 30]
    # Tolérance : quelques courts paragraphes acceptables (titres de section corrigeables)
    assert len(short) < len(paragraphs) // 2


@pytest.mark.integration
def test_real_chapter_paragraphs_protect_inline_latex(fixtures_dir: Path) -> None:
    """Au moins quelques paragraphes contiennent des tokens (latex inline protégé)."""
    f = fixtures_dir / "latex" / "10_real_book_excerpt.tex"
    project = Project.from_path(f)
    paragraphs = collect_paragraphs(project.root, project.source)
    paragraphs_with_tokens = [p for p in paragraphs if len(p.token_map) > 0]
    assert len(paragraphs_with_tokens) >= 5
