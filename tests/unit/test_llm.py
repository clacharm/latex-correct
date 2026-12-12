"""Tests unitaires du provider LLM local (avec mocks, sans Ollama réel)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import pytest

from latex_correct.errors import LatexCorrectError, ProviderError
from latex_correct.providers.llm import (
    LLMMode,
    LLMProvider,
    OllamaClient,
    _load_system_prompt,
    _passes_guardrails,
    _strip_tokens,
)

# ----------------------------------------------------------------------
# OllamaClient
# ----------------------------------------------------------------------


@pytest.mark.unit
def test_ollama_chat_returns_content() -> None:
    """Une réponse JSON valide retourne le contenu trimmé."""
    client = OllamaClient(model="qwen2.5:7b")
    fake_response = MagicMock()
    fake_response.raise_for_status = MagicMock()
    fake_response.json.return_value = {"message": {"content": "  Texte corrigé.  "}}

    fake_http = MagicMock()
    fake_http.post.return_value = fake_response

    with patch.object(client, "_ensure_client", return_value=fake_http):
        result = client.chat("system", "user")
    assert result == "Texte corrigé."
    fake_http.post.assert_called_once()


@pytest.mark.unit
def test_ollama_chat_http_error_raises_provider_error() -> None:
    """Une erreur httpx remonte en ProviderError."""
    client = OllamaClient()
    fake_http = MagicMock()
    fake_http.post.side_effect = httpx.ConnectError("connexion refusée")

    with (
        patch.object(client, "_ensure_client", return_value=fake_http),
        pytest.raises(ProviderError, match="appel échoué"),
    ):
        client.chat("s", "u")


@pytest.mark.unit
def test_ollama_chat_timeout_raises_provider_error() -> None:
    """Un timeout httpx remonte en ProviderError."""
    client = OllamaClient()
    fake_http = MagicMock()
    fake_http.post.side_effect = httpx.ReadTimeout("timeout")

    with (
        patch.object(client, "_ensure_client", return_value=fake_http),
        pytest.raises(ProviderError, match="appel échoué"),
    ):
        client.chat("s", "u")


@pytest.mark.unit
def test_ollama_chat_empty_content_raises() -> None:
    """Une réponse vide remonte en ProviderError."""
    client = OllamaClient()
    fake_response = MagicMock()
    fake_response.raise_for_status = MagicMock()
    fake_response.json.return_value = {"message": {"content": ""}}
    fake_http = MagicMock()
    fake_http.post.return_value = fake_response
    with patch.object(client, "_ensure_client", return_value=fake_http), pytest.raises(ProviderError, match="vide"):
        client.chat("s", "u")


@pytest.mark.unit
def test_ollama_close_idempotent() -> None:
    """close() est idempotent."""
    client = OllamaClient()
    client.close()  # rien à fermer
    fake = MagicMock()
    client._client = fake
    client.close()
    fake.close.assert_called_once()
    assert client._client is None


# ----------------------------------------------------------------------
# LLMProvider.check
# ----------------------------------------------------------------------


@pytest.mark.unit
def test_check_empty_text_returns_empty() -> None:
    provider = LLMProvider()
    assert provider.check("", "fr") == []
    assert provider.check("   \n\t", "fr") == []


@pytest.mark.unit
def test_check_unchanged_response_returns_empty() -> None:
    """Si le LLM renvoie le même texte, pas de suggestion."""
    provider = LLMProvider()
    fake_client = MagicMock()
    fake_client.chat.return_value = "Voici un texte."
    with (
        patch.object(provider, "_ensure_client", return_value=fake_client),
        patch.object(provider, "_ensure_system_prompt", return_value="prompt"),
    ):
        result = provider.check("Voici un texte.", "fr")
    assert result == []


@pytest.mark.unit
def test_check_valid_correction_emits_suggestion() -> None:
    """Une correction valide donne une suggestion couvrant tout le paragraphe."""
    provider = LLMProvider(mode="orthographe")
    fake_client = MagicMock()
    text = "Voici un texte avec une erurr."
    fake_client.chat.return_value = "Voici un texte avec une erreur."

    with (
        patch.object(provider, "_ensure_client", return_value=fake_client),
        patch.object(provider, "_ensure_system_prompt", return_value="prompt"),
    ):
        result = provider.check(text, "fr")

    assert len(result) == 1
    sug = result[0]
    assert sug.start == 0
    assert sug.end == len(text)
    assert sug.original == text
    assert sug.replacements == ["Voici un texte avec une erreur."]
    assert sug.provider == "local-llm"
    assert "orthographe" in sug.message


@pytest.mark.unit
def test_check_tokens_violation_rejected() -> None:
    """Une réponse qui perd un token est rejetée."""
    provider = LLMProvider(mode="orthographe")
    fake_client = MagicMock()
    text = "Voici __LATEX_TOKEN_0__ un texte avec erurr."
    # Le LLM a supprimé le token
    fake_client.chat.return_value = "Voici un texte avec erreur."

    with (
        patch.object(provider, "_ensure_client", return_value=fake_client),
        patch.object(provider, "_ensure_system_prompt", return_value="prompt"),
    ):
        result = provider.check(text, "fr")
    assert result == []


@pytest.mark.unit
def test_check_levenshtein_violation_rejected() -> None:
    """Une réponse trop différente (Levenshtein) est rejetée en mode orthographe."""
    provider = LLMProvider(mode="orthographe")
    fake_client = MagicMock()
    text = "abc def ghi"
    # Texte totalement différent : ratio Levenshtein ≈ 1.0 > 0.25
    fake_client.chat.return_value = "xyz uvw rst"
    with (
        patch.object(provider, "_ensure_client", return_value=fake_client),
        patch.object(provider, "_ensure_system_prompt", return_value="prompt"),
    ):
        result = provider.check(text, "fr")
    assert result == []


@pytest.mark.unit
def test_check_length_ratio_violation_rejected() -> None:
    """Une réponse trop courte est rejetée."""
    provider = LLMProvider(mode="orthographe")
    fake_client = MagicMock()
    text = "Voici un long texte avec une faute corrigeable ici."
    fake_client.chat.return_value = "ok"  # ratio bien < 0.85
    with (
        patch.object(provider, "_ensure_client", return_value=fake_client),
        patch.object(provider, "_ensure_system_prompt", return_value="prompt"),
    ):
        result = provider.check(text, "fr")
    assert result == []


@pytest.mark.unit
def test_check_provider_error_returns_empty() -> None:
    """En cas d'erreur Ollama, retourne [] (warning loggé)."""
    provider = LLMProvider()
    fake_client = MagicMock()
    fake_client.chat.side_effect = ProviderError("Ollama : KO")
    with (
        patch.object(provider, "_ensure_client", return_value=fake_client),
        patch.object(provider, "_ensure_system_prompt", return_value="prompt"),
    ):
        result = provider.check("Texte.", "fr")
    assert result == []


@pytest.mark.unit
def test_check_unsupported_backend_returns_empty() -> None:
    """Backend non implémenté → [] (warning loggé)."""
    provider = LLMProvider(backend="llama-cpp")
    result = provider.check("Texte.", "fr")
    assert result == []


@pytest.mark.unit
def test_close_idempotent() -> None:
    provider = LLMProvider()
    provider.close()
    provider._client = MagicMock()
    provider.close()
    assert provider._client is None


# ----------------------------------------------------------------------
# _passes_guardrails
# ----------------------------------------------------------------------


@pytest.mark.unit
def test_guardrails_tokens_missing_fails() -> None:
    assert (
        _passes_guardrails(
            "Voici __LATEX_TOKEN_0__ texte.",
            "Voici texte.",
            LLMMode.ORTHOGRAPHE,
        )
        is False
    )


@pytest.mark.unit
def test_guardrails_tokens_reordered_fails() -> None:
    assert (
        _passes_guardrails(
            "__LATEX_TOKEN_0__ __LATEX_TOKEN_1__",
            "__LATEX_TOKEN_1__ __LATEX_TOKEN_0__",
            LLMMode.ORTHOGRAPHE,
        )
        is False
    )


@pytest.mark.unit
def test_guardrails_levenshtein_too_high_fails() -> None:
    # En reformulation, pas de seuil → True quand même sur la dimension Levenshtein
    # Ici on teste en orthographe avec un grand écart
    assert _passes_guardrails("abc def ghi", "xxx yyy zzz", LLMMode.ORTHOGRAPHE) is False


@pytest.mark.unit
def test_guardrails_length_ratio_too_low_fails() -> None:
    text = "a" * 100
    assert _passes_guardrails(text, "ab", LLMMode.ORTHOGRAPHE) is False


@pytest.mark.unit
def test_guardrails_length_ratio_too_high_fails() -> None:
    text = "a" * 10
    assert _passes_guardrails(text, "a" * 100, LLMMode.ORTHOGRAPHE) is False


@pytest.mark.unit
def test_guardrails_pass_when_close_enough() -> None:
    """Une correction proche passe."""
    assert (
        _passes_guardrails(
            "Voici un texte avec une erurr ici.",
            "Voici un texte avec une erreur ici.",
            LLMMode.ORTHOGRAPHE,
        )
        is True
    )


@pytest.mark.unit
def test_guardrails_reformulation_skips_levenshtein() -> None:
    """En reformulation, le seuil Levenshtein n'est pas appliqué."""
    # Ratio longueur reste dans [0.30, 3.00]
    assert (
        _passes_guardrails(
            "Le chat dort sur le tapis.",
            "Sur la moquette, le félin se repose.",
            LLMMode.REFORMULATION,
        )
        is True
    )


@pytest.mark.unit
def test_guardrails_modes_have_distinct_thresholds() -> None:
    """Les trois modes existent et leurs seuils diffèrent."""
    from latex_correct.providers.llm import _THRESHOLDS

    assert LLMMode.ORTHOGRAPHE in _THRESHOLDS
    assert LLMMode.STYLE_LEGER in _THRESHOLDS
    assert LLMMode.REFORMULATION in _THRESHOLDS
    assert _THRESHOLDS[LLMMode.ORTHOGRAPHE].max_levenshtein_ratio is not None
    assert _THRESHOLDS[LLMMode.REFORMULATION].max_levenshtein_ratio is None
    assert _THRESHOLDS[LLMMode.STYLE_LEGER].max_length_ratio > _THRESHOLDS[LLMMode.ORTHOGRAPHE].max_length_ratio


# ----------------------------------------------------------------------
# _strip_tokens
# ----------------------------------------------------------------------


@pytest.mark.unit
def test_strip_tokens_removes_all() -> None:
    assert _strip_tokens("abc __LATEX_TOKEN_0__ def __LATEX_TOKEN_42__ ghi") == "abc  def  ghi"


@pytest.mark.unit
def test_strip_tokens_noop_without_tokens() -> None:
    assert _strip_tokens("abc def ghi") == "abc def ghi"


# ----------------------------------------------------------------------
# _load_system_prompt
# ----------------------------------------------------------------------


@pytest.mark.unit
def test_load_system_prompt_orthographe() -> None:
    """Le prompt orthographe est chargeable et non vide."""
    text = _load_system_prompt(LLMMode.ORTHOGRAPHE)
    assert text  # non vide
    assert "__LATEX_TOKEN_" in text  # consigne stable


@pytest.mark.unit
def test_load_system_prompt_style_leger() -> None:
    text = _load_system_prompt(LLMMode.STYLE_LEGER)
    assert text
    assert "__LATEX_TOKEN_" in text


@pytest.mark.unit
def test_load_system_prompt_reformulation() -> None:
    """C2 : la reformulation a son prompt dédié (plus de fallback orthographe)."""
    text = _load_system_prompt(LLMMode.REFORMULATION)
    assert text
    assert "__LATEX_TOKEN_" in text  # consigne stable de protection des tokens
    assert "reformul" in text.lower()  # prompt réellement orienté reformulation
    # distinct du prompt orthographe (sinon le fallback n'a pas été corrigé)
    assert text != _load_system_prompt(LLMMode.ORTHOGRAPHE)


@pytest.mark.unit
def test_load_system_prompt_missing_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Si le fichier prompt n'existe pas, lève LatexCorrectError."""
    from pathlib import Path as _P

    # On patch is_file() pour simuler l'absence du fichier
    real_is_file = _P.is_file

    def fake_is_file(self: _P) -> bool:
        if self.name == "system_orthographe.md":
            return False
        return real_is_file(self)

    monkeypatch.setattr(_P, "is_file", fake_is_file)
    with pytest.raises(LatexCorrectError, match="introuvable"):
        _load_system_prompt(LLMMode.ORTHOGRAPHE)


@pytest.mark.unit
def test_chat_streaming_collects_chunks_and_calls_callback() -> None:
    """M7 : en streaming, chaque fragment passe par on_chunk et le texte complet est retourne."""
    import json as _json
    from contextlib import contextmanager
    from unittest.mock import MagicMock

    from latex_correct.providers.llm import OllamaClient

    lines = [
        _json.dumps({"message": {"content": "Bon"}, "done": False}),
        "",
        _json.dumps({"message": {"content": "jour."}, "done": True}),
    ]
    fake_response = MagicMock()
    fake_response.iter_lines.return_value = iter(lines)
    fake_response.raise_for_status.return_value = None

    @contextmanager
    def fake_stream(method, url, json=None):  # noqa: ANN001, ANN202, ARG001
        yield fake_response

    client = OllamaClient()
    client._client = MagicMock()
    client._client.stream = fake_stream

    chunks: list[str] = []
    result = client.chat("sys", "user", on_chunk=chunks.append)
    assert result == "Bonjour."
    assert chunks == ["Bon", "jour."]


@pytest.mark.unit
def test_provider_check_passes_on_chunk_to_chat() -> None:
    """M7 : le callback pose sur le provider est transmis au client."""
    from unittest.mock import MagicMock, patch

    from latex_correct.providers.llm import LLMProvider

    provider = LLMProvider()
    cb = lambda s: None  # noqa: E731
    provider.on_chunk = cb
    fake_client = MagicMock()
    fake_client.chat.return_value = "texte corrige different"
    with (
        patch.object(provider, "_ensure_client", return_value=fake_client),
        patch.object(provider, "_ensure_system_prompt", return_value="sys"),
    ):
        provider.check("texte original a corriger", "fr")
    assert fake_client.chat.call_args.kwargs.get("on_chunk") is cb


@pytest.mark.unit
def test_active_providers_public_accessor() -> None:
    """M7 : la session expose ses instances de providers en lecture."""
    from pathlib import Path as _P
    from tempfile import TemporaryDirectory

    from latex_correct import CorrectionSession, Project

    with TemporaryDirectory() as tmp:
        f = _P(tmp) / "doc.tex"
        f.write_text("Texte.", encoding="utf-8")
        session = CorrectionSession(project=Project.from_path(f), providers=["local-llm"])
        provs = session.active_providers
        assert len(provs) == 1
        assert provs[0].name == "local-llm"
