"""Tests unitaires du module report (audit TeXtidote)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from latex_correct.errors import LatexCorrectError
from latex_correct.report import (
    ReportFormat,
    ToolUnavailableError,
    _parse_warnings_count,
    find_textidote,
    run_textidote,
)


@pytest.mark.unit
def test_find_textidote_absent() -> None:
    """find_textidote retourne None si textidote n'est pas dans PATH."""
    with patch("latex_correct.report.shutil.which", return_value=None):
        assert find_textidote() is None


@pytest.mark.unit
def test_find_textidote_present() -> None:
    """find_textidote retourne le chemin si textidote est dans PATH."""
    with patch("latex_correct.report.shutil.which", return_value="/usr/local/bin/textidote"):
        assert find_textidote() == "/usr/local/bin/textidote"


@pytest.mark.unit
def test_run_textidote_raises_tool_unavailable(tmp_path: Path) -> None:
    """ToolUnavailableError si textidote absent du PATH."""
    source = tmp_path / "main.tex"
    source.write_text("\\documentclass{article}\n", encoding="utf-8")
    output = tmp_path / "rapport.html"
    with (
        patch("latex_correct.report.shutil.which", return_value=None),
        pytest.raises(ToolUnavailableError, match="textidote n'est pas installé"),
    ):
        run_textidote(source, output)


@pytest.mark.unit
def test_run_textidote_html_success(tmp_path: Path) -> None:
    """Succès HTML : fichier écrit, warnings_count parsé."""
    source = tmp_path / "main.tex"
    source.write_text("\\documentclass{article}\n", encoding="utf-8")
    output = tmp_path / "rapport.html"

    fake_result = MagicMock()
    fake_result.stdout = "<html><body>rapport</body></html>"
    fake_result.stderr = "Found 5 warnings."
    fake_result.returncode = 0

    with (
        patch("latex_correct.report.shutil.which", return_value="/usr/local/bin/textidote"),
        patch("latex_correct.report.subprocess.run", return_value=fake_result),
    ):
        result = run_textidote(source, output, ReportFormat.HTML)

    assert result.output_path == output
    assert result.format == ReportFormat.HTML
    assert result.warnings_count == 5
    assert output.exists()
    assert "<html>" in output.read_text(encoding="utf-8")


@pytest.mark.unit
def test_run_textidote_json_success_no_warnings_in_stderr(tmp_path: Path) -> None:
    """Succès JSON : warnings_count = None si pattern absent dans stderr."""
    source = tmp_path / "main.tex"
    source.write_text("\\documentclass{article}\n", encoding="utf-8")
    output = tmp_path / "rapport.json"

    fake_result = MagicMock()
    fake_result.stdout = '[{"diagnostic": "x"}]'
    fake_result.stderr = ""
    fake_result.returncode = 0

    with (
        patch("latex_correct.report.shutil.which", return_value="/usr/local/bin/textidote"),
        patch("latex_correct.report.subprocess.run", return_value=fake_result),
    ):
        result = run_textidote(source, output, ReportFormat.JSON)

    assert result.format == ReportFormat.JSON
    assert result.warnings_count is None
    assert output.exists()
    assert output.read_text(encoding="utf-8").startswith("[")


@pytest.mark.unit
def test_run_textidote_empty_stdout_raises(tmp_path: Path) -> None:
    """stdout vide → LatexCorrectError."""
    source = tmp_path / "main.tex"
    source.write_text("\\documentclass{article}\n", encoding="utf-8")
    output = tmp_path / "rapport.html"

    fake_result = MagicMock()
    fake_result.stdout = ""
    fake_result.stderr = "boom"
    fake_result.returncode = 1

    with (
        patch("latex_correct.report.shutil.which", return_value="/usr/local/bin/textidote"),
        patch("latex_correct.report.subprocess.run", return_value=fake_result),
        pytest.raises(LatexCorrectError, match="aucune sortie"),
    ):
        run_textidote(source, output)


@pytest.mark.unit
def test_run_textidote_timeout_raises(tmp_path: Path) -> None:
    """Timeout → LatexCorrectError contenant 'secondes'."""
    source = tmp_path / "main.tex"
    source.write_text("\\documentclass{article}\n", encoding="utf-8")
    output = tmp_path / "rapport.html"

    with (
        patch("latex_correct.report.shutil.which", return_value="/usr/local/bin/textidote"),
        patch(
            "latex_correct.report.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="textidote", timeout=10),
        ),
        pytest.raises(LatexCorrectError, match="secondes"),
    ):
        run_textidote(source, output, timeout=10)


@pytest.mark.unit
def test_parse_warnings_count_match() -> None:
    """'Found 42 warnings.' → 42."""
    assert _parse_warnings_count("Found 42 warnings.") == 42


@pytest.mark.unit
def test_parse_warnings_count_match_singular() -> None:
    """'Found 1 warning' (singulier) → 1."""
    assert _parse_warnings_count("Found 1 warning") == 1


@pytest.mark.unit
def test_parse_warnings_count_nomatch_empty() -> None:
    """Stderr vide → None."""
    assert _parse_warnings_count("") is None


@pytest.mark.unit
def test_parse_warnings_count_nomatch_other_text() -> None:
    """Stderr sans pattern → None."""
    assert _parse_warnings_count("Some unrelated log line") is None


@pytest.mark.unit
def test_run_textidote_creates_parent_dir(tmp_path: Path) -> None:
    """run_textidote crée le répertoire parent du output."""
    source = tmp_path / "main.tex"
    source.write_text("\\documentclass{article}\n", encoding="utf-8")
    nested_output = tmp_path / "deep" / "nested" / "rapport.html"

    fake_result = MagicMock()
    fake_result.stdout = "<html></html>"
    fake_result.stderr = "Found 0 warnings"
    fake_result.returncode = 0

    with (
        patch("latex_correct.report.shutil.which", return_value="/usr/local/bin/textidote"),
        patch("latex_correct.report.subprocess.run", return_value=fake_result),
    ):
        result = run_textidote(source, nested_output)

    assert nested_output.exists()
    assert nested_output.parent.is_dir()
    assert result.warnings_count == 0
