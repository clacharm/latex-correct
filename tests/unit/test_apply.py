"""Tests de CorrectionSession.apply()."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from latex_correct import (
    CorrectionSession,
    Project,
    Suggestion,
    SuggestionWithContext,
)
from latex_correct._internal.paragraphs import Paragraph, collect_paragraphs


def _make_session(tmp_path: Path, content: str) -> tuple[CorrectionSession, list[Paragraph]]:
    """Crée une session vide + retourne ses paragraphes."""
    f = tmp_path / "doc.tex"
    f.write_text(content, encoding="utf-8")
    project = Project.from_path(f)
    paragraphs = collect_paragraphs(project.root, project.source)
    with patch("language_tool_python.LanguageTool"):
        session = CorrectionSession(project=project, providers=["languagetool"])
    return session, paragraphs


def _swc(paragraph: Paragraph, start: int, end: int, replacement: str) -> SuggestionWithContext:
    sug = Suggestion(
        start=start,
        end=end,
        original=paragraph.protected_text[start:end],
        replacements=[replacement],
        message="x",
        provider="languagetool",
    )
    return SuggestionWithContext(paragraph=paragraph, suggestion=sug)


@pytest.mark.unit
def test_apply_no_acceptance_writes_nothing(tmp_path: Path) -> None:
    session, _ = _make_session(tmp_path, "Du texte.")
    n = session.apply()
    assert n == 0
    assert (tmp_path / "doc.tex").read_text() == "Du texte."


@pytest.mark.unit
def test_apply_single_correction(tmp_path: Path) -> None:
    session, paragraphs = _make_session(tmp_path, "Voici une erurr.")
    p = paragraphs[0]
    idx_start = p.protected_text.find("erurr")
    swc = _swc(p, idx_start, idx_start + len("erurr"), "erreur")
    session.accept(swc)
    n = session.apply()
    assert n == 1
    assert (tmp_path / "doc.tex").read_text() == "Voici une erreur."


@pytest.mark.unit
def test_apply_multiple_corrections_descending(tmp_path: Path) -> None:
    text = "Du texte avec deux erurrs sucessives."
    session, paragraphs = _make_session(tmp_path, text)
    p = paragraphs[0]
    s1 = p.protected_text.find("erurrs")
    s2 = p.protected_text.find("sucessives")
    swc1 = _swc(p, s1, s1 + len("erurrs"), "erreurs")
    swc2 = _swc(p, s2, s2 + len("sucessives"), "successives")
    session.accept(swc1)
    session.accept(swc2)
    n = session.apply()
    assert n == 2
    assert (tmp_path / "doc.tex").read_text() == "Du texte avec deux erreurs successives."


@pytest.mark.unit
def test_apply_preserves_inline_latex(tmp_path: Path) -> None:
    """Une correction proche d'un \\emph{...} ne casse pas le LaTeX."""
    text = r"Voici un texte \emph{important} avec erurr ici."
    session, paragraphs = _make_session(tmp_path, text)
    p = paragraphs[0]
    s = p.protected_text.find("erurr")
    swc = _swc(p, s, s + len("erurr"), "erreur")
    session.accept(swc)
    session.apply()
    result = (tmp_path / "doc.tex").read_text()
    assert r"\emph{important}" in result
    assert "erreur" in result


@pytest.mark.unit
def test_apply_backup_keeps_original(tmp_path: Path) -> None:
    session, paragraphs = _make_session(tmp_path, "Du txt.")
    p = paragraphs[0]
    s = p.protected_text.find("txt")
    swc = _swc(p, s, s + 3, "texte")
    session.accept(swc)
    session.apply(backup=True)
    bak = tmp_path / "doc.tex.bak"
    assert bak.is_file()
    assert bak.read_text() == "Du txt."
    assert (tmp_path / "doc.tex").read_text() == "Du texte."


@pytest.mark.unit
def test_apply_two_paragraphs(tmp_path: Path) -> None:
    """Corrections dans deux paragraphes distincts."""
    text = "Premier paragrf.\n\nDeuxième texte avec eror."
    session, paragraphs = _make_session(tmp_path, text)
    assert len(paragraphs) == 2
    p1, p2 = paragraphs
    s1 = p1.protected_text.find("paragrf")
    s2 = p2.protected_text.find("eror")
    session.accept(_swc(p1, s1, s1 + len("paragrf"), "paragraphe"))
    session.accept(_swc(p2, s2, s2 + len("eror"), "erreur"))
    session.apply()
    result = (tmp_path / "doc.tex").read_text()
    assert "paragraphe" in result
    assert "erreur" in result
