from datetime import date

from cbwatch.config import MarketSpec
from cbwatch.markets import market_rows, quote_from_closes, rate_row


def test_quote_change_from_last_two_closes() -> None:
    spec = MarketSpec("S&P 500", "yahoo", symbol="^GSPC")
    row = quote_from_closes(
        spec, [("2026-12-17", 100.0), ("2026-12-18", 98.0), ("2026-12-19", 99.0)]
    )
    assert row["value"] == 99.0
    assert row["change"] == 1.0
    assert row["change_pct"] == round(100 * (99 / 98 - 1), 2)
    assert row["date"] == "2026-12-19"


def test_quote_without_data_or_with_nan() -> None:
    spec = MarketSpec("X", "yahoo", symbol="X")
    assert quote_from_closes(spec, [])["value"] is None
    row = quote_from_closes(spec, [("2026-12-18", 5.0), ("2026-12-19", float("nan"))])
    assert row["value"] == 5.0 and "change" not in row


def test_rate_row_change_in_bp() -> None:
    row = rate_row(MarketSpec("US 10 ans", "ust", tenor="10 Yr"), date(2026, 12, 18), 4.25, 4.20)
    assert row["unit"] == "%" and row["change_bp"] == 5.0


def test_market_rows_keep_order_and_survive_source_failure() -> None:
    specs = [
        MarketSpec("US 10 ans", "ust", tenor="10 Yr"),
        MarketSpec("S&P 500", "yahoo", symbol="^GSPC"),
    ]
    errors: list[str] = []
    # Sans réseau la source Treasury échoue : la ligne reste, vide, et l'erreur est notée.
    import cbwatch.markets as m

    def boom(*_: object) -> list[dict[str, object]]:
        raise OSError("hors ligne")

    original = m.treasury_rows
    m.treasury_rows = boom  # type: ignore[assignment]
    try:
        rows = market_rows(specs, {"^GSPC": [("d1", 1.0), ("d2", 2.0)]}, date(2026, 12, 21), errors)
    finally:
        m.treasury_rows = original
    assert [r["name"] for r in rows] == ["US 10 ans", "S&P 500"]
    assert rows[0]["value"] is None and rows[1]["change_pct"] == 100.0
    assert errors and "hors ligne" in errors[0]


def test_slope_row_in_basis_points(monkeypatch: "object") -> None:
    import cbwatch.markets as m

    days = iter(
        [
            (date(2026, 12, 18), {"2 Yr": 4.0, "10 Yr": 4.3}),
            (date(2026, 12, 17), {"2 Yr": 4.1, "10 Yr": 4.3}),
        ]
    )

    import cbresearch.market.rate_curves as rc

    original = rc.treasury_par_yields
    rc.treasury_par_yields = lambda on: next(days)  # type: ignore[assignment]
    try:
        (row,) = m.treasury_rows(
            [MarketSpec("Pente", "ust", tenor="10 Yr-2 Yr")], date(2026, 12, 21)
        )
    finally:
        rc.treasury_par_yields = original
    assert row["unit"] == "bp" and row["value"] == 30.0 and row["change_bp"] == 10.0
