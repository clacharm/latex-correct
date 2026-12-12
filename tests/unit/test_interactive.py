"""Tests du helper interactive (boucle de validation)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from latex_correct import (
    InteractiveOptions,
    run_interactive_fix_loop,
)
from latex_correct._internal.paragraphs import Paragraph
from latex_correct._internal.tokens import TokenMap
from latex_correct.api import CorrectionSession, SuggestionWithContext
from latex_correct.ast.nodes import Node, NodeType
from latex_correct.providers.base import Suggestion


def _make_swc(
    text: str = "erurr",
    replacements: list[str] | None = None,
) -> SuggestionWithContext:
    leaf = Node(
        id="n1",
        type=NodeType.TEXT_LEAF,
        start=0,
        end=len(text),
        raw=text,
        correctable=True,
    )
    paragraph = Paragraph(
        start=0,
        end=len(text),
        source_slice=text,
        protected_text=text,
        token_map=TokenMap(fragments={}),
        leaves=[leaf],
    )
    suggestion = Suggestion(
        start=0,
        end=len(text),
        original=text,
        replacements=replacements if replacements is not None else ["erreur"],
        message="Faute",
        provider="languagetool",
    )
    return SuggestionWithContext(paragraph=paragraph, suggestion=suggestion)


def _make_session_with_suggestions(swcs: list[SuggestionWithContext]) -> CorrectionSession:
    """Mock session yielding pre-defined suggestions."""
    session = MagicMock(spec=CorrectionSession)
    session.iter_suggestions = MagicMock(return_value=iter(swcs))
    session.accept = MagicMock()
    session.reject = MagicMock()
    return session


@pytest.mark.unit
def test_accept_all() -> None:
    swcs = [_make_swc("a"), _make_swc("b")]
    session = _make_session_with_suggestions(swcs)
    with patch("latex_correct.interactive.typer.prompt", side_effect=["a", "a"]):
        stats = run_interactive_fix_loop(session, options=InteractiveOptions(persist_decisions=False))
    assert stats.accepted == 2
    assert session.accept.call_count == 2


@pytest.mark.unit
def test_reject_all() -> None:
    swcs = [_make_swc("a"), _make_swc("b")]
    session = _make_session_with_suggestions(swcs)
    with patch("latex_correct.interactive.typer.prompt", side_effect=["r", "r"]):
        stats = run_interactive_fix_loop(session, options=InteractiveOptions(persist_decisions=False))
    assert stats.rejected == 2


@pytest.mark.unit
def test_ignore_all() -> None:
    swcs = [_make_swc("a")]
    session = _make_session_with_suggestions(swcs)
    with patch("latex_correct.interactive.typer.prompt", side_effect=["i"]):
        stats = run_interactive_fix_loop(session, options=InteractiveOptions(persist_decisions=False))
    assert stats.ignored == 1


@pytest.mark.unit
def test_quit_aborts() -> None:
    swcs = [_make_swc("a"), _make_swc("b"), _make_swc("c")]
    session = _make_session_with_suggestions(swcs)
    with patch("latex_correct.interactive.typer.prompt", side_effect=["a", "q"]):
        stats = run_interactive_fix_loop(session, options=InteractiveOptions(persist_decisions=False))
    assert stats.accepted == 1


@pytest.mark.unit
def test_persistence_records_rejected(tmp_path: Path) -> None:
    swcs = [_make_swc("a")]
    session = _make_session_with_suggestions(swcs)
    with patch("latex_correct.interactive.typer.prompt", side_effect=["r"]):
        run_interactive_fix_loop(
            session,
            options=InteractiveOptions(
                persist_decisions=True,
                project_root_for_decisions=tmp_path,
            ),
        )
    decisions_file = tmp_path / ".latex-correct" / "decisions.json"
    assert decisions_file.is_file()
    content = decisions_file.read_text(encoding="utf-8")
    assert "languagetool" in content


@pytest.mark.unit
def test_collect_decisions_appends_to_lists() -> None:
    swcs = [_make_swc("a"), _make_swc("b"), _make_swc("c")]
    session = _make_session_with_suggestions(swcs)
    with patch("latex_correct.interactive.typer.prompt", side_effect=["a", "r", "i"]):
        stats = run_interactive_fix_loop(
            session,
            options=InteractiveOptions(persist_decisions=False, collect_decisions=True),
        )
    assert len(stats.accepted_swcs) == 1
    assert len(stats.rejected_swcs) == 1
    assert stats.accepted_swcs[0].suggestion.original == "a"
    assert stats.rejected_swcs[0].suggestion.original == "b"


@pytest.mark.unit
def test_collect_decisions_disabled_keeps_lists_empty() -> None:
    swcs = [_make_swc("a")]
    session = _make_session_with_suggestions(swcs)
    with patch("latex_correct.interactive.typer.prompt", side_effect=["a"]):
        stats = run_interactive_fix_loop(
            session,
            options=InteractiveOptions(persist_decisions=False, collect_decisions=False),
        )
    assert stats.accepted == 1
    assert stats.accepted_swcs == []


@pytest.mark.unit
def test_stats_track_by_provider() -> None:
    swcs = [_make_swc("a"), _make_swc("b")]
    session = _make_session_with_suggestions(swcs)
    with patch("latex_correct.interactive.typer.prompt", side_effect=["i", "i"]):
        stats = run_interactive_fix_loop(
            session,
            options=InteractiveOptions(persist_decisions=False),
        )
    assert stats.by_provider["languagetool"] == 2


@pytest.mark.unit
def test_stats_track_by_message_type() -> None:
    swcs = [_make_swc("a"), _make_swc("b")]
    session = _make_session_with_suggestions(swcs)
    with patch("latex_correct.interactive.typer.prompt", side_effect=["i", "i"]):
        stats = run_interactive_fix_loop(
            session,
            options=InteractiveOptions(persist_decisions=False),
        )
    # Le message est "Faute" (cf. _make_swc)
    assert stats.by_message_type["Faute"] == 2


@pytest.mark.unit
def test_stats_total_seen_property() -> None:
    swcs = [_make_swc("a"), _make_swc("b"), _make_swc("c"), _make_swc("d")]
    session = _make_session_with_suggestions(swcs)
    with patch("latex_correct.interactive.typer.prompt", side_effect=["a", "r", "i", "i"]):
        stats = run_interactive_fix_loop(
            session,
            options=InteractiveOptions(persist_decisions=False),
        )
    assert stats.total_seen == 4


@pytest.mark.unit
def test_numbered_choice_picks_replacement() -> None:
    """Une réponse '2' choisit le replacement à l'index 1 (1-based UI)."""
    swc = _make_swc("pensee", replacements=["pensée", "pense", "penser"])
    session = _make_session_with_suggestions([swc])
    with patch("latex_correct.interactive.typer.prompt", side_effect=["2"]):
        stats = run_interactive_fix_loop(
            session,
            options=InteractiveOptions(persist_decisions=False),
        )
    assert stats.accepted == 1
    session.accept.assert_called_once()
    _, kwargs = session.accept.call_args
    # peut être passé en kwarg ou positionnel
    if "replacement_index" in kwargs:
        assert kwargs["replacement_index"] == 1
    else:
        # second positional arg
        args, _ = session.accept.call_args
        assert args[1] == 1


@pytest.mark.unit
def test_edit_with_valid_text_accepts_custom() -> None:
    """Un edit avec texte non vide et tokens préservés est accepté."""
    swc = _make_swc("erurr", replacements=["erreur"])
    session = _make_session_with_suggestions([swc])
    # prompt suite : 'e' puis "ma correction libre"
    with patch(
        "latex_correct.interactive.typer.prompt",
        side_effect=["e", "ma correction libre"],
    ):
        stats = run_interactive_fix_loop(
            session,
            options=InteractiveOptions(persist_decisions=False),
        )
    assert stats.accepted == 1
    session.accept.assert_called_once()
    _, kwargs = session.accept.call_args
    assert kwargs.get("custom_replacement") == "ma correction libre"


@pytest.mark.unit
def test_edit_with_missing_tokens_is_rejected() -> None:
    """Si l'édition supprime un token LaTeX, elle est refusée (stats.ignored++)."""
    # Construction manuelle d'un SWC dont l'original contient un token
    leaf = Node(id="n1", type=NodeType.TEXT_LEAF, start=0, end=5, raw="x", correctable=True)
    paragraph = Paragraph(
        start=0,
        end=5,
        source_slice="x",
        protected_text="x",
        token_map=TokenMap(fragments={}),
        leaves=[leaf],
    )
    suggestion = Suggestion(
        start=0,
        end=20,
        original="abc __LATEX_TOKEN_0__ def",
        replacements=["abc __LATEX_TOKEN_0__ ghi"],
        message="Faute",
        provider="languagetool",
    )
    swc = SuggestionWithContext(paragraph=paragraph, suggestion=suggestion)
    session = _make_session_with_suggestions([swc])

    # L'utilisateur édite et oublie le token
    with patch(
        "latex_correct.interactive.typer.prompt",
        side_effect=["e", "abc def"],
    ):
        stats = run_interactive_fix_loop(
            session,
            options=InteractiveOptions(persist_decisions=False),
        )
    assert stats.accepted == 0
    assert stats.ignored == 1
    session.accept.assert_not_called()


@pytest.mark.unit
def test_auto_skip_previously_rejected(tmp_path: Path) -> None:
    # 1er passage : reject
    swcs1 = [_make_swc("erurr")]
    session1 = _make_session_with_suggestions(swcs1)
    with patch("latex_correct.interactive.typer.prompt", side_effect=["r"]):
        run_interactive_fix_loop(
            session1,
            options=InteractiveOptions(
                persist_decisions=True,
                project_root_for_decisions=tmp_path,
            ),
        )

    # 2e passage : meme suggestion, on devrait l'auto-skip sans rien demander
    swcs2 = [_make_swc("erurr")]
    session2 = _make_session_with_suggestions(swcs2)
    with patch("latex_correct.interactive.typer.prompt") as mock_prompt:
        stats = run_interactive_fix_loop(
            session2,
            options=InteractiveOptions(
                persist_decisions=True,
                project_root_for_decisions=tmp_path,
            ),
        )
    mock_prompt.assert_not_called()
    assert stats.auto_skipped == 1
