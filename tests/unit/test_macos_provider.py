"""Tests unitaires du provider macOS (avec mocks pyobjc)."""

from __future__ import annotations

import sys
from unittest.mock import MagicMock, patch

import pytest

from latex_correct.providers.macos import MacosProvider, _token_overlaps


def _fake_range(location: int, length: int) -> MagicMock:
    """Simule un NSRange (struct avec .location et .length)."""
    r = MagicMock()
    r.location = location
    r.length = length
    return r


@pytest.mark.unit
def test_language_code_mapping() -> None:
    provider = MacosProvider(language="fr")
    assert provider._macos_language_code() == "fr_FR"
    provider = MacosProvider(language="en")
    assert provider._macos_language_code() == "en_US"


@pytest.mark.unit
def test_language_code_passthrough() -> None:
    provider = MacosProvider(language="it_IT")
    assert provider._macos_language_code() == "it_IT"


@pytest.mark.unit
def test_check_no_errors() -> None:
    """Un texte sans faute retourne aucune suggestion."""
    provider = MacosProvider()
    fake_checker = MagicMock()
    fake_checker.checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_.return_value = (
        _fake_range(0, 0),  # length 0 = pas de faute
        0,
    )
    with patch.object(provider, "_ensure_checker", return_value=fake_checker):
        result = provider.check("Texte sans faute.", "fr")
    assert result == []


@pytest.mark.unit
def test_check_returns_one_suggestion() -> None:
    """Un mot mal orthographié + guesses → 1 Suggestion."""
    provider = MacosProvider()
    fake_checker = MagicMock()
    # 1er appel : trouve "erurr" en position 10..15
    # 2e appel : plus rien
    fake_checker.checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_.side_effect = [
        (_fake_range(10, 5), 1),
        (_fake_range(0, 0), 0),
    ]
    fake_checker.guessesForWordRange_inString_language_inSpellDocumentWithTag_.return_value = [
        "erreur",
        "errer",
    ]
    with patch.object(provider, "_ensure_checker", return_value=fake_checker):
        result = provider.check("Voici une erurr ici.", "fr")
    assert len(result) == 1
    s = result[0]
    assert s.start == 10
    assert s.end == 15
    assert s.original == "erurr"
    assert s.replacements == ["erreur", "errer"]
    assert s.provider == "macos"


@pytest.mark.unit
def test_check_skips_token_overlap() -> None:
    """Une faute qui tombe sur un token LaTeX est ignorée."""
    provider = MacosProvider()
    fake_checker = MagicMock()
    # Le texte : "Voici __LATEX_TOKEN_0__ ici."
    # La "faute" est sur "TOKEN" → position 13..18 dans le texte
    text = "Voici __LATEX_TOKEN_0__ ici."
    pos = text.find("TOKEN")
    fake_checker.checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_.side_effect = [
        (_fake_range(pos, 5), 1),
        (_fake_range(0, 0), 0),
    ]
    fake_checker.guessesForWordRange_inString_language_inSpellDocumentWithTag_.return_value = ["XOKEN"]
    with patch.object(provider, "_ensure_checker", return_value=fake_checker):
        result = provider.check(text, "fr")
    assert result == []


@pytest.mark.unit
def test_check_skips_allowlist() -> None:
    """Un mot dans l'allowlist est ignoré même si NSSpellChecker le signale."""
    provider = MacosProvider(allowlist=frozenset({"GEII"}))
    fake_checker = MagicMock()
    text = "Le département GEII forme."
    pos = text.find("GEII")
    fake_checker.checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_.side_effect = [
        (_fake_range(pos, 4), 1),
        (_fake_range(0, 0), 0),
    ]
    fake_checker.guessesForWordRange_inString_language_inSpellDocumentWithTag_.return_value = ["GEI"]
    with patch.object(provider, "_ensure_checker", return_value=fake_checker):
        result = provider.check(text, "fr")
    assert result == []


@pytest.mark.unit
def test_check_skips_when_no_guesses() -> None:
    """Pas de guesses → pas de suggestion."""
    provider = MacosProvider()
    fake_checker = MagicMock()
    fake_checker.checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_.side_effect = [
        (_fake_range(0, 5), 1),
        (_fake_range(0, 0), 0),
    ]
    fake_checker.guessesForWordRange_inString_language_inSpellDocumentWithTag_.return_value = None
    with patch.object(provider, "_ensure_checker", return_value=fake_checker):
        result = provider.check("xyzab.", "fr")
    assert result == []


@pytest.mark.unit
def test_ensure_checker_raises_on_non_darwin() -> None:
    """Sur Linux, _ensure_checker doit lever RuntimeError."""
    provider = MacosProvider()
    with patch.object(sys, "platform", "linux"), pytest.raises(RuntimeError, match="macOS"):
        provider._ensure_checker()


@pytest.mark.unit
def test_close_idempotent() -> None:
    provider = MacosProvider()
    provider.close()  # OK sans init
    provider._checker = MagicMock()
    provider.close()
    assert provider._checker is None


@pytest.mark.unit
def test_token_overlaps_helper() -> None:
    text = "abc __LATEX_TOKEN_0__ def"
    # Le token est à la position 4..24
    assert _token_overlaps(text, 5, 10)
    assert _token_overlaps(text, 0, 5)  # chevauche le début
    assert _token_overlaps(text, 20, 30)  # chevauche la fin
    assert not _token_overlaps(text, 0, 3)  # entièrement avant
    assert not _token_overlaps(text, 25, 30)  # entièrement après


@pytest.mark.unit
def test_check_multiple_misspellings() -> None:
    """Plusieurs fautes dans le même texte."""
    provider = MacosProvider()
    fake_checker = MagicMock()
    fake_checker.checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_.side_effect = [
        (_fake_range(5, 5), 1),
        (_fake_range(15, 4), 1),
        (_fake_range(0, 0), 0),
    ]
    fake_checker.guessesForWordRange_inString_language_inSpellDocumentWithTag_.side_effect = [
        ["erreur"],
        ["mois"],
    ]
    with patch.object(provider, "_ensure_checker", return_value=fake_checker):
        result = provider.check("xxxxx erurr xxxx mosi yyyy", "fr")
    assert len(result) == 2
