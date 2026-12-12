"""Garde-fou de l'API publique figée en v1.0 (SemVer).

Si ce test casse, c'est qu'un nom public a été retiré ou renommé : cela
impose une version majeure. Ajouter un nom est permis (compléter la liste).
"""

from __future__ import annotations

import importlib
import inspect

import pytest

import latex_correct

PUBLIC_API_V1 = frozenset(
    {
        "AuditResult",
        "AuditWarning",
        "CompilationError",
        "CorrectionMode",
        "CorrectionProvider",
        "CorrectionSession",
        "DecisionLog",
        "EncodingError",
        "GitDirtyError",
        "IgnoredDecision",
        "InteractiveOptions",
        "InteractiveStats",
        "LLMMode",
        "LLMProvider",
        "LanguageToolProvider",
        "LatexCorrectConfig",
        "LatexCorrectError",
        "Node",
        "NodeType",
        "Paragraph",
        "ParsingError",
        "Project",
        "PromptResult",
        "ProviderError",
        "PylatexencVisitor",
        "Suggestion",
        "SuggestionWithContext",
        "TextidoteNotAvailable",
        "TokenMap",
        "TokenValidationError",
        "VisitorConfig",
        "collect_paragraphs",
        "extract_token_indices",
        "find_config",
        "find_repo_root",
        "git_available",
        "is_clean",
        "load_config",
        "prompt_user",
        "protect_latex_fragments",
        "require_clean",
        "restore_latex_fragments",
        "run_interactive_fix_loop",
        "run_textidote_audit",
        "validate_tokens",
    }
)

# Modules publics : chemin -> noms garantis à cet emplacement.
PUBLIC_MODULES = {
    "latex_correct.api": ["CorrectionMode", "CorrectionSession", "Project", "Suggestion", "SuggestionWithContext"],
    "latex_correct.ast": ["Node", "NodeType"],
    "latex_correct.ast.visitor": ["PylatexencVisitor", "VisitorConfig"],
    "latex_correct.audit": ["AuditResult", "AuditWarning", "TextidoteNotAvailable", "run_textidote_audit"],
    "latex_correct.config": ["LatexCorrectConfig", "find_config", "load_config"],
    "latex_correct.decisions": ["DecisionLog", "IgnoredDecision"],
    "latex_correct.errors": ["LatexCorrectError", "GitDirtyError", "TokenValidationError"],
    "latex_correct.git": ["find_repo_root", "git_available", "is_clean", "require_clean"],
    "latex_correct.interactive": ["InteractiveOptions", "InteractiveStats", "run_interactive_fix_loop"],
    "latex_correct.providers": ["CorrectionProvider", "Suggestion"],
    "latex_correct.providers.languagetool": ["LanguageToolProvider"],
    "latex_correct.providers.llm": ["LLMMode", "LLMProvider"],
}


@pytest.mark.unit
def test_all_matches_frozen_surface() -> None:
    """Aucun nom de la v1.0 ne disparaît ; les ajouts sont listés ici."""
    exported = frozenset(latex_correct.__all__)
    missing = PUBLIC_API_V1 - exported
    assert not missing, f"API v1 retirée de __all__ : {sorted(missing)}"
    unlisted = exported - PUBLIC_API_V1
    assert not unlisted, f"Nouveaux noms publics à ajouter à PUBLIC_API_V1 : {sorted(unlisted)}"


@pytest.mark.unit
def test_all_names_importable_and_public() -> None:
    for name in latex_correct.__all__:
        obj = getattr(latex_correct, name)
        assert obj is not None
        assert not name.startswith("_")
        if inspect.isclass(obj) or inspect.isfunction(obj):
            assert (obj.__doc__ or "").strip(), f"{name} sans docstring"


@pytest.mark.unit
@pytest.mark.parametrize(("module", "names"), sorted(PUBLIC_MODULES.items()))
def test_public_modules_expose_names(module: str, names: list[str]) -> None:
    mod = importlib.import_module(module)
    for name in names:
        assert hasattr(mod, name), f"{module}.{name} manquant"
        # Le même objet que celui réexporté à la racine, quand il y est.
        if name in latex_correct.__all__:
            assert getattr(mod, name) is getattr(latex_correct, name)


@pytest.mark.unit
def test_version_is_semver() -> None:
    parts = latex_correct.__version__.split(".")
    assert len(parts) >= 3 and all(p.split("+")[0].split("rc")[0].isdigit() for p in parts[:3])


@pytest.mark.unit
def test_correction_session_signature_frozen() -> None:
    """Les paramètres nommés du constructeur font partie du contrat v1."""
    params = inspect.signature(latex_correct.CorrectionSession).parameters
    expected = {
        "project",
        "providers",
        "mode",
        "interactive",
        "language",
        "allowlist",
        "picky",
        "llm_model",
        "llm_base_url",
    }
    assert expected <= set(params)
    methods = {"iter_suggestions", "accept", "reject", "apply", "compile", "close"}
    methods |= {"active_providers", "dead_providers"}
    assert methods <= set(dir(latex_correct.CorrectionSession))


@pytest.mark.unit
def test_correction_mode_values_frozen() -> None:
    assert {m.value for m in latex_correct.CorrectionMode} == {"orthographe", "style-leger", "reformulation"}
