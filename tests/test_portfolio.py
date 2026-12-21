from pathlib import Path

from cbwatch import portfolio


def test_currency_of() -> None:
    assert portfolio.currency_of("AAPL") == "USD"
    assert portfolio.currency_of("MC.PA") == "EUR"
    assert portfolio.currency_of("SAP.DE") == "EUR"
    assert portfolio.currency_of("VOD.L") == "GBp"
    assert portfolio.currency_of("NESN.SW") == "CHF"


def test_universe_symbols_and_quotes(tmp_path: Path) -> None:
    path = tmp_path / "u.csv"
    path.write_text("symbol,name,index\nAAPL,Apple Inc.,S&P 500\nMC.PA,LVMH,CAC 40\n")
    names = portfolio.load_universe(path)
    assert names == {"AAPL": "Apple Inc.", "MC.PA": "LVMH"}
    syms = portfolio.symbols(names, ["MC.PA", " SHOP.TO ", ""])
    assert syms == ["AAPL", "MC.PA", "SHOP.TO"]
    rows = portfolio.quote_rows(
        names,
        syms,
        {"AAPL": [("2026-12-18", 100.0), ("2026-12-21", 101.5)], "MC.PA": [("d", 370.0)]},
    )
    assert rows == [
        ["AAPL", "Apple Inc.", "USD", 101.5, 100.0, "2026-12-21"],
        ["MC.PA", "LVMH", "EUR", 370.0, None, "d"],
    ]
    assert portfolio.load_universe(tmp_path / "absent.csv") == {}


def test_bundled_universe_is_present() -> None:
    names = portfolio.load_universe(Path(__file__).parents[1] / "data" / "universe.csv")
    assert len(names) > 550 and names["MC.PA"] == "LVMH" and "BRK-B" in names
