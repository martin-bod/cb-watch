"""Cours publiés pour l'onglet Portefeuille.

Les positions (ticker, quantité, prix de revient) ne quittent jamais le téléphone :
elles sont gardées dans le stockage local de l'app. Le calcul quotidien publie
seulement les cours d'un univers d'actions (S&P 500, CAC 40, Euro Stoxx 50, les
sous-jacents des CB suivies et les tickers ajoutés dans ``config.toml``) ; l'app
valorise les positions avec ces cours.
"""

import csv
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from cbwatch.markets import Closes

EUR_SUFFIXES = (".PA", ".DE", ".AS", ".MI", ".MC", ".BR", ".HE", ".LS", ".IR", ".VI", ".F")
OTHER_SUFFIXES = {
    ".L": "GBp",
    ".SW": "CHF",
    ".TO": "CAD",
    ".AX": "AUD",
    ".HK": "HKD",
    ".T": "JPY",
    ".ST": "SEK",
    ".OL": "NOK",
    ".CO": "DKK",
}


def currency_of(symbol: str) -> str:
    """Devise de cotation d'après le suffixe Yahoo (``MC.PA`` → EUR, ``AAPL`` → USD)."""
    upper = symbol.upper()
    if upper.endswith(EUR_SUFFIXES):
        return "EUR"
    for suffix, cur in OTHER_SUFFIXES.items():
        if upper.endswith(suffix):
            return cur
    return "USD"


def load_universe(path: Path) -> dict[str, str]:
    """``symbole → nom`` lus dans ``data/universe.csv``."""
    if not path.exists():
        return {}
    with path.open(newline="") as f:
        return {row["symbol"]: row["name"] for row in csv.DictReader(f)}


def symbols(universe: Mapping[str, str], extra: Iterable[str]) -> list[str]:
    """Tous les symboles dont publier le cours (univers puis ajouts, sans doublon)."""
    out = list(universe)
    seen = set(out)
    for s in extra:
        s = s.strip()
        if s and s not in seen:
            out.append(s)
            seen.add(s)
    return out


def quote_rows(
    names: Mapping[str, str], wanted: Sequence[str], closes: Mapping[str, Closes]
) -> list[list[object]]:
    """``[symbole, nom, devise, dernier cours, clôture précédente, date]`` par action cotée."""
    rows: list[list[object]] = []
    for sym in wanted:
        series = closes.get(sym) or []
        if not series:
            continue
        day, last = series[-1]
        prev = series[-2][1] if len(series) >= 2 else None
        rows.append(
            [
                sym,
                names.get(sym, sym),
                currency_of(sym),
                round(last, 4),
                None if prev is None else round(prev, 4),
                day,
            ]
        )
    return rows
