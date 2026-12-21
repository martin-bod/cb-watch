"""Les CB suivies : cours frais, prix modèle, delta, parité, prime, alertes.

Les données lentes (volatilité calibrée, taux, spread de crédit, coût d'emprunt)
viennent du dernier snapshot sauvegardé par cbresearch ; seul le cours de l'action
est rafraîchi. Le prix est celui du modèle TF (EDP Crank–Nicolson), sur une grille
plus grossière que dans la GUI pour rester rapide.
"""

from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

from cbwatch.alerts import Alert, clause_alerts, price_alerts, short_name, upcoming_events
from cbwatch.config import BondSpec, Config
from cbwatch.markets import Closes

CONVERSION_LABEL = "Contingent (stock price trigger until the free period)"


def latest_snapshot(bond_id: str, folder: Path) -> Path | None:
    """Dernier snapshot ``<id>_<date>.json`` (le nom trie par date)."""
    paths = sorted(folder.glob(f"{bond_id}_????-??-??.json"))
    return paths[-1] if paths else None


def snapshot_ticker(path: Path) -> str:
    """Symbole Yahoo du sous-jacent dans un snapshot."""
    from cbresearch.market.yahoo import MarketSnapshot

    return MarketSnapshot.load(path).ticker


def value_bond(
    spec: BondSpec, cfg: Config, closes: dict[str, Closes], today: date
) -> tuple[dict[str, Any], list[Alert]]:
    """Ligne d'une CB suivie et ses alertes."""
    from cbresearch.gui.library_service import bond_at, market_inputs
    from cbresearch.gui.service import Model, ModelSpec, price
    from cbresearch.instruments.library import load_terms
    from cbresearch.market.yahoo import MarketSnapshot

    terms = load_terms(spec.id, cfg.library)
    row: dict[str, Any] = {
        "id": spec.id,
        "short": short_name(terms.ticker, terms.coupon_rate, terms.maturity_date.isoformat()),
        "name": terms.name,
        "ticker": terms.ticker,
        "currency": terms.currency,
        "conversion_price": round(terms.conversion_price, 2),
        "maturity": terms.maturity_date.isoformat(),
        "coupon": terms.coupon_rate,
    }
    path = latest_snapshot(spec.id, cfg.market_data)
    if path is None:
        row["error"] = "aucun snapshot sauvegardé dans cbresearch"
        return row, []
    snap = MarketSnapshot.load(path)
    row["ticker"] = snap.ticker
    row["snapshot_date"] = snap.as_of
    series = closes.get(snap.ticker, [])
    spot, change_pct = snap.spot, None
    if series:
        spot = series[-1][1]
        if len(series) >= 2 and series[-2][1]:
            change_pct = 100.0 * (spot / series[-2][1] - 1.0)
        row["spot_date"] = series[-1][0]
    else:
        row["stale_spot"] = True
    row["spot"] = round(spot, 2)
    row["spot_change_pct"] = None if change_pct is None else round(change_pct, 2)

    inputs = replace(market_inputs(snap, terms, "surface"), spot=spot)
    market = inputs.to_market()
    bond = bond_at(terms, today, CONVERSION_LABEL)
    model = ModelSpec(model=Model.TF_PDE, n_space=300, n_time=200)

    def clean(s: float) -> float:
        r = price(bond, replace(market, spot=s), model)
        return r.price - r.accrued_interest

    h = 0.01 * spot
    up, mid, down = clean(spot + h), clean(spot), clean(spot - h)
    parity = spot * terms.conversion_rate * 100.0 / terms.denomination
    delta = (up - down) / (2 * h) / (terms.conversion_rate * 100.0 / terms.denomination)
    reference = spec.market_price if spec.market_price is not None else mid
    row.update(
        model_price=round(mid, 2),
        parity=round(parity, 2),
        delta=round(delta, 3),
        premium_pct=round(100.0 * (reference / parity - 1.0), 1) if parity > 0 else None,
        volatility=round(inputs.volatility, 4),
        credit_spread=round(inputs.credit_spread, 4),
        market_price=spec.market_price,
    )
    richness = None
    if spec.market_price is not None:
        richness = spec.market_price - mid
        row["richness"] = round(richness, 2)
    events = upcoming_events(terms.raw, today)
    if events:
        day, label = events[0]
        row["next_event"] = {"date": day.isoformat(), "label": label}
    label = row["short"]
    alerts = clause_alerts(
        spec.id, terms.raw, spot, terms.conversion_price, today, cfg.alerts, label
    )
    alerts += price_alerts(spec.id, change_pct, richness, cfg.alerts, today, label)
    return row, alerts
