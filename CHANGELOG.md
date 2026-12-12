# Changelog

Toutes les modifications notables de ce projet sont documentées dans ce fichier.

Le format est basé sur [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/),
et ce projet adhère au [Semantic Versioning](https://semver.org/lang/fr/).

L'API publique est stable depuis la v1.0 (voir `docs/api.md`) : un nom
public n'est retiré ou renommé qu'avec une version majeure.

## [1.0.0] — 2026-10-22

### Ajouté

- **API publique figée (v1)** : `latex_correct` réexporte désormais toute la
  surface utilisée par les intégrateurs (bookai) — AST (`Node`, `NodeType`,
  `PylatexencVisitor`, `VisitorConfig`), paragraphes (`collect_paragraphs`),
  protection par tokens (`TokenMap`, `protect_latex_fragments`,
  `restore_latex_fragments`, `validate_tokens`, `extract_token_indices`),
  providers (`CorrectionProvider`, `LanguageToolProvider`, `LLMProvider`,
  `LLMMode`), décisions (`DecisionLog`, `IgnoredDecision`), configuration
  (`find_config`), Git (`require_clean`, `is_clean`, `find_repo_root`,
  `git_available`) et toutes les erreurs. Plus besoin d'importer
  `latex_correct._internal`, qui reste hors contrat.
- `docs/api.md` : référence de l'API et politique de stabilité (SemVer).
- `tests/unit/test_public_api.py` : verrouille la surface publique (toute
  suppression casse la CI), la signature de `CorrectionSession` et les
  valeurs de `CorrectionMode`.

### Modifié

- Métadonnées du paquet : statut « Production/Stable », URLs vers
  `github.com/clacharm/latex-correct`. Wheel publié sur la release GitHub.

## [0.4.10] — 2026-06-10

### Ajouté

- **M7 — Streaming de la génération LLM.** `OllamaClient.chat()` accepte un
  callback `on_chunk` : l'appel passe alors en `stream:true` et chaque
  fragment généré est remonté au fil de l'eau (le texte complet reste la
  valeur de retour). `LLMProvider.on_chunk` permet à l'appelant (ex. bookai)
  de poser le callback ; `CorrectionSession.active_providers` expose les
  instances de providers en lecture pour ce câblage.

## [0.4.9] — 2026-06-09

### Corrigé

- **`__version__` lu depuis les métadonnées du paquet** (`importlib.metadata`)
  au lieu d'être codé en dur. Plus de dérive possible : la seule source de
  vérité est `pyproject.toml`. (Le `__version__` figé avait déjà divergé une
  fois, faussant `/api/health` côté bookai.)

## [0.4.8] — 2026-06-09

### Ajouté

- **Audit TeXtidote : sélection automatique d'un JDK compatible.** Quand
  TeXtidote échoue parce que le Java par défaut est trop ancien
  (`UnsupportedClassVersionError`), le moteur déduit la version requise
  depuis le message, cherche un JDK suffisant (Homebrew, JVM système macOS,
  `/usr/lib/jvm` sous Linux) et **relance automatiquement** avec le bon
  `JAVA_HOME` — sans configuration manuelle. Validé end-to-end : avec
  `JAVA_HOME` forcé sur Java 21, l'audit récupère seul via openjdk 25.

## [0.4.7] — 2026-06-09

### Corrigé

- **Parser d'audit TeXtidote aligné sur la vraie sortie `singleline`**
  (validé contre TeXtidote installé). La 0.4.6 ne gérait pas :
  - les **codes ANSI** que TeXtidote émet même en pipe (retirés au parsing) ;
  - le format réel `message. Suggestions: [a, b] (offset) "contexte"` — le
    contexte cité et l'offset sont désormais retirés, les suggestions
    extraites correctement, le double point final nettoyé.
  - Garde-fou : un `stdout` vide avec code de sortie non nul et `stderr`
    (ex. mauvaise version de Java) lève désormais une erreur explicite au
    lieu de renvoyer « 0 avertissement » faussement rassurant.

## [0.4.6] — 2026-06-09

### Ajouté

- **Audit document TeXtidote** (`latex_correct.audit`) : `run_textidote_audit()`
  lance TeXtidote sur un fichier `.tex` entier (format `--output singleline`)
  et retourne des `AuditWarning` localisés (ligne/colonne, message,
  suggestions). Contrairement aux providers (par paragraphe, sur texte
  protégé), c'est une analyse document-level qui expose les contrôles
  structure/style propres au LaTeX. `TextidoteNotAvailable` est levée si le
  binaire est absent, pour un affichage propre côté appelant.
- Exports publics : `run_textidote_audit`, `AuditResult`, `AuditWarning`,
  `TextidoteNotAvailable`.

### Corrigé

- **`__version__`** était resté figé à `0.4.2` (oubli lors des bumps 0.4.3
  → 0.4.5) ; il est désormais synchronisé. Le `/api/health` de bookai
  reportait une version erronée.

## [0.4.5] — 2026-06-08

### Ajouté

- **C3 — Configuration LLM par session.** `CorrectionSession` et
  `_instantiate_provider` acceptent `llm_model` et `llm_base_url`,
  transmis au provider `local-llm` (les défauts du provider restent
  utilisés si `None`). Permet de choisir le modèle Ollama et l'URL du
  serveur sans modifier le code.
- **Propriété publique `CorrectionSession.dead_providers`** : ensemble
  (frozenset) des providers désactivés en cours de session après un
  échec. Consultable dans le callback `on_paragraph_analyzed` pour
  signaler un provider mort à l'utilisateur (ex. Ollama injoignable).

## [0.4.4] — 2026-06-08

### Ajouté

- **C2 — Mode `reformulation` au niveau session.** `CorrectionMode` gagne
  une valeur `reformulation`, jusqu'ici accessible uniquement via la
  commande CLI interactive `reformulate`. Elle est transmise au provider
  `local-llm` (les providers non-LLM l'ignorent), avec les garde-fous
  Levenshtein assouplis déjà définis (`max_levenshtein_ratio=None`, ratio
  longueur 0.30–3.00).
- **Prompt système dédié `system_reformulation.md`** : le mode
  reformulation utilisait jusqu'ici le prompt orthographe en fallback. Il
  dispose désormais d'un prompt propre (réécriture structurelle préservant
  le sens, les faits et les marqueurs LaTeX).

## [0.4.3] — 2026-06-08

### Corrigé

- **F4 — Filtre faux positifs picky LanguageTool.** En mode `--picky`,
  LanguageTool signalait parfois une lettre isolée (souvent « a »)
  collée à un mot, ce qui polluait `decisions.json` côté bookai. Ajout
  de `LanguageToolProvider._is_midword_single_letter()` : un match
  d'une seule lettre jouxtée par un caractère alphabétique est ignoré.
  Les vraies corrections sur lettre autonome (`a` → `à` entouré
  d'espaces) restent proposées. Filtre actif uniquement en mode picky ;
  comportement par défaut inchangé.

## [0.4.2] — 2026-05-25

### Corrigé

- **`tolerant_parsing=True`** dans le visitor pylatexenc : les cas réels
  (ex. `lstlisting` contenant `$`) ne font plus échouer le parsing.
  Débloque `bookai >= 0.8`.

### Ajouté

- **Provider mort + callback de progression** dans l'API : `iter_suggestions`
  accepte un `paragraph_range` et exécute les providers en parallèle, avec
  remontée de progression paragraphe par paragraphe.

## [0.4.1] — 2026-05-23

### Ajouté

- **Choix numérotés `[1-9]`** dans la boucle interactive : chaque
  replacement est listé avec son index (`[1]`, `[2]`...). Taper le
  chiffre accepte le replacement correspondant. `[a]` accepte toujours
  la suggestion `[1]` par défaut. Plus de confusion entre suggestion
  principale et alternatives.
- **Édition manuelle `[e]`** : permet à l'utilisateur de saisir sa
  propre correction. Validation automatique des tokens LaTeX
  (`__LATEX_TOKEN_N__`) : si un token est manquant, l'édition est
  refusée et la suggestion est ignorée.
- **`CorrectionSession.accept(swc, replacement_index=N)`** et
  `accept(swc, custom_replacement="...")` : nouvelles options de l'API
  publique pour piloter le choix depuis du code Python tiers.
- **Mode `--picky` pour LanguageTool** : nouveau drapeau exposé sur
  `latex-correct check` et `latex-correct fix`, ainsi que sur
  `CorrectionSession(picky=True)` et `LanguageToolProvider(picky=True)`.
  Active les règles strictes (`a` → `à`, `ce` → `se`, accord de
  participes…).
- Helper `prompt_user()` et type `PromptResult` exportés depuis
  `latex_correct` pour faciliter l'intégration côté bookai et autres
  outils.

### Modifié

- README : nouvelle table des providers disponibles, documentation
  explicite de l'extra `[macos]` (NSSpellChecker via pyobjc), exemple
  multi-providers `--providers languagetool,macos --picky`.
- `display_suggestion()` : affichage des replacements numérotés
  `[1] ... [2] ...` au lieu de `pensée, pense, penser` séparés par
  virgules. Surbrillance de la zone fautive sur fond blanc.

### Tests

- `test_api.py` : 4 nouveaux tests (`replacement_index`,
  `custom_replacement`, `index=0 noop`, `picky propagated`).
- `test_interactive.py` : 3 nouveaux tests (`numbered_choice`,
  `edit_valid`, `edit_missing_tokens`).
- `test_languagetool.py` : 2 nouveaux tests (`picky_flag_set_on_tool`,
  `picky_flag_default_false`).

## [0.4.0] — 2026-05-23

### Ajouté

- **Multi-fichiers `\input` / `\include`** : nouveau module `latex_correct._internal.inputs` qui détecte récursivement les fichiers inclus via regex (`\input{...}`, `\include{...}`, `\subfile{...}`). Résolution relative au répertoire du fichier appelant, extension `.tex` ajoutée automatiquement. Protection contre cycles (set `visited`) et profondeur max (`MAX_DEPTH = 10`).
- **Option CLI `--follow-input`** sur `latex-correct fix` et `latex-correct check` : traite séquentiellement le fichier racine puis tous les fichiers inclus en cascade. Stats cumulées sur l'ensemble, mais chaque fichier reste un `Project` distinct (pas de refactor invasif).
- **`InteractiveStats` enrichi** :
  - `by_provider: Counter[str]` : comptage des suggestions par provider.
  - `by_message_type: Counter[str]` : comptage par premier mot du message (heuristique de classification).
  - `accepted_swcs / rejected_swcs: list[SuggestionWithContext]` : collecte facultative des suggestions traitées, activée par `InteractiveOptions(collect_decisions=True)`.
  - propriété `total_seen` : somme accepted+rejected+ignored+auto_skipped.
- **Affichage résumé Rich** : à la fin de `fix`, trois tables Rich (résumé global, par provider, top 5 types de message) à la place de la ligne unique.
- **Rapport HTML de session** : nouveau module `latex_correct.report_session` avec `SessionReport` (dataclass) et `write_session_report()`. Génère un fichier HTML auto-suffisant (CSS inline) listant métadonnées, stats par provider, top types de message, et toutes les suggestions acceptées/rejetées (tronqué à 200). Activé par `--session-report PATH` sur `fix`.
- Helper `_render_stats()` dans `cli.py` pour mutualiser l'affichage Rich des compteurs.

### Modifié

- `InteractiveOptions` gagne un champ `collect_decisions: bool = False`. Si `True`, les SWCs sont conservés dans `stats.accepted_swcs` / `stats.rejected_swcs`. Activé automatiquement quand `--session-report` est passé.
- La commande `fix` boucle désormais sur `files_to_process` et cumule les stats. Comportement identique à v0.3.1 quand `--follow-input` n'est pas activé.
- La commande `check` accepte aussi `--follow-input` et concatène les résultats.

### Tests

- `tests/unit/test_inputs.py` : 11 tests (cas simples, récursion, cycles, profondeur max, fichiers manquants, doublons).
- `tests/unit/test_report_session.py` : 7 tests (HTML produit, métadonnées, listes acceptées/rejetées, troncature à 200, création parent, sections vides, échappement HTML).
- `tests/unit/test_interactive.py` enrichi : 5 nouveaux tests (`collect_decisions`, `by_provider`, `by_message_type`, `total_seen`).
- Total : **217 tests verts**, couverture globale **79 %**. Modules nouveaux : `inputs.py` 95 %, `report_session.py` 100 %.

## [0.3.1] — 2026-05-22

### Ajouté

- `latex_correct.interactive` : helpers publics `run_interactive_fix_loop`, `InteractiveStats`, `InteractiveOptions` pour réutilisation par des outils tiers (`bookai` notamment).

### Modifié

- La commande `fix` utilise maintenant le helper public en interne (refactor sans changement de comportement).

## [0.3.0] — 2026-05-22

### Ajouté

- **Provider LLM local** (`local-llm`) via Ollama (HTTP `/api/chat`). Dépendance `rapidfuzz>=3.0` pour le calcul de distance Levenshtein.
- **Garde-fous quantifiés** sur les réponses LLM, paramétrés par mode :
  - `orthographe` : Levenshtein normalisée ≤ 0.25, ratio longueur ∈ [0.85, 1.20].
  - `style-leger` : Levenshtein ≤ 0.45, ratio ∈ [0.70, 1.40].
  - `reformulation` : pas de seuil auto, validation humaine obligatoire.
- Vérification systématique de l'intégrité des tokens (présence, ordre, pas de doublon) sur toute réponse LLM.
- Commande **`reformulate <file> --paragraph N`** : reformulation paragraphe par paragraphe, **non-batch**, validation humaine obligatoire. La sortie est consignée dans `reports/reformulations/<timestamp>_pN.md` (pas de réécriture du source en v0.3 — déléguée à v0.4).
- Prompts système embarqués pour les modes `orthographe` et `style-leger`.

### Modifié

- Le registry de providers expose désormais `"local-llm"` en plus de `"languagetool"` et `"macos"`.

## [0.2.0] — 2026-05-22

### Ajouté

- **Provider macOS** (`macos`) via `pyobjc-framework-Cocoa` et `NSSpellChecker`. Activé automatiquement si `sys.platform == "darwin"`, désactivé silencieusement sinon. Filtrage des suggestions chevauchant un token LaTeX et de l'allowlist.
- **Commande `report`** : génère un rapport HTML ou JSON via TeXtidote (audit global du fichier LaTeX). Détection automatique de l'absence de l'outil avec message clair.
- **Sécurité Git** : option `--require-clean-git` (active par défaut sur `fix`), `--allow-dirty` pour bypasser, `--no-git-check` pour désactiver complètement. Vérification via subprocess `git status --porcelain`.
- **Recompilation post-correction** : option `--compile-at-end` sur `fix`, lance `latexmk` après réinjection. Affichage du log tail si échec.
- **Polish CLI** :
  - Callback global `--verbose / -v` (logs INFO) et `--debug` (logs DEBUG).
  - Résumé statistique en table Rich à la fin de `check` (suggestions par provider).
  - Prompt interactif `fix` amélioré : Panel Rich avec surbrillance du segment fautif.

### Modifié

- Marker plateforme PEP 508 ajouté sur `pyobjc-framework-Cocoa` (`; sys_platform == 'darwin'`) pour permettre `uv sync --all-extras` sur Linux (CI).

## [0.1.0] — 2026-05-22

### Ajouté

#### Socle technique

- Scaffold projet Python 3.12+ basé sur `uv`, `hatchling`, `pyproject.toml`.
- Configuration Ruff (target py312, line-length 120, rules E/W/F/I/B/UP/C4/SIM).
- Configuration mypy strict.
- Configuration pytest + pytest-cov avec markers (`unit`, `integration`, `slow`, `golden`).
- CI GitLab (`.gitlab-ci.yml`) : matrice Python 3.12 / 3.13 sur Linux, lint + tests.
- Pre-commit hooks : ruff + mypy.
- Licence MIT.

#### Parseur et structure

- `_internal/tokens.py` : protection et restauration des fragments LaTeX inline
  (maths `$...$`, commandes `\macro{...}`, tildes `~`, commentaires `%`)
  via tokens `__LATEX_TOKEN_N__`. Validation stricte : tokens manquants,
  inconnus, dupliqués ou désordonnés rejetés. 100 % couverture.
- `ast/nodes.py` : dataclass `Node` et `NodeType` (DOCUMENT, COMMAND,
  ENVIRONMENT, MATH_INLINE/DISPLAY, COMMENT, TEXT_BLOCK, TEXT_LEAF,
  PROTECTED, UNKNOWN).
- `ast/visitor.py` : `PylatexencVisitor` qui transforme l'AST `pylatexenc`
  en arbre `Node`. Commandes textuelles (`\section`, `\chapter`, `\emph`,
  `\caption`, `\footnote`, etc.) marquées correctables ; commandes
  protégées (`\ref`, `\cite`, `\label`, `\url`, etc.) jamais touchées ;
  environnements protégés (maths, `verbatim`, `lstlisting`, `tikzpicture`,
  `tabular`, `algorithm`, etc.) intacts.
- `_internal/paragraphs.py` : assemblage des feuilles textuelles
  contiguës en paragraphes cohérents avant envoi aux providers.
  Découpage sur ligne vide, `\par`, `\begin{...}`, commandes structurelles.

#### Providers de correction

- `providers/base.py` : Protocol `CorrectionProvider` et dataclass `Suggestion`.
- `providers/languagetool.py` : Provider LanguageTool via `language-tool-python`.
  Démarrage paresseux du serveur, filtrage automatique des suggestions
  qui chevaucheraient un token LaTeX, filtrage allowlist.

#### Configuration

- `config.py` : modèles Pydantic v2 pour `latex-correct.toml`.
  Sections : `[language]`, `[encoding]`, `[providers]`, `[terms]`, `[latex]`.
- Allowlist de termes techniques (acronymes, noms propres, jargon)
  configurable via :
  - inline : `[terms] allow = ["HF", "BF", "GEII"]` ;
  - fichier externe : `[terms] allow_files = ["vocabulaire.txt"]`,
    un terme par ligne, `#` pour commentaire.
- Auto-détection du `latex-correct.toml` (répertoire du fichier puis parents).

#### Persistance des décisions

- `decisions.py` : `DecisionLog` chargé/sauvegardé depuis
  `.latex-correct/decisions.json`. Format JSON simple, versionnable.
  Les suggestions refusées (`reject`) sont mémorisées par hash de
  paragraphe + suggestion : pas reproposées au prochain run.

#### CLI

- Point d'entrée `latex-correct` (Typer + Rich).
- Commandes implémentées :
  - `latex-correct check <file>` : liste les suggestions sans modifier.
  - `latex-correct fix <file> --interactive` : prompt suggestion par
    suggestion (`[a]ccept / [r]eject / [i]gnore / [q]uit`), écriture
    atomique du fichier corrigé, option `--backup`, option `--dry-run`.
  - `latex-correct config init` : génère un `latex-correct.toml`
    template.
- Commandes en stub (à venir v0.2+) : `normalize`, `reformulate`,
  `decisions list/clear`.

#### API Python publique

- `from latex_correct import Project, CorrectionSession, CorrectionMode,
  Suggestion, SuggestionWithContext, Paragraph, LatexCorrectConfig`.
- `Project.from_path(path)` : charge un `.tex`, détecte l'encodage
  via charset-normalizer, parse via `PylatexencVisitor`.
- `CorrectionSession` : itère sur les suggestions, accepte/rejette,
  applique au fichier (écriture atomique + option `backup`).

#### Tests

- 109 tests unitaires + intégration, tous verts.
- Couverture globale : 72 %. Modules métier : tokens 100 %, visitor 97 %,
  paragraphs 96 %, api 95 %, decisions 100 %, config 95 %.
- Fixture réelle : extrait de 1 250 lignes du tome 1 d'un livre
  scientifique sur la transmission radio (`tests/fixtures/latex/10_real_book_excerpt.tex`).

### Limitations connues de la v0.1

- Le provider macOS (`NSSpellChecker` via pyobjc) est en stub uniquement.
- Le provider TeXtidote est en stub.
- Le provider LLM local (Ollama) est en stub.
- Mode `reformulate` non implémenté (commande dédiée v0.3).
- Pas encore de vérification Git (`--require-clean-git`).
- Pas encore de recompilation post-correction (`--compile-at-end`).
- Pas de TUI (Textual prévu en v0.4).
- Support Windows : non.
