"""Test sanity : vérifie que le paquet s'importe et expose son API publique."""

from __future__ import annotations

import pytest

import latex_correct


@pytest.mark.unit
def test_version_exposed() -> None:
    # Verifie le format X.Y.Z plutot qu'une version exacte (sinon il faut
    # patcher ce test a chaque bump).
    import re

    assert re.match(r"^\d+\.\d+\.\d+$", latex_correct.__version__), latex_correct.__version__


@pytest.mark.unit
def test_public_api() -> None:
    """L'API publique documentée est exportée."""
    assert hasattr(latex_correct, "Project")
    assert hasattr(latex_correct, "CorrectionSession")
    assert hasattr(latex_correct, "CorrectionMode")
    assert hasattr(latex_correct, "Suggestion")


@pytest.mark.unit
def test_correction_modes() -> None:
    """Les deux modes batch sont définis."""
    assert latex_correct.CorrectionMode.ORTHOGRAPHE.value == "orthographe"
    assert latex_correct.CorrectionMode.STYLE_LEGER.value == "style-leger"
