"""Types de nœuds de l'AST simplifié."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class NodeType(StrEnum):
    """Types de nœuds reconnus par l'AST latex-correct."""

    DOCUMENT = "DOCUMENT"
    COMMAND = "COMMAND"
    ENVIRONMENT = "ENVIRONMENT"
    MATH_INLINE = "MATH_INLINE"
    MATH_DISPLAY = "MATH_DISPLAY"
    COMMENT = "COMMENT"
    TEXT_BLOCK = "TEXT_BLOCK"
    TEXT_LEAF = "TEXT_LEAF"
    PROTECTED = "PROTECTED"
    UNKNOWN = "UNKNOWN"


@dataclass
class Node:
    """Nœud de l'AST latex-correct."""

    id: str
    type: NodeType
    start: int
    end: int
    raw: str
    children: list[Node] = field(default_factory=list)
    correctable: bool = False
