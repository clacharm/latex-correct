"""Chargement et validation de la configuration latex-correct.toml.

Le fichier est cherché à plusieurs emplacements (du plus prioritaire au moins) :

    1. chemin explicite passé à load_config()
    2. ./latex-correct.toml dans le répertoire courant
    3. parent direct du fichier .tex traité

Si aucun n'existe, une configuration par défaut est retournée.
"""

from __future__ import annotations

import logging
import tomllib
from pathlib import Path

from pydantic import BaseModel, Field

from latex_correct.errors import LatexCorrectError

logger = logging.getLogger(__name__)


class LanguageConfig(BaseModel):
    """Section [language]."""

    default: str = "fr"


class EncodingConfig(BaseModel):
    """Section [encoding]."""

    normalize_utf8: bool = True


class ProvidersConfig(BaseModel):
    """Section [providers]."""

    default: list[str] = Field(default_factory=lambda: ["languagetool"])


class TermsConfig(BaseModel):
    """Allowlist de termes techniques jamais corrigés.

    Deux sources possibles :
        - `allow` : liste inline.
        - `allow_files` : fichiers texte (un terme par ligne, # = commentaire).

    L'allowlist effective est l'union des deux.
    """

    allow: list[str] = Field(default_factory=list)
    allow_files: list[str] = Field(default_factory=list)


class LLMConfig(BaseModel):
    """Section [llm]."""

    backend: str = "ollama"
    model: str = "qwen2.5:7b"
    mode: str = "orthographe"


class LatexCompileConfig(BaseModel):
    """Section [latex]."""

    compile: str = "latexmk -pdf -interaction=nonstopmode main.tex"


class LatexCorrectConfig(BaseModel):
    """Configuration complète d'un projet latex-correct."""

    language: LanguageConfig = Field(default_factory=LanguageConfig)
    encoding: EncodingConfig = Field(default_factory=EncodingConfig)
    providers: ProvidersConfig = Field(default_factory=ProvidersConfig)
    terms: TermsConfig = Field(default_factory=TermsConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    latex: LatexCompileConfig = Field(default_factory=LatexCompileConfig)

    def resolve_allowlist(self, base_dir: Path) -> set[str]:
        """Calcule l'allowlist effective en fusionnant inline + fichiers externes.

        Args:
            base_dir : répertoire de référence pour résoudre les chemins
                relatifs de `allow_files`.

        Returns:
            Set de termes (sensibles à la casse) à ne jamais corriger.
        """
        result: set[str] = set(self.terms.allow)
        for rel in self.terms.allow_files:
            p = (base_dir / rel).resolve() if not Path(rel).is_absolute() else Path(rel)
            if not p.exists():
                logger.warning("Fichier allowlist introuvable : %s", p)
                continue
            for line in p.read_text(encoding="utf-8").splitlines():
                term = line.split("#", 1)[0].strip()
                if term:
                    result.add(term)
        return result


def find_config(start: Path) -> Path | None:
    """Cherche un latex-correct.toml en remontant depuis `start`.

    Args:
        start : fichier ou répertoire de départ.

    Returns:
        Chemin du `latex-correct.toml` trouvé, ou None.
    """
    p = start if start.is_dir() else start.parent
    for candidate in [p, *p.parents]:
        toml = candidate / "latex-correct.toml"
        if toml.is_file():
            return toml
    return None


def load_config(path: Path | None = None) -> LatexCorrectConfig:
    """Charge la configuration depuis un fichier TOML.

    Args:
        path : chemin explicite du fichier latex-correct.toml.
            Si None, utilise les valeurs par défaut.

    Returns:
        Configuration validée.

    Raises:
        LatexCorrectError : si le fichier existe mais est invalide.
    """
    if path is None:
        return LatexCorrectConfig()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise LatexCorrectError(f"Lecture impossible de {path} : {exc}") from exc
    try:
        return LatexCorrectConfig.model_validate(data)
    except Exception as exc:
        raise LatexCorrectError(f"Configuration {path} invalide : {exc}") from exc
