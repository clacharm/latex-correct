"""Test d'intégration : visiteur pylatexenc sur un vrai chapitre de livre.

Le fichier `tests/fixtures/latex/10_real_book_excerpt.tex` est un extrait
réel du tome 1 d'un livre technique sur la radio (1250 lignes). Il sert
de stress test : vrai LaTeX scientifique avec \\chapter, \\section,
\\emph, \\ref, maths, guillemets français, etc.

Ces tests ne vérifient pas la justesse des corrections (pas de gold).
Ils vérifient :
- absence de crash du parseur ;
- structure attendue (chapitre, sections) ;
- extraction non vide de feuilles textuelles correctables ;
- présence des macros protégées attendues (\\label, \\ref, \\cite).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from latex_correct.ast.nodes import NodeType
from latex_correct.ast.visitor import PylatexencVisitor, collect_correctable_leaves


@pytest.fixture
def real_chapter_path(fixtures_dir: Path) -> Path:
    """Chemin vers le fixture réel."""
    return fixtures_dir / "latex" / "10_real_book_excerpt.tex"


@pytest.fixture
def real_chapter_root(real_chapter_path: Path):  # type: ignore[no-untyped-def]
    """Arbre Node parsé depuis le fixture réel."""
    visitor = PylatexencVisitor()
    return visitor.parse_file(real_chapter_path)


@pytest.mark.integration
def test_parses_without_crash(real_chapter_root) -> None:  # type: ignore[no-untyped-def]
    """Le visiteur ne crashe pas sur 1250 lignes de LaTeX réel."""
    assert real_chapter_root.type == NodeType.DOCUMENT
    assert len(real_chapter_root.children) > 0


@pytest.mark.integration
def test_chapter_command_present(real_chapter_root) -> None:  # type: ignore[no-untyped-def]
    """Le \\chapter d'ouverture est bien parsé comme COMMAND correctable."""
    chapter_nodes = [
        c for c in real_chapter_root.children if c.type == NodeType.COMMAND and c.raw.startswith("\\chapter")
    ]
    assert len(chapter_nodes) >= 1, "Le \\chapter d'ouverture doit être détecté"


@pytest.mark.integration
def test_extraction_yields_many_leaves(real_chapter_root) -> None:  # type: ignore[no-untyped-def]
    """Un chapitre de 1250 lignes donne forcément de nombreuses TEXT_LEAFs."""
    leaves = collect_correctable_leaves(real_chapter_root)
    # Le chapitre a des dizaines de paragraphes, on attend au moins 50 leaves
    assert len(leaves) > 50, f"Attendu > 50 leaves correctables, trouvé {len(leaves)}"
    # Toutes doivent être marquées correctables
    assert all(leaf.correctable for leaf in leaves)


@pytest.mark.integration
def test_french_quotes_preserved(real_chapter_root) -> None:  # type: ignore[no-untyped-def]
    """Les guillemets français « » apparaissent dans le texte extrait."""
    leaves = collect_correctable_leaves(real_chapter_root)
    full_text = "".join(leaf.raw for leaf in leaves)
    assert "«" in full_text and "»" in full_text


@pytest.mark.integration
def test_protected_refs_not_extracted(real_chapter_root) -> None:  # type: ignore[no-untyped-def]
    """Les \\ref{...} ne sont pas extraits comme feuilles correctables."""
    leaves = collect_correctable_leaves(real_chapter_root)
    full_text = "".join(leaf.raw for leaf in leaves)
    # Aucun label de référence ne doit fuiter dans le texte correctable.
    # Les \ref{ch:t1-...} ont une forme reconnaissable :
    assert "\\ref{" not in full_text
    assert "\\label{" not in full_text
