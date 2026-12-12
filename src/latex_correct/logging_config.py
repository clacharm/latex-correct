"""Configuration du logger pour latex-correct."""

from __future__ import annotations

import logging

from rich.logging import RichHandler


def setup_logging(verbose: bool = False) -> logging.Logger:
    """Configure le logger racine du paquet avec un handler Rich.

    Args:
        verbose: si True, niveau DEBUG, sinon INFO.

    Returns:
        Le logger nommé "latex_correct".
    """
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(rich_tracebacks=True)],
    )
    return logging.getLogger("latex_correct")
