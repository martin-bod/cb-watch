"""État entre deux exécutions : alertes actives et dépôts déjà vus (``state/state.json``)."""

import json
from dataclasses import dataclass, field
from pathlib import Path

MAX_SEEN = 3000


@dataclass(slots=True)
class State:
    """Ce qui a déjà été notifié."""

    active_alerts: set[str] = field(default_factory=set)
    seen_filings: list[str] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> "State":
        """Lit l'état ; vide si le fichier n'existe pas."""
        if not path.exists():
            return cls()
        raw = json.loads(path.read_text())
        return cls(set(raw.get("active_alerts", [])), list(raw.get("seen_filings", [])))

    def save(self, path: Path) -> None:
        """Écrit l'état."""
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = {
            "active_alerts": sorted(self.active_alerts),
            "seen_filings": self.seen_filings[-MAX_SEEN:],
        }
        path.write_text(json.dumps(raw, indent=1) + "\n")

    def new_alert_keys(self, keys: set[str]) -> set[str]:
        """Clés apparues depuis la dernière exécution ; l'état retient désormais ``keys``."""
        new = keys - self.active_alerts
        self.active_alerts = set(keys)
        return new

    def new_filings(self, adshs: list[str]) -> set[str]:
        """Dépôts jamais vus ; ils sont ajoutés à l'état."""
        known = set(self.seen_filings)
        new = [a for a in adshs if a not in known]
        self.seen_filings.extend(new)
        return set(new)
