"""Tests du journal de décisions persistant."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from latex_correct.decisions import (
    DECISIONS_DIR,
    DECISIONS_FILE,
    DecisionLog,
)


@pytest.mark.unit
def test_load_when_absent(tmp_path: Path) -> None:
    log = DecisionLog.load(tmp_path)
    assert log.ignored == []
    assert log.accepted_terms == []


@pytest.mark.unit
def test_save_creates_directory(tmp_path: Path) -> None:
    log = DecisionLog()
    log.record_ignored("Un paragraphe.", "errurr", "erreur", "languagetool")
    out = log.save(tmp_path)
    assert out == tmp_path / DECISIONS_DIR / DECISIONS_FILE
    assert out.is_file()


@pytest.mark.unit
def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    log = DecisionLog()
    log.record_ignored("Un paragraphe.", "errurr", "erreur", "languagetool")
    log.record_ignored("Autre paragraphe.", "HF", "hF", "languagetool")
    log.accepted_terms = ["GEII", "Nyquist"]
    log.save(tmp_path)

    loaded = DecisionLog.load(tmp_path)
    assert len(loaded.ignored) == 2
    assert "GEII" in loaded.accepted_terms


@pytest.mark.unit
def test_is_ignored_exact_match(tmp_path: Path) -> None:
    log = DecisionLog()
    log.record_ignored("Texte.", "a", "b", "languagetool")
    assert log.is_ignored("Texte.", "a", "b", "languagetool")
    assert not log.is_ignored("Texte.", "a", "c", "languagetool")
    assert not log.is_ignored("Autre.", "a", "b", "languagetool")


@pytest.mark.unit
def test_save_atomic_replaces(tmp_path: Path) -> None:
    """Une save écrase l'ancienne."""
    log1 = DecisionLog()
    log1.record_ignored("p1", "a", "b", "lt")
    log1.save(tmp_path)

    log2 = DecisionLog()
    log2.record_ignored("p2", "x", "y", "lt")
    log2.save(tmp_path)

    loaded = DecisionLog.load(tmp_path)
    assert len(loaded.ignored) == 1
    assert loaded.ignored[0].original == "x"


@pytest.mark.unit
def test_invalid_json_returns_empty(tmp_path: Path) -> None:
    d = tmp_path / DECISIONS_DIR
    d.mkdir()
    (d / DECISIONS_FILE).write_text("not valid json {", encoding="utf-8")
    log = DecisionLog.load(tmp_path)
    assert log.ignored == []


@pytest.mark.unit
def test_record_ignored_writes_iso_timestamp(tmp_path: Path) -> None:
    log = DecisionLog()
    log.record_ignored("p", "a", "b", "lt")
    log.save(tmp_path)
    data = json.loads((tmp_path / DECISIONS_DIR / DECISIONS_FILE).read_text())
    ts = data["ignored"][0]["decided_at"]
    assert "T" in ts  # ISO format
