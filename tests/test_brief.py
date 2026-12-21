from datetime import date
from pathlib import Path
from typing import Any

from cbwatch import news
from cbwatch.alerts import Alert
from cbwatch.brief import Sources, build, digest_line, fx_symbols, fx_to_eur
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

    def filings(*_: Any, **__: Any) -> list[Filing]:
        return [
            Filing("A1", "pricing", "Émission placée", "Ex", "EX", "9", "8-K", "2026-12-19", "u"),
            Filing("A2", "repurchase", "Rachat", "Ex", "EX", "9", "8-K", "2026-12-19", "u"),
        ]

    def articles(*_: Any) -> list[news.Article]:
        a = news.Article(
            "Big Co Prices €600m Convertible Bonds",
            "Wire",
            "",
            "https://n/1",
            "2026-12-20T08:00+00:00",
            category="pricing",
            company="Big Co",
            amount="EUR 600 m",
            amount_usd_m=660.0,
        )
        return [a]

    def headlines(*_: Any) -> list[news.Article]:
        return [
            news.Article(
                "Fed holds",
                "Reuters",
                "https://www.reuters.com",
                "https://n/2",
                "2026-12-21T08:00+00:00",
            )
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
        articles=articles,
        headlines=headlines,
        lookup=lambda name, ticker: {
            "name": name,
            "ticker": ticker or "BIG",
            "pitch": f"{name} does things.",
            "market_cap_usd": 5e9,
        },
        fetch_doc=lambda url, ua: b"",
        post=lambda url, msg: posted.append(msg) or 200,
        env=env if env is not None else {"SEC_USER_AGENT": "x", "NTFY_TOPIC": "secret-topic"},
    )


def _cfg(cfg: Config, tmp_path: Path, markets: bool = True) -> Config:
    universe = tmp_path / "universe.csv"
    universe.write_text("symbol,name,index\nAAPL,Apple Inc.,S&P 500\nMC.PA,LVMH,CAC 40\n")
    return Config(
        cfg.cbresearch_root,
        markets=cfg.markets if markets else [],
        bonds=[BondSpec("B1")],
        universe=universe,
        portfolio_extra=["SHOP.TO"],
    )


def test_first_run_primes_state_without_pushing(cfg: Config, tmp_path: Path) -> None:
    cfg = _cfg(cfg, tmp_path)
    posted: list[dict[str, Any]] = []
    state = tmp_path / "state.json"
    brief = build(cfg, TODAY, state, send_notifications=True, sources=make_sources(posted))
    assert posted == [] and state.exists()
    assert brief["edgar"] == "ok"
    assert [d["key"] for d in brief["deals"]] == ["press:https://n/1", "sec:A1", "sec:A2"]
    assert brief["deals"][0]["pitch"] == "Big Co does things."
    assert brief["alerts"][0]["key"] == "softcall-crossed:B1"
    assert all(a["new"] for a in brief["alerts"]) and all(d["new"] for d in brief["deals"])
    assert [h["source"] for h in brief["headlines"]] == ["Reuters"]
    # cours de l'univers, des sous-jacents (TICK) et des ajouts ; change vers l'euro
    assert [q[0] for q in brief["quotes"]] == ["AAPL", "MC.PA", "TICK", "SHOP.TO"]
    assert set(brief["fx_to_eur"]) == {"EUR", "USD", "CAD"}

    # Deuxième passage : rien de nouveau, rien d'envoyé.
    brief = build(cfg, TODAY, state, send_notifications=True, sources=make_sources(posted))
    assert posted == [] and not any(a["new"] for a in brief["alerts"])
    assert not any(d["new"] for d in brief["deals"])


def test_new_items_are_pushed(cfg: Config, tmp_path: Path) -> None:
    state = tmp_path / "state.json"
    state.write_text('{"active_alerts": [], "seen": []}')
    cfg = _cfg(cfg, tmp_path, markets=False)  # pas d'alerte marché
    posted: list[dict[str, Any]] = []
    brief = build(
        cfg, TODAY, state, send_notifications=True, digest=True, sources=make_sources(posted)
    )
    titles = [m["title"] for m in posted]
    # alerte high, émission placée (presse), émission placée (SEC) ; le rachat d'un émetteur
    # non suivi reste dans l'app ; puis le résumé
    assert titles == [
        "t",
        "CB · Émission placée : Big Co (BIG)",
        "CB · Émission placée : Ex (EX)",
        "cb-watch · le point du jour",
    ]
    assert brief["notified"] == 4
    assert all(m["topic"] == "secret-topic" for m in posted)


def test_without_secrets_nothing_is_sent_and_edgar_is_off(cfg: Config, tmp_path: Path) -> None:
    posted: list[dict[str, Any]] = []
    brief = build(
        _cfg(cfg, tmp_path),
        TODAY,
        tmp_path / "s.json",
        send_notifications=True,
        sources=make_sources(posted, env={}),
    )
    assert posted == [] and brief["edgar"].startswith("désactivée")
    assert [d["source"] for d in brief["deals"]] == ["Presse"]


def test_big_index_move_creates_market_alert(cfg: Config, tmp_path: Path) -> None:
    brief = build(_cfg(cfg, tmp_path), TODAY, tmp_path / "s.json", sources=make_sources([]))
    assert any(a["key"].startswith("index-move:^GSPC") for a in brief["alerts"])


def test_fx() -> None:
    fx = fx_symbols({"EUR", "USD", "GBp"})
    assert fx == {"GBp": "GBPEUR=X", "USD": "USDEUR=X"}
    rates = fx_to_eur(fx, {"USDEUR=X": [("d", 0.93)], "GBPEUR=X": [("d", 1.2)]})
    assert rates == {"EUR": 1.0, "USD": 0.93, "GBp": 0.012}


def test_digest_line() -> None:
    rows = [
        {"name": "S&P 500", "symbol": "^GSPC", "value": 5000.0, "change_pct": 0.42},
        {"name": "VIX", "symbol": "^VIX", "value": 14.21, "change_pct": -2.0},
        {"name": "US 10 ans", "value": 4.18, "unit": "%", "change_bp": 3.0},
        {"name": "Panne", "value": None},
    ]
    assert digest_line(rows) == "S&P 500 +0.4 % · VIX 14.2 · US 10 ans 4.18 % (+3 bp)"
