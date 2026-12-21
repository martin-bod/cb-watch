from pathlib import Path

import pytest

from cbwatch.config import DEFAULT_CONFIG, load_config, parse_config


def test_default_config_reads() -> None:
    cfg = load_config(DEFAULT_CONFIG)
    assert len(cfg.markets) == 13
    assert {m.kind for m in cfg.markets} == {"yahoo", "ust", "ecb"}
    assert cfg.bonds and cfg.library.name == "library"


def test_relative_root_and_env_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CBWATCH_CBRESEARCH_ROOT", raising=False)
    cfg = parse_config({"cbresearch_root": "../x"}, tmp_path)
    assert cfg.cbresearch_root == (tmp_path / "../x").resolve()
    monkeypatch.setenv("CBWATCH_CBRESEARCH_ROOT", "/opt/cbr")
    cfg = parse_config({"cbresearch_root": "../x"}, tmp_path)
    assert cfg.market_data == Path("/opt/cbr/data/market")
