# API Python publique de latex-correct (v1)

Depuis la **v1.0.0**, l'API décrite ici est stable au sens
[SemVer](https://semver.org/lang/fr/) :

- un nom listé ici n'est ni retiré ni renommé, et les paramètres nommés de
  ses fonctions et constructeurs ne changent pas de sens, avant une version
  **2.0** ;
- des paramètres optionnels, des méthodes et des noms peuvent être **ajoutés**
  dans une version mineure (1.x) ;
- `latex_correct._internal` et tout nom commençant par `_` sont **hors
  contrat** : utiliser les réexports de `latex_correct` ;
- la CLI `latex-correct` (sous-commandes et options documentées dans le
  README) suit la même règle ;
- le fichier `latex-correct.toml` et `.latex-correct/decisions.json` sont des
  formats stables : une version 1.x lit toujours les fichiers écrits par une
  version 1.y antérieure.

Le test `tests/unit/test_public_api.py` verrouille cette surface : toute
suppression fait échouer la CI.

```python
from latex_correct import Project, CorrectionSession, CorrectionMode
```

Tous les objets ci-dessous s'importent depuis `latex_correct`. Le module
d'origine est indiqué pour la lecture du code source ; il est lui aussi
public pour ces noms.

## 1. Session de correction

### `Project` — `latex_correct.project`

Un fichier `.tex` chargé et parsé.

| Membre | Description |
|---|---|
| `Project.from_path(path)` | Lit le fichier (détection d'encodage), parse avec `PylatexencVisitor`. Lève `EncodingError` ou `ParsingError`. |
| `path: Path` | Chemin du fichier. |
| `source: str` | Texte complet du fichier. |
| `root: Node` | Racine de l'AST. |
| `encoding: str` | Encodage détecté (`utf-8` par défaut). |

### `CorrectionMode` — `latex_correct.api`

`StrEnum` : `ORTHOGRAPHE = "orthographe"`, `STYLE_LEGER = "style-leger"`,
`REFORMULATION = "reformulation"`. Les providers non-LLM ignorent le mode ;
`reformulation` n'a de sens qu'avec `local-llm`.

### `CorrectionSession` — `latex_correct.api`

```python
CorrectionSession(
    project: Project,
    providers: list[str],                     # "languagetool", "macos", "local-llm"
    mode: CorrectionMode = CorrectionMode.ORTHOGRAPHE,
    interactive: bool = True,
    language: str = "fr",
    allowlist: frozenset[str] | None = None,  # termes jamais signalés
    picky: bool = False,                      # LanguageTool strict
    llm_model: str | None = None,             # modèle Ollama
    llm_base_url: str | None = None,          # URL du serveur Ollama
)
```

| Membre | Description |
|---|---|
| `iter_suggestions(paragraph_range=None, on_paragraph_analyzed=None)` | Itère les `SuggestionWithContext` paragraphe par paragraphe ; les providers d'un paragraphe tournent en parallèle. `paragraph_range=(début, fin)` (0-based, fin incluse) limite l'analyse ; le callback reçoit `(index, total)` après chaque paragraphe (progression). |
| `accept(swc, replacement_index=0, custom_replacement=None)` | Retient une suggestion : le remplacement n° `replacement_index`, ou `custom_replacement` saisi à la main (ses tokens sont vérifiés à `apply`, `TokenValidationError` sinon). |
| `reject(swc)` | Écarte une suggestion. |
| `apply(backup=False) -> int` | Réécrit le fichier avec les suggestions acceptées (écriture atomique, `.bak` optionnel). Retourne le nombre de corrections appliquées. |
| `compile() -> int` | Lance la commande `[latex] compile` de la configuration. |
| `close()` | Libère les providers (serveur LanguageTool, client HTTP). |
| `active_providers` | Instances des providers (lecture) : permet par exemple de poser `LLMProvider.on_chunk`. |
| `dead_providers` | Noms des providers désactivés après une exception en cours de session. |

### `Suggestion` — `latex_correct.providers.base`

Dataclass gelée : `start`, `end` (offsets dans le **texte protégé** du
paragraphe), `original`, `replacements: list[str]`, `message`, `provider`,
`confidence: float | None`.

### `SuggestionWithContext` — `latex_correct.api`

Dataclass gelée : `paragraph: Paragraph`, `suggestion: Suggestion`. C'est
l'unité manipulée par `iter_suggestions`, `accept` et `reject`.

## 2. Boucle interactive (terminal)

`latex_correct.interactive` : `run_interactive_fix_loop(session, console=None,
options=None) -> InteractiveStats`, `InteractiveOptions` (`persist_decisions`,
`project_root_for_decisions`, `show_panel`, `collect_decisions`),
`InteractiveStats` (compteurs `accepted`, `rejected`, `ignored`,
`auto_skipped`, `by_provider`, `by_message_type`, listes `accepted_swcs`,
`rejected_swcs`), `prompt_user(console, n_replacements) -> PromptResult`,
`PromptResult` (`kind`, `index`, `edited_text`).

## 3. Analyse du source

### AST — `latex_correct.ast`

- `PylatexencVisitor(config: VisitorConfig | None = None)` :
  `parse(source) -> Node`, `parse_file(path) -> Node`.
- `VisitorConfig` : ensembles `text_commands`, `protected_commands`,
  `protected_environments`, `float_environments` (valeurs par défaut sûres :
  maths, `verbatim`, `lstlisting`, `tikzpicture`, `tabular`…).
- `Node` : `id`, `type: NodeType`, `start`, `end`, `raw`, `children`,
  `correctable`.

### Paragraphes — `latex_correct._internal.paragraphs` (réexporté)

- `collect_paragraphs(root: Node, source: str) -> list[Paragraph]` : regroupe
  les feuilles de texte naturel en paragraphes, chacun avec son texte protégé.
- `Paragraph` : `start`, `end` (offsets dans le source), `source_slice`,
  `protected_text`, `token_map: TokenMap`, `leaves`.

### Protection par tokens — `latex_correct._internal.tokens` (réexporté)

Les fragments LaTeX inline (`$…$`, `\ref{}`, `~`…) sont remplacés par des
jetons `__LATEX_TOKEN_N__` avant l'envoi au correcteur.

- `protect_latex_fragments(text) -> (protected, TokenMap)`
- `restore_latex_fragments(protected, token_map) -> str`
- `validate_tokens(protected, token_map)` : lève `TokenValidationError` si un
  jeton manque, est dupliqué ou désordonné.
- `extract_token_indices(text) -> list[int]`
- `TokenMap` : `fragments: dict[int, str]`, propriété `indices`.

## 4. Providers — `latex_correct.providers`

- `CorrectionProvider` (Protocol) : `name: str`,
  `check(text, language) -> list[Suggestion]`, `close()`.
- `LanguageToolProvider(language="fr", allowlist=None, picky=False)` : serveur
  LanguageTool local (Java), démarré au premier `check`.
- `LLMProvider(language="fr", allowlist=None, mode="orthographe",
  backend="ollama", model="qwen2.5:7b", base_url="http://localhost:11434",
  timeout=120.0)` : LLM local via Ollama ; `on_chunk: Callable[[str], None] |
  None` pour le streaming ; garde-fous Levenshtein et tokens, 0 ou 1
  suggestion couvrant le paragraphe.
- `LLMMode` : `StrEnum` des modes LLM (`orthographe`, `style-leger`,
  `reformulation`).

Le provider `macos` (`latex_correct.providers.macos.MacosProvider`) n'est
disponible qu'avec l'extra `[macos]` ; il s'instancie par son nom via
`CorrectionSession`.

## 5. Configuration et décisions

### `latex_correct.config`

- `find_config(start: Path) -> Path | None` : cherche `latex-correct.toml`
  dans le dossier du fichier puis ses parents.
- `load_config(path=None) -> LatexCorrectConfig` : valeurs par défaut si
  `None`.
- `LatexCorrectConfig` (Pydantic) : sections `language.default`,
  `encoding`, `providers.default`, `terms.allow` / `terms.allow_files`,
  `llm.backend|model|mode`, `latex.compile` ;
  `resolve_allowlist(base_dir) -> set[str]` fusionne `allow` et le contenu
  des `allow_files`.

### `latex_correct.decisions`

- `DecisionLog.load(project_root)` / `save(project_root)` : fichier
  `.latex-correct/decisions.json`.
- `record_ignored(paragraph_source, original, suggestion, provider)`,
  `is_ignored(...)`, listes `ignored: list[IgnoredDecision]` et
  `accepted_terms: list[str]`.
- `IgnoredDecision` : `text_hash`, `original`, `suggestion`, `provider`,
  `decided_at`.

## 6. Audit TeXtidote — `latex_correct.audit`

- `run_textidote_audit(path, language="fr", binary="textidote",
  timeout=180.0) -> AuditResult` ; lève `TextidoteNotAvailable` si l'outil
  ou un JDK compatible manque.
- `AuditResult` : `warnings: list[AuditWarning]`, `n_warnings`.
- `AuditWarning` : `line`, `column`, `end_line`, `end_column`, `message`,
  `suggestions`.

## 7. Git — `latex_correct.git`

`git_available()`, `find_repo_root(path) -> Path | None`,
`is_clean(repo_root) -> bool`, `require_clean(file, allow_dirty)` (lève
`GitDirtyError`).

## 8. Erreurs — `latex_correct.errors`

`LatexCorrectError` (base) et ses sous-classes `EncodingError`,
`ParsingError`, `ProviderError`, `TokenValidationError`, `GitDirtyError`,
`CompilationError`.

## 9. Version

`latex_correct.__version__` : lue dans les métadonnées du paquet installé
(`"0.0.0"` hors installation).

## Exemple complet

```python
from pathlib import Path

from latex_correct import (
    CorrectionMode,
    CorrectionSession,
    DecisionLog,
    Project,
    find_config,
    load_config,
)

target = Path("chapitres/ch01.tex")
cfg_path = find_config(target)
cfg = load_config(cfg_path)
base_dir = cfg_path.parent if cfg_path else target.parent
decisions = DecisionLog.load(base_dir)

project = Project.from_path(target)
session = CorrectionSession(
    project,
    providers=cfg.providers.default,
    mode=CorrectionMode.ORTHOGRAPHE,
    language=cfg.language.default,
    allowlist=frozenset(cfg.resolve_allowlist(base_dir)) | frozenset(decisions.accepted_terms),
    picky=True,
)
try:
    for swc in session.iter_suggestions():
        s = swc.suggestion
        if decisions.is_ignored(swc.paragraph.source_slice, s.original, s.replacements[0], s.provider):
            continue
        session.accept(swc)  # ou session.reject(swc)
    n = session.apply(backup=True)
    print(f"{n} corrections appliquées")
finally:
    session.close()
```
