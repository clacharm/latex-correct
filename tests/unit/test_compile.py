"""Tests unitaires du module compile (recompilation latexmk)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from latex_correct.compile import (
    DEFAULT_LATEXMK_CMD,
    compile_file,
    latexmk_available,
)
from latex_correct.errors import CompilationError, LatexCorrectError


@pytest.mark.unit
def test_latexmk_available_absent() -> None:
    """latexmk_available retourne False si latexmk n'est pas dans PATH."""
    with patch("latex_correct.compile.shutil.which", return_value=None):
        assert latexmk_available() is False


@pytest.mark.unit
def test_latexmk_available_present() -> None:
    """latexmk_available retourne True si latexmk est dans PATH."""
    with patch("latex_correct.compile.shutil.which", return_value="/usr/local/bin/latexmk"):
        assert latexmk_available() is True


@pytest.mark.unit
def test_compile_file_raises_if_not_installed(tmp_path: Path) -> None:
    """compile_file lève LatexCorrectError si latexmk absent."""
    file = tmp_path / "main.tex"
    file.write_text("\\documentclass{article}\n", encoding="utf-8")
    with (
        patch("latex_correct.compile.shutil.which", return_value=None),
        pytest.raises(LatexCorrectError, match="latexmk"),
    ):
        compile_file(file)


@pytest.mark.unit
def test_compile_file_success(tmp_path: Path) -> None:
    """compile_file retourne success=True si returncode=0."""
    file = tmp_path / "main.tex"
    file.write_text("\\documentclass{article}\\begin{document}x\\end{document}\n", encoding="utf-8")

    fake_result = MagicMock()
    fake_result.stdout = "Compilation successful\n"
    fake_result.stderr = ""
    fake_result.returncode = 0

    with (
        patch("latex_correct.compile.shutil.which", return_value="/usr/local/bin/latexmk"),
        patch("latex_correct.compile.subprocess.run", return_value=fake_result),
    ):
        result = compile_file(file)

    assert result.success is True
    assert result.return_code == 0
    assert result.duration_seconds >= 0
    assert "Compilation successful" in result.log_tail


@pytest.mark.unit
def test_compile_file_failure(tmp_path: Path) -> None:
    """compile_file retourne success=False si returncode != 0 (pas d'exception)."""
    file = tmp_path / "main.tex"
    file.write_text("broken\n", encoding="utf-8")

    fake_result = MagicMock()
    fake_result.stdout = "! Undefined control sequence."
    fake_result.stderr = "error"
    fake_result.returncode = 1

    with (
        patch("latex_correct.compile.shutil.which", return_value="/usr/local/bin/latexmk"),
        patch("latex_correct.compile.subprocess.run", return_value=fake_result),
    ):
        result = compile_file(file)

    assert result.success is False
    assert result.return_code == 1
    assert "Undefined control sequence" in result.log_tail


@pytest.mark.unit
def test_compile_file_timeout(tmp_path: Path) -> None:
    """compile_file lève CompilationError sur timeout."""
    file = tmp_path / "main.tex"
    file.write_text("\\documentclass{article}\n", encoding="utf-8")

    with (
        patch("latex_correct.compile.shutil.which", return_value="/usr/local/bin/latexmk"),
        patch(
            "latex_correct.compile.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="latexmk", timeout=180),
        ),
        pytest.raises(CompilationError, match="secondes"),
    ):
        compile_file(file, timeout=180)


@pytest.mark.unit
def test_compile_file_log_tail_truncated(tmp_path: Path) -> None:
    """log_tail contient au maximum ~30 lignes."""
    file = tmp_path / "main.tex"
    file.write_text("\\documentclass{article}\n", encoding="utf-8")

    long_stdout = "\n".join(f"line{i}" for i in range(100))
    fake_result = MagicMock()
    fake_result.stdout = long_stdout
    fake_result.stderr = ""
    fake_result.returncode = 0

    with (
        patch("latex_correct.compile.shutil.which", return_value="/usr/local/bin/latexmk"),
        patch("latex_correct.compile.subprocess.run", return_value=fake_result),
    ):
        result = compile_file(file)

    # log_tail tronqué : on s'attend à environ 30 lignes (split sur \n)
    lines = result.log_tail.splitlines()
    assert len(lines) <= 31  # marge pour la séparation stdout+stderr
    # Les dernières lignes doivent être présentes
    assert "line99" in result.log_tail


@pytest.mark.unit
def test_compile_file_custom_command(tmp_path: Path) -> None:
    """compile_file accepte une commande custom."""
    file = tmp_path / "main.tex"
    file.write_text("x", encoding="utf-8")

    fake_result = MagicMock()
    fake_result.stdout = "ok"
    fake_result.stderr = ""
    fake_result.returncode = 0

    captured: dict[str, object] = {}

    def fake_run(parts: list[str], **kwargs: object) -> MagicMock:
        captured["parts"] = parts
        captured["cwd"] = kwargs.get("cwd")
        return fake_result

    with (
        patch("latex_correct.compile.shutil.which", return_value="/usr/local/bin/latexmk"),
        patch("latex_correct.compile.subprocess.run", side_effect=fake_run),
    ):
        compile_file(file, command="latexmk -xelatex")

    assert captured["parts"] == ["latexmk", "-xelatex", "main.tex"]
    assert captured["cwd"] == tmp_path


@pytest.mark.unit
def test_default_command_constant() -> None:
    """La constante DEFAULT_LATEXMK_CMD est documentée et stable."""
    assert "latexmk" in DEFAULT_LATEXMK_CMD
    assert "-pdf" in DEFAULT_LATEXMK_CMD
    assert "nonstopmode" in DEFAULT_LATEXMK_CMD
