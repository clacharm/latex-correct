"""Tests CLI de la commande `reformulate` (avec mocks)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from latex_correct.cli import app


@pytest.mark.unit
def test_reformulate_non_interactive_exits_2(tmp_path: Path) -> None:
    """--non-interactive doit refuser et sortir avec exit 2."""
    f = tmp_path / "doc.tex"
    f.write_text("Voici un texte.", encoding="utf-8")
    runner = CliRunner()
    result = runner.invoke(
        app,
        ["reformulate", str(f), "--paragraph", "0", "--non-interactive"],
    )
    assert result.exit_code == 2
    assert "interactive" in result.stdout.lower()


@pytest.mark.unit
def test_reformulate_out_of_range_exits_2(tmp_path: Path) -> None:
    """Index de paragraphe hors plage → exit 2."""
    f = tmp_path / "doc.tex"
    f.write_text("Voici un texte simple.\n", encoding="utf-8")
    runner = CliRunner()
    result = runner.invoke(
        app,
        ["reformulate", str(f), "--paragraph", "99"],
    )
    assert result.exit_code == 2
    assert "hors plage" in result.stdout.lower() or "99" in result.stdout


@pytest.mark.unit
def test_reformulate_no_paragraphs_exits_0(tmp_path: Path) -> None:
    """Un fichier sans paragraphes corrigeables sort proprement (exit 0)."""
    f = tmp_path / "doc.tex"
    # Que des commandes pures, aucun texte
    f.write_text("\\documentclass{article}\n", encoding="utf-8")
    runner = CliRunner()
    result = runner.invoke(
        app,
        ["reformulate", str(f), "--paragraph", "0"],
    )
    assert result.exit_code == 0
    assert "aucun" in result.stdout.lower()


@pytest.mark.unit
def test_reformulate_no_suggestion_exits_0(tmp_path: Path) -> None:
    """Si le LLM renvoie une réponse rejetée, exit 0 avec message."""
    f = tmp_path / "doc.tex"
    f.write_text("Voici un texte simple.\n", encoding="utf-8")

    with patch("latex_correct.providers.llm.LLMProvider.check", return_value=[]):
        runner = CliRunner()
        result = runner.invoke(
            app,
            ["reformulate", str(f), "--paragraph", "0"],
        )
    assert result.exit_code == 0
    assert "aucune reformulation" in result.stdout.lower()


@pytest.mark.unit
def test_reformulate_refuse_branch(tmp_path: Path) -> None:
    """Avec une suggestion mockée, refuser la reformulation (entrée 'r')."""
    f = tmp_path / "doc.tex"
    f.write_text("Voici un texte simple.\n", encoding="utf-8")

    from latex_correct.providers.base import Suggestion

    fake_sug = Suggestion(
        start=0,
        end=23,
        original="Voici un texte simple.\n",
        replacements=["Voici un autre texte ici.\n"],
        message="Correction LLM (reformulation)",
        provider="local-llm",
    )

    with patch(
        "latex_correct.providers.llm.LLMProvider.check",
        return_value=[fake_sug],
    ):
        runner = CliRunner()
        result = runner.invoke(
            app,
            ["reformulate", str(f), "--paragraph", "0"],
            input="r\n",
        )
    assert result.exit_code == 0
    assert "refusée" in result.stdout.lower() or "rejet" in result.stdout.lower()


@pytest.mark.unit
def test_reformulate_help_works() -> None:
    """L'aide CLI s'affiche."""
    runner = CliRunner()
    result = runner.invoke(app, ["reformulate", "--help"])
    assert result.exit_code == 0
    assert "paragraph" in result.stdout.lower()
