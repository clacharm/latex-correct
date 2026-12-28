# Contribuer à latex-correct

## Préparer le poste

Il faut Python 3.12 ou plus, [uv](https://docs.astral.sh/uv/) et Git. Java est nécessaire pour LanguageTool.

```bash
git clone https://github.com/clacharm/latex-correct.git
cd latex-correct
uv sync --all-extras --dev
uv run pre-commit install
uv run pre-commit install --hook-type pre-push
```

## Contrôles

`scripts/ci.sh` lance tout :

1. `uv run ruff check .` et `uv run ruff format --check .`
2. `uv run mypy src/` (mode strict)
3. `uv run pytest -m "not slow"`

Ruff et mypy tournent aussi à chaque commit. `scripts/ci.sh` tourne à chaque push et le bloque en cas d'échec.

Marqueurs de tests : `unit`, `integration` (peut demander `latexmk`), `slow` et `golden` (non-régression).

## Règles du projet

- Une correction ne doit jamais modifier une commande LaTeX, une formule ou une référence. Tout changement de la
  protection par jetons vient avec un test.
- L'API publique est décrite dans [docs/api.md](docs/api.md). Aucun nom n'est retiré ni renommé sans version majeure.
- Tout changement visible est noté dans [CHANGELOG.md](CHANGELOG.md).

## Branches et commits

La branche principale est `main`. Pour une contribution extérieure, ouvrir une *pull request* vers `main`.
Messages de commit en français, au format `type(domaine): description`, par exemple
`feat(api): v1.0.0 — API publique figée`.
