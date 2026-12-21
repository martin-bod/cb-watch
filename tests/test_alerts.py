from datetime import date

from cbwatch.alerts import (
    Alert,
    clause_alerts,
    market_alerts,
    price_alerts,
    short_name,
    sort_alerts,
    upcoming_events,
)
from cbwatch.config import Thresholds

TH = Thresholds()
TODAY = date(2027, 6, 1)
RAW = {
    "maturity_date": "2030-03-01",
    "conversion": {
        "free_conversion_start": "2029-12-03",
        "contingent_conversion": {"stock_price_trigger": 1.3},
    },
    "calls": [{"type": "provisional", "start": "2027-03-05", "end": "2030-01-31", "trigger": 1.3}],
    "puts": [
        {"type": "holder", "date": "2027-08-01", "price": 1.0},
        {"type": "fundamental_change", "price": 1.0},
    ],
}


def keys(alerts: list[Alert]) -> set[str]:
    return {a.key.split(":")[0] for a in alerts}


def test_soft_call_crossed_is_high_when_callable() -> None:
    out = clause_alerts("B", RAW, spot=140.0, conversion_price=100.0, today=TODAY, th=TH)
    crossed = [a for a in out if a.key == "softcall-crossed:B"]
    assert crossed and crossed[0].level == "high"
    assert "coco-open" in keys(out)


def test_soft_call_crossed_before_call_window_is_warn() -> None:
    out = clause_alerts("B", RAW, 140.0, 100.0, date(2026, 12, 1), TH)
    assert [a.level for a in out if a.key == "softcall-crossed:B"] == ["warn"]


def test_soft_call_near() -> None:
    out = clause_alerts("B", RAW, 120.0, 100.0, TODAY, TH)  # 120 % ≥ 90 % × 130 %
    assert "softcall-near" in keys(out) and "softcall-crossed" not in keys(out)


def test_nothing_far_from_triggers_except_events() -> None:
    out = clause_alerts("B", RAW, 50.0, 100.0, TODAY, TH)
    assert keys(out) == {"event"}  # le put du 2027-08-01 tombe dans les 90 jours
    (event,) = out
    assert "put porteur à 100 %" in event.title and event.level == "info"


def test_event_within_30_days_is_warn() -> None:
    out = clause_alerts("B", RAW, 50.0, 100.0, date(2027, 7, 20), TH, label="MSTR 0 % 2030")
    assert out[0].level == "warn" and out[0].title.startswith("MSTR 0 % 2030 : put")


def test_no_coco_alert_once_conversion_is_free() -> None:
    out = clause_alerts("B", RAW, 140.0, 100.0, date(2029, 12, 10), TH)
    assert "coco-open" not in keys(out)


def test_upcoming_events_sorted_and_skip_fundamental_change() -> None:
    events = upcoming_events(RAW, date(2027, 1, 1))
    assert [d.isoformat() for d, _ in events] == [
        "2027-03-05",
        "2027-08-01",
        "2029-12-03",
        "2030-03-01",
    ]


def test_market_alerts() -> None:
    rows = [
        {"name": "S&P 500", "symbol": "^GSPC", "value": 5000, "change_pct": -2.4, "date": "d"},
        {"name": "Nasdaq", "symbol": "^NDX", "value": 5000, "change_pct": 1.0, "date": "d"},
        {"name": "VIX", "symbol": "^VIX", "value": 31.0, "change_pct": 30.0, "date": "d"},
        {"name": "EUR/USD", "symbol": "EURUSD=X", "value": 1.1, "change_pct": 3.0, "date": "d"},
    ]
    out = market_alerts(rows, TH)
    assert [a.key for a in out] == ["index-move:^GSPC:d", "vix-high:d"]


def test_price_alerts() -> None:
    out = price_alerts("B", -6.0, 2.5, TH, TODAY)
    assert keys(out) == {"stock-move", "richness"}
    assert "cher" in out[1].title
    assert price_alerts("B", 1.0, -0.5, TH, TODAY) == []


def test_sort_and_short_name() -> None:
    a = [Alert("1", "info", "", ""), Alert("2", "high", "", ""), Alert("3", "warn", "", "")]
    assert [x.key for x in sort_alerts(a)] == ["2", "3", "1"]
    assert short_name("AMZN", 0.0075, "2030-01-15") == "AMZN 0.75 % 2030"
