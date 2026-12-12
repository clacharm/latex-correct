"""Tests de chargement et validation de la configuration."""

from __future__ import annotations

from pathlib import Path

import pytest

from latex_correct.config import (
    LatexCorrectConfig,
    TermsConfig,
    find_config,
    load_config,
)
from latex_correct.errors import LatexCorrectError


@pytest.mark.unit
def test_default_config() -> None:
    cfg = LatexCorrectConfig()
    assert cfg.language.default == "fr"
    assert cfg.terms.allow == []


@pytest.mark.unit
def test_load_config_minimal(tmp_path: Path) -> None:
    f = tmp_path / "latex-correct.toml"
    f.write_text('[language]\ndefault = "en"\n', encoding="utf-8")
    cfg = load_config(f)
    assert cfg.language.default == "en"


@pytest.mark.unit
def test_load_config_terms_inline(tmp_path: Path) -> None:
    f = tmp_path / "latex-correct.toml"
    f.write_text(
        '[terms]\nallow = ["HF", "BF", "GEII"]\n',
        encoding="utf-8",
    )
    cfg = load_config(f)
    assert set(cfg.terms.allow) == {"HF", "BF", "GEII"}


@pytest.mark.unit
def test_load_config_invalid(tmp_path: Path) -> None:
    f = tmp_path / "latex-correct.toml"
    f.write_text("[language\nbroken", encoding="utf-8")
    with pytest.raises(LatexCorrectError):
        load_config(f)


@pytest.mark.unit
def test_resolve_allowlist_inline(tmp_path: Path) -> None:
    cfg = LatexCorrectConfig(terms=TermsConfig(allow=["AGC", "PTT"]))
    result = cfg.resolve_allowlist(tmp_path)
    assert result == {"AGC", "PTT"}


@pytest.mark.unit
def test_resolve_allowlist_from_file(tmp_path: Path) -> None:
    vocab = tmp_path / "vocabulaire.txt"
    vocab.write_text(
        "# Acronymes radio\n"
        "HF\n"
        "BF  \n"  # avec espaces
        "\n"  # ligne vide
        "RF # avec commentaire\n",
        encoding="utf-8",
    )
    cfg = LatexCorrectConfig(terms=TermsConfig(allow_files=["vocabulaire.txt"]))
    result = cfg.resolve_allowlist(tmp_path)
    assert result == {"HF", "BF", "RF"}


@pytest.mark.unit
def test_resolve_allowlist_union(tmp_path: Path) -> None:
    vocab = tmp_path / "v.txt"
    vocab.write_text("HF\nBF\n", encoding="utf-8")
    cfg = LatexCorrectConfig(
        terms=TermsConfig(allow=["AGC"], allow_files=["v.txt"]),
    )
    result = cfg.resolve_allowlist(tmp_path)
    assert result == {"HF", "BF", "AGC"}


@pytest.mark.unit
def test_resolve_allowlist_missing_file_logged(tmp_path: Path, caplog) -> None:  # type: ignore[no-untyped-def]
    cfg = LatexCorrectConfig(terms=TermsConfig(allow_files=["does-not-exist.txt"]))
    result = cfg.resolve_allowlist(tmp_path)
    assert result == set()
    assert "introuvable" in caplog.text.lower()


@pytest.mark.unit
def test_find_config_in_same_dir(tmp_path: Path) -> None:
    f = tmp_path / "latex-correct.toml"
    f.write_text("[language]\n", encoding="utf-8")
    found = find_config(tmp_path / "doc.tex")
    assert found == f


@pytest.mark.unit
def test_find_config_in_parent(tmp_path: Path) -> None:
    f = tmp_path / "latex-correct.toml"
    f.write_text("[language]\n", encoding="utf-8")
    sub = tmp_path / "sub"
    sub.mkdir()
    found = find_config(sub / "doc.tex")
    assert found == f


@pytest.mark.unit
def test_find_config_not_found(tmp_path: Path) -> None:
    assert find_config(tmp_path / "doc.tex") is None
