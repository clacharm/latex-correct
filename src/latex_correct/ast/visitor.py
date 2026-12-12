"""Visiteur pylatexenc -> arbre Node de latex-correct.

Ce module est la SEULE porte d'entree pour parser du LaTeX. Aucun autre
module ne doit utiliser pylatexenc directement.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

# pylatexenc ne fournit pas de stubs typing : on ignore l'import non type.
from pylatexenc.latexwalker import (  # type: ignore[import-untyped]
    LatexCharsNode,
    LatexCommentNode,
    LatexEnvironmentNode,
    LatexGroupNode,
    LatexMacroNode,
    LatexMathNode,
    LatexSpecialsNode,
    LatexWalker,
    LatexWalkerError,
)

from latex_correct.ast.nodes import Node, NodeType
from latex_correct.errors import ParsingError

# ---------------------------------------------------------------------------
# Configurations par defaut (a terme derivees de latex-correct.toml)
# ---------------------------------------------------------------------------

DEFAULT_TEXT_COMMANDS: frozenset[str] = frozenset(
    {
        "chapter",
        "section",
        "subsection",
        "subsubsection",
        "paragraph",
        "caption",
        "footnote",
        "emph",
        "textbf",
        "textit",
        "textsc",
        "underline",
    }
)

DEFAULT_PROTECTED_COMMANDS: frozenset[str] = frozenset(
    {
        "label",
        "ref",
        "eqref",
        "pageref",
        "autoref",
        "cite",
        "citet",
        "citep",
        "url",
        "href",
        "includegraphics",
        "input",
        "include",
        "bibliography",
        "bibliographystyle",
    }
)

DEFAULT_PROTECTED_ENVIRONMENTS: frozenset[str] = frozenset(
    {
        "equation",
        "equation*",
        "align",
        "align*",
        "gather",
        "gather*",
        "multline",
        "multline*",
        "split",
        "matrix",
        "pmatrix",
        "bmatrix",
        "vmatrix",
        "Vmatrix",
        "verbatim",
        "Verbatim",
        "lstlisting",
        "minted",
        "tikzpicture",
        "circuitikz",
        "pspicture",
        "tabular",
        "tabularx",
        "array",
        "longtable",
        "algorithm",
        "algorithmic",
        "algorithmicx",
    }
)

DEFAULT_FLOAT_ENVIRONMENTS: frozenset[str] = frozenset(
    {
        "figure",
        "figure*",
        "table",
        "table*",
    }
)


@dataclass(frozen=True)
class VisitorConfig:
    """Configuration du visiteur (commandes textuelles / protegees / environnements)."""

    text_commands: frozenset[str] = DEFAULT_TEXT_COMMANDS
    protected_commands: frozenset[str] = DEFAULT_PROTECTED_COMMANDS
    protected_environments: frozenset[str] = DEFAULT_PROTECTED_ENVIRONMENTS
    float_environments: frozenset[str] = DEFAULT_FLOAT_ENVIRONMENTS


class PylatexencVisitor:
    """Visite l'AST pylatexenc et produit un arbre Node de latex-correct."""

    def __init__(self, config: VisitorConfig | None = None) -> None:
        self.config = config or VisitorConfig()
        self._id_counter = 0

    # ------------------------------------------------------------------
    # API publique
    # ------------------------------------------------------------------

    def parse(self, source: str) -> Node:
        """Parse un texte LaTeX et retourne le Node racine (DOCUMENT).

        Utilise tolerant_parsing=True : pylatexenc tente de continuer malgre les
        bizarreries (typiquement : $ dans un lstlisting, accolades depareillees,
        environnements rares). On accepte des AST imparfaits plutot que de
        bloquer toute correction sur des fichiers du monde reel.
        """
        try:
            walker = LatexWalker(source, tolerant_parsing=True)
            nodelist, _, _ = walker.get_latex_nodes()
        except LatexWalkerError as exc:
            raise ParsingError(f"pylatexenc a echoue : {exc}") from exc

        root = self._make_node(
            NodeType.DOCUMENT,
            start=0,
            end=len(source),
            raw=source,
            correctable=False,
        )
        root.children.extend(self._visit_nodes(nodelist))
        return root

    def parse_file(self, path: Path) -> Node:
        """Parse un fichier .tex (UTF-8 suppose)."""
        text = path.read_text(encoding="utf-8")
        return self.parse(text)

    # ------------------------------------------------------------------
    # Fabrication des nodes
    # ------------------------------------------------------------------

    def _make_node(
        self,
        type_: NodeType,
        start: int,
        end: int,
        raw: str,
        correctable: bool,
    ) -> Node:
        self._id_counter += 1
        return Node(
            id=f"n{self._id_counter}",
            type=type_,
            start=start,
            end=end,
            raw=raw,
            correctable=correctable,
        )

    # ------------------------------------------------------------------
    # Dispatch principal
    # ------------------------------------------------------------------

    def _visit_nodes(self, nodelist: list[Any]) -> list[Node]:
        result: list[Node] = []
        for n in nodelist:
            if n is None:
                continue
            if isinstance(n, LatexCharsNode):
                result.append(self._visit_chars(n))
            elif isinstance(n, LatexMacroNode):
                result.append(self._visit_macro(n))
            elif isinstance(n, LatexEnvironmentNode):
                result.append(self._visit_environment(n))
            elif isinstance(n, LatexMathNode):
                result.append(self._visit_math(n))
            elif isinstance(n, LatexCommentNode):
                result.append(self._visit_comment(n))
            elif isinstance(n, LatexGroupNode):
                # un groupe {...} - on traite ses enfants comme s'ils etaient au meme niveau
                result.extend(self._visit_nodes(n.nodelist))
            elif isinstance(n, LatexSpecialsNode):
                result.append(self._visit_specials(n))
            else:
                # Type inconnu - on protege par securite
                result.append(
                    self._make_node(
                        NodeType.UNKNOWN,
                        start=n.pos,
                        end=n.pos + n.len,
                        raw=n.latex_verbatim(),
                        correctable=False,
                    )
                )
        return result

    # ------------------------------------------------------------------
    # Visiteurs specialises
    # ------------------------------------------------------------------

    def _visit_chars(self, n: LatexCharsNode) -> Node:
        return self._make_node(
            NodeType.TEXT_LEAF,
            start=n.pos,
            end=n.pos + n.len,
            raw=n.chars,
            correctable=True,
        )

    def _visit_macro(self, n: LatexMacroNode) -> Node:
        macroname = n.macroname
        raw = n.latex_verbatim()
        start = n.pos
        end = n.pos + n.len

        if macroname in self.config.protected_commands:
            return self._make_node(
                NodeType.COMMAND,
                start=start,
                end=end,
                raw=raw,
                correctable=False,
            )

        if macroname in self.config.text_commands:
            node = self._make_node(
                NodeType.COMMAND,
                start=start,
                end=end,
                raw=raw,
                correctable=False,
            )
            # Descend dans les arguments groupes pour extraire les enfants corrigeables.
            nodeargd = getattr(n, "nodeargd", None)
            argnlist = getattr(nodeargd, "argnlist", None) if nodeargd else None
            if argnlist:
                for arg in argnlist:
                    if arg is None:
                        continue
                    if isinstance(arg, LatexGroupNode):
                        node.children.extend(self._visit_nodes(arg.nodelist))
            return node

        # Commande inconnue : protegee par defaut.
        return self._make_node(
            NodeType.COMMAND,
            start=start,
            end=end,
            raw=raw,
            correctable=False,
        )

    def _visit_environment(self, n: LatexEnvironmentNode) -> Node:
        envname = n.environmentname
        raw = n.latex_verbatim()
        start = n.pos
        end = n.pos + n.len

        if envname in self.config.protected_environments:
            return self._make_node(
                NodeType.PROTECTED,
                start=start,
                end=end,
                raw=raw,
                correctable=False,
            )

        node = self._make_node(
            NodeType.ENVIRONMENT,
            start=start,
            end=end,
            raw=raw,
            correctable=False,
        )
        # Pour figure/table (float) et autres environnements non protegees,
        # on descend dans le contenu pour decouvrir d'eventuels \caption{}.
        node.children.extend(self._visit_nodes(n.nodelist))
        return node

    def _visit_math(self, n: LatexMathNode) -> Node:
        type_ = NodeType.MATH_DISPLAY if n.displaytype == "display" else NodeType.MATH_INLINE
        return self._make_node(
            type_,
            start=n.pos,
            end=n.pos + n.len,
            raw=n.latex_verbatim(),
            correctable=False,
        )

    def _visit_comment(self, n: LatexCommentNode) -> Node:
        return self._make_node(
            NodeType.COMMENT,
            start=n.pos,
            end=n.pos + n.len,
            raw=n.latex_verbatim(),
            correctable=False,
        )

    def _visit_specials(self, n: LatexSpecialsNode) -> Node:
        return self._make_node(
            NodeType.PROTECTED,
            start=n.pos,
            end=n.pos + n.len,
            raw=n.latex_verbatim(),
            correctable=False,
        )


# ---------------------------------------------------------------------------
# Helpers publics
# ---------------------------------------------------------------------------


def collect_correctable_leaves(root: Node) -> list[Node]:
    """Parcourt l'arbre et retourne tous les Nodes correctable=True.

    Utilise par CorrectionSession pour iterer sur les paragraphes a corriger.
    """
    result: list[Node] = []
    _collect(root, result)
    return result


def _collect(node: Node, acc: list[Node]) -> None:
    if node.correctable:
        acc.append(node)
    for child in node.children:
        _collect(child, acc)
