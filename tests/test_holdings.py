"""Valorisation d'une vraie CB de la bibliothèque cbresearch (sans réseau)."""

from datetime import date

import pytest

from cbwatch.config import DEFAULT_CONFIG, BondSpec, load_config
from cbwatch.holdings import latest_snapshot, value_bond

CFG = load_config(DEFAULT_CONFIG)
pytestmark = pytest.mark.skipif(
    latest_snapshot("AMZN_0.75_2030", CFG.market_data) is None,
    reason="bibliothèque cbresearch absente",
)


def test_value_bond_with_fresh_spot() -> None:
    closes = {"AMZN": [("2026-12-18", 250.0), ("2026-12-19", 265.0)]}
    row, alerts = value_bond(
        BondSpec("AMZN_0.75_2030", market_price=110.0), CFG, closes, date(2026, 12, 21)
    )
    assert row["spot"] == 265.0 and row["spot_change_pct"] == 6.0
    assert row["short"] == "AMZN 0.75 % 2030"
    assert 80 < row["model_price"] < 140 and 0 < row["delta"] < 1
    assert row["parity"] == pytest.approx(265.0 * 100 / row["conversion_price"], rel=1e-3)
    assert row["richness"] == pytest.approx(110.0 - row["model_price"], abs=0.01)
    assert {a.key.split(":")[0] for a in alerts} >= {"stock-move"}


def test_stale_spot_falls_back_to_snapshot() -> None:
    row, _ = value_bond(BondSpec("MSTR_0_2030"), CFG, {}, date(2026, 12, 21))
    assert row["stale_spot"] and row["spot_change_pct"] is None and row["model_price"] > 0
