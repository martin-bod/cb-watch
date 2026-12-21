"""Fiche courte d'un émetteur : pitch, secteur, capitalisation, site officiel (Yahoo Finance).

Le pitch est la ou les deux premières phrases de la description d'activité de Yahoo.
Les fiches sont gardées dans l'état (``state.json``) pour ne pas les redemander à
chaque passage.
"""

import re
from collections.abc import Callable, MutableMapping
from typing import Any

Profile = dict[str, Any]
"""``{"name", "ticker", "pitch", "sector", "market_cap_usd", "website"}`` (champs facultatifs)."""

USD_PER = {
    "USD": 1.0,
    "EUR": 1.1,
    "GBP": 1.3,
    "GBp": 0.013,
    "CHF": 1.15,
    "JPY": 0.0068,
    "AUD": 0.65,
    "CAD": 0.72,
    "HKD": 0.13,
    "KRW": 0.00072,
    "TWD": 0.031,
    "CNY": 0.14,
    "SEK": 0.095,
    "NOK": 0.093,
    "DKK": 0.15,
    "SGD": 0.75,
    "INR": 0.012,
}
"""Taux de change approximatifs, seulement pour comparer une capitalisation à un seuil."""


def pitch_of(summary: str, max_chars: int = 320) -> str:
    """Une ou deux premières phrases d'une description d'activité."""
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", " ".join(summary.split()))
    out = ""
    for sentence in sentences:
        if out and len(out) + len(sentence) + 1 > max_chars:
            break
        out = f"{out} {sentence}".strip()
        if len(out) >= 160:
            break
    if len(out) > max_chars:
        out = out[: max_chars - 1].rsplit(" ", 1)[0] + "…"
    return out


def profile_from_info(info: dict[str, Any], ticker: str) -> Profile:
    """Fiche à partir du dictionnaire ``Ticker.info`` de yfinance."""
    cap = info.get("marketCap")
    cur = info.get("financialCurrency") or info.get("currency") or "USD"
    rate = USD_PER.get(str(cur))
    return {
        "name": info.get("longName") or info.get("shortName") or ticker,
        "ticker": ticker,
        "pitch": pitch_of(str(info.get("longBusinessSummary") or "")),
        "sector": info.get("sector") or "",
        "market_cap_usd": float(cap) * rate if cap and rate else None,
        "website": info.get("website") or "",
    }


def _yahoo_lookup(name: str, ticker: str) -> Profile | None:
    import yfinance as yf

    symbol = ticker
    if not symbol:
        quotes = yf.Search(name, max_results=5, news_count=0).quotes
        equities = [q for q in quotes if q.get("quoteType") == "EQUITY" and q.get("symbol")]
        if not equities:
            return None
        symbol = str(equities[0]["symbol"])
    info = yf.Ticker(symbol).info
    if not info or not (info.get("longName") or info.get("shortName")):
        return None
    return profile_from_info(info, symbol)


Lookup = Callable[[str, str], Profile | None]


def profile(
    name: str,
    ticker: str,
    cache: MutableMapping[str, Profile],
    lookup: Lookup | None = None,
) -> Profile | None:
    """Fiche d'un émetteur (``cache`` d'abord, puis Yahoo). ``None`` si introuvable."""
    key = (ticker or name).strip().lower()
    if not key:
        return None
    if key in cache:
        return cache[key] or None
    try:
        found = (lookup or _yahoo_lookup)(name, ticker)
    except Exception:  # Yahoo est capricieux : on réessaiera au prochain passage
        return None
    cache[key] = found or {}
    return found
