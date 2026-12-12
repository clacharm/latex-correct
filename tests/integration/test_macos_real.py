"""Test d'intégration : NSSpellChecker réel (lourd, marqué slow + darwin only)."""

from __future__ import annotations

import sys

import pytest

from latex_correct.providers.macos import MacosProvider


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "darwin", reason="NSSpellChecker disponible uniquement sur macOS")
def test_macos_real_detection() -> None:
    """Vérifie que NSSpellChecker détecte une faute sur un texte simple."""
    provider = MacosProvider(language="fr")
    try:
        result = provider.check("Voici une erurr.", "fr")
    finally:
        provider.close()
    # On attend AU MOINS une suggestion contenant "erreur" comme proposition
    assert any("erreur" in s.replacements for s in result), f"Aucune suggestion 'erreur' : {result}"
