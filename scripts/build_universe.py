"""Construit ``data/universe.csv`` : les actions proposées dans l'onglet Portefeuille.

    python scripts/build_universe.py DOSSIER

``DOSSIER`` contient les pages Wikipedia (anglais) téléchargées au préalable :
``List_of_S%26P_500_companies.html``, ``CAC_40.html``, ``EURO_STOXX_50.html``.
Les tableaux de composition en sont extraits (symboles au format Yahoo Finance).
À relancer de temps en temps : la composition des indices change peu.
Nécessite pandas et lxml.
"""

import csv
import io
import sys
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "data" / "universe.csv"
SOURCES = {
    "List_of_S%26P_500_companies.html": ("S&P 500", "Symbol", "Security"),
    "CAC_40.html": ("CAC 40", "Ticker", "Company"),
    "EURO_STOXX_50.html": ("Euro Stoxx 50", "Ticker", "Name"),
}


def table_with(path: Path, symbol_col: str, name_col: str) -> pd.DataFrame:
    """Premier tableau de la page qui a les deux colonnes."""
    for table in pd.read_html(io.StringIO(path.read_text())):
        cols = [str(c) for c in table.columns]
        if symbol_col in cols and name_col in cols and len(table) >= 30:
            return table
    raise ValueError(f"pas de tableau {symbol_col}/{name_col} dans {path.name}")


def main() -> int:
    folder = Path(sys.argv[1])
    rows: dict[str, tuple[str, str]] = {}
    for file, (index, symbol_col, name_col) in SOURCES.items():
        table = table_with(folder / file, symbol_col, name_col)
        for symbol, name in zip(table[symbol_col], table[name_col], strict=True):
            sym = (
                str(symbol).strip().replace(".", "-") if index == "S&P 500" else str(symbol).strip()
            )
            if sym and sym not in rows:
                rows[sym] = (str(name).strip(), index)
        print(f"{index}: {len(table)} valeurs")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["symbol", "name", "index"])
        for sym in sorted(rows):
            w.writerow([sym, *rows[sym]])
    print(f"{len(rows)} actions → {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
