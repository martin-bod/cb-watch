"""Notifications push par ntfy (application gratuite sur iPhone).

On publie en JSON sur ``https://ntfy.sh`` : le sujet (``NTFY_TOPIC``) joue le rôle
de mot de passe, car quiconque le connaît peut lire les messages. Choisir un nom
long et imprévisible.
"""

from collections.abc import Callable, Sequence
from typing import Any

from cbwatch.alerts import Alert

NTFY_SERVER = "https://ntfy.sh"
MAX_SINGLE = 5
PRIORITY = {"high": 5, "warn": 4, "info": 3}
TAGS = {"high": ["rotating_light"], "warn": ["warning"], "info": ["information_source"]}

Poster = Callable[[str, dict[str, Any]], int]


def alert_message(topic: str, alert: Alert, click: str = "") -> dict[str, Any]:
    """Message ntfy d'une alerte."""
    msg: dict[str, Any] = {
        "topic": topic,
        "title": alert.title,
        "message": alert.body,
        "priority": PRIORITY.get(alert.level, 3),
        "tags": TAGS.get(alert.level, []),
    }
    if alert.url or click:
        msg["click"] = alert.url or click
    return msg


def deal_message(topic: str, deal: dict[str, Any]) -> dict[str, Any]:
    """Message ntfy d'une opération sur convertibles."""
    who = f"{deal['company']} ({deal['ticker']})" if deal.get("ticker") else deal["company"]
    terms = deal.get("terms") or {}
    detail = " · ".join(str(terms[k]) for k in ("amount", "coupon", "maturity") if terms.get(k))
    body = deal.get("title", "")
    if detail:
        body += f"\n{detail}"
    if deal.get("pitch"):
        body += f"\n{deal['pitch']}"
    msg: dict[str, Any] = {
        "topic": topic,
        "title": f"CB · {deal['label']} : {who}",
        "message": body,
        "priority": 4 if deal.get("tracked") else 3,
        "tags": ["page_facing_up"],
    }
    if deal.get("links"):
        msg["click"] = deal["links"][0]["url"]
    return msg


def digest_message(topic: str, line: str, n_alerts: int, click: str = "") -> dict[str, Any]:
    """Résumé du matin : une ligne de marchés et le nombre d'alertes."""
    msg: dict[str, Any] = {
        "topic": topic,
        "title": "cb-watch · le point du jour",
        "message": line + (f"\n{n_alerts} alerte(s) en cours" if n_alerts else ""),
        "priority": 2,
        "tags": ["chart_with_upwards_trend"],
    }
    if click:
        msg["click"] = click
    return msg


def build_messages(
    topic: str,
    alerts: Sequence[Alert],
    deals: Sequence[dict[str, Any]],
    click: str = "",
) -> list[dict[str, Any]]:
    """Messages des nouveautés : au plus :data:`MAX_SINGLE` individuels, le reste résumé."""
    items: list[dict[str, Any]] = [alert_message(topic, a, click) for a in alerts]
    items += [deal_message(topic, d) for d in deals]
    if len(items) <= MAX_SINGLE:
        return items
    rest = items[MAX_SINGLE - 1 :]
    summary: dict[str, Any] = {
        "topic": topic,
        "title": f"cb-watch · {len(rest)} autres nouveautés",
        "message": "\n".join(f"• {m['title']}" for m in rest[:15]),
        "priority": 3,
        "tags": ["bell"],
    }
    if click:
        summary["click"] = click
    return [*items[: MAX_SINGLE - 1], summary]


def send(messages: Sequence[dict[str, Any]], post: Poster | None = None) -> int:
    """Publie les messages ; renvoie le nombre envoyés."""
    from cbwatch import net

    poster = post or net.post_json
    sent = 0
    for msg in messages:
        if poster(NTFY_SERVER, msg) < 300:
            sent += 1
    return sent
