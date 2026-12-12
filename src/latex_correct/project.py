"""Modèle Project : représente un document LaTeX en cours de correction."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

from charset_normalizer import from_bytes

from latex_correct.ast.nodes import Node
from latex_correct.ast.visitor import PylatexencVisitor
from latex_correct.errors import EncodingError


@dataclass
class Project:
    """Un projet de correction = un fichier LaTeX chargé en mémoire."""

    path: Path
    source: str
    root: Node = field(repr=False)
    encoding: str = "utf-8"

    @classmethod
    def from_path(cls, path: str | Path) -> Self:
        """Charge un fichier .tex depuis le disque, parse son AST.

        Détecte l'encodage via charset-normalizer, convertit en UTF-8 interne.
        Lève EncodingError si l'encodage ne peut être déterminé.
        """
        p = Path(path)
        raw = p.read_bytes()
        result = from_bytes(raw).best()
        if result is None:
            raise EncodingError(f"Encodage non détectable pour {p}")
        source = str(result)
        encoding = result.encoding or "utf-8"
        visitor = PylatexencVisitor()
        root = visitor.parse(source)
        return cls(path=p, source=source, root=root, encoding=encoding)
