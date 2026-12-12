"""Assemblage des feuilles textuelles en paragraphes.

Un paragraphe est un bloc source contigu où plusieurs TEXT_LEAFs corrigeables
appartiennent au même flux de prose (séparées éventuellement par des
fragments LaTeX inline : \\emph{...}, $...$, ~, \\ref{...}, etc.).

Ce module fournit la fonction collect_paragraphs() utilisée par
CorrectionSession.iter_suggestions() pour envoyer aux providers de correction
des paragraphes complets plutôt que des fragments isolés.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from latex_correct._internal.tokens import TokenMap, protect_latex_fragments
from latex_correct.ast.nodes import Node
from latex_correct.ast.visitor import collect_correctable_leaves

# Motifs qui signalent une rupture de paragraphe entre deux feuilles
_PARAGRAPH_BREAK_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\n\s*\n"),  # ligne vide
    re.compile(r"\\par\b"),  # \par explicite
    re.compile(r"\\begin\{"),  # début d'environnement
    re.compile(r"\\end\{"),  # fin d'environnement
    re.compile(r"\\chapter\b"),  # commandes structurelles
    re.compile(r"\\section\b"),
    re.compile(r"\\subsection\b"),
    re.compile(r"\\subsubsection\b"),
    re.compile(r"\\paragraph\b"),
]


@dataclass(frozen=True)
class Paragraph:
    """Paragraphe assemblé prêt à être envoyé à un provider de correction.

    Attributs :
        start : position absolue du début dans le source (incluse).
        end : position absolue de la fin (exclue).
        source_slice : portion brute du source LaTeX entre start et end.
        protected_text : version avec fragments LaTeX remplacés par tokens.
        token_map : mapping des tokens vers leurs fragments d'origine.
        leaves : feuilles d'origine qui ont contribué au paragraphe (au moins 1).
    """

    start: int
    end: int
    source_slice: str
    protected_text: str
    token_map: TokenMap
    leaves: list[Node] = field(default_factory=list)


def _is_paragraph_break(between: str) -> bool:
    """Détecte si la portion source entre deux feuilles rompt le paragraphe."""
    return any(pat.search(between) for pat in _PARAGRAPH_BREAK_PATTERNS)


# Motif de découpe interne d'une feuille : blanc + ligne vide + blanc.
_INTERNAL_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")


def _split_leaf_on_internal_breaks(leaf: Node, source: str) -> list[Node]:
    """Découpe une feuille en plusieurs sous-feuilles si elle contient des
    séparateurs de paragraphe (ligne vide) à l'intérieur.

    pylatexenc agrège parfois plusieurs paragraphes textuels en un seul
    LatexCharsNode ; on récupère ici la granularité paragraphe.
    """
    text = source[leaf.start : leaf.end]
    if not _INTERNAL_PARAGRAPH_BREAK.search(text):
        return [leaf]

    pieces: list[Node] = []
    cursor = 0
    while True:
        match = _INTERNAL_PARAGRAPH_BREAK.search(text, cursor)
        if match is None:
            piece_text = text[cursor:]
            if piece_text.strip():
                pieces.append(
                    Node(
                        id=f"{leaf.id}.{len(pieces)}",
                        type=leaf.type,
                        start=leaf.start + cursor,
                        end=leaf.start + len(text),
                        raw=piece_text,
                        correctable=leaf.correctable,
                    )
                )
            break
        piece_text = text[cursor : match.start()]
        if piece_text.strip():
            pieces.append(
                Node(
                    id=f"{leaf.id}.{len(pieces)}",
                    type=leaf.type,
                    start=leaf.start + cursor,
                    end=leaf.start + match.start(),
                    raw=piece_text,
                    correctable=leaf.correctable,
                )
            )
        cursor = match.end()
    return pieces if pieces else [leaf]


def collect_paragraphs(root: Node, source: str) -> list[Paragraph]:
    """Identifie et assemble les paragraphes corrigeables d'un document.

    Args:
        root : nœud racine de l'arbre Node (typiquement Project.root).
        source : texte source complet (typiquement Project.source).

    Returns:
        Liste de Paragraph, dans l'ordre source. Chaque paragraphe contient
        au moins une TEXT_LEAF corrigeable. Les paragraphes ne se chevauchent
        pas. Le paragraphe N+1 commence forcément après le paragraphe N.

    Garanties :
        - L'union des [p.start, p.end] couvre toutes les zones corrigeables.
        - source[p.start:p.end] == p.source_slice.
        - protect_latex_fragments(p.source_slice) == (p.protected_text, p.token_map).
    """
    raw_leaves = sorted(
        collect_correctable_leaves(root),
        key=lambda n: n.start,
    )
    # Étape 1 : découper les feuilles qui contiennent elles-mêmes des
    # séparateurs de paragraphe (pylatexenc agrège parfois plusieurs lignes).
    leaves: list[Node] = []
    for leaf in raw_leaves:
        leaves.extend(_split_leaf_on_internal_breaks(leaf, source))

    if not leaves:
        return []

    groups: list[list[Node]] = []
    current: list[Node] = [leaves[0]]

    for leaf in leaves[1:]:
        last = current[-1]
        if leaf.start < last.end:
            # Recouvrement — situation inhabituelle. On regroupe par sécurité.
            current.append(leaf)
            continue
        between = source[last.end : leaf.start]
        if _is_paragraph_break(between):
            groups.append(current)
            current = [leaf]
        else:
            current.append(leaf)
    groups.append(current)

    return [_build_paragraph(g, source) for g in groups]


def _build_paragraph(leaves: list[Node], source: str) -> Paragraph:
    start = leaves[0].start
    end = leaves[-1].end
    source_slice = source[start:end]
    protected, token_map = protect_latex_fragments(source_slice)
    return Paragraph(
        start=start,
        end=end,
        source_slice=source_slice,
        protected_text=protected,
        token_map=token_map,
        leaves=list(leaves),
    )
