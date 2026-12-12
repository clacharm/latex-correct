# Spécification technique — latex-correct

> Document de référence opérationnelle pour le développement.
> Pour les choix fonctionnels : voir `spec_correcteur_latex_local.md`.
> Pour le raisonnement derrière les choix : voir `choix_techniques_bookai.md` (historique).

---

## 1. Stack figée

| Catégorie | Techno | Version min | Statut |
|---|---|---|---|
| Langage | Python | 3.12 | obligatoire |
| Gestionnaire d'env/paquets | uv | 0.4 | obligatoire (dev) |
| Build backend | hatchling | 1.25 | obligatoire |
| Lint / format | Ruff | 0.6 | obligatoire |
| Type checking | mypy (`--strict`) | 1.11 | obligatoire |
| Tests | pytest | 8.0 | obligatoire |
| Couverture | pytest-cov | 5.0 | obligatoire |
| Fixtures complexes | factory-boy | 3.3 | optionnel |
| CLI | Typer | 0.12 | obligatoire |
| Rendu terminal | Rich | 13.7 | obligatoire |
| Validation config | Pydantic | 2.7 | obligatoire |
| Parser LaTeX | pylatexenc | 2.10 | obligatoire (exclusif) |
| Détection encodage | charset-normalizer | 3.3 | obligatoire |
| Diff / hunks | unidiff | 0.7 | obligatoire |
| Écriture TOML | tomli-w | 1.0 | obligatoire |
| Lecture TOML | `tomllib` (stdlib) | — | obligatoire |
| Grammaire | language-tool-python | 2.8 | obligatoire |
| HTTP (LLM local) | httpx | 0.27 | obligatoire |
| Logs | `logging` (stdlib) | — | obligatoire |
| Intégration macOS | pyobjc-framework-Cocoa | 10.3 | optionnel (`[macos]`) |
| TUI | Textual | 0.70 | optionnel (`[tui]`, v0.5+) |
| CI | GitLab CI (forge.univ-lyon1.fr) | — | obligatoire |
| Distribution | PyPI | — | obligatoire |
| Versioning | SemVer | — | obligatoire (à partir de v1.0) |

`structlog` est explicitement écarté : la stdlib `logging` suffit.
Aucun binaire Swift natif : l'intégration macOS passe uniquement par `pyobjc`.
Aucune regex maison pour parser LaTeX : tout passe par `pylatexenc`.

---

## 2. Plateformes et versions supportées

### Python

- Version minimale : **3.12**
- Versions testées en CI : **3.12** et **3.13**
- Pas de support 3.11 ni antérieur (utilisation de `tomllib`, syntaxe générique PEP 695 éventuelle, `typing.Self`, etc.)

### Systèmes d'exploitation

| OS | Version min | Statut v0.1 |
|---|---|---|
| macOS (Apple Silicon) | 13 Ventura | supporté |
| macOS (Intel) | 13 Ventura | supporté |
| Linux — Fedora | 40 | supporté |
| Linux — Ubuntu | 22.04 LTS | supporté |
| Linux — Debian | 12 Bookworm | supporté |
| Windows | — | **non supporté en v0.1** |

### Dépendances système

- **LaTeX** (TeX Live ≥ 2023 ou MacTeX ≥ 2023) requis pour les tests d'intégration de compilation (`latexmk`).
- **Java 8+** requis par `language-tool-python` (téléchargé automatiquement à la première exécution si absent du `PATH`).
- **`pyobjc-framework-Cocoa`** activé automatiquement lorsque `sys.platform == "darwin"` via un marker d'environnement dans `pyproject.toml`.

### Détection plateforme

L'extra `[macos]` est résolu côté `pyproject.toml` avec un marker :

```toml
"pyobjc-framework-Cocoa>=10.3; sys_platform == 'darwin'"
```

Aucun code applicatif ne dépend de pyobjc en dehors du provider `providers/macos.py`, qui doit lever proprement une `ProviderError` si l'import échoue.

---

## 3. Structure du dépôt

```text
latex-correct/
├── pyproject.toml
├── README.md
├── CHANGELOG.md
├── LICENSE
├── .gitignore
├── .pre-commit-config.yaml
├── .gitlab-ci.yml
│   └── workflows/
│       └── ci.yml
├── src/
│   └── latex_correct/
│       ├── __init__.py
│       ├── cli.py
│       ├── api.py
│       ├── project.py
│       ├── config.py
│       ├── decisions.py
│       ├── errors.py
│       ├── logging_setup.py
│       ├── _internal/
│       │   ├── __init__.py
│       │   ├── encoding.py
│       │   ├── git.py
│       │   ├── compile.py
│       │   └── diff.py
│       ├── ast/
│       │   ├── __init__.py
│       │   ├── visitor.py
│       │   └── nodes.py
│       ├── providers/
│       │   ├── __init__.py
│       │   ├── base.py
│       │   ├── languagetool.py
│       │   ├── textidote.py
│       │   ├── macos.py
│       │   └── llm.py
│       └── prompts/
│           ├── __init__.py
│           ├── system_orthographe.md
│           ├── system_style_leger.md
│           └── user_reformulation.md
└── tests/
    ├── conftest.py
    ├── fixtures/
    │   ├── latex/
    │   │   ├── simple.tex
    │   │   ├── math_heavy.tex
    │   │   └── ...
    │   └── gold/
    │       ├── simple.expected.tex
    │       └── ...
    ├── unit/
    │   ├── test_config.py
    │   ├── test_decisions.py
    │   ├── test_ast_visitor.py
    │   └── ...
    └── integration/
        ├── test_cli_check.py
        ├── test_cli_fix.py
        ├── test_golden.py
        └── test_compile.py
```

### Règles de placement

- Tout module dont le nom commence par `_` ou situé dans `_internal/` est **privé**.
- Les **prompts LLM** sont embarqués comme ressources package (lus via `importlib.resources`).
- Les **fixtures LaTeX** ne sont jamais générées dynamiquement : elles vivent en clair dans `tests/fixtures/latex/`.
- Les **fichiers golden** (sortie attendue) vivent dans `tests/fixtures/gold/` et sont versionnés.

---

## 4. pyproject.toml type

```toml
[build-system]
requires = ["hatchling>=1.25"]
build-backend = "hatchling.build"

[project]
name = "latex-correct"
version = "0.1.0"
description = "Correcteur orthographique et grammatical local pour fichiers LaTeX."
readme = "README.md"
requires-python = ">=3.12"
license = { text = "MIT" }
authors = [
    { name = "Cédric Lacharmoise", email = "36226707+clacharm@users.noreply.github.com" },
]
keywords = ["latex", "spellcheck", "grammar", "languagetool", "cli"]
classifiers = [
    "Development Status :: 3 - Alpha",
    "Environment :: Console",
    "Intended Audience :: End Users/Desktop",
    "License :: OSI Approved :: MIT License",
    "Operating System :: MacOS",
    "Operating System :: POSIX :: Linux",
    "Programming Language :: Python :: 3",
    "Programming Language :: Python :: 3.12",
    "Programming Language :: Python :: 3.13",
    "Topic :: Text Processing :: Markup :: LaTeX",
    "Topic :: Text Processing :: Linguistic",
]

dependencies = [
    "typer>=0.12",
    "rich>=13.7",
    "pydantic>=2.7",
    "pylatexenc>=2.10",
    "charset-normalizer>=3.3",
    "language-tool-python>=2.8",
    "httpx>=0.27",
    "unidiff>=0.7",
    "tomli-w>=1.0",
]

[project.optional-dependencies]
macos = [
    "pyobjc-framework-Cocoa>=10.3; sys_platform == 'darwin'",
]
llm = [
    # placeholder pour les backends optionnels (ollama, lmstudio, etc.)
    # httpx déjà en dépendance principale
]
tui = [
    "textual>=0.70",
]
dev = [
    "pytest>=8.0",
    "pytest-cov>=5.0",
    "factory-boy>=3.3",
    "ruff>=0.6",
    "mypy>=1.11",
    "pre-commit>=3.7",
    "types-requests",
]

[project.urls]
Homepage = "https://github.com/clacharm/latex-correct"
Repository = "https://github.com/clacharm/latex-correct"
Changelog = "https://github.com/clacharm/latex-correct/blob/main/CHANGELOG.md"
Issues = "https://github.com/clacharm/latex-correct/issues"

[project.scripts]
latex-correct = "latex_correct.cli:app"

# ---------- Hatch ----------

[tool.hatch.build.targets.wheel]
packages = ["src/latex_correct"]

[tool.hatch.build.targets.sdist]
include = [
    "src/latex_correct",
    "README.md",
    "CHANGELOG.md",
    "LICENSE",
    "pyproject.toml",
]

# ---------- Ruff ----------

[tool.ruff]
target-version = "py312"
line-length = 120
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "W", "F", "I", "B", "UP", "C4", "SIM"]
ignore = []

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["B011"]

[tool.ruff.format]
quote-style = "double"
indent-style = "space"

# ---------- mypy ----------

[tool.mypy]
strict = true
python_version = "3.12"
warn_return_any = true
warn_unused_configs = true
warn_redundant_casts = true
warn_unused_ignores = true
disallow_untyped_defs = true
disallow_any_generics = true
no_implicit_reexport = true
files = ["src/latex_correct"]

[[tool.mypy.overrides]]
module = ["pylatexenc.*", "language_tool_python.*", "unidiff.*"]
ignore_missing_imports = true

# ---------- pytest ----------

[tool.pytest.ini_options]
minversion = "8.0"
testpaths = ["tests"]
addopts = "--cov=latex_correct --cov-report=term-missing --cov-branch -ra"
markers = [
    "unit: tests unitaires rapides",
    "integration: tests d'intégration (CLI, providers réels)",
    "slow: tests lents (compile LaTeX, télécharge LanguageTool, etc.)",
    "golden: tests à comparaison de fichier de référence",
]
```

---

## 5. Conventions de code

### Nommage

- Modules : `snake_case`.
- Classes : `PascalCase`.
- Fonctions et variables : `snake_case`.
- Constantes : `UPPER_SNAKE_CASE` (au niveau module).
- Modules privés : préfixe `_` ou placement dans `_internal/`.

### Docstrings

- Style **Google** (sections `Args`, `Returns`, `Raises`, `Example`).
- **Obligatoires** pour toute l'API publique (`latex_correct.api`, `latex_correct.project`, `latex_correct.config`, et toute classe/fonction exportée par `latex_correct/__init__.py`).
- Facultatives mais encouragées pour les modules internes non triviaux.

### Type hints

- **100 % obligatoires** (mypy strict).
- `Any` interdit sauf justification dans un commentaire `# noqa: ANY ...` ou un `# mypy: ...` localisé.
- Préférer `list[str]` à `List[str]` (PEP 585).
- Utiliser `typing.Self`, `typing.LiteralString`, `Literal[...]` quand pertinent.
- `from __future__ import annotations` non requis (Python 3.12+).

### Imports

- Triés par Ruff (`I`) en trois groupes : stdlib, third-party, local.
- Imports relatifs autorisés à l'intérieur d'un sous-package (`from .base import Provider`), interdits entre packages racines.
- Pas d'import en milieu de fonction sauf pour briser un cycle ou un import optionnel (pyobjc).

### Fichiers et chemins

- `pathlib.Path` partout, `os.path` interdit dans le nouveau code.
- Ouverture de fichiers : `path.read_text(encoding="utf-8")` / `path.write_text(..., encoding="utf-8")`. Pas d'encodage implicite.

### Chaînes

- f-strings préférées pour l'interpolation.
- `str.format` toléré pour les templates très longs.
- Concaténation `+` à éviter pour plus de 2 segments.

### Async

- À éviter en v0.1. La CLI est synchrone. `httpx` est utilisé en mode sync (`httpx.Client`).
- Si un backend LLM impose du streaming, on encapsule via un itérateur synchrone.

### Logs

- `logging.getLogger("latex_correct")` au sommet du module ; jamais `print()` dans la bibliothèque (`src/latex_correct/cli.py` excepté).

---

## 6. Architecture interne (modules)

### Couches

```text
cli ──► api ──► project ──► ast/visitor ──► providers ──► decisions
                       │
                       ├──► config (pydantic)
                       └──► prompts (ressources embarquées)

_internal/  : utilitaires bas niveau (encoding, git, compile, diff)
errors      : exceptions custom (importé par tout le monde)
logging_setup : configuration logging (importé par cli.py uniquement)
```

### Rôles

| Module | Rôle | Dépend de |
|---|---|---|
| `cli` | Définition Typer : commandes, options, sous-commandes. Sortie utilisateur (Rich). | `api`, `logging_setup`, `errors` |
| `api` | Façade publique : `Project`, `CorrectionSession`, `Suggestion`, `CorrectionMode`. | `project`, `errors` |
| `project` | Représentation d'un projet LaTeX (fichiers, racine, config). | `config`, `ast`, `providers`, `_internal` |
| `config` | Schémas Pydantic, chargement TOML, validation. | `errors` |
| `ast/visitor` | Traversée du nœud `pylatexenc` ; itère sur les segments analysables. | `ast/nodes` |
| `ast/nodes` | Wrappers typés au-dessus de `pylatexenc.latexwalker`. | — |
| `providers/base` | Interface abstraite `Provider` : `analyze(text, lang) -> list[Suggestion]`. | `errors` |
| `providers/languagetool` | Wrapper `language-tool-python` (serveur local). | `providers/base`, `errors` |
| `providers/textidote` | Optionnel ; appelle l'outil Textidote en sous-process si présent. | `providers/base`, `errors` |
| `providers/macos` | Pont vers NSSpellChecker via pyobjc. Import paresseux. | `providers/base`, `errors` |
| `providers/llm` | Client HTTP générique pour Ollama / OpenAI-compatible / LM Studio / llama.cpp. | `providers/base`, `errors` |
| `prompts/` | Fichiers Markdown embarqués, chargés via `importlib.resources`. | — |
| `decisions` | Persistance des décisions utilisateur (allow-list, ignore, accepted). | `_internal`, `errors` |
| `_internal/encoding` | Détection + normalisation UTF-8 via `charset-normalizer`. | `errors` |
| `_internal/git` | Vérification working tree clean, création de commits "before fix". | `errors` |
| `_internal/compile` | Lance `latexmk -interaction=nonstopmode` ; parse les erreurs. | `errors` |
| `_internal/diff` | Génération de hunks `unidiff` pour aperçu interactif. | — |
| `errors` | Hiérarchie d'exceptions. | — |
| `logging_setup` | `configure_logging(verbose, debug)` appelé depuis `cli`. | — |

### Règles d'acyclicité

- `cli` peut tout importer.
- `api` ne dépend que de `project` et `errors`.
- `project` peut importer `config`, `ast`, `providers`, `decisions`, `_internal`.
- `providers/*` ne s'importent **jamais** entre eux.
- `_internal/*` ne dépend de rien sauf `errors`.
- `errors` est une feuille du graphe.

---

## 7. API publique vs interne

### Public

Exporté par `latex_correct/__init__.py` :

```python
from latex_correct.api import (
    Project,
    CorrectionSession,
    Suggestion,
    CorrectionMode,
)
from latex_correct.errors import (
    LatexCorrectError,
    EncodingError,
    ParsingError,
    ProviderError,
)

__all__ = [
    "Project",
    "CorrectionSession",
    "Suggestion",
    "CorrectionMode",
    "LatexCorrectError",
    "EncodingError",
    "ParsingError",
    "ProviderError",
]
```

La forme concrète de `Project`, `CorrectionSession`, `Suggestion` et `CorrectionMode` est définie dans `spec_correcteur_latex_local.md` §22.

### Interne

- Tout module préfixé par `_` ou situé dans `latex_correct/_internal/`.
- Les providers concrets (`providers/languagetool.py`, etc.) sont considérés **internes** : on ne garantit pas leur API.
- Les schémas Pydantic de `config.py` sont **publics** pour permettre la réutilisation, mais peuvent évoluer entre versions mineures avant v1.0.

### Garanties SemVer

- **À partir de v1.0** : SemVer strict sur l'API publique.
- **Avant v1.0** (0.x) : breaking changes autorisés sur mineure (0.1 → 0.2), mais **obligatoirement documentés** dans `CHANGELOG.md` sous la rubrique `### Breaking`.
- Les exit codes de la CLI sont également couverts par SemVer dès la v1.0.

---

## 8. Configuration utilisateur (latex-correct.toml)

### Chargement

```python
import tomllib
from pathlib import Path
from latex_correct.config import LatexCorrectConfig

def load_config(path: Path) -> LatexCorrectConfig:
    with path.open("rb") as f:
        raw = tomllib.load(f)
    return LatexCorrectConfig.model_validate(raw)
```

### Recherche du fichier

Ordre de résolution (premier trouvé l'emporte) :

1. Argument explicite `--config <path>`.
2. `./latex-correct.toml` (cwd).
3. Remontée des parents jusqu'à la racine du repo Git.
4. `$XDG_CONFIG_HOME/latex-correct/config.toml` (Linux) ou `~/Library/Application Support/latex-correct/config.toml` (macOS).

### Schéma Pydantic

```python
from typing import Literal
from pydantic import BaseModel, Field


class LanguageConfig(BaseModel):
    default: str = "fr"


class EncodingConfig(BaseModel):
    normalize_utf8: bool = True


class ProvidersConfig(BaseModel):
    languagetool: bool = True
    textidote: bool = False
    macos: bool = False
    llm: bool = False


class LLMConfig(BaseModel):
    backend: Literal["ollama", "openai-compatible", "llamacpp", "lmstudio"]
    model: str
    mode: Literal["orthographe", "style-leger"] = "orthographe"
    endpoint: str | None = None
    timeout_s: float = 60.0


class CommandsConfig(BaseModel):
    skip: list[str] = Field(default_factory=list)
    text_only: list[str] = Field(default_factory=list)


class EnvironmentsConfig(BaseModel):
    skip: list[str] = Field(default_factory=lambda: ["equation", "align", "lstlisting", "verbatim"])


class TermsConfig(BaseModel):
    allowlist: list[str] = Field(default_factory=list)
    blocklist: list[str] = Field(default_factory=list)


class LatexCompileConfig(BaseModel):
    enabled: bool = True
    engine: Literal["pdflatex", "xelatex", "lualatex"] = "pdflatex"
    latexmk_args: list[str] = Field(default_factory=lambda: ["-interaction=nonstopmode"])


class LatexCorrectConfig(BaseModel):
    language: LanguageConfig = LanguageConfig()
    encoding: EncodingConfig = EncodingConfig()
    providers: ProvidersConfig
    llm: LLMConfig | None = None
    commands: CommandsConfig = CommandsConfig()
    environments: EnvironmentsConfig = EnvironmentsConfig()
    terms: TermsConfig = TermsConfig()
    latex: LatexCompileConfig = LatexCompileConfig()
```

### Écriture

L'écriture (commande `config init`, mise à jour de l'allowlist) passe par **tomli-w** :

```python
import tomli_w
path.write_bytes(tomli_w.dumps(config.model_dump(exclude_none=True)).encode("utf-8"))
```

---

## 9. CLI (commandes, sous-commandes, exit codes)

### Squelette Typer

```python
import typer

app = typer.Typer(no_args_is_help=True, add_completion=False)
decisions_app = typer.Typer(no_args_is_help=True)
config_app = typer.Typer(no_args_is_help=True)
app.add_typer(decisions_app, name="decisions")
app.add_typer(config_app, name="config")
```

### Tableau des commandes

| Commande | Description | Exit codes |
|---|---|---|
| `latex-correct check <file>` | Analyse sans modifier le fichier. | 0 aucune erreur, 1 erreurs trouvées, 2 fichier introuvable, 3 problème d'encodage |
| `latex-correct fix <file> --interactive` | Correction interactive avec aperçu diff. | 0 succès, 1 abandon utilisateur, 4 git non clean, 5 compile LaTeX en échec |
| `latex-correct reformulate <file> --paragraph N` | Reformulation d'un paragraphe via LLM. | 0 succès, 1 abandon utilisateur, 6 LLM indisponible |
| `latex-correct normalize <file> --utf8` | Conversion d'un fichier vers UTF-8. | 0 succès, 3 encodage indétectable |
| `latex-correct decisions list` | Liste les décisions enregistrées. | 0 succès |
| `latex-correct decisions clear` | Efface l'historique des décisions. | 0 succès |
| `latex-correct decisions export-allowlist` | Exporte les termes acceptés vers `latex-correct.toml`. | 0 succès |
| `latex-correct config init` | Génère un `latex-correct.toml` par défaut. | 0 succès, 7 fichier déjà existant (sans `--force`) |

### Convention des exit codes

| Code | Sens |
|---|---|
| 0 | Succès |
| 1 | Échec applicatif (erreurs détectées, abandon utilisateur) |
| 2 | Fichier introuvable |
| 3 | Erreur d'encodage |
| 4 | Working tree Git non clean |
| 5 | Compilation LaTeX en échec |
| 6 | Provider externe indisponible (LLM, LanguageTool serveur) |
| 7 | Conflit fichier existant |
| 64+ | Codes réservés Typer (usage error) — ne pas réutiliser |

### Options globales

| Option | Effet |
|---|---|
| `--config <path>` | Force un chemin de config. |
| `--verbose / -v` | Log level INFO. |
| `--debug` | Log level DEBUG. |
| `--no-color` | Désactive la coloration Rich. |
| `--lang <code>` | Surcharge `language.default`. |

---

## 10. Erreurs et logs

### Hiérarchie d'exceptions

`latex_correct/errors.py` :

```python
class LatexCorrectError(Exception):
    """Exception de base pour latex-correct."""


class EncodingError(LatexCorrectError):
    """Encodage source indétectable ou conversion échouée."""


class ParsingError(LatexCorrectError):
    """Erreur de parsing pylatexenc."""


class ProviderError(LatexCorrectError):
    """Échec d'un provider (LanguageTool, LLM, macOS, etc.)."""


class TokenValidationError(LatexCorrectError):
    """Le diff proposé enfreint les invariants de tokens LaTeX."""


class GitDirtyError(LatexCorrectError):
    """Working tree Git non propre alors qu'il devrait l'être."""


class CompilationError(LatexCorrectError):
    """latexmk a retourné un code non nul après correction."""
```

### Règles

- Toute exception remontant à la CLI est interceptée dans `cli.py` et mappée vers un exit code (voir §9).
- Les messages d'exception ne contiennent **jamais** de stack trace utilisateur en mode normal ; activées avec `--debug`.
- Aucune exception nue (`except:` ou `except Exception:` sans relancement) en dehors du point d'entrée CLI.

### Logging

- Logger racine : `logging.getLogger("latex_correct")`.
- Sous-loggers conventionnels : `latex_correct.providers.languagetool`, `latex_correct.providers.llm`, `latex_correct.ast`, `latex_correct.config`, `latex_correct._internal.git`, etc.
- Niveau par défaut : `WARNING`.
- `--verbose` : `INFO`. `--debug` : `DEBUG`.
- Format :

```text
%(asctime)s [%(levelname)s] %(name)s: %(message)s
```

- Aucun `print()` dans `src/latex_correct/`, à l'exception de `cli.py` qui utilise `rich.console.Console` pour la sortie utilisateur.

---

## 11. Tests

### Cible de couverture

- **≥ 85 %** sur le code de production (`src/latex_correct/`).
- Mesure via `pytest-cov` (`--cov-branch`).
- La couverture < 85 % fait **échouer la CI**.

### Markers

| Marker | Usage |
|---|---|
| `unit` | Tests unitaires purs, sans I/O. |
| `integration` | CLI réelle, providers locaux (LanguageTool serveur). |
| `slow` | > 1 s par test (compile LaTeX, téléchargement LT). |
| `golden` | Comparaison sortie vs fichier de référence (`tests/fixtures/gold/`). |

Lancer un sous-ensemble :

```bash
uv run pytest -m "unit"
uv run pytest -m "golden"
uv run pytest -m "not slow"
```

### Fixtures

- Les fixtures LaTeX sont décrites dans `spec_correcteur_latex_local.md` §19.
- `conftest.py` expose des fixtures partagées (config par défaut, projet temporaire, provider mocké).
- Pour les corpus complexes, utiliser `factory-boy` ; sinon, fonctions factory simples.

### Tests golden

- `pytest -k golden` doit passer à **100 %** (zéro tolérance).
- Mise à jour explicite via `LATEX_CORRECT_UPDATE_GOLDEN=1 uv run pytest -m golden`.

### Tests d'intégration LaTeX

- Nécessitent `latexmk` dans le `PATH`.
- Décorés avec un skip conditionnel :

```python
import shutil
import pytest

needs_latexmk = pytest.mark.skipif(
    shutil.which("latexmk") is None,
    reason="latexmk non installé",
)
```

---

## 12. CI/CD

### `.gitlab-ci.yml`

CI hébergée sur `forge.univ-lyon1.fr`. Pas de runner macOS disponible par défaut — la matrice se limite à Linux. Les tests macOS-only (`pyobjc`) sont exécutés localement avant release.

```yaml
stages:
  - lint
  - test

variables:
  UV_VERSION: "0.5"
  UV_CACHE_DIR: "$CI_PROJECT_DIR/.uv-cache"

cache:
  paths:
    - .uv-cache/

.uv-base:
  before_script:
    - pip install --quiet uv==${UV_VERSION}
    - uv sync --all-extras --dev

lint:
  stage: lint
  image: python:3.12-slim
  extends: .uv-base
  script:
    - uv run ruff check .
    - uv run ruff format --check .
    - uv run mypy src/

test:py312:
  stage: test
  image: python:3.12-slim
  extends: .uv-base
  script:
    - uv run pytest -m "not slow" --cov-fail-under=85

test:py313:
  stage: test
  image: python:3.13-slim
  extends: .uv-base
  script:
    - uv run pytest -m "not slow" --cov-fail-under=85
```

### Pré-commit local

`.pre-commit-config.yaml` :

```yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.6.0
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format
  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.11.0
    hooks:
      - id: mypy
        additional_dependencies: [pydantic>=2.7, types-requests]
        args: [--strict, src/]
  - repo: local
    hooks:
      - id: pytest-fast
        name: pytest-fast
        entry: uv run pytest -m "not slow"
        language: system
        pass_filenames: false
        stages: [pre-push]
```

### Vérifications obligatoires avant merge

- `ruff check .` clean.
- `ruff format --check .` clean.
- `mypy src/` clean.
- `pytest -m "not slow"` vert sur la matrice complète.
- Couverture ≥ 85 %.

---

## 13. Packaging et release

### Build

```bash
uv build
```

Produit `dist/latex_correct-X.Y.Z-py3-none-any.whl` et `dist/latex_correct-X.Y.Z.tar.gz`.

### Publication

```bash
uv publish
```

Authentification par `UV_PUBLISH_TOKEN` (token PyPI scoped au projet).

### SemVer et CHANGELOG

- Format : `MAJOR.MINOR.PATCH`.
- Pré-versions : `0.x.y` autorisent les breaking changes en mineure tant que documentés.
- `CHANGELOG.md` au format **Keep-a-Changelog** :

```markdown
## [Unreleased]
### Added
### Changed
### Deprecated
### Removed
### Fixed
### Security
### Breaking
```

### Tags Git

- Tags annotés : `git tag -a v0.1.0 -m "Release 0.1.0"`.
- Push : `git push origin v0.1.0`.
- Pas de release automatique en v0.1 (release manuelle après tag).

### Installation utilisateur

```bash
pipx install latex-correct
# ou
uv tool install latex-correct
```

Les deux méthodes sont supportées et testées manuellement avant chaque release.

---

## 14. Dépendances et politique de versions

### Pin

- **Pin minimum sans pin maximum** : `pydantic>=2.7`, pas `pydantic<3`.
- Exception : si une lib majeure casse l'API entre deux mineures (rare), on ajoute un cap explicite avec commentaire.

### Mises à jour

- **Dependabot** activé sur le dépôt (PR hebdomadaires).
- Groupage : on regroupe les deps `dev` dans une PR mensuelle.

### Audit sécurité

- `bandit` en dépendance optionnelle `dev`, exécuté manuellement (`uv run bandit -r src/`).
- `pip-audit` ou `uv pip audit` exécuté avant chaque release.

### Dépendances optionnelles

- `[macos]` : pyobjc activé via marker `sys_platform == 'darwin'`. Aucun coût pour les utilisateurs Linux.
- `[tui]` : Textual installé à la demande (v0.5+).
- `[llm]` : réservé pour des dépendances spécifiques à un backend (vide en v0.1, `httpx` suffit).
- `[dev]` : outillage complet (tests, lint, mypy, pre-commit).

---

## 15. Hors scope v0.1

| Sujet | Statut | Cible |
|---|---|---|
| TUI Textual | reporté | v0.5 |
| Intégration LTeX (LSP) | incertain | v0.x à confirmer |
| Distribution binaire (PyInstaller, Nuitka, Briefcase) | abandonné | — |
| Support Windows | non prévu | — |
| Code async (asyncio) | non utilisé | — |
| Backend cloud LLM (OpenAI, Anthropic API publique) | hors périmètre | — |
| Plugin VS Code | hors périmètre (séparé) | — |
| Génération automatique de release notes | non prévu en v0.1 | v1.0 |

---

## Annexe : commandes courantes

```bash
# Setup
uv sync --all-extras --dev
uv run pre-commit install

# Dév quotidien
uv run ruff check . --fix
uv run ruff format .
uv run mypy src/
uv run pytest -m "not slow"

# Release locale
uv build
uv publish

# Lancement CLI en dev
uv run latex-correct check tests/fixtures/latex/simple.tex
```
