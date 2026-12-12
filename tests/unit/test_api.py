"""Tests unitaires de l'API publique (Project, CorrectionSession)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from latex_correct import (
    CorrectionMode,
    CorrectionSession,
    Paragraph,
    Project,
    Suggestion,
    SuggestionWithContext,
)


@pytest.mark.unit
def test_project_from_path_utf8(tmp_path: Path) -> None:
    """Charge un fichier UTF-8 simple."""
    f = tmp_path / "doc.tex"
    f.write_text("Bonjour le monde.", encoding="utf-8")
    project = Project.from_path(f)
    assert project.path == f
    assert "Bonjour" in project.source


@pytest.mark.unit
def test_project_from_path_latex_structure(tmp_path: Path) -> None:
    """Le fichier est parsé : l'arbre Node racine est un DOCUMENT."""
    f = tmp_path / "doc.tex"
    f.write_text(r"\section{Intro}Du texte.", encoding="utf-8")
    project = Project.from_path(f)
    from latex_correct.ast.nodes import NodeType

    assert project.root.type == NodeType.DOCUMENT
    assert len(project.root.children) > 0


@pytest.mark.unit
def test_correction_session_unknown_provider(tmp_path: Path) -> None:
    """Un provider inconnu lève ValueError."""
    f = tmp_path / "doc.tex"
    f.write_text("Texte.", encoding="utf-8")
    project = Project.from_path(f)
    with pytest.raises(ValueError, match="Provider inconnu"):
        CorrectionSession(project=project, providers=["does-not-exist"])


@pytest.mark.unit
def test_iter_suggestions_with_mock_provider(tmp_path: Path) -> None:
    """Le pipeline visiteur → tokens → provider produit des SuggestionWithContext."""
    f = tmp_path / "doc.tex"
    f.write_text("Voici un texte avec une erurr.", encoding="utf-8")
    project = Project.from_path(f)

    # On mocke le LanguageTool sous-jacent
    fake_match = MagicMock()
    fake_match.offset = 23
    fake_match.errorLength = 5
    fake_match.replacements = ["erreur"]
    fake_match.message = "Mot mal orthographié"
    fake_tool = MagicMock()
    fake_tool.check.return_value = [fake_match]

    with patch("language_tool_python.LanguageTool", return_value=fake_tool):
        session = CorrectionSession(project=project, providers=["languagetool"])
        results = list(session.iter_suggestions())
        session.close()

    assert len(results) >= 1
    swc = results[0]
    assert isinstance(swc, SuggestionWithContext)
    assert isinstance(swc.paragraph, Paragraph)
    assert len(swc.paragraph.leaves) >= 1
    assert isinstance(swc.suggestion, Suggestion)
    assert "erreur" in swc.suggestion.replacements


@pytest.mark.unit
def test_correction_mode_default() -> None:
    """Le mode par défaut est ORTHOGRAPHE."""
    assert CorrectionMode.ORTHOGRAPHE.value == "orthographe"
    assert CorrectionMode.STYLE_LEGER.value == "style-leger"


@pytest.mark.unit
def test_correction_mode_reformulation_exists() -> None:
    """C2 : le mode reformulation est désormais disponible au niveau session."""
    assert CorrectionMode.REFORMULATION.value == "reformulation"
    assert CorrectionMode("reformulation") is CorrectionMode.REFORMULATION


@pytest.mark.unit
def test_correction_session_llm_config_propagated(tmp_path: Path) -> None:
    """C3 : model / base_url sont transmis au provider local-llm."""
    f = tmp_path / "doc.tex"
    f.write_text("Texte.", encoding="utf-8")
    project = Project.from_path(f)
    session = CorrectionSession(
        project=project,
        providers=["local-llm"],
        mode=CorrectionMode.STYLE_LEGER,
        llm_model="mistral:7b",
        llm_base_url="http://ollama.local:11434",
    )
    prov = session._providers[0]
    assert prov.model == "mistral:7b"  # type: ignore[attr-defined]
    assert prov.base_url == "http://ollama.local:11434"  # type: ignore[attr-defined]


@pytest.mark.unit
def test_correction_session_llm_config_defaults(tmp_path: Path) -> None:
    """C3 : sans config explicite, le provider garde ses défauts."""
    f = tmp_path / "doc.tex"
    f.write_text("Texte.", encoding="utf-8")
    project = Project.from_path(f)
    session = CorrectionSession(project=project, providers=["local-llm"], mode=CorrectionMode.STYLE_LEGER)
    prov = session._providers[0]
    assert prov.model == "qwen2.5:7b"  # type: ignore[attr-defined]
    assert prov.base_url == "http://localhost:11434"  # type: ignore[attr-defined]


@pytest.mark.unit
def test_dead_providers_property_initially_empty(tmp_path: Path) -> None:
    """C3 : dead_providers est vide tant qu'aucun provider n'a échoué."""
    f = tmp_path / "doc.tex"
    f.write_text("Texte.", encoding="utf-8")
    project = Project.from_path(f)
    session = CorrectionSession(project=project, providers=["local-llm"])
    assert session.dead_providers == frozenset()
    # Un provider marqué mort apparaît dans la propriété publique.
    session._mark_provider_dead("local-llm", RuntimeError("boom"))
    assert session.dead_providers == frozenset({"local-llm"})


@pytest.mark.unit
def test_correction_session_reformulation_mode_propagated(tmp_path: Path) -> None:
    """C2 : le mode reformulation est transmis au provider local-llm."""
    from latex_correct.providers.llm import LLMMode

    f = tmp_path / "doc.tex"
    f.write_text("Texte.", encoding="utf-8")
    project = Project.from_path(f)
    session = CorrectionSession(
        project=project,
        providers=["local-llm"],
        mode=CorrectionMode.REFORMULATION,
    )
    assert session.mode is CorrectionMode.REFORMULATION
    assert session._providers[0].mode is LLMMode.REFORMULATION  # type: ignore[attr-defined]


@pytest.mark.unit
def test_accept_reject_track(tmp_path: Path) -> None:
    """accept/reject stockent dans les listes internes."""
    f = tmp_path / "doc.tex"
    f.write_text("Texte.", encoding="utf-8")
    project = Project.from_path(f)
    with patch("language_tool_python.LanguageTool"):
        session = CorrectionSession(project=project, providers=["languagetool"])

    # Suggestion factice
    from latex_correct._internal.tokens import TokenMap
    from latex_correct.ast.nodes import Node, NodeType

    fake_leaf = Node(id="n1", type=NodeType.TEXT_LEAF, start=0, end=5, raw="texte", correctable=True)
    fake_paragraph = Paragraph(
        start=0,
        end=5,
        source_slice="texte",
        protected_text="texte",
        token_map=TokenMap({}),
        leaves=[fake_leaf],
    )
    fake_suggestion = Suggestion(
        start=0,
        end=5,
        original="texte",
        replacements=["text"],
        message="x",
        provider="languagetool",
    )
    swc = SuggestionWithContext(
        paragraph=fake_paragraph,
        suggestion=fake_suggestion,
    )

    session.accept(swc)
    session.reject(swc)
    assert len(session._accepted) == 1
    assert len(session._rejected) == 1


def _make_swc_for_accept(replacements: list[str]) -> SuggestionWithContext:
    """Construit un SuggestionWithContext minimal pour tester accept()."""
    from latex_correct._internal.tokens import TokenMap
    from latex_correct.ast.nodes import Node, NodeType

    leaf = Node(id="n", type=NodeType.TEXT_LEAF, start=0, end=4, raw="word", correctable=True)
    paragraph = Paragraph(
        start=0,
        end=4,
        source_slice="word",
        protected_text="word",
        token_map=TokenMap({}),
        leaves=[leaf],
    )
    suggestion = Suggestion(
        start=0,
        end=4,
        original="word",
        replacements=replacements,
        message="x",
        provider="languagetool",
    )
    return SuggestionWithContext(paragraph=paragraph, suggestion=suggestion)


@pytest.mark.unit
def test_accept_with_replacement_index(tmp_path: Path) -> None:
    """accept(swc, replacement_index=2) place le replacement choisi en position 0."""
    f = tmp_path / "doc.tex"
    f.write_text("Texte.", encoding="utf-8")
    project = Project.from_path(f)
    with patch("language_tool_python.LanguageTool"):
        session = CorrectionSession(project=project, providers=["languagetool"])

    swc = _make_swc_for_accept(["pensée", "pense", "penser"])
    session.accept(swc, replacement_index=2)

    assert len(session._accepted) == 1
    stored = session._accepted[0]
    assert stored.suggestion.replacements[0] == "penser"
    # L'original (pensée) doit avoir été permuté vers la position 2
    assert "pensée" in stored.suggestion.replacements


@pytest.mark.unit
def test_accept_with_custom_replacement(tmp_path: Path) -> None:
    """accept(swc, custom_replacement='foo') met 'foo' en tête."""
    f = tmp_path / "doc.tex"
    f.write_text("Texte.", encoding="utf-8")
    project = Project.from_path(f)
    with patch("language_tool_python.LanguageTool"):
        session = CorrectionSession(project=project, providers=["languagetool"])

    swc = _make_swc_for_accept(["pensée", "pense"])
    session.accept(swc, custom_replacement="ma correction")

    assert len(session._accepted) == 1
    stored = session._accepted[0]
    assert stored.suggestion.replacements[0] == "ma correction"
    # Les anciens replacements sont conservés derrière
    assert stored.suggestion.replacements[1:] == ["pensée", "pense"]


@pytest.mark.unit
def test_accept_with_index_zero_is_noop(tmp_path: Path) -> None:
    """replacement_index=0 (par défaut) ne modifie pas l'ordre."""
    f = tmp_path / "doc.tex"
    f.write_text("Texte.", encoding="utf-8")
    project = Project.from_path(f)
    with patch("language_tool_python.LanguageTool"):
        session = CorrectionSession(project=project, providers=["languagetool"])

    swc = _make_swc_for_accept(["a", "b", "c"])
    session.accept(swc, replacement_index=0)
    assert session._accepted[0].suggestion.replacements == ["a", "b", "c"]


@pytest.mark.unit
def test_correction_session_picky_propagated(tmp_path: Path) -> None:
    """picky=True est transmis au provider languagetool."""
    f = tmp_path / "doc.tex"
    f.write_text("Texte.", encoding="utf-8")
    project = Project.from_path(f)
    with patch("language_tool_python.LanguageTool"):
        session = CorrectionSession(
            project=project,
            providers=["languagetool"],
            picky=True,
        )
    # Provider exposé via la liste interne
    assert session.picky is True
    assert session._providers[0].picky is True  # type: ignore[attr-defined]
