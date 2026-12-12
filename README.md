# latex-correct

Correcteur local intelligent pour documents LaTeX : orthographe, grammaire,
typographie française — **sans jamais casser la structure LaTeX**.

Les commandes, équations, références (`\ref`, `\eqref`), citations (`\cite`),
labels et environnements protégés (équations, code, TikZ, tableaux, etc.)
ne sont jamais modifiés.

## Pourquoi

Les correcteurs grand public (LanguageTool, correcteur macOS, LLM) ignorent
LaTeX et cassent souvent la structure du document. `latex-correct` :

1. Parse le `.tex` avec `pylatexenc` (parseur LaTeX dédié).
2. Extrait uniquement les paragraphes de **texte naturel**.
3. Protège les fragments LaTeX inline (maths, `\ref`, `\emph`...) via tokens.
4. Envoie le texte protégé à un ou plusieurs providers de correction.
5. Permet de valider chaque correction interactivement.
6. Réinjecte les corrections validées sans toucher au LaTeX.

## Installation

Pré-requis : Python 3.12+, [`uv`](https://docs.astral.sh/uv/) recommandé.

Depuis le wheel de la [dernière release GitHub](https://github.com/clacharm/latex-correct/releases) :

```bash
uv tool install ./latex_correct-*.whl
# ou
pipx install ./latex_correct-*.whl
```

Extras optionnels :

```bash
pipx install "latex-correct[macos]"   # correcteur natif macOS via pyobjc (v0.2+)
pipx install "latex-correct[tui]"     # interface Textual (v0.4+)
```

## Utilisation

### Lister les suggestions sans modifier

```bash
latex-correct check chapitre.tex
```

Sortie type :

```
@5204 languagetool 'trajete' → trajet, trajets  (Faute de frappe possible trouvée.)
@7669 languagetool ' mais' → ', mais'  (Une virgule est conseillée dans ce contexte.)
@10944 languagetool 'multi-trajets' → multitrajets  (Le préfixe « multi » est généralement associé au terme qu'il précède.)
```

### Corriger interactivement

```bash
latex-correct fix chapitre.tex --interactive
```

Pour chaque suggestion : `[a]ccept / [r]eject / [i]gnore / [q]uit`.
Les rejets sont mémorisés dans `.latex-correct/decisions.json` et ne
seront plus reproposés au prochain run.

Options utiles :

```bash
latex-correct fix chapitre.tex --backup       # garde un .bak du fichier original
latex-correct fix chapitre.tex --dry-run      # n'écrit pas, affiche seulement
latex-correct fix chapitre.tex --providers languagetool  # provider explicite
latex-correct fix chapitre.tex --picky        # règles strictes LT (a/à, ce/se, etc.)
```

Pour chaque suggestion, les replacements sont **numérotés** :

```
[1] première suggestion (acceptée par défaut avec [a])
[2] deuxième
[3] troisième
```

Touches disponibles :

- `a` accepte la suggestion par défaut `[1]` ;
- `1`..`9` accepte le replacement numéroté correspondant ;
- `e` permet de saisir une correction manuelle (les tokens LaTeX sont
  vérifiés) ;
- `r` rejette (mémorisé dans `decisions.json`) ;
- `i` ignore juste cette fois ;
- `q` quitte la boucle.

### Providers disponibles

| Provider | Description | Activation |
|---|---|---|
| `languagetool` | LanguageTool local (Java) — par défaut. | toujours dispo |
| `macos` | NSSpellChecker Apple (Mail/Notes/Safari). | macOS + extra `[macos]` |
| `local-llm` | LLM local via Ollama. | nécessite Ollama qui tourne |

Pour utiliser plusieurs providers en cascade :

```bash
latex-correct fix livre.tex --providers languagetool,macos --picky
```

`--picky` active le mode strict de LanguageTool (détecte `a` → `à`,
`ce` → `se`, accord de participes, etc.).

Sur macOS, installer l'extra pyobjc pour profiter de NSSpellChecker :

```bash
uv add 'latex-correct[macos]'      # ou : pip install 'latex-correct[macos]'
```

### Configurer une allowlist de termes techniques

Beaucoup d'acronymes (`HF`, `BF`, `RF`, `GEII`...) génèrent du bruit dans
LanguageTool. Crée un `latex-correct.toml` à la racine de ton projet :

```bash
latex-correct config init
```

Puis édite la section `[terms]` :

```toml
[terms]
allow = ["GEII", "Nyquist", "Sallen-Key", "PWM"]
allow_files = ["vocabulaire-radio.txt"]
```

Le fichier `vocabulaire-radio.txt` contient un terme par ligne :

```
# Acronymes radio
HF
BF
RF
AGC
PTT
```

Le fichier `latex-correct.toml` est cherché automatiquement dans le
répertoire du fichier `.tex` et ses parents, ou peut être passé en
explicite via `--config`.

## API Python

`latex-correct` peut être utilisé comme bibliothèque (par exemple par
[`bookai`](https://github.com/clacharm/bookai)) :

```python
from latex_correct import Project, CorrectionSession

project = Project.from_path("chapitre.tex")
session = CorrectionSession(
    project=project,
    providers=["languagetool"],
    allowlist=frozenset({"GEII", "HF", "BF"}),
)

for swc in session.iter_suggestions():
    print(swc.paragraph.start, swc.suggestion.original, "→", swc.suggestion.replacements)
    if my_decision(swc):
        session.accept(swc)
    else:
        session.reject(swc)

session.apply(backup=True)   # écriture atomique + .bak
session.close()
```

L'API publique est **stable depuis la v1.0** (SemVer : pas de retrait ni de
renommage avant une 2.0). Référence complète : [`docs/api.md`](./docs/api.md).

## Garanties de sécurité LaTeX

Aucune correction ne peut :

- modifier une commande LaTeX (sauf le contenu textuel des commandes
  marquées textuelles : `\chapter`, `\section`, `\emph`, `\caption`...) ;
- modifier `\ref`, `\eqref`, `\pageref`, `\autoref` ;
- modifier `\cite`, `\citet`, `\citep` ;
- modifier `\label`, `\url`, `\href`, `\includegraphics`, `\input`, `\include` ;
- modifier le contenu d'un environnement maths (`equation`, `align`, etc.) ;
- modifier `verbatim`, `lstlisting`, `minted`, `tikzpicture`, `circuitikz`,
  `tabular`, `array`, `longtable`, `algorithm`, etc.

Les fragments inline (maths `$...$`, références, tildes insécables `~`)
sont protégés par tokens avant envoi au correcteur. Si une réponse altère
les tokens, la correction est **rejetée**.

## Statut et limitations

v1.0 : pipeline complet (`check`, `fix`, `reformulate`, `report`, `config`,
`decisions`, `normalize`) avec providers LanguageTool / macOS NSSpellChecker /
Ollama LLM local (streaming) / TeXtidote (audit), API Python stable. Voir
[`CHANGELOG.md`](./CHANGELOG.md) et [`ROADMAP.md`](./ROADMAP.md).

Hors périmètre : interface graphique (c'est le rôle de
[bookai](https://github.com/clacharm/bookai)), support Windows.

## Développement

```bash
git clone https://github.com/clacharm/latex-correct.git
cd latex-correct
uv sync --all-extras --dev
uv run pytest -m "not slow"
uv run latex-correct --help
```

## Spécifications

Les spécifications de référence sont versionnées dans ce repo, dans `docs/` :

- [`docs/spec_fonctionnelle.md`](./docs/spec_fonctionnelle.md) : spec fonctionnelle (extraction, providers, garde-fous, CLI).
- [`docs/spec_technique.md`](./docs/spec_technique.md) : spec technique figée (stack, conventions, CI, packaging).
- [`docs/api.md`](./docs/api.md) : référence de l'API Python publique (v1, SemVer).

## Licence

MIT — voir [`LICENSE`](./LICENSE).
