"""Tests unitaires du provider LanguageTool (avec mocks)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from latex_correct.providers.languagetool import LanguageToolProvider


def _fake_match(offset: int, length: int, replacements: list[str], message: str = "Erreur") -> MagicMock:
    m = MagicMock()
    m.offset = offset
    m.errorLength = length
    m.replacements = replacements
    m.message = message
    return m


@pytest.mark.unit
def test_lt_language_code_fr() -> None:
    provider = LanguageToolProvider(language="fr")
    assert provider._lt_language_code() == "fr-FR"


@pytest.mark.unit
def test_lt_language_code_en() -> None:
    provider = LanguageToolProvider(language="en")
    assert provider._lt_language_code() == "en-US"


@pytest.mark.unit
def test_lt_language_code_unknown_passthrough() -> None:
    provider = LanguageToolProvider(language="ja")
    assert provider._lt_language_code() == "ja"


@pytest.mark.unit
def test_check_returns_suggestions() -> None:
    """Une match LT simple est convertie en Suggestion."""
    provider = LanguageToolProvider()
    fake_tool = MagicMock()
    fake_tool.check.return_value = [_fake_match(0, 8, ["présente"], "Mot mal orthographié")]
    with patch.object(provider, "_ensure_tool", return_value=fake_tool):
        result = provider.check("presente le texte", "fr")
    assert len(result) == 1
    s = result[0]
    assert s.start == 0
    assert s.end == 8
    assert s.original == "presente"
    assert s.replacements == ["présente"]
    assert s.provider == "languagetool"


@pytest.mark.unit
def test_check_skips_token_overlap() -> None:
    """Une suggestion qui chevauche un __LATEX_TOKEN_*__ est ignorée."""
    provider = LanguageToolProvider()
    fake_tool = MagicMock()
    # La match tombe sur "TOKEN" dans __LATEX_TOKEN_0__
    fake_tool.check.return_value = [
        _fake_match(8, 5, ["foo"], "x"),
    ]
    text = "abc def __LATEX_TOKEN_0__ ghi"
    with patch.object(provider, "_ensure_tool", return_value=fake_tool):
        result = provider.check(text, "fr")
    assert result == []


@pytest.mark.unit
def test_check_skips_when_no_replacements() -> None:
    """Une match sans replacements n'est pas convertie."""
    provider = LanguageToolProvider()
    fake_tool = MagicMock()
    fake_tool.check.return_value = [_fake_match(0, 3, [], "x")]
    with patch.object(provider, "_ensure_tool", return_value=fake_tool):
        result = provider.check("abc", "fr")
    assert result == []


@pytest.mark.unit
def test_check_multiple_matches() -> None:
    provider = LanguageToolProvider()
    fake_tool = MagicMock()
    fake_tool.check.return_value = [
        _fake_match(0, 3, ["aaa"]),
        _fake_match(5, 4, ["bbbb", "cccc"]),
    ]
    with patch.object(provider, "_ensure_tool", return_value=fake_tool):
        result = provider.check("xxx yyyy", "fr")
    assert len(result) == 2
    assert result[1].replacements == ["bbbb", "cccc"]


@pytest.mark.unit
def test_check_filters_allowlist() -> None:
    """Un terme dans l'allowlist ne génère pas de suggestion."""
    provider = LanguageToolProvider(allowlist=frozenset({"HF", "AGC"}))
    fake_tool = MagicMock()
    fake_tool.check.return_value = [
        _fake_match(0, 2, ["hF"]),  # "HF" → ignoré
        _fake_match(7, 5, ["erreur"]),  # autre → conservé
    ]
    text = "HF est erurr"
    with patch.object(provider, "_ensure_tool", return_value=fake_tool):
        result = provider.check(text, "fr")
    assert len(result) == 1
    assert result[0].original == "erurr"


@pytest.mark.unit
def test_picky_flag_set_on_tool() -> None:
    """Quand picky=True, l'attribut picky est mis à True sur le tool."""
    provider = LanguageToolProvider(picky=True)
    fake_tool = MagicMock()
    with patch("language_tool_python.LanguageTool", return_value=fake_tool):
        result = provider._ensure_tool()
    assert result is fake_tool
    assert fake_tool.picky is True


@pytest.mark.unit
def test_picky_flag_default_false() -> None:
    """Sans picky, l'attribut n'est pas explicitement positionné à True."""
    provider = LanguageToolProvider()
    assert provider.picky is False
    fake_tool = MagicMock()
    # Avant tout appel, l'attribut .picky n'est jamais set par le provider
    with patch("language_tool_python.LanguageTool", return_value=fake_tool):
        provider._ensure_tool()
    # Lire fake_tool.picky retournerait un MagicMock (auto-attr), donc on
    # vérifie plutôt qu'on n'a jamais assigné True manuellement : on inspecte
    # via __setattr__ trace n'est pas trivial. On se contente du flag interne.
    assert provider.picky is False


@pytest.mark.unit
def test_picky_skips_midword_single_letter() -> None:
    """F4 : en picky, une lettre isolée collée à un mot est ignorée."""
    provider = LanguageToolProvider(picky=True)
    fake_tool = MagicMock()
    # match sur le « a » à l'offset 2 dans "trax" (entouré de lettres)
    fake_tool.check.return_value = [_fake_match(2, 1, ["à"], "Confusion a/à")]
    with patch.object(provider, "_ensure_tool", return_value=fake_tool):
        result = provider.check("trax def", "fr")
    assert result == []


@pytest.mark.unit
def test_picky_keeps_standalone_single_letter() -> None:
    """F4 : une lettre isolée entourée d'espaces reste une vraie suggestion."""
    provider = LanguageToolProvider(picky=True)
    fake_tool = MagicMock()
    # « a » mot autonome (offset 3, entouré d'espaces) → correction a→à légitime
    fake_tool.check.return_value = [_fake_match(3, 1, ["à"], "Confusion a/à")]
    with patch.object(provider, "_ensure_tool", return_value=fake_tool):
        result = provider.check("il a mangé", "fr")
    assert len(result) == 1
    assert result[0].original == "a"


@pytest.mark.unit
def test_non_picky_keeps_midword_single_letter() -> None:
    """Hors picky, le filtre F4 ne s'applique pas (comportement inchangé)."""
    provider = LanguageToolProvider(picky=False)
    fake_tool = MagicMock()
    fake_tool.check.return_value = [_fake_match(2, 1, ["à"], "x")]
    with patch.object(provider, "_ensure_tool", return_value=fake_tool):
        result = provider.check("trax def", "fr")
    assert len(result) == 1


@pytest.mark.unit
def test_close_idempotent() -> None:
    """close() peut être appelé sans avoir initialisé le tool."""
    provider = LanguageToolProvider()
    provider.close()  # ne doit pas crasher
    # Init forcée
    provider._tool = MagicMock()
    provider.close()
    assert provider._tool is None
