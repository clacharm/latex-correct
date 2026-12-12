"""Tests du module d'audit TeXtidote (subprocess mocké, pas de binaire requis)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from latex_correct.audit import (
    AuditResult,
    TextidoteNotAvailable,
    _find_compatible_java_home,
    _parse_singleline,
    _required_java_from_stderr,
    run_textidote_audit,
)
from latex_correct.errors import LatexCorrectError

_JAVA_ERR = (
    "Erreur : LinkageError\n"
    "\tjava.lang.UnsupportedClassVersionError: ca/uqac/lif/textidote/Main has "
    "been compiled by a more recent version of the Java Runtime (class file "
    "version 69.0), this version only recognizes up to 65.0"
)

# Lignes telles que TeXtidote les émet réellement : codes ANSI + contexte
# cité en fin + « Suggestions: [...] (offset) ».
_C = "\x1b[1;33m"  # début couleur fichier
_R = "\x1b[0m\x1b[39m\x1b[49m"  # reset
_SAMPLE = (
    f"{_C}doc.tex(L3C1-L3C22){_R}: A section title should start with a capital "
    f'letter. "{_C}\\section{{intro}}{_R}"\n'
    f"{_C}doc.tex(L3C10-L3C21){_R}: Cette phrase ne commence pas par une "
    f'majuscule.. Suggestions: [Introduction] (0) "{_C}\\section{{intro}}{_R}"\n'
    "==== TeXtidote summary line to ignore ====\n"
    "\n"
    f"{_C}doc.tex(L4C47-L4C47){_R}: La préposition à est attendue.. "
    f'Suggestions: [à] (59) "{_C}il vais a la maison.{_R}"\n'
)


@pytest.mark.unit
def test_parse_singleline_counts_and_ignores_noise() -> None:
    warnings = _parse_singleline(_SAMPLE)
    assert len(warnings) == 3  # l'en-tête et la ligne vide sont ignorés


@pytest.mark.unit
def test_parse_singleline_strips_ansi_and_locations() -> None:
    w = _parse_singleline(_SAMPLE)[0]
    assert (w.line, w.column, w.end_line, w.end_column) == (3, 1, 3, 22)
    # le message ne contient ni code ANSI ni le contexte cité
    assert "\x1b" not in w.message
    assert w.message == "A section title should start with a capital letter."


@pytest.mark.unit
def test_parse_singleline_extracts_suggestions_strips_offset_and_context() -> None:
    w = _parse_singleline(_SAMPLE)[1]
    assert w.suggestions == ["Introduction"]
    # « Suggestions: [...] (0) » et le contexte cité sont retirés ;
    # le double point final est nettoyé.
    assert w.message == "Cette phrase ne commence pas par une majuscule."


@pytest.mark.unit
def test_parse_singleline_warning_with_single_suggestion() -> None:
    w = _parse_singleline(_SAMPLE)[2]
    assert w.suggestions == ["à"]
    assert w.message == "La préposition à est attendue."


@pytest.mark.unit
def test_parse_singleline_empty_output() -> None:
    assert _parse_singleline("") == []


@pytest.mark.unit
def test_run_audit_binary_missing_raises(tmp_path: Path) -> None:
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    with (
        patch("latex_correct.audit.shutil.which", return_value=None),
        pytest.raises(TextidoteNotAvailable, match="introuvable"),
    ):
        run_textidote_audit(f)


@pytest.mark.unit
def test_run_audit_parses_subprocess_output(tmp_path: Path) -> None:
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    completed = subprocess.CompletedProcess(args=[], returncode=2, stdout=_SAMPLE, stderr="")
    with (
        patch("latex_correct.audit.shutil.which", return_value="/usr/bin/textidote"),
        patch("latex_correct.audit.subprocess.run", return_value=completed) as run,
    ):
        result = run_textidote_audit(f, language="fr")
    assert isinstance(result, AuditResult)
    assert result.n_warnings == 3
    # la commande utilise bien --output singleline et --check fr
    cmd = run.call_args.args[0]
    assert "--output" in cmd and "singleline" in cmd
    assert "--check" in cmd and "fr" in cmd


@pytest.mark.unit
def test_run_audit_crash_surfaces_stderr(tmp_path: Path) -> None:
    """stdout vide + code non nul + stderr = vrai échec (ex. mauvaise version Java)."""
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    completed = subprocess.CompletedProcess(
        args=[],
        returncode=1,
        stdout="",
        stderr="java.lang.UnsupportedClassVersionError: bad version\n  at ...",
    )
    with (
        patch("latex_correct.audit.shutil.which", return_value="/usr/bin/textidote"),
        patch("latex_correct.audit.subprocess.run", return_value=completed),
        pytest.raises(LatexCorrectError, match="UnsupportedClassVersionError"),
    ):
        run_textidote_audit(f)


@pytest.mark.unit
def test_required_java_from_stderr() -> None:
    assert _required_java_from_stderr(_JAVA_ERR) == 25  # class 69 → Java 25
    assert _required_java_from_stderr("autre erreur") is None
    # UnsupportedClassVersionError sans numéro de classe → indéterminable
    assert _required_java_from_stderr("UnsupportedClassVersionError: boom") is None


@pytest.mark.unit
def test_find_compatible_java_home_picks_highest(monkeypatch: pytest.MonkeyPatch) -> None:
    versions = {Path("/a"): 17, Path("/b"): 25, Path("/c"): 21}
    monkeypatch.setattr("latex_correct.audit._candidate_java_homes", lambda: list(versions))
    monkeypatch.setattr("latex_correct.audit._java_major", lambda h: versions[h])
    assert _find_compatible_java_home(21) == Path("/b")  # plus haute ≥ 21
    assert _find_compatible_java_home(25) == Path("/b")
    assert _find_compatible_java_home(26) is None  # aucune assez récente


@pytest.mark.unit
def test_run_audit_retries_with_compatible_java(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Java trop ancien → on trouve un JDK compatible et on relance avec JAVA_HOME."""
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    java_err = subprocess.CompletedProcess([], returncode=1, stdout="", stderr=_JAVA_ERR)
    success = subprocess.CompletedProcess([], returncode=2, stdout=_SAMPLE, stderr="")
    calls: list[dict | None] = []

    def fake_run(cmd, capture_output=True, text=True, timeout=None, env=None):  # noqa: ANN001, ANN003, ARG001
        calls.append(env)
        return java_err if len(calls) == 1 else success

    monkeypatch.setattr("latex_correct.audit.shutil.which", lambda b: "/usr/bin/textidote")
    monkeypatch.setattr("latex_correct.audit.subprocess.run", fake_run)
    monkeypatch.setattr("latex_correct.audit._find_compatible_java_home", lambda m: Path("/jdk25"))

    result = run_textidote_audit(f)
    assert result.n_warnings == 3
    assert calls[0] is None  # 1er appel : env hérité
    assert calls[1] is not None and calls[1]["JAVA_HOME"] == "/jdk25"  # retry ciblé


@pytest.mark.unit
def test_run_audit_raises_if_no_compatible_java(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    java_err = subprocess.CompletedProcess([], returncode=1, stdout="", stderr=_JAVA_ERR)
    monkeypatch.setattr("latex_correct.audit.shutil.which", lambda b: "/usr/bin/textidote")
    monkeypatch.setattr("latex_correct.audit.subprocess.run", lambda *a, **k: java_err)
    monkeypatch.setattr("latex_correct.audit._find_compatible_java_home", lambda m: None)
    with pytest.raises(LatexCorrectError, match="TeXtidote a échoué"):
        run_textidote_audit(f)


@pytest.mark.unit
def test_run_audit_timeout_raises(tmp_path: Path) -> None:
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    with (
        patch("latex_correct.audit.shutil.which", return_value="/usr/bin/textidote"),
        patch(
            "latex_correct.audit.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="textidote", timeout=1),
        ),
        pytest.raises(LatexCorrectError, match="délai"),
    ):
        run_textidote_audit(f)
