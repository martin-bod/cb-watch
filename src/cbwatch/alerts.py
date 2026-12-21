"""Règles d'alerte : marchés, clauses des CB suivies, prix.

Toutes les fonctions sont pures (pas de réseau) : elles reçoivent les données et
renvoient des :class:`Alert`. Une alerte a une clé stable tant que la situation
dure, ce qui permet de ne notifier qu'à son apparition (voir :mod:`cbwatch.state`).
"""

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from cbwatch.config import Thresholds

LEVELS = ("high", "warn", "info")
"""Niveaux, du plus au moins important."""


@dataclass(frozen=True, slots=True)
class Alert:
    """Une alerte affichée dans l'app et, si elle est nouvelle, notifiée."""

    key: str
    level: str
    title: str
    body: str
    group: str = "CB"
    url: str = ""

    def as_dict(self) -> dict[str, Any]:
        """Forme JSON."""
        return asdict(self)


def sort_alerts(alerts: Iterable[Alert]) -> list[Alert]:
    """Trie par importance (stable dans chaque niveau)."""
    return sorted(alerts, key=lambda a: LEVELS.index(a.level) if a.level in LEVELS else 9)


# ------------------------------------------------------------------- marchés


def market_alerts(rows: Iterable[Mapping[str, Any]], th: Thresholds) -> list[Alert]:
    """Gros mouvement d'un indice, VIX élevé."""
    out = []
    for row in rows:
        name, pct, value = row.get("name", ""), row.get("change_pct"), row.get("value")
        symbol = str(row.get("symbol", ""))
        if symbol == "^VIX":
            if value is not None and value >= th.vix_level:
                out.append(
                    Alert(
                        f"vix-high:{row.get('date')}",
                        "warn",
                        f"VIX à {value:.1f}",
                        f"Volatilité implicite élevée (seuil {th.vix_level:g}).",
                        "Marché",
                    )
                )
            continue
        if symbol.startswith("^") and pct is not None and abs(pct) >= th.index_move_pct:
            out.append(
                Alert(
                    f"index-move:{symbol}:{row.get('date')}",
                    "warn",
                    f"{name} {pct:+.1f} %",
                    f"Variation du jour supérieure à {th.index_move_pct:g} %.",
                    "Marché",
                )
            )
    return out


# ------------------------------------------------------------- clauses des CB


def _day(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


def short_name(ticker: str, coupon: float, maturity: str) -> str:
    """``MSTR 0 % 2030`` : libellé court d'une CB."""
    return f"{ticker.split('.')[0]} {100 * coupon:g} % {maturity[:4]}"


def upcoming_events(raw: Mapping[str, Any], today: date) -> list[tuple[date, str]]:
    """Dates contractuelles à venir, triées : puts, début du call, conversion libre, maturité."""
    events: list[tuple[date, str]] = []
    for put in raw.get("puts", []):
        day = _day(put.get("date"))
        if put.get("type") == "holder" and day and day >= today:
            events.append((day, f"Put porteur à {100 * put.get('price', 1.0):g} %"))
    for call in raw.get("calls", []):
        start = _day(call.get("start"))
        if start and start >= today:
            kind = "du soft call" if call.get("trigger") else "du call émetteur"
            events.append((start, f"Ouverture {kind}"))
    conv = raw.get("conversion", {})
    free = _day(conv.get("free_conversion_start"))
    if free and free >= today:
        events.append((free, "Début de la conversion libre"))
    maturity = _day(raw.get("maturity_date"))
    if maturity and maturity >= today:
        events.append((maturity, "Maturité"))
    return sorted(events)


def clause_alerts(
    bond_id: str,
    raw: Mapping[str, Any],
    spot: float,
    conversion_price: float,
    today: date,
    th: Thresholds,
    label: str = "",
) -> list[Alert]:
    """Soft call franchi ou proche, conversion contingente ouverte, échéances proches."""
    out: list[Alert] = []
    name = label or bond_id
    ratio = spot / conversion_price
    for call in raw.get("calls", []):
        trigger = call.get("trigger")
        start, end = _day(call.get("start")), _day(call.get("end"))
        if not trigger or not end or end < today:
            continue
        active = start is None or start <= today
        level_txt = f"cours {spot:.2f} = {ratio:.0%} du prix de conversion (seuil {trigger:.0%})"
        if ratio >= trigger:
            out.append(
                Alert(
                    f"softcall-crossed:{bond_id}",
                    "high" if active else "warn",
                    f"{name} : seuil de soft call franchi",
                    level_txt
                    + (
                        " ; l'émetteur peut appeler après 20 jours sur 30."
                        if active
                        else f" ; call possible seulement à partir du {start}."
                    ),
                )
            )
        elif ratio >= th.soft_call_near * trigger and active:
            out.append(
                Alert(
                    f"softcall-near:{bond_id}",
                    "warn",
                    f"{name} : proche du seuil de soft call",
                    level_txt + ".",
                )
            )
    coco = (raw.get("conversion", {}).get("contingent_conversion") or {}).get("stock_price_trigger")
    free = _day(raw.get("conversion", {}).get("free_conversion_start"))
    if coco and ratio >= coco and (free is None or today < free):
        out.append(
            Alert(
                f"coco-open:{bond_id}",
                "info",
                f"{name} : seuil de conversion contingente atteint",
                f"Cours à {ratio:.0%} du prix de conversion (seuil {coco:.0%}) : la conversion "
                "s'ouvre au trimestre suivant si la condition tient 20 jours sur 30.",
            )
        )
    for day, what in upcoming_events(raw, today):
        days = (day - today).days
        if days <= th.event_days:
            out.append(
                Alert(
                    f"event:{bond_id}:{day.isoformat()}:{what}",
                    "warn" if days <= 30 else "info",
                    f"{name} : {what[0].lower() + what[1:]} dans {days} j",
                    f"{what} le {day.isoformat()}.",
                )
            )
    return out


def price_alerts(
    bond_id: str,
    spot_change_pct: float | None,
    richness: float | None,
    th: Thresholds,
    today: date,
    label: str = "",
) -> list[Alert]:
    """Gros mouvement du sous-jacent ; CB cher ou bon marché contre le modèle."""
    out = []
    name = label or bond_id
    if spot_change_pct is not None and abs(spot_change_pct) >= th.stock_move_pct:
        out.append(
            Alert(
                f"stock-move:{bond_id}:{today.isoformat()}",
                "warn",
                f"{name} : action {spot_change_pct:+.1f} %",
                f"Mouvement du sous-jacent supérieur à {th.stock_move_pct:g} % sur la séance.",
            )
        )
    if richness is not None and abs(richness) >= th.rich_cheap_points:
        verdict = "cher" if richness > 0 else "bon marché"
        out.append(
            Alert(
                f"richness:{bond_id}:{verdict}",
                "info",
                f"{name} : {verdict} de {abs(richness):.1f} pts contre le modèle",
                "Prix de marché saisi dans config.toml comparé au prix TF du modèle.",
            )
        )
    return out
