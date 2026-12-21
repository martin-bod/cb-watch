import json
from pathlib import Path
from typing import Any

import pytest

from cbwatch.config import Config, MarketSpec, Thresholds

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def edgar_payload() -> dict[str, Any]:
    return json.loads((FIXTURES / "edgar_search.json").read_text())


@pytest.fixture
def cfg(tmp_path: Path) -> Config:
    return Config(
        cbresearch_root=tmp_path / "cbresearch",
        markets=[
            MarketSpec("S&P 500", "yahoo", symbol="^GSPC"),
            MarketSpec("VIX", "yahoo", symbol="^VIX"),
        ],
        alerts=Thresholds(),
    )
