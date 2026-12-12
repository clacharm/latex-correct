"""Fixtures pytest globales."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def fixtures_dir() -> Path:
    """Chemin vers le répertoire de fixtures LaTeX."""
    return Path(__file__).parent / "fixtures"
