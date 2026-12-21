"""Le tableau des marchés : une dizaine de lignes, valeur et variation du jour."""

import contextlib
import math
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from typing import Any

from cbwatch.config import MarketSpec

Closes = list[tuple[str, float]]
"""Clôtures ``(date ISO, valeur)`` par ordre chronologique."""


def quote_from_closes(spec: MarketSpec, closes: Sequence[tuple[str, float]]) -> dict[str, Any]:
    """Ligne d'un instrument coté : dernière valeur et variation depuis la clôture précédente."""
    points = [(d, v) for d, v in closes if v is not None and math.isfinite(v)]
    row: dict[str, Any] = {"name": spec.name, "kind": spec.kind, "symbol": spec.symbol}
    if not points:
        return {**row, "value": None, "error": "pas de cotation"}
    day, last = points[-1]
    row.update(value=round(last, spec.decimals), decimals=spec.decimals, date=day, unit="")
    if len(points) >= 2:
        prev = points[-2][1]
        row["change"] = round(last - prev, spec.decimals)
        row["change_pct"] = round(100.0 * (last / prev - 1.0), 2) if prev else None
    return row


def rate_row(
    spec: MarketSpec, day: date, value_pct: float, prev_pct: float | None
) -> dict[str, Any]:
    """Ligne d'un taux : niveau en % et variation en points de base."""
    row: dict[str, Any] = {
        "name": spec.name,
        "kind": spec.kind,
        "value": round(value_pct, 3),
        "decimals": 2,
        "unit": "%",
        "date": day.isoformat(),
    }
    if prev_pct is not None:
        row["change_bp"] = round(100.0 * (value_pct - prev_pct), 1)
    return row


def fetch_closes(symbols: Sequence[str], days: int = 10) -> dict[str, Closes]:
    """Clôtures journalières récentes de symboles Yahoo Finance (yfinance)."""
    if not symbols:
        return {}
    import yfinance as yf

    frame = yf.download(
        list(symbols),
        period=f"{days}d",
        interval="1d",
        progress=False,
        auto_adjust=True,
        threads=True,
    )
    out: dict[str, Closes] = {}
    if frame is None or frame.empty:
        return out
    close = frame["Close"]
    for sym in symbols:
        if hasattr(close, "columns"):
            if sym not in close.columns:
                continue
            series = close[sym]
        else:  # un seul symbole, colonnes à un niveau
            series = close
        series = series.dropna()
        out[sym] = [(idx.date().isoformat(), float(v)) for idx, v in series.items()]
    return out


def treasury_rows(specs: Sequence[MarketSpec], today: date) -> list[dict[str, Any]]:
    """Taux Treasury (courbe par officielle) : dernier jour publié et la veille."""
    from cbresearch.market.rate_curves import treasury_par_yields

    day, last = treasury_par_yields(today)
    prev: dict[str, float] = {}
    with contextlib.suppress(Exception):  # la variation est facultative
        _, prev = treasury_par_yields(day - timedelta(days=1))
    rows = []
    for spec in specs:
        long_leg, _, short_leg = spec.tenor.partition("-")
        if short_leg:  # pente, par exemple "10 Yr-2 Yr", en points de base
            if long_leg not in last or short_leg not in last:
                rows.append(
                    {"name": spec.name, "kind": spec.kind, "value": None, "error": "absent"}
                )
                continue
            now = 100.0 * (last[long_leg] - last[short_leg])
            before = (
                100.0 * (prev[long_leg] - prev[short_leg])
                if long_leg in prev and short_leg in prev
                else None
            )
            row = {
                "name": spec.name,
                "kind": spec.kind,
                "value": round(now, 1),
                "decimals": 0,
                "unit": "bp",
                "date": day.isoformat(),
            }
            if before is not None:
                row["change_bp"] = round(now - before, 1)
            rows.append(row)
            continue
        if spec.tenor not in last:
            rows.append({"name": spec.name, "kind": spec.kind, "value": None, "error": "absent"})
            continue
        rows.append(rate_row(spec, day, last[spec.tenor], prev.get(spec.tenor)))
    return rows


def ecb_rows(specs: Sequence[MarketSpec]) -> list[dict[str, Any]]:
    """Taux de la courbe BCE AAA (Svensson) : dernier jour publié et la veille si disponible."""
    from cbresearch.market.rate_curves import ecb_svensson

    day, params = ecb_svensson()
    prev = None
    with contextlib.suppress(Exception):  # l'API BCE est capricieuse sur les dates passées
        _, prev = ecb_svensson(day - timedelta(days=1))
    rows = []
    for spec in specs:
        value = 100.0 * params.zero_rate(spec.maturity)
        before = None if prev is None else 100.0 * prev.zero_rate(spec.maturity)
        rows.append(rate_row(spec, day, value, before))
    return rows


def _safe(
    fn: Callable[[], list[dict[str, Any]]], specs: Sequence[MarketSpec], errors: list[str]
) -> list[dict[str, Any]]:
    try:
        return fn()
    except Exception as exc:
        errors.append(f"{specs[0].kind}: {exc}")
        return [
            {"name": s.name, "kind": s.kind, "value": None, "error": "indisponible"} for s in specs
        ]


def market_rows(
    specs: Sequence[MarketSpec],
    closes: dict[str, Closes],
    today: date,
    errors: list[str],
) -> list[dict[str, Any]]:
    """Toutes les lignes du tableau, dans l'ordre de la configuration."""
    ust = [s for s in specs if s.kind == "ust"]
    ecb = [s for s in specs if s.kind == "ecb"]
    by_name: dict[str, dict[str, Any]] = {}
    if ust:
        for row in _safe(lambda: treasury_rows(ust, today), ust, errors):
            by_name[row["name"]] = row
    if ecb:
        for row in _safe(lambda: ecb_rows(ecb), ecb, errors):
            by_name[row["name"]] = row
    rows = []
    for spec in specs:
        if spec.kind == "yahoo":
            rows.append(quote_from_closes(spec, closes.get(spec.symbol, [])))
        else:
            rows.append(by_name[spec.name])
    return rows
