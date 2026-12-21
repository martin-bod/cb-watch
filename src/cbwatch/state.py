"""État entre deux exécutions (``state/state.json``).

- les alertes actives (une alerte n'est notifiée qu'à son apparition) ;
- les opérations CB déjà vues (dépôts SEC et articles) ;
- des caches : fiches des émetteurs et détails lus dans les communiqués.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAX_SEEN = 3000
MAX_CACHE = 400


def _trim(cache: dict[str, Any], limit: int = MAX_CACHE) -> dict[str, Any]:
    """Garde les ``limit`` dernières entrées (ordre d'insertion)."""
    items = list(cache.items())[-limit:]
    return dict(items)


@dataclass(slots=True)
class State:
    """Ce qui a déjà été notifié, et les caches."""

    active_alerts: set[str] = field(default_factory=set)
    seen: list[str] = field(default_factory=list)
    """Clés des opérations CB déjà vues (``sec:<numéro>`` ou ``press:<lien>``)."""
    profiles: dict[str, Any] = field(default_factory=dict)
    documents: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "State":
        """Lit l'état ; vide si le fichier n'existe pas."""
        if not path.exists():
            return cls()
        raw = json.loads(path.read_text())
        return cls(
            set(raw.get("active_alerts", [])),
            list(raw.get("seen", raw.get("seen_filings", []))),
            dict(raw.get("profiles", {})),
            dict(raw.get("documents", {})),
        )

    def save(self, path: Path) -> None:
        """Écrit l'état."""
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = {
            "active_alerts": sorted(self.active_alerts),
            "seen": self.seen[-MAX_SEEN:],
            "profiles": _trim(self.profiles),
            "documents": _trim(self.documents),
        }
        path.write_text(json.dumps(raw, indent=1, ensure_ascii=False) + "\n")

    def new_alert_keys(self, keys: set[str]) -> set[str]:
        """Clés apparues depuis la dernière exécution ; l'état retient désormais ``keys``."""
        new = keys - self.active_alerts
        self.active_alerts = set(keys)
        return new

    def new_items(self, keys: list[str]) -> set[str]:
        """Opérations jamais vues ; elles sont ajoutées à l'état."""
        known = set(self.seen)
        new = [k for k in keys if k not in known]
        self.seen.extend(new)
        return set(new)
