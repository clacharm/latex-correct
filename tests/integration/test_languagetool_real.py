"""Test d'intégration : LanguageTool réel (lourd, marqué slow)."""

from __future__ import annotations

import shutil

import pytest

from latex_correct.providers.languagetool import LanguageToolProvider


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(shutil.which("java") is None, reason="Java requis pour LanguageTool")
def test_real_languagetool_french() -> None:
    """Vérifie que LanguageTool détecte au moins une faute sur du faux français."""
    provider = LanguageToolProvider(language="fr")
    try:
        result = provider.check("Voici une phrase avec une erurr dedans.", "fr")
    finally:
        provider.close()
    assert any("erreur" in s.replacements for s in result), f"Aucune suggestion 'erreur' trouvée : {result}"
