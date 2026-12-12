"""Tests de la génération de rapport HTML de session."""

from __future__ import annotations

from pathlib import Path

import pytest

from latex_correct._internal.paragraphs import Paragraph
from latex_correct._internal.tokens import TokenMap
from latex_correct.api import SuggestionWithContext
from latex_correct.ast.nodes import Node, NodeType
from latex_correct.interactive import InteractiveStats
from latex_correct.providers.base import Suggestion
from latex_correct.report_session import SessionReport, write_session_report


def _make_swc(original: str = "erurr", message: str = "Faute typo") -> SuggestionWithContext:
    leaf = Node(
        id="n1",
        type=NodeType.TEXT_LEAF,
        start=0,
        end=len(original),
        raw=original,
        correctable=True,
    )
    paragraph = Paragraph(
        start=0,
        end=len(original),
        source_slice=original,
        protected_text=original,
        token_map=TokenMap(fragments={}),
        leaves=[leaf],
    )
    suggestion = Suggestion(
        start=0,
        end=len(original),
        original=original,
        replacements=["erreur"],
        message=message,
        provider="languagetool",
    )
    return SuggestionWithContext(paragraph=paragraph, suggestion=suggestion)


@pytest.mark.unit
def test_write_session_report_produces_html_file(tmp_path: Path) -> None:
    stats = InteractiveStats(accepted=2, rejected=1)
    stats.by_provider["languagetool"] = 3
    stats.by_message_type["Faute typo"] = 3
    report = SessionReport(
        files=[tmp_path / "main.tex"],
        providers=["languagetool"],
        stats=stats,
    )
    out = write_session_report(tmp_path / "report.html", report)
    assert out.is_file()
    content = out.read_text(encoding="utf-8")
    assert "<!DOCTYPE html>" in content
    assert "latex-correct" in content


@pytest.mark.unit
def test_report_mentions_metadata(tmp_path: Path) -> None:
    stats = InteractiveStats(accepted=5, rejected=2, ignored=1, auto_skipped=3)
    report = SessionReport(
        files=[tmp_path / "doc.tex"],
        providers=["languagetool", "macos"],
        stats=stats,
    )
    out = write_session_report(tmp_path / "r.html", report)
    content = out.read_text(encoding="utf-8")
    assert "doc.tex" in content
    assert "languagetool" in content
    assert "macos" in content
    # total_seen = 5+2+1+3 = 11
    assert "11" in content


@pytest.mark.unit
def test_report_lists_accepted_and_rejected(tmp_path: Path) -> None:
    stats = InteractiveStats(accepted=1, rejected=1)
    stats.by_provider["languagetool"] = 2
    swc_a = _make_swc("erurr", "Orthographe")
    swc_r = _make_swc("autre", "Style")
    report = SessionReport(
        files=[tmp_path / "main.tex"],
        providers=["languagetool"],
        stats=stats,
        accepted=[swc_a],
        rejected=[swc_r],
    )
    out = write_session_report(tmp_path / "r.html", report)
    content = out.read_text(encoding="utf-8")
    assert "erurr" in content
    assert "autre" in content
    # Le bloc accepté contient le compteur 1
    assert "Suggestions acceptées (1)" in content
    assert "Suggestions rejetées (1)" in content


@pytest.mark.unit
def test_report_truncates_above_200(tmp_path: Path) -> None:
    stats = InteractiveStats(accepted=250)
    swcs = [_make_swc(f"x{i}") for i in range(250)]
    report = SessionReport(
        files=[tmp_path / "main.tex"],
        providers=["languagetool"],
        stats=stats,
        accepted=swcs,
    )
    out = write_session_report(tmp_path / "r.html", report)
    content = out.read_text(encoding="utf-8")
    assert "et 50 autres" in content


@pytest.mark.unit
def test_report_creates_parent_dir(tmp_path: Path) -> None:
    stats = InteractiveStats()
    report = SessionReport(
        files=[tmp_path / "main.tex"],
        providers=["languagetool"],
        stats=stats,
    )
    target = tmp_path / "subdir1" / "subdir2" / "report.html"
    assert not target.parent.exists()
    out = write_session_report(target, report)
    assert out.is_file()
    assert target.parent.is_dir()


@pytest.mark.unit
def test_report_empty_sections(tmp_path: Path) -> None:
    stats = InteractiveStats()
    report = SessionReport(
        files=[tmp_path / "main.tex"],
        providers=["languagetool"],
        stats=stats,
    )
    out = write_session_report(tmp_path / "r.html", report)
    content = out.read_text(encoding="utf-8")
    assert "(aucune)" in content
    assert "(aucun)" in content


@pytest.mark.unit
def test_report_escapes_html(tmp_path: Path) -> None:
    stats = InteractiveStats(accepted=1)
    leaf = Node(id="n", type=NodeType.TEXT_LEAF, start=0, end=5, raw="<x>", correctable=True)
    paragraph = Paragraph(
        start=0,
        end=5,
        source_slice="<x>",
        protected_text="<x>",
        token_map=TokenMap(fragments={}),
        leaves=[leaf],
    )
    suggestion = Suggestion(
        start=0,
        end=3,
        original="<script>",
        replacements=["safe"],
        message="msg & <em>",
        provider="lt",
    )
    swc = SuggestionWithContext(paragraph=paragraph, suggestion=suggestion)
    report = SessionReport(
        files=[tmp_path / "main.tex"],
        providers=["lt"],
        stats=stats,
        accepted=[swc],
    )
    out = write_session_report(tmp_path / "r.html", report)
    content = out.read_text(encoding="utf-8")
    # Le tag <script> doit être échappé
    assert "&lt;script&gt;" in content
    assert "<script>safe" not in content
