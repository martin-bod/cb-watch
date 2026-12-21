from datetime import date
from pathlib import Path
from typing import Any

from cbwatch.alerts import Alert
from cbwatch.brief import Sources, build, digest_line
from cbwatch.config import BondSpec, Config
from cbwatch.edgar import Filing

TODAY = date(2026, 12, 21)


def make_sources(
    posted: list[dict[str, Any]], move: float = -3.0, env: dict[str, str] | None = None
) -> Sources:
    def closes(symbols: list[str]) -> dict[str, list[tuple[str, float]]]:
        return {s: [("2026-12-18", 100.0), ("2026-12-19", 100.0 + move)] for s in symbols}

    def bond(
        spec: BondSpec, cfg: Config, closes: Any, today: date
    ) -> tuple[dict[str, Any], list[Alert]]:
        return {"id": spec.id, "model_price": 101.0}, [
            Alert(f"softcall-crossed:{spec.id}", "high", "t", "b")
        ]

    def filings(*_: Any) -> list[Filing]:
        return [
            Filing("A1", "pricing", "Émission placée", "Ex", "EX", "9", "8-K", "2026-12-19", "u"),
            Filing("A2", "repurchase", "Rachat", "Ex", "EX", "9", "8-K", "2026-12-19", "u"),
        ]

    def markets(specs: Any, closes: Any, today: date, errors: list[str]) -> list[dict[str, Any]]:
        from cbwatch.markets import quote_from_closes

        return [quote_from_closes(s, closes.get(s.symbol, [])) for s in specs]

    return Sources(
        closes=closes,
        markets=markets,
        bond=bond,
        ticker=lambda bond_id, cfg: "TICK",
        filings=filings,
        post=lambda url, msg: posted.append(msg) or 200,
        env=env if env is not None else {"SEC_USER_AGENT": "x", "NTFY_TOPIC": "secret-topic"},
    )


def test_first_run_primes_state_without_pushing(cfg: Config, tmp_path: Path) -> None:
    cfg = Config(cfg.cbresearch_root, markets=cfg.markets, bonds=[BondSpec("B1")])
    posted: list[dict[str, Any]] = []
    state = tmp_path / "state.json"
    brief = build(cfg, TODAY, state, send_notifications=True, sources=make_sources(posted))
    assert posted == [] and state.exists()
    assert brief["edgar"] == "ok" and len(brief["filings"]) == 2
    assert brief["alerts"][0]["key"] == "softcall-crossed:B1"
    assert all(a["new"] for a in brief["alerts"])

    # Deuxième passage : rien de nouveau, rien d'envoyé.
    brief = build(cfg, TODAY, state, send_notifications=True, sources=make_sources(posted))
    assert posted == [] and not any(a["new"] for a in brief["alerts"])


def test_new_items_are_pushed(cfg: Config, tmp_path: Path) -> None:
    state = tmp_path / "state.json"
    state.write_text('{"active_alerts": [], "seen_filings": []}')
    cfg = Config(cfg.cbresearch_root, markets=[], bonds=[BondSpec("B1")])  # pas d'alerte marché
    posted: list[dict[str, Any]] = []
    brief = build(
        cfg, TODAY, state, send_notifications=True, digest=True, sources=make_sources(posted)
    )
    titles = [m["title"] for m in posted]
    # alerte high + dépôt « pricing » (le rachat d'un émetteur non suivi reste dans l'app) + résumé
    assert titles == ["t", "CB · Émission placée : Ex (EX)", "cb-watch · le point du jour"]
    assert brief["notified"] == 3
    assert all(m["topic"] == "secret-topic" for m in posted)


def test_without_secrets_nothing_is_sent_and_edgar_is_off(cfg: Config, tmp_path: Path) -> None:
    posted: list[dict[str, Any]] = []
    brief = build(
        cfg,
        TODAY,
        tmp_path / "s.json",
        send_notifications=True,
        sources=make_sources(posted, env={}),
    )
    assert posted == [] and brief["filings"] == [] and brief["edgar"].startswith("désactivée")


def test_big_index_move_creates_market_alert(cfg: Config, tmp_path: Path) -> None:
    brief = build(cfg, TODAY, tmp_path / "s.json", sources=make_sources([], move=-3.0))
    assert any(a["key"].startswith("index-move:^GSPC") for a in brief["alerts"])


def test_digest_line() -> None:
    rows = [
        {"name": "S&P 500", "symbol": "^GSPC", "value": 5000.0, "change_pct": 0.42},
        {"name": "VIX", "symbol": "^VIX", "value": 14.21, "change_pct": -2.0},
        {"name": "US 10 ans", "value": 4.18, "unit": "%", "change_bp": 3.0},
        {"name": "Panne", "value": None},
    ]
    assert digest_line(rows) == "S&P 500 +0.4 % · VIX 14.2 · US 10 ans 4.18 % (+3 bp)"
