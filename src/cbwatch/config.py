"""Lecture de ``config.toml``."""

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROJECT = Path(__file__).resolve().parents[2]
"""Racine du projet cb-watch."""
DEFAULT_CONFIG = PROJECT / "config.toml"


@dataclass(frozen=True, slots=True)
class MarketSpec:
    """Une ligne du tableau des marchés."""

    name: str
    kind: str
    """``yahoo``, ``ust`` ou ``ecb``."""
    symbol: str = ""
    tenor: str = ""
    maturity: float = 10.0
    decimals: int = 2


@dataclass(frozen=True, slots=True)
class BondSpec:
    """Une obligation suivie (identifiant de la bibliothèque cbresearch)."""

    id: str
    market_price: float | None = None


@dataclass(frozen=True, slots=True)
class Thresholds:
    """Seuils des alertes."""

    index_move_pct: float = 2.0
    vix_level: float = 25.0
    stock_move_pct: float = 5.0
    soft_call_near: float = 0.90
    event_days: int = 90
    rich_cheap_points: float = 2.0


@dataclass(frozen=True, slots=True)
class Config:
    """Configuration complète."""

    cbresearch_root: Path
    site_url: str = ""
    markets: list[MarketSpec] = field(default_factory=list)
    bonds: list[BondSpec] = field(default_factory=list)
    alerts: Thresholds = field(default_factory=Thresholds)
    edgar_lookback_days: int = 3
    edgar_max_items: int = 25

    @property
    def library(self) -> Path:
        """Dossier ``library`` de cbresearch (term sheets)."""
        return self.cbresearch_root / "library"

    @property
    def market_data(self) -> Path:
        """Dossier ``data/market`` de cbresearch (snapshots sauvegardés)."""
        return self.cbresearch_root / "data" / "market"


def parse_config(raw: dict[str, Any], base: Path) -> Config:
    """Construit la :class:`Config` à partir du TOML lu (chemins relatifs à ``base``)."""
    root_text = os.environ.get("CBWATCH_CBRESEARCH_ROOT") or raw.get(
        "cbresearch_root", "../CONVERTIBLE_BOND_RESEARCH"
    )
    root = Path(root_text)
    if not root.is_absolute():
        root = (base / root).resolve()
    edgar = raw.get("edgar", {})
    return Config(
        cbresearch_root=root,
        site_url=str(os.environ.get("CBWATCH_SITE_URL") or raw.get("site_url", "")),
        markets=[MarketSpec(**m) for m in raw.get("markets", [])],
        bonds=[BondSpec(**b) for b in raw.get("bonds", [])],
        alerts=Thresholds(**raw.get("alerts", {})),
        edgar_lookback_days=int(edgar.get("lookback_days", 3)),
        edgar_max_items=int(edgar.get("max_items", 25)),
    )


def load_config(path: Path = DEFAULT_CONFIG) -> Config:
    """Lit ``config.toml``."""
    with path.open("rb") as f:
        raw = tomllib.load(f)
    return parse_config(raw, path.parent)
