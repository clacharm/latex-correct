"""Tests unitaires du visiteur pylatexenc -> Node."""

from __future__ import annotations

import pytest

from latex_correct.ast.nodes import Node, NodeType
from latex_correct.ast.visitor import (
    PylatexencVisitor,
    collect_correctable_leaves,
)

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _walk(node: Node) -> list[Node]:
    """Aplati l'arbre en parcours prefixe."""
    acc: list[Node] = [node]
    for child in node.children:
        acc.extend(_walk(child))
    return acc


def _find_types(root: Node, type_: NodeType) -> list[Node]:
    return [n for n in _walk(root) if n.type is type_]


# ---------------------------------------------------------------------------
# Parsing de base
# ---------------------------------------------------------------------------


def test_parse_empty_string() -> None:
    root = PylatexencVisitor().parse("")
    assert root.type is NodeType.DOCUMENT
    assert root.children == []
    assert root.correctable is False


def test_parse_plain_text() -> None:
    root = PylatexencVisitor().parse("Bonjour le monde.")
    assert root.type is NodeType.DOCUMENT
    leaves = _find_types(root, NodeType.TEXT_LEAF)
    assert len(leaves) == 1
    assert leaves[0].correctable is True
    assert leaves[0].raw == "Bonjour le monde."


def test_parse_tolerant_on_malformed_input() -> None:
    """Depuis v0.4.2 : tolerant_parsing=True. Les LaTeX imparfaits courants
    (math non ferme, $ dans lstlisting, accolades depareillees) ne doivent
    PAS lever : sinon on bloque la correction sur des fichiers reels.
    """
    for source in [
        r"$x",
        r"\begin{lstlisting}$\end{lstlisting}",
        r"\begin{document}{",
    ]:
        root = PylatexencVisitor().parse(source)
        assert root is not None


def test_parse_file_reads_utf8(tmp_path) -> None:  # type: ignore[no-untyped-def]
    file = tmp_path / "doc.tex"
    file.write_text("Étoile filante.", encoding="utf-8")
    root = PylatexencVisitor().parse_file(file)
    leaves = _find_types(root, NodeType.TEXT_LEAF)
    assert len(leaves) == 1
    assert leaves[0].raw == "Étoile filante."


# ---------------------------------------------------------------------------
# Maths
# ---------------------------------------------------------------------------


def test_inline_math_protected() -> None:
    root = PylatexencVisitor().parse("Soit $x=1$ donc...")
    inline = _find_types(root, NodeType.MATH_INLINE)
    assert len(inline) == 1
    assert inline[0].correctable is False
    assert "$x=1$" in inline[0].raw


def test_display_math_protected() -> None:
    root = PylatexencVisitor().parse(r"Soit \[ x = 1 \] donc...")
    display = _find_types(root, NodeType.MATH_DISPLAY)
    assert len(display) == 1
    assert display[0].correctable is False


# ---------------------------------------------------------------------------
# Commandes textuelles
# ---------------------------------------------------------------------------


def test_section_correctable() -> None:
    root = PylatexencVisitor().parse(r"\section{Introduction}")
    commands = _find_types(root, NodeType.COMMAND)
    assert len(commands) == 1
    section = commands[0]
    assert section.correctable is False  # le wrapper n'est pas corrigeable, son contenu oui
    # L'argument {Introduction} doit avoir ete descendu : un TEXT_LEAF corrigeable
    leaves = collect_correctable_leaves(root)
    assert any(leaf.raw == "Introduction" for leaf in leaves)


def test_caption_correctable() -> None:
    root = PylatexencVisitor().parse(r"\caption{Une figure.}")
    leaves = collect_correctable_leaves(root)
    # pylatexenc traite \caption comme une macro sans argspec, le {Une figure.}
    # devient un LatexGroupNode separe que l'on descend : le texte est correctable.
    assert any(leaf.raw == "Une figure." for leaf in leaves)


def test_emph_correctable() -> None:
    root = PylatexencVisitor().parse(r"Du texte \emph{important} ici.")
    leaves = collect_correctable_leaves(root)
    contenu = {leaf.raw for leaf in leaves}
    assert "Du texte " in contenu
    assert "important" in contenu
    assert " ici." in contenu


# ---------------------------------------------------------------------------
# Commandes protegees
# ---------------------------------------------------------------------------


def test_ref_protected() -> None:
    root = PylatexencVisitor().parse(r"voir \ref{fig:a}")
    commands = _find_types(root, NodeType.COMMAND)
    assert len(commands) == 1
    ref = commands[0]
    assert ref.correctable is False
    assert ref.children == []
    # Aucun fragment "fig:a" ne doit etre correctable.
    leaves = collect_correctable_leaves(root)
    assert not any("fig:a" in leaf.raw for leaf in leaves)


def test_cite_protected() -> None:
    root = PylatexencVisitor().parse(r"\cite{toto2020}")
    commands = _find_types(root, NodeType.COMMAND)
    assert len(commands) == 1
    assert commands[0].correctable is False
    assert commands[0].children == []
    leaves = collect_correctable_leaves(root)
    assert not any("toto2020" in leaf.raw for leaf in leaves)


def test_label_protected() -> None:
    root = PylatexencVisitor().parse(r"\label{eq:1}")
    commands = _find_types(root, NodeType.COMMAND)
    assert len(commands) == 1
    assert commands[0].correctable is False
    leaves = collect_correctable_leaves(root)
    assert not any("eq:1" in leaf.raw for leaf in leaves)


# ---------------------------------------------------------------------------
# Environnements
# ---------------------------------------------------------------------------


def test_equation_env_protected() -> None:
    root = PylatexencVisitor().parse(r"\begin{equation} x = 1 \end{equation}")
    protected = _find_types(root, NodeType.PROTECTED)
    assert len(protected) == 1
    assert protected[0].correctable is False
    # Pas de descente : aucun enfant.
    assert protected[0].children == []


def test_tikz_env_protected() -> None:
    root = PylatexencVisitor().parse(r"\begin{tikzpicture} \draw (0,0) -- (1,1); \end{tikzpicture}")
    protected = _find_types(root, NodeType.PROTECTED)
    assert len(protected) == 1
    assert protected[0].children == []
    assert protected[0].correctable is False


def test_figure_env_descends() -> None:
    src = r"\begin{figure}\includegraphics{a.png}\caption{Texte legende.}\end{figure}"
    root = PylatexencVisitor().parse(src)
    envs = _find_types(root, NodeType.ENVIRONMENT)
    assert len(envs) == 1
    # On a bien descendu dedans : un TEXT_LEAF correctable porte la legende.
    leaves = collect_correctable_leaves(root)
    assert any(leaf.raw == "Texte legende." for leaf in leaves)


# ---------------------------------------------------------------------------
# Macros inconnues
# ---------------------------------------------------------------------------


def test_unknown_macro_protected() -> None:
    root = PylatexencVisitor().parse(r"\mamacro{contenu}")
    commands = _find_types(root, NodeType.COMMAND)
    assert len(commands) == 1
    assert commands[0].correctable is False
    assert commands[0].children == []
    # Le contenu {contenu} est un groupe separe et sera descendu ; mais on
    # verifie surtout que la commande elle-meme reste protegee. Le groupe
    # exterieur du contenu n'est pas couvert par la commande inconnue, donc
    # selon la realite pylatexenc le texte "contenu" peut apparaitre. Ce test
    # protege uniquement la *commande*.


def test_comment_protected() -> None:
    root = PylatexencVisitor().parse("Texte normal % un commentaire\n")
    comments = _find_types(root, NodeType.COMMENT)
    assert len(comments) == 1
    assert comments[0].correctable is False


def test_tilde_specials_protected() -> None:
    """Le tilde insecable ~ est un LatexSpecialsNode protege."""
    root = PylatexencVisitor().parse("Monsieur~Dupont")
    protected = _find_types(root, NodeType.PROTECTED)
    assert len(protected) == 1
    assert protected[0].raw == "~"
    assert protected[0].correctable is False


# ---------------------------------------------------------------------------
# Helper collect_correctable_leaves
# ---------------------------------------------------------------------------


def test_collect_simple() -> None:
    root = PylatexencVisitor().parse("Du texte.")
    leaves = collect_correctable_leaves(root)
    assert len(leaves) == 1
    assert leaves[0].raw == "Du texte."


def test_collect_none_in_math() -> None:
    root = PylatexencVisitor().parse("$x=1$")
    leaves = collect_correctable_leaves(root)
    assert leaves == []


def test_collect_mixed() -> None:
    src = r"Du texte. $x=1$ et \section{Titre} voir \ref{fig:a}."
    root = PylatexencVisitor().parse(src)
    leaves = collect_correctable_leaves(root)
    raws = [leaf.raw for leaf in leaves]
    # Texte brut et titre de section presents
    assert any("Du texte." in r for r in raws)
    assert "Titre" in raws
    # Ni la math ni la ref ne sont correctable
    assert not any("x=1" in r for r in raws)
    assert not any("fig:a" in r for r in raws)


# ---------------------------------------------------------------------------
# IDs uniques
# ---------------------------------------------------------------------------


def test_node_ids_are_unique() -> None:
    src = r"Du texte. $x=1$ \section{Titre} \ref{fig:a}."
    root = PylatexencVisitor().parse(src)
    ids = [n.id for n in _walk(root)]
    assert len(ids) == len(set(ids))
