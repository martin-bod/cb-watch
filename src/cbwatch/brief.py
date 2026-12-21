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
from cbwatch import edgar, notify
from cbwatch.alerts import Alert
from cbwatch.config import Config
from cbwatch.markets import Closes, fetch_closes, market_rows
from cbwatch.state import State

NOTIFIED_LEVELS = frozenset({"high", "warn"})
"""Niveaux d'alerte poussés sur le téléphone ; ``info`` reste dans l'app."""
NOTIFIED_CATEGORIES = frozenset({"pricing", "redemption"})
"""Dépôts EDGAR poussés même quand l'émetteur n'est pas suivi."""


@dataclass(slots=True)
class Sources:
    """Accès au monde extérieur, remplaçables dans les tests."""

    closes: Callable[[Sequence[str]], dict[str, Closes]] = fetch_closes
    markets: Callable[..., list[dict[str, Any]]] = market_rows
    bond: Callable[..., tuple[dict[str, Any], list[Alert]]] | None = None
    ticker: Callable[[str, Config], str | None] | None = None
    filings: Callable[..., list[edgar.Filing]] = edgar.search
    post: notify.Poster | None = None
    env: dict[str, str] = field(default_factory=lambda: dict(os.environ))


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
    symbols = [m.symbol for m in cfg.markets if m.kind == "yahoo"]
    symbols += [t for t in tickers.values() if t not in symbols]
    try:
        closes = src.closes(symbols)
    except Exception as exc:
        errors.append(f"cotations Yahoo: {exc}")
        closes = {}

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
            )
            edgar_status = "ok"
        except Exception as exc:
            errors.append(f"EDGAR: {exc}")
            edgar_status = "erreur"

    first_run = not state_path.exists()
    state = State.load(state_path)
    alert_list = rules.sort_alerts(all_alerts)
    new_keys = state.new_alert_keys({a.key for a in alert_list})
    new_adsh = state.new_filings([f.adsh for f in filings])
    state.save(state_path)

    brief: dict[str, Any] = {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "date": today.isoformat(),
        "markets": markets,
        "alerts": [{**a.as_dict(), "new": a.key in new_keys} for a in alert_list],
        "bonds": bonds,
        "filings": [{**f.as_dict(), "new": f.adsh in new_adsh} for f in filings],
        "edgar": edgar_status,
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
            push_filings = [
                f
                for f in filings
                if f.adsh in new_adsh and (f.tracked or f.category in NOTIFIED_CATEGORIES)
            ]
            messages = notify.build_messages(topic, push_alerts, push_filings, cfg.site_url)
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
