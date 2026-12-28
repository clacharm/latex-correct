---
nom: latex-correct
resume: Correcteur local d'orthographe, de grammaire et de typographie pour documents LaTeX, qui ne modifie jamais les commandes. Moteur de bookai.
categorie: outil
etat: utilisé
niveau: 2
version: 1.0.0
prochaine_etape: Faire tourner les contrôles en CI sur GitHub, où se trouve maintenant le dépôt principal.
verifie_le: 2026-12-28
---

# latex-correct : fiche d'état

## À quoi il sert

Corriger un fichier `.tex` sans casser sa structure. Le programme extrait le texte, protège les commandes, les formules
et les références, interroge un ou plusieurs correcteurs, puis ne réinjecte que les corrections acceptées.

Deux usages : la commande `latex-correct`, et la bibliothèque Python qu'utilise
[bookai](https://github.com/clacharm/bookai). Il n'a pas d'interface graphique : c'est le rôle de bookai. Windows n'est
pas pris en charge.

Correcteurs disponibles : LanguageTool (local, Java), le correcteur de macOS et un modèle local par Ollama. TeXtidote
sert à l'audit.

## Où il en est

**Fait** : version 1.0.0. L'API publique est stable et décrite dans [api.md](api.md). Commandes `check`, `fix`,
`reformulate`, `report`, `config`, `decisions` et `normalize`.

**En cours** : rien de visible dans le dépôt. Le seul commit public date du 12 décembre 2026.

**Reste à faire** : la [feuille de route](../ROADMAP.md) garde des idées non datées, dont l'intégration de LTeX, un
filtre des faux positifs du mode strict et la sortie sous forme de diff.

## Technique

Python 3.12 ou plus, Typer, Pydantic, pylatexenc, language-tool-python, httpx. Pas de base de données : les décisions
sont gardées dans `.latex-correct/decisions.json`, à côté du document.

| Dossier | Contenu |
|---|---|
| `src/latex_correct/ast/` | lecture du LaTeX |
| `src/latex_correct/providers/` | correcteurs |
| `src/latex_correct/api.py` | API publique |
| `tests/` | tests unitaires et d'intégration |

## Lancer et tester

```bash
uv sync --all-extras --dev
uv run latex-correct check chapitre.tex
uv run latex-correct fix chapitre.tex --interactive
scripts/ci.sh        # Ruff, mypy, pytest
```

## Dépôts et mise en service

- `origin` (GitHub, public) : dépôt principal, branche `main`, étiquette `v1.0.0`.
- `forge` (GitLab de l'université) : ancien historique, arrêté au 22 octobre 2026 au dernier relevé local. Il ne
  partage pas de commit avec le dépôt public.
- `archive` (GitHub, privé) : historique d'avant la publication.

Le paquet se télécharge depuis la [version GitHub](https://github.com/clacharm/latex-correct/releases). La publication
sur PyPI a été abandonnée le 22 octobre 2026.

## Documents

| Document | Présent |
|---|---|
| README | oui, [README.md](../README.md) |
| CHANGELOG | oui, [CHANGELOG.md](../CHANGELOG.md) |
| CONTRIBUTING | oui, [CONTRIBUTING.md](../CONTRIBUTING.md) |
| LICENSE | oui, MIT, [LICENSE](../LICENSE) |
| Spécifications | oui, [fonctionnelle](spec_fonctionnelle.md) et [technique](spec_technique.md) |

## Points à surveiller

- Le seul fichier de CI est `.gitlab-ci.yml`, alors que le dépôt principal est sur GitHub : aucun contrôle automatique
  n'y tourne. Les contrôles se font sur le poste, au commit et au push.
- gitleaks n'est ni dans pre-commit ni en CI, alors que le dépôt est public.
- La feuille de route est en partie dépassée : elle classe encore des points « v0.5 » et « v0.6 » après la 1.0.
- bookai utilise ce dépôt en version source dans le dossier voisin : un changement ici agit aussitôt sur bookai en
  développement.

## Historique de la fiche

- 2026-12-28 : création.
