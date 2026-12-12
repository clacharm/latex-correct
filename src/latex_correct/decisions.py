"""Persistance des décisions humaines : .latex-correct/decisions.json.

Stocke les suggestions rejetées et ignorées pour ne pas reproposer la même
chose au prochain run. Format JSON volontairement simple, versionnable.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Self

logger = logging.getLogger(__name__)

DECISIONS_DIR = ".latex-correct"
DECISIONS_FILE = "decisions.json"


@dataclass(frozen=True)
class IgnoredDecision:
    """Une suggestion qui a été refusée ou ignorée par l'utilisateur."""

    text_hash: str  # sha256 du source_slice du paragraphe
    original: str
    suggestion: str  # le replacement qui avait été proposé
    provider: str
    decided_at: str  # ISO timestamp UTC


@dataclass
class DecisionLog:
    """Journal des décisions humaines, persisté en JSON."""

    ignored: list[IgnoredDecision] = field(default_factory=list)
    accepted_terms: list[str] = field(default_factory=list)

    @classmethod
    def load(cls, project_root: Path) -> Self:
        """Charge le journal depuis project_root/.latex-correct/decisions.json.

        Si absent, retourne un journal vide. Si invalide, log un warning
        et retourne un journal vide.
        """
        path = project_root / DECISIONS_DIR / DECISIONS_FILE
        if not path.is_file():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("decisions.json invalide, journal réinitialisé : %s", exc)
            return cls()
        ignored = [IgnoredDecision(**entry) for entry in data.get("ignored", []) if isinstance(entry, dict)]
        accepted_terms = list(data.get("accepted_terms", []))
        return cls(ignored=ignored, accepted_terms=accepted_terms)

    def save(self, project_root: Path) -> Path:
        """Sauvegarde atomique du journal dans project_root/.latex-correct/."""
        out_dir = project_root / DECISIONS_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / DECISIONS_FILE
        tmp = out.with_suffix(".json.tmp")
        payload = {
            "ignored": [
                {
                    "text_hash": d.text_hash,
                    "original": d.original,
                    "suggestion": d.suggestion,
                    "provider": d.provider,
                    "decided_at": d.decided_at,
                }
                for d in self.ignored
            ],
            "accepted_terms": list(self.accepted_terms),
        }
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(out)
        return out

    def record_ignored(self, paragraph_source: str, original: str, suggestion: str, provider: str) -> None:
        """Ajoute une décision d'ignorance/rejet."""
        entry = IgnoredDecision(
            text_hash=_hash_text(paragraph_source),
            original=original,
            suggestion=suggestion,
            provider=provider,
            decided_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        self.ignored.append(entry)

    def is_ignored(self, paragraph_source: str, original: str, suggestion: str, provider: str) -> bool:
        """Détermine si cette suggestion exacte a déjà été refusée."""
        h = _hash_text(paragraph_source)
        return any(
            d.text_hash == h and d.original == original and d.suggestion == suggestion and d.provider == provider
            for d in self.ignored
        )


def _hash_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
