"""Providers de correction (LanguageTool, TeXtidote, macOS, LLM)."""

from latex_correct.providers.base import CorrectionProvider, Suggestion

__all__ = ["CorrectionProvider", "Suggestion"]
