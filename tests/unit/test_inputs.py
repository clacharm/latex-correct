"""Tests de la détection multi-fichiers via \\input/\\include."""

from __future__ import annotations

from pathlib import Path

import pytest

from latex_correct._internal.inputs import MAX_DEPTH, find_input_files


@pytest.mark.unit
def test_no_input_returns_only_main(tmp_path: Path) -> None:
    main = tmp_path / "main.tex"
    main.write_text("Hello world.\n", encoding="utf-8")
    result = find_input_files(main)
    assert result == [main.resolve()]


@pytest.mark.unit
def test_single_input(tmp_path: Path) -> None:
    main = tmp_path / "main.tex"
    ch1 = tmp_path / "ch1.tex"
    ch1.write_text("Chapter content.\n", encoding="utf-8")
    main.write_text("\\input{ch1}\n", encoding="utf-8")
    result = find_input_files(main)
    assert result == [main.resolve(), ch1.resolve()]


@pytest.mark.unit
def test_input_with_explicit_tex_extension(tmp_path: Path) -> None:
    main = tmp_path / "main.tex"
    ch1 = tmp_path / "ch1.tex"
    ch1.write_text("Body.\n", encoding="utf-8")
    main.write_text("\\input{ch1.tex}\n", encoding="utf-8")
    result = find_input_files(main)
    assert ch1.resolve() in result


@pytest.mark.unit
def test_include_command(tmp_path: Path) -> None:
    main = tmp_path / "main.tex"
    ch1 = tmp_path / "ch1.tex"
    ch1.write_text("Body.\n", encoding="utf-8")
    main.write_text("\\include{ch1}\n", encoding="utf-8")
    result = find_input_files(main)
    assert ch1.resolve() in result


@pytest.mark.unit
def test_subfile_command(tmp_path: Path) -> None:
    main = tmp_path / "main.tex"
    ch1 = tmp_path / "ch1.tex"
    ch1.write_text("Body.\n", encoding="utf-8")
    main.write_text("\\subfile{ch1}\n", encoding="utf-8")
    result = find_input_files(main)
    assert ch1.resolve() in result


@pytest.mark.unit
def test_missing_input_warned_and_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    main = tmp_path / "main.tex"
    main.write_text("\\input{does_not_exist}\n", encoding="utf-8")
    with caplog.at_level("WARNING"):
        result = find_input_files(main)
    assert result == [main.resolve()]
    assert any("introuvable" in r.message for r in caplog.records)


@pytest.mark.unit
def test_recursive_includes(tmp_path: Path) -> None:
    main = tmp_path / "main.tex"
    ch1 = tmp_path / "ch1.tex"
    ch2 = tmp_path / "ch2.tex"
    ch2.write_text("Inner.\n", encoding="utf-8")
    ch1.write_text("\\input{ch2}\n", encoding="utf-8")
    main.write_text("\\input{ch1}\n", encoding="utf-8")
    result = find_input_files(main)
    assert result == [main.resolve(), ch1.resolve(), ch2.resolve()]


@pytest.mark.unit
def test_cycle_does_not_loop(tmp_path: Path) -> None:
    a = tmp_path / "a.tex"
    b = tmp_path / "b.tex"
    a.write_text("\\input{b}\n", encoding="utf-8")
    b.write_text("\\input{a}\n", encoding="utf-8")
    # Ne doit pas boucler à l'infini
    result = find_input_files(a)
    assert a.resolve() in result
    assert b.resolve() in result
    assert len(result) == 2


@pytest.mark.unit
def test_max_depth_protects_against_runaway(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    # Chaîne profonde : 0 -> 1 -> 2 -> ... -> MAX_DEPTH+2
    n = MAX_DEPTH + 2
    for i in range(n):
        f = tmp_path / f"f{i}.tex"
        if i < n - 1:
            f.write_text(f"\\input{{f{i + 1}}}\n", encoding="utf-8")
        else:
            f.write_text("end.\n", encoding="utf-8")
    with caplog.at_level("WARNING"):
        result = find_input_files(tmp_path / "f0.tex")
    # On atteint la limite à un moment
    assert any("Profondeur" in r.message for r in caplog.records)
    # On ne descend pas jusqu'au bout
    assert len(result) <= MAX_DEPTH + 1


@pytest.mark.unit
def test_duplicates_eliminated(tmp_path: Path) -> None:
    main = tmp_path / "main.tex"
    ch1 = tmp_path / "ch1.tex"
    ch1.write_text("Body.\n", encoding="utf-8")
    # Même fichier inclus deux fois
    main.write_text("\\input{ch1}\n\\input{ch1}\n", encoding="utf-8")
    result = find_input_files(main)
    assert result.count(ch1.resolve()) == 1


@pytest.mark.unit
def test_missing_main_file(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    bogus = tmp_path / "nope.tex"
    with caplog.at_level("WARNING"):
        result = find_input_files(bogus)
    assert result == []
