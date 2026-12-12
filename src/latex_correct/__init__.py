"""latex-correct : correcteur local intelligent pour documents LaTeX.

API publique (stable depuis la v1.0, SemVer) : les noms de ``__all__``
ci-dessous, importables depuis ``latex_correct`` directement. Les
sous-modules ``latex_correct.config``, ``.errors``, ``.git``, ``.decisions``,
``.audit``, ``.interactive``, ``.providers`` et ``.ast`` restent importables
pour ces mêmes noms. ``latex_correct._internal`` n'est pas public et peut
changer sans préavis : ses fonctions utiles sont réexportées ici.

Utilisation typique :

    from latex_correct import Project, CorrectionSession, CorrectionMode

    project = Project.from_path("chapitre.tex")
    session = CorrectionSession(project, providers=["languagetool"])
    for swc in session.iter_suggestions():
        ...
    session.apply(backup=True)
    session.close()

Voir ``docs/api.md`` pour la description de chaque objet.
"""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version

from latex_correct._internal.paragraphs import Paragraph, collect_paragraphs
from latex_correct._internal.tokens import (
    TokenMap,
    extract_token_indices,
    protect_latex_fragments,
    restore_latex_fragments,
    validate_tokens,
)
from latex_correct.api import (
    CorrectionMode,
    CorrectionSession,
    Project,
    Suggestion,
    SuggestionWithContext,
)
from latex_correct.ast.nodes import Node, NodeType
from latex_correct.ast.visitor import PylatexencVisitor, VisitorConfig
from latex_correct.audit import (
    AuditResult,
    AuditWarning,
    TextidoteNotAvailable,
    run_textidote_audit,
)
from latex_correct.config import LatexCorrectConfig, find_config, load_config
from latex_correct.decisions import DecisionLog, IgnoredDecision
from latex_correct.errors import (
    CompilationError,
    EncodingError,
    GitDirtyError,
    LatexCorrectError,
    ParsingError,
    ProviderError,
    TokenValidationError,
)
from latex_correct.git import find_repo_root, git_available, is_clean, require_clean
from latex_correct.interactive import (
    InteractiveOptions,
    InteractiveStats,
    PromptResult,
    prompt_user,
    run_interactive_fix_loop,
)
from latex_correct.providers.base import CorrectionProvider
from latex_correct.providers.languagetool import LanguageToolProvider
from latex_correct.providers.llm import LLMMode, LLMProvider

__all__ = [
    # Session de correction
    "CorrectionMode",
    "CorrectionSession",
    "Project",
    "Suggestion",
    "SuggestionWithContext",
    # Boucle interactive (CLI)
    "InteractiveOptions",
    "InteractiveStats",
    "PromptResult",
    "prompt_user",
    "run_interactive_fix_loop",
    # Analyse du source : AST, paragraphes, protection par tokens
    "Node",
    "NodeType",
    "Paragraph",
    "PylatexencVisitor",
    "TokenMap",
    "VisitorConfig",
    "collect_paragraphs",
    "extract_token_indices",
    "protect_latex_fragments",
    "restore_latex_fragments",
    "validate_tokens",
    # Providers
    "CorrectionProvider",
    "LLMMode",
    "LLMProvider",
    "LanguageToolProvider",
    # Configuration et décisions persistées
    "DecisionLog",
    "IgnoredDecision",
    "LatexCorrectConfig",
    "find_config",
    "load_config",
    # Audit TeXtidote
    "AuditResult",
    "AuditWarning",
    "TextidoteNotAvailable",
    "run_textidote_audit",
    # Git
    "find_repo_root",
    "git_available",
    "is_clean",
    "require_clean",
    # Erreurs
    "CompilationError",
    "EncodingError",
    "GitDirtyError",
    "LatexCorrectError",
    "ParsingError",
    "ProviderError",
    "TokenValidationError",
]

# Source de vérité unique : la version déclarée dans pyproject.toml, lue via
# les métadonnées du paquet installé. Évite toute dérive d'un __version__ codé en dur.
try:
    __version__ = _pkg_version("latex-correct")
except PackageNotFoundError:  # paquet non installé (exécution depuis les sources brutes)
    __version__ = "0.0.0"
