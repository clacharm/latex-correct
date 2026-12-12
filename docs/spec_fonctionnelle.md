# Spécification — Correcteur local intelligent pour documents LaTeX

## 1. Objectif

Créer un outil local pour corriger de gros documents LaTeX sans envoyer l’ensemble du contenu à une IA distante et sans modifier la structure LaTeX.

L’outil doit :

- ouvrir un ou plusieurs fichiers `.tex` ;
- détecter et convertir proprement en UTF-8 ;
- extraire uniquement les paragraphes de texte naturel ;
- représenter le document sous forme d’arbre simplifié où les textes sont des feuilles ;
- protéger les commandes LaTeX, les références, les citations, les maths et les environnements sensibles ;
- envoyer les feuilles textuelles à des correcteurs locaux ;
- proposer les corrections avec diff ;
- réinjecter les corrections validées dans le fichier `.tex` ;
- recompiler le document LaTeX ;
- refuser ou signaler toute correction qui casse la compilation.

L’outil vise d’abord la correction orthographique, grammaticale et typographique : accents, accords, ponctuation française, espaces insécables, fautes simples.

Il ne doit pas reformuler massivement le texte sauf demande explicite.

---

## 2. Principe fondamental

Le fichier LaTeX source est la source de vérité.

L’outil ne doit jamais modifier directement :

- les commandes LaTeX ;
- les environnements ;
- les équations ;
- les labels ;
- les références ;
- les citations ;
- les chemins de fichiers ;
- les macros personnalisées ;
- les blocs TikZ, listings, tableaux, figures ou algorithmes.

Règle centrale :

```text
On ne corrige que les feuilles textuelles clairement identifiées.
Tout fragment LaTeX est protégé avant correction.
Toute correction doit être validable par diff.
```

---

## 3. Cas d’usage principal

Commande typique :

```bash
latex-correct fix main.tex --interactive
```

L’outil analyse le projet, extrait les paragraphes corrigeables, puis propose :

```text
Fichier : chapitres/ch1.tex
Paragraphe 12 / 348

Avant :
Ce chapitre presente les differentes methode de modulation.

Après :
Ce chapitre présente les différentes méthodes de modulation.

[a] accepter  [r] refuser  [e] éditer  [i] ignorer  [q] quitter
```

Mode recommandé pour un livre complet :

```bash
latex-correct fix main.tex \
  --providers languagetool,macos,local-llm \
  --model ollama:qwen2.5:7b \
  --llm-mode orthographe \
  --interactive \
  --patch corrections.patch \
  --compile-at-end
```

---

## 4. Plateformes cibles

- macOS ;
- Fedora Linux ;
- Debian/Ubuntu en second temps.

Langage principal : Python 3.12 ou supérieur.

Un petit outil Swift peut être utilisé sur macOS pour accéder au correcteur natif Apple.

---

## 5. Encodage

L’outil doit :

1. détecter l’encodage d’entrée ;
2. convertir en interne en UTF-8 ;
3. signaler les fichiers non UTF-8 ;
4. proposer une normalisation UTF-8 ;
5. préserver les fins de ligne autant que possible.

Commandes :

```bash
latex-correct normalize main.tex --utf8
latex-correct check main.tex --encoding-report
```

---

## 6. Architecture générale

```text
Fichier .tex
   ↓
Loader + normalisation UTF-8
   ↓
Analyse LaTeX simplifiée
   ↓
Arbre syntaxique
   ↓
Extraction des feuilles textuelles
   ↓
Protection des fragments LaTeX inline
   ↓
Correcteurs locaux
   ├── LanguageTool
   ├── TeXtidote
   ├── LTeX / LTeX+ si intégrable
   ├── correcteur macOS
   └── LLM local
   ↓
Fusion des suggestions
   ↓
Diff + validation humaine
   ↓
Réinjection dans le .tex
   ↓
Compilation LaTeX
   ↓
Rapport final
```

---

## 7. Représentation interne

Créer une représentation arborescente simplifiée.

Types de nœuds :

```text
DOCUMENT
COMMAND
ENVIRONMENT
MATH_INLINE
MATH_DISPLAY
COMMENT
TEXT_BLOCK
TEXT_LEAF
PROTECTED
UNKNOWN
```

Structure Python indicative :

```python
class Node:
    id: str
    type: str
    start: int
    end: int
    raw: str
    children: list["Node"]
    correctable: bool
```

Exemple :

```text
DOCUMENT
├── COMMAND: \chapter{...}
│   └── TEXT_LEAF: Introduction générale
├── TEXT_BLOCK
│   └── TEXT_LEAF: Ce chapitre présente...
├── ENVIRONMENT: equation
│   └── PROTECTED
└── TEXT_BLOCK
    └── TEXT_LEAF: Nous pouvons donc conclure...
```

### 7.1 Parseur obligatoire

Le parsing LaTeX repose EXCLUSIVEMENT sur `pylatexenc.latexwalker`. Aucun parseur regex maison n'est autorisé pour les commandes, environnements ou maths. Les expressions régulières sont réservées à la post-extraction (détection d'espaces, tokens, ponctuation).

L'AST `pylatexenc` est mappé sur la structure `Node` ci-dessus via un visiteur défini dans `latex_correct/ast/visitor.py`.

Gestion des macros inconnues :
- une macro non listée dans `[commands.text]` du `latex-correct.toml` est traitée comme `UNKNOWN` ;
- les nœuds `UNKNOWN` ne sont JAMAIS corrigés, leur contenu n'est JAMAIS extrait ;
- en cas de doute, on ne corrige pas. Mieux vaut rater 5 % des corrections que casser 1 % du LaTeX.

---

## 8. Extraction du texte

### 8.1 Zones corrigeables

Corriger uniquement :

- paragraphes hors commandes ;
- titres dans `\chapter{}`, `\section{}`, `\subsection{}` ;
- légendes `\caption{}` ;
- notes `\footnote{}` si option activée ;
- contenu textuel de `\emph{}`, `\textbf{}`, `\textit{}`.

Commandes textuelles configurables :

```latex
\chapter{...}
\section{...}
\subsection{...}
\paragraph{...}
\caption{...}
\footnote{...}
\emph{...}
\textbf{...}
\textit{...}
```

### 8.2 Zones protégées

Ne jamais corriger :

```latex
\label{...}
\ref{...}
\eqref{...}
\pageref{...}
\cite{...}
\autoref{...}
\url{...}
\href{...}{...}
\includegraphics{...}
\input{...}
\include{...}
\bibliography{...}
\bibliographystyle{...}
```

Environnements protégés :

```latex
equation
align
gather
multline
split
matrix
pmatrix
bmatrix
verbatim
lstlisting
minted
tikzpicture
circuitikz
tabular
array
longtable
algorithm
algorithmic
```

Pour `figure` et `table`, ne pas corriger le contenu brut, mais extraire éventuellement `\caption{...}`.

---

## 9. Protection des fragments LaTeX inline

Même dans un paragraphe textuel, il peut rester du LaTeX :

```latex
La tension $u(t)$ est mesurée avec \SI{5}{\volt} dans la figure~\ref{fig:mesure}.
```

Avant correction :

```text
La tension __LATEX_TOKEN_1__ est mesurée avec __LATEX_TOKEN_2__ dans la figure__LATEX_TOKEN_3__.
```

Après correction, réinjection stricte :

```latex
La tension $u(t)$ est mesurée avec \SI{5}{\volt} dans la figure~\ref{fig:mesure}.
```

Sécurités obligatoires :

- tous les tokens doivent être retrouvés ;
- aucun token ne doit être ajouté ;
- l’ordre des tokens doit être conservé ;
- une correction est rejetée si elle supprime ou déplace un token critique.

---

## 10. Correcteurs à intégrer

Chaque correcteur est un fournisseur interchangeable.

Interface indicative :

```python
class CorrectionProvider:
    name: str

    def check(self, text: str, language: str) -> list[Suggestion]:
        ...

    def correct(self, text: str, language: str) -> str | None:
        ...
```

Suggestion :

```python
class Suggestion:
    start: int
    end: int
    original: str
    replacements: list[str]
    message: str
    provider: str
    confidence: float | None
```

### 10.1 LanguageTool local

Fournisseur de base multiplateforme.

Modes possibles :

- serveur LanguageTool local ;
- `language-tool-python` ;
- appel CLI externe.

### 10.2 TeXtidote

Utilisation en audit global ou comme source de diagnostics.

Exemples :

```bash
textidote --check fr --output html main.tex > rapport.html
textidote --check fr --output json main.tex
```

Si la sortie JSON est disponible et stable, convertir les diagnostics en suggestions internes.

### 10.3 LTeX / LTeX+

Prévoir une intégration future via serveur LSP.

Objectif : récupérer les diagnostics LTeX hors VSCode si possible.

Dans une première version, ne pas bloquer le projet sur cette intégration.

### 10.4 Correcteur natif macOS

Sur macOS, utiliser les fonctionnalités de correction/relecture du système Apple, similaires à celles utilisées dans Mail, Notes, Pages, TextEdit et Safari.

**Implémentation** : appel direct à `NSSpellChecker` via `pyobjc`. PAS de binaire Swift externe.

Le module `latex_correct/providers/macos.py` :

1. charge `AppKit` via `pyobjc` ;
2. instancie `NSSpellChecker.sharedSpellChecker()` ;
3. appelle `checkString_range_types_options_inSpellDocumentWithTag_orthography_wordCount_()` ;
4. convertit le résultat en `Suggestion` interne.

Activation :

- automatique si `sys.platform == "darwin"` et si `pyobjc` est installé ;
- désactivé silencieusement sinon (pas d'erreur, juste absent de la liste des providers disponibles).

Installation utilisateur :

```bash
pip install latex-correct[macos]
```

Commandes :

```bash
latex-correct fix main.tex --provider macos
latex-correct fix main.tex --providers macos,languagetool
```

Limites :

- le correcteur macOS ne comprend pas LaTeX ;
- il doit recevoir uniquement du texte déjà nettoyé et protégé par tokens ;
- il est surtout utile pour accents, orthographe simple et typographie courante.

### 10.5 LLM local

L’outil doit pouvoir être branché sur un LLM local.

Backends possibles :

- Ollama ;
- llama.cpp ;
- LM Studio ;
- serveur local compatible API OpenAI ;
- vLLM local en option avancée.

Commandes :

```bash
latex-correct fix main.tex --provider local-llm --model ollama:qwen2.5:7b
latex-correct fix main.tex --providers languagetool,macos,local-llm --llm-mode orthographe
```

Le LLM local ne doit jamais recevoir un fichier complet.

Il reçoit seulement :

- un paragraphe isolé ;
- les fragments LaTeX remplacés par des tokens ;
- une consigne stricte ;
- éventuellement le titre de section courant comme contexte court.

Prompt système :

```text
Tu corriges uniquement l’orthographe, les accents, la grammaire, la typographie et la ponctuation française.
Tu ne reformules pas sauf nécessité grammaticale.
Tu ne changes pas le sens.
Tu ne modifies jamais les marqueurs protégés du type __LATEX_TOKEN_12__.
Tu conserves exactement tous les marqueurs présents.
Tu ne supprimes aucun marqueur.
Tu n’ajoutes aucun commentaire.
Tu retournes uniquement le texte corrigé.
```

Modes disponibles pour `latex-correct fix` (batch autorisé) :

```bash
--llm-mode orthographe   # défaut
--llm-mode style-leger
```

Le mode `reformulation` n'est PAS disponible via `fix`. Il fait l'objet d'une commande dédiée non-batch (voir §10.6).

Garde-fous quantifiés après réponse LLM :

**Mode `orthographe`** (défaut, strict) :

1. tous les tokens `__LATEX_TOKEN_N__` présents en entrée doivent être présents en sortie, dans le même ordre ;
2. distance de Levenshtein normalisée entre entrée et sortie (hors tokens) ≤ 0.25 ;
3. ratio `longueur_sortie / longueur_entrée` ∈ [0.85, 1.20] ;
4. aucune ligne entièrement nouvelle (absente de l'entrée) ne doit apparaître en sortie ;
5. diff affiché systématiquement avant écriture.

**Mode `style-leger`** (seuils relâchés) :

- Levenshtein normalisée ≤ 0.45 ;
- ratio longueur ∈ [0.70, 1.40] ;
- contrainte tokens identique au mode orthographe.

**Mode `reformulation`** :

- AUCUN seuil automatique ;
- validation humaine obligatoire pour CHAQUE paragraphe ;
- commande séparée (voir ci-dessous), jamais accessible via `fix --mode reformulation` ;
- enregistrement systématique dans `reports/reformulations/`.

Toute réponse violant un garde-fou est rejetée sans modification du fichier source.

### 10.6 Mode reformulation — commande dédiée

Le mode `reformulation` n'est PAS un mode batch.

Contraintes obligatoires :

- ne s'applique qu'à UN paragraphe à la fois, sélectionné explicitement (pas de `--all`, pas de globbing) ;
- nécessite validation humaine systématique avant écriture ;
- enregistre original + reformulation dans `reports/reformulations/` avec timestamp et modèle utilisé ;
- refuse de s'exécuter si `--batch` ou `--non-interactive` est passé.

Commande dédiée :

```bash
latex-correct reformulate sources/ch1.tex --paragraph 42
```

Il n'existe PAS de variante `latex-correct fix --mode reformulation` applicable à un fichier entier.

### 10.7 Surcharge des prompts

Les prompts par défaut sont embarqués dans le package Python (`latex_correct/prompts/`).

Surcharge possible :

```bash
latex-correct fix main.tex --prompt-dir chemin/vers/prompts/
```

Le dossier doit contenir les fichiers attendus (`system-orthographe.md`, `system-style-leger.md`, etc.). Les fichiers manquants retombent sur les prompts par défaut.

---

## 11. Configuration projet

Fichier `latex-correct.toml` :

```toml
[language]
default = "fr"

[encoding]
normalize_utf8 = true

[providers]
default = ["languagetool", "macos"]

[llm]
backend = "ollama"
model = "qwen2.5:7b"
mode = "orthographe"

[commands.text]
chapter = [1]
section = [1]
subsection = [1]
caption = [1]
footnote = [1]
emph = [1]
textbf = [1]
textit = [1]

[commands.ignore]
label = "all"
ref = "all"
eqref = "all"
cite = "all"
url = "all"
href = "all"
includegraphics = "all"

[environments.ignore]
items = [
  "equation",
  "align",
  "verbatim",
  "lstlisting",
  "minted",
  "tikzpicture",
  "circuitikz",
  "tabular"
]

[terms]
allow = [
  "GEII",
  "Nyquist",
  "Laplace",
  "CoppeliaSim",
  "ROS2",
  "Sallen-Key",
  "PWM",
  "CAN",
  "UART"
]

[latex]
compile = "latexmk -pdf -interaction=nonstopmode main.tex"
```

Note sur la dérivation depuis `book.toml` :

Si le projet utilise `bookai` (plateforme parente), le fichier `latex-correct.toml` peut être généré automatiquement à partir de la section `[correction]` du `book.toml` racine, via la commande `bookai sync-config`. La dérivation est unidirectionnelle : `book.toml` → `latex-correct.toml`. Éditer `latex-correct.toml` ne modifie pas `book.toml`.

En usage standalone (sans bookai), `latex-correct.toml` est autonome et édité directement.

---

## 12. Réinjection dans le document `.tex`

Après validation, l’outil réinjecte uniquement les textes corrigés dans les plages textuelles correspondantes.

Il doit préserver :

- les commandes ;
- les environnements ;
- les commentaires ;
- les mathématiques ;
- les labels ;
- les citations ;
- les retours à la ligne autant que possible.

Modes de sortie :

```bash
--write
--patch corrections.patch
--output-dir corrected/
--backup
```

La méthode recommandée est le patch Git :

```bash
latex-correct fix main.tex --interactive --patch corrections.patch
```

---

## 12 bis. Mémoire des décisions humaines

L'outil maintient un fichier `.latex-correct/decisions.json` à la racine du projet :

```json
{
  "ignored": [
    {
      "text_hash": "sha256:...",
      "original": "presente",
      "suggestion": "présente",
      "provider": "languagetool",
      "decided_at": "2026-05-22T14:32:00"
    }
  ],
  "accepted_terms": ["GEII", "Nyquist", "Sallen-Key"]
}
```

Une suggestion identique (même hash de paragraphe + même position + même remplacement) n'est plus reproposée lors d'un run ultérieur.

Les `accepted_terms` alimentent automatiquement la section `[terms.allow]` du `latex-correct.toml`.

Commandes :

```bash
latex-correct decisions list
latex-correct decisions clear
latex-correct decisions export-allowlist
```

Ce fichier doit être versionné dans Git pour partager les décisions entre contributeurs d'un même projet.

---

## 13. Sécurité Git

Avant toute écriture, vérifier :

```bash
git status --porcelain
```

Si le dépôt n’est pas propre, refuser l’écriture automatique sauf option explicite :

```bash
--force
--no-git-check
```

Par défaut :

```bash
--require-clean-git
```

---

## 14. Recompilation LaTeX

Après réinjection, l’outil doit pouvoir recompiler le document.

Commandes :

```bash
latex-correct fix main.tex --compile-at-end
latex-correct fix main.tex --compile-after-each-file
```

Compilation par défaut :

```bash
latexmk -pdf -interaction=nonstopmode main.tex
```

Si la compilation échoue, afficher :

- fichier concerné ;
- extrait de l’erreur LaTeX ;
- dernière correction appliquée si identifiable ;
- commande de compilation ;
- conseil de retour arrière via Git ou patch.

---

## 15. Interface CLI souhaitée

Commandes :

```bash
latex-correct check main.tex
latex-correct fix main.tex --interactive
latex-correct report main.tex --html rapport.html
latex-correct normalize main.tex --utf8
latex-correct config init
```

Exemples :

```bash
latex-correct check main.tex --lang fr
latex-correct fix chapitres/ch1.tex --interactive
latex-correct fix main.tex --patch corrections.patch
latex-correct report main.tex --provider textidote --html rapport.html
```

Exemple complet :

```bash
latex-correct fix main.tex \
  --providers languagetool,macos,local-llm \
  --model ollama:qwen2.5:7b \
  --llm-mode orthographe \
  --interactive \
  --patch corrections.patch \
  --compile-at-end
```

---

## 16. Interface TUI possible

À moyen terme, utiliser `textual` ou `rich`.

Vue souhaitée :

```text
┌──────────────────────────────────────────────────────────┐
│ chapitre1.tex — paragraphe 45 / 348                      │
├──────────────────────────────────────────────────────────┤
│ AVANT                                                    │
│ Ce chapitre presente les differentes methode...          │
├──────────────────────────────────────────────────────────┤
│ APRÈS                                                    │
│ Ce chapitre présente les différentes méthodes...         │
├──────────────────────────────────────────────────────────┤
│ [A]ccepter  [R]efuser  [E]diter  [I]gnorer  [Q]uitter    │
└──────────────────────────────────────────────────────────┘
```

---

## 17. Dépendances proposées

```toml
[project]
requires-python = ">=3.12"
dependencies = [
  "typer",
  "rich",
  "pydantic",
  "charset-normalizer",
  "language-tool-python",
  "pylatexenc",
  "tomli-w",
  "unidiff"
]

[project.optional-dependencies]
tui = ["textual"]
llm = ["httpx"]
macos = ["pyobjc"]
dev = ["pytest", "ruff", "mypy", "black"]
```

---

## 18. Stratégie de développement

### Version 0.1

- CLI Python ;
- détection UTF-8 ;
- extraction naïve mais prudente des paragraphes ;
- protection des maths inline et commandes courantes ;
- LanguageTool local ;
- diff interactif ;
- patch de sortie.

### Version 0.2

- configuration TOML ;
- meilleure gestion des macros ;
- TeXtidote en audit ;
- recompilation LaTeX ;
- sécurité Git.

### Version 0.3

- correcteur macOS via Swift ou PyObjC ;
- dictionnaire projet ;
- gestion des termes techniques.

### Version 0.4

- LLM local via Ollama ;
- modes `orthographe`, `style-leger`, `reformulation` ;
- vérification stricte des tokens.

### Version 0.5

- TUI avec validation confortable ;
- statistiques ;
- rapport HTML ;
- traitement multi-fichiers depuis `main.tex`.

---

## 19. Tests indispensables

Le corpus de test est explicite et exhaustif. Il sert de référence de non-régression.

Structure obligatoire :

```text
tests/fixtures/latex/
├── 01_simple_accents.tex          # 20 lignes, accents manquants
├── 02_inline_math.tex             # paragraphes avec $...$
├── 03_refs_cites.tex              # \ref, \cite, \eqref
├── 04_sections_captions.tex       # \section, \caption
├── 05_tikz_protected.tex          # bloc tikzpicture intact
├── 06_lstlisting_protected.tex    # code inline
├── 07_unknown_macros.tex          # \mamacro{...}
├── 08_non_utf8.tex                # latin-1
├── 09_long_chapter.tex            # 500 lignes réelles
└── 10_real_book_excerpt.tex       # extrait anonymisé du livre cible

tests/fixtures/gold/
├── 01_simple_accents.expected.tex # version corrigée attendue
├── 02_inline_math.expected.tex
├── ...
```

Chaque paire `(input, expected)` constitue un test de non-régression. La commande `pytest -k golden` doit passer à 100 %.

Tests obligatoires en plus du corpus :

- texte simple avec accents manquants ;
- texte avec maths inline préservés ;
- texte avec `\ref`, `\cite`, `\label` non modifiés ;
- section et caption corrigées, environnements protégés ;
- tableaux, listings, TikZ non touchés ;
- macros inconnues laissées telles quelles ;
- fichier non UTF-8 détecté et signalé ;
- compilation `latexmk` réussie après réinjection ;
- rejet d'une correction LLM qui supprime ou déplace un token.

Exemple de paire :

Input `tests/fixtures/latex/02_inline_math.tex` :

```latex
Ce chapitre presente les differentes methode de mesure.
La tension $u(t)$ est de \SI{5}{\volt}, voir la figure~\ref{fig:test}.
```

Expected `tests/fixtures/gold/02_inline_math.expected.tex` :

```latex
Ce chapitre présente les différentes méthodes de mesure.
La tension $u(t)$ est de \SI{5}{\volt}, voir la figure~\ref{fig:test}.
```

---

## 20. Contraintes non négociables

- Pas de correction automatique globale sans diff.
- Pas d’envoi d’un livre complet à un LLM.
- Pas de modification des commandes LaTeX.
- Pas de modification des labels/références/citations.
- Pas d’écriture si le dépôt Git n’est pas propre, sauf option explicite.
- Toute correction issue d’un LLM local doit être vérifiée par tokens protégés.
- La compilation LaTeX doit pouvoir être lancée après correction.
- Le mode par défaut doit être conservateur.

---

## 20 bis. Critères de succès v0.1

La version 0.1 est considérée comme livrée si l'ensemble des critères ci-dessous est validé.

**Performance** :

- traitement d'un fichier `.tex` de 1000 lignes en < 30 secondes (LanguageTool local, hors démarrage serveur) ;
- mémoire < 500 Mo pour un projet de 10 000 lignes.

**Qualité** :

- 0 % de compilation cassée sur le corpus de test après réinjection ;
- ≥ 95 % des fautes triviales détectées (accents, accords simples) sur le corpus gold-standard `tests/fixtures/gold/` ;
- 0 token `__LATEX_TOKEN_*__` perdu ou dupliqué.

**Robustesse** :

- aucun crash sur les 50 fichiers du corpus `tests/fixtures/latex/` ;
- refus propre (exit code ≠ 0, message clair) si :
  - encodage non détecté ;
  - `pylatexenc` lève une exception ;
  - dépôt Git non propre sans `--allow-dirty`.

---

## 21. Prompt de développement pour agent IA

Tu dois développer un outil Python nommé `latex-correct`.

L’objectif est de corriger localement des fichiers LaTeX longs sans casser la structure LaTeX. L’outil extrait les paragraphes de texte naturel, protège tous les fragments LaTeX, applique des correcteurs locaux, propose un diff interactif, réinjecte les corrections validées, puis recompile le document.

Respecte strictement les règles suivantes :

1. Ne modifie jamais les commandes LaTeX.
2. Ne modifie jamais les maths.
3. Ne modifie jamais les labels, références, citations, chemins de fichiers ou macros inconnues.
4. Travaille uniquement sur les feuilles textuelles.
5. Protège tous les fragments LaTeX par tokens avant correction.
6. Vérifie que tous les tokens sont conservés après correction.
7. Utilise LanguageTool local comme premier fournisseur.
8. Prévois TeXtidote comme fournisseur d’audit.
9. Prévois un fournisseur macOS utilisant le correcteur natif Apple.
10. Prévois un fournisseur LLM local via Ollama ou API locale compatible OpenAI.
11. Le LLM local ne reçoit jamais un fichier complet, seulement un paragraphe protégé.
12. Le mode par défaut est `orthographe`, pas reformulation.
13. Toute correction doit être affichée en diff avant acceptation.
14. L’écriture directe est interdite si Git n’est pas propre.
15. Après réinjection, l’outil doit pouvoir lancer `latexmk` et signaler toute erreur.

Commence par une version minimale robuste : CLI, extraction prudente, protection des tokens, LanguageTool, diff interactif, sortie patch.

---

## 22. Intégration en tant que bibliothèque Python

`latex-correct` est publié sur PyPI comme paquet autonome et expose une API Python stable pour les outils tiers (notamment `bookai`).

API publique :

```python
from latex_correct import Project, CorrectionSession

project = Project.from_path("sources/tome-1/main.tex")
session = CorrectionSession(
    project,
    providers=["languagetool", "macos"],
    mode="orthographe",
    interactive=False,  # pour pilotage programmatique
)

for suggestion in session.iter_suggestions():
    if my_logic(suggestion):
        session.accept(suggestion)
    else:
        session.reject(suggestion)

session.apply()    # réinjection + écriture
session.compile()  # latexmk
```

Garanties de stabilité :

- l'API publique suit semver à partir de v1.0 ;
- avant v1.0, breaking changes autorisés mais documentés dans `CHANGELOG.md` ;
- les modules non préfixés par `_` sont considérés publics ;
- les modules `_internal` peuvent changer sans préavis.

Articulation avec `bookai` :

- `latex-correct` et `bookai` sont deux paquets séparés, dans deux dépôts séparés ;
- `bookai` dépend de `latex-correct` (déclaré dans `pyproject.toml`) ;
- `latex-correct` ne dépend jamais de `bookai`.

Dérivation de configuration :

- `latex-correct.toml` peut être généré à partir d'un `book.toml` parent par `bookai sync-config` ;
- si `latex-correct.toml` existe déjà, il est respecté ;
- `latex-correct` reste utilisable en standalone sans `bookai` ni `book.toml`.

