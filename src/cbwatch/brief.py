"""Assemble le brief quotidien (``site/data/brief.json``) et envoie les notifications."""

import json
import os
import traceback
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from cbwatch import alerts as rules
from cbwatch import deals as deal_feed
from cbwatch import edgar, net, news, notify, portfolio
from cbwatch.alerts import Alert
from cbwatch.companies import Lookup
from cbwatch.config import Config
from cbwatch.markets import Closes, fetch_closes, market_rows
from cbwatch.state import State

NOTIFIED_LEVELS = frozenset({"high", "warn"})
"""Niveaux d'alerte poussés sur le téléphone ; ``info`` reste dans l'app."""
NOTIFIED_CATEGORIES = frozenset({"offering", "pricing", "redemption"})
"""Opérations CB poussées même quand l'émetteur n'est pas suivi."""


@dataclass(slots=True)
class Sources:
    """Accès au monde extérieur, remplaçables dans les tests."""

    closes: Callable[[Sequence[str]], dict[str, Closes]] = fetch_closes
    markets: Callable[..., list[dict[str, Any]]] = market_rows
    bond: Callable[..., tuple[dict[str, Any], list[Alert]]] | None = None
    ticker: Callable[[str, Config], str | None] | None = None
    filings: Callable[..., list[edgar.Filing]] = edgar.search
    articles: Callable[..., list[news.Article]] = news.cb_articles
    headlines: Callable[..., list[news.Article]] = news.macro_headlines
    lookup: Lookup | None = None
    """Fiche d'un émetteur (Yahoo par défaut)."""
    fetch_doc: Callable[[str, str], bytes] | None = None
    """Lecture d'un document SEC ``(url, user_agent)``."""
    post: notify.Poster | None = None
    env: dict[str, str] = field(default_factory=lambda: dict(os.environ))


def _sec_get(url: str, user_agent: str) -> bytes:
    return net.get(url, headers={"User-Agent": user_agent})


def fx_symbols(currencies: set[str]) -> dict[str, str]:
    """Symbole Yahoo du taux de change vers l'euro de chaque devise (``USD`` → ``USDEUR=X``)."""
    out = {}
    for cur in sorted(currencies):
        base = "GBP" if cur == "GBp" else cur
        if base != "EUR":
            out[cur] = f"{base}EUR=X"
    return out


def fx_to_eur(fx: dict[str, str], closes: dict[str, Closes]) -> dict[str, float]:
    """Euros pour une unité de chaque devise (pence : 1/100 de livre)."""
    out = {"EUR": 1.0}
    for cur, sym in fx.items():
        series = closes.get(sym) or []
        if series:
            out[cur] = series[-1][1] / (100.0 if cur == "GBp" else 1.0)
    return out


def _bond_ticker(bond_id: str, cfg: Config) -> str | None:
    from cbwatch.holdings import latest_snapshot, snapshot_ticker

    path = latest_snapshot(bond_id, cfg.market_data)
    return None if path is None else snapshot_ticker(path)


def _value_bond(*args: Any) -> tuple[dict[str, Any], list[Alert]]:
    from cbwatch.holdings import value_bond

    return value_bond(*args)


def digest_line(rows: Sequence[dict[str, Any]], limit: int = 6) -> str:
    """``S&P 500 +0.4 % · VIX 14.2 · US 10 ans 4.18 % (+3 bp)``."""
    parts = []
    for row in rows:
        value = row.get("value")
        if value is None:
            continue
        if row.get("unit") == "%":
            bp = row.get("change_bp")
            move = f" ({bp:+.0f} bp)" if bp is not None else ""
            parts.append(f"{row['name']} {value:.2f} %{move}")
        elif row.get("symbol") == "^VIX":
            parts.append(f"VIX {value:.1f}")
        elif row.get("change_pct") is not None:
            parts.append(f"{row['name']} {row['change_pct']:+.1f} %")
        if len(parts) >= limit:
            break
    return " · ".join(parts)


def tracked_ciks(cfg: Config) -> list[str]:
    """CIK SEC des émetteurs des CB suivies (champ ``cik`` des term sheets)."""
    out = []
    for spec in cfg.bonds:
        path = cfg.library / "terms" / f"{spec.id}.json"
        if path.exists():
            cik = json.loads(path.read_text()).get("cik")
            if cik:
                out.append(str(cik))
    return out


def build(
    cfg: Config,
    today: date,
    state_path: Path,
    *,
    send_notifications: bool = False,
    digest: bool = False,
    sources: Sources | None = None,
) -> dict[str, Any]:
    """Construit le brief, met à jour l'état et notifie les nouveautés."""
    src = sources or Sources()
    bond_fn = src.bond or _value_bond
    ticker_fn = src.ticker or _bond_ticker
    errors: list[str] = []

    tickers: dict[str, str] = {}
    for spec in cfg.bonds:
        try:
            t = ticker_fn(spec.id, cfg)
            if t:
                tickers[spec.id] = t
        except Exception as exc:
            errors.append(f"{spec.id}: {exc}")
    names = portfolio.load_universe(cfg.universe)
    stock_symbols = portfolio.symbols(names, [*tickers.values(), *cfg.portfolio_extra])
    fx = fx_symbols({portfolio.currency_of(s) for s in stock_symbols})
    symbols = [m.symbol for m in cfg.markets if m.kind == "yahoo"]
    seen = set(symbols)
    for sym in [*fx.values(), *stock_symbols]:
        if sym not in seen:
            symbols.append(sym)
            seen.add(sym)
    try:
        closes = src.closes(symbols)
    except Exception as exc:
        errors.append(f"cotations Yahoo: {exc}")
        closes = {}
    quotes = portfolio.quote_rows(names, stock_symbols, closes)

    markets = src.markets(cfg.markets, closes, today, errors)
    all_alerts: list[Alert] = rules.market_alerts(markets, cfg.alerts)

    bonds = []
    for spec in cfg.bonds:
        try:
            row, bond_alerts = bond_fn(spec, cfg, closes, today)
        except Exception as exc:
            errors.append(f"{spec.id}: {exc}")
            traceback.print_exc()
            row, bond_alerts = {"id": spec.id, "error": str(exc)}, []
        bonds.append(row)
        all_alerts += bond_alerts

    user_agent = src.env.get("SEC_USER_AGENT", "").strip()
    filings: list[edgar.Filing] = []
    edgar_status = "désactivée : définir SEC_USER_AGENT"
    if user_agent:
        try:
            filings = src.filings(
                user_agent,
                today,
                cfg.edgar_lookback_days,
                tracked_ciks(cfg),
                cfg.edgar_max_items,
                errors=errors,
            )
            edgar_status = "ok"
        except Exception as exc:
            errors.append(f"EDGAR: {exc}")
            edgar_status = "erreur"

    first_run = not state_path.exists()
    state = State.load(state_path)

    articles: list[news.Article] = []
    headlines: list[news.Article] = []
    if cfg.news.enabled:
        try:
            articles = src.articles(cfg.news.lookback_days, cfg.news.min_amount_usd_m)
        except Exception as exc:
            errors.append(f"presse CB: {exc}")
        try:
            headlines = src.headlines(cfg.news.macro_headlines)
        except Exception as exc:
            errors.append(f"titres macro: {exc}")

    fetch_doc = None
    if user_agent:
        sec_get = src.fetch_doc or _sec_get

        def fetch_doc(url: str) -> bytes:
            return sec_get(url, user_agent)

    deal_list = deal_feed.build(
        filings,
        articles,
        details_cache=state.documents,
        profile_cache=state.profiles,
        fetch_doc=fetch_doc,
        lookup=src.lookup,
        min_market_cap_usd=cfg.news.min_market_cap_usd,
        min_amount_usd_m=cfg.news.min_amount_usd_m,
        limit=cfg.news.max_deals,
    )

    alert_list = rules.sort_alerts(all_alerts)
    new_keys = state.new_alert_keys({a.key for a in alert_list})
    new_deals = state.new_items([d["key"] for d in deal_list])
    state.save(state_path)
    for d in deal_list:
        d["new"] = d["key"] in new_deals

    brief: dict[str, Any] = {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "date": today.isoformat(),
        "markets": markets,
        "headlines": [
            {"title": a.title, "source": a.source, "url": a.url, "published": a.published}
            for a in headlines
        ],
        "alerts": [{**a.as_dict(), "new": a.key in new_keys} for a in alert_list],
        "bonds": bonds,
        "deals": deal_list,
        "edgar": edgar_status,
        "quotes": quotes,
        "fx_to_eur": fx_to_eur(fx, closes),
        "errors": errors,
    }

    topic = src.env.get("NTFY_TOPIC", "").strip()
    brief["notified"] = 0
    if send_notifications and topic:
        if first_run:
            messages = []  # premier passage : on mémorise l'existant sans tout pousser
        else:
            push_alerts = [
                a for a in alert_list if a.key in new_keys and a.level in NOTIFIED_LEVELS
            ]
            push_deals = [
                d
                for d in deal_list
                if d["new"] and (d["tracked"] or d["category"] in NOTIFIED_CATEGORIES)
            ]
            messages = notify.build_messages(topic, push_alerts, push_deals, cfg.site_url)
        if digest:
            messages.append(
                notify.digest_message(topic, digest_line(markets), len(alert_list), cfg.site_url)
            )
        try:
            brief["notified"] = notify.send(messages, src.post)
        except Exception as exc:
            errors.append(f"ntfy: {exc}")
    return brief


def write(brief: dict[str, Any], out: Path) -> None:
    """Écrit le brief en JSON."""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(brief, ensure_ascii=False, indent=1) + "\n")
