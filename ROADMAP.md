# ROADMAP — latex-correct

## ✅ Versions livrées

### v0.1 — Pipeline minimal
- [x] Scaffold projet (Python 3.12+, uv, Ruff, mypy strict, pytest)
- [x] tokens : protection/restauration fragments LaTeX
- [x] Visiteur pylatexenc → arbre Node
- [x] Provider LanguageTool
- [x] Assemblage paragraphes
- [x] CLI `check` end-to-end
- [x] Allowlist configurable
- [x] `fix --interactive` + `apply()` + decisions persistées
- [x] CHANGELOG, README, ROADMAP, tag v0.1.0

### v0.2 — Providers étendus
- [x] Provider macOS (NSSpellChecker via pyobjc)
- [x] Provider TeXtidote (commande `report --html`)
- [x] Git safety (`--require-clean-git` / `--allow-dirty`)
- [x] Recompilation `--compile-at-end`
- [x] Polish CLI (Rich tables, panels, --verbose)

### v0.3 — LLM local + reformulate
- [x] Provider Ollama (httpx)
- [x] Garde-fous Levenshtein + ratio longueur
- [x] Commande `reformulate <fichier> --paragraph N`
- [x] v0.3.1 : helper public `run_interactive_fix_loop` pour bookai

### v0.4 — Robustesse production
- [x] Multi-fichiers `\input` / `\include` (--follow-input)
- [x] Stats étendues (par provider, par type de message)
- [x] Rapport HTML par session (--session-report)
- [x] v0.4.1 : choix numérotés [1-9] + édition manuelle [e] + picky LT
- [x] v0.4.2 : **tolerant_parsing=True** (fix bug lstlisting+$)

---

## 🟩 Features programmées restantes

| Version | Feature | Effort |
|---------|---------|--------|
| v0.5 | API `Project.reload_source()` (pour édition sans redémarrer côté bookai) | medium |
| v0.5 | Mode batch de décisions (refactor : decisions buffered, apply en bloc) | medium |
| v0.5 | Stream stdout latexmk pour bookai compile streamé | small |
| v0.6 | Filtre regex anti-faux-positifs picky LT | small |
| v0.6 | Provider LTeX/LTeX+ via LSP (si intégration faisable) | gros |
| v1.0 | ✅ 2026-10-22 — API publique figée (`docs/api.md`, test de surface), semver strict, wheel sur la release GitHub (PyPI abandonné) | fait |

---

## ❌ Retirées

- ~~**TUI Textual**~~ — décision utilisateur (2026-05-25) : la GUI web de bookai couvre les besoins. Pas de duplication.

---

## 🔗 Inter-dépendance avec bookai

- bookai dépend de `latex-correct >= 0.4.2`
- v0.5 nécessaire pour bookai v0.9 (F1 édition sans redémarrer)

---

## Backlog (idées, non priorisé)

- Intégration LTeX/LTeX+ via LSP
- Cache SQLite des décisions et des corrections (pour très gros projets)
- Diff Git produit en sortie au lieu de réécriture directe (`--patch`)
- Mode parallèle multi-feuilles via `asyncio`
- Bouton « tout accepter pour ce provider »
- Statistiques par type de faute (orthographe / typo / accord / répétition)
