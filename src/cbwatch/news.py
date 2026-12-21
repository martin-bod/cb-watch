"""Presse : annonces d'obligations convertibles et grands titres macro (Google News RSS).

Les flux RSS de recherche de Google News sont publics et réservés à un usage de
lecteur de flux personnel : l'app n'en reprend que le titre, la source, la date et le
lien. Les titres sont classés (émission, placement, remboursement, rachat), l'émetteur
est extrait du titre, et les articles sur la même opération sont regroupés.
"""

import email.utils
import re
import urllib.parse
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

RSS_URL = "https://news.google.com/rss/search"

CB_QUERIES: tuple[tuple[str, str], ...] = (
    ('"convertible senior notes" (pricing OR offering OR prices)', "en"),
    ('"convertible bonds" (offering OR placement OR pricing OR launches)', "en"),
    ('"exchangeable bonds" (offering OR placement OR pricing)', "en"),
    ('"obligations convertibles" OR OCEANE', "fr"),
)
"""Requêtes Google News (texte, langue)."""

MACRO_QUERY = "(Fed OR ECB OR BCE OR inflation OR payrolls OR GDP OR recession OR tariffs)"

OFFICIAL_SOURCES = (
    "globenewswire.com",
    "businesswire.com",
    "prnewswire.com",
    "newsfilecorp.com",
    "accessnewswire.com",
    "actusnews.com",
)
"""Diffuseurs de communiqués : leurs articles sont les communiqués des émetteurs."""

MACRO_SOURCES = (
    "reuters.com",
    "bloomberg.com",
    "ft.com",
    "wsj.com",
    "cnbc.com",
    "apnews.com",
    "lesechos.fr",
    "marketwatch.com",
    "economist.com",
    "barrons.com",
    "lemonde.fr",
    "bfmtv.com",
)
"""Sources retenues pour les titres macro (peu nombreux mais fiables)."""

_STRONG = re.compile(
    r"convertible senior|convertible (bonds?|debentures)|convertible notes (offering|due)|"
    r"exchangeable (bonds|notes)|obligations? convertibles?|\boceanes?\b",
    re.I,
)
_EXCLUDE = re.compile(
    r"conversion of|on conversion|converts all|appendix 3b|unquoted|issues? [\d,.]+ (million )?"
    r"(ordinary )?shares|to issue [\d,.]+|options? issue|share purchase plan|class action|"
    r"tender offer|term sheet|delisting|maturity, ",
    re.I,
)
_CATEGORIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("redemption", re.compile(r"redemption|redeem|calls? (its|for)|remboursement", re.I)),
    ("repurchase", re.compile(r"repurchase|buy ?back|exchange (offer|of)|rachat|échange", re.I)),
    (
        "pricing",
        re.compile(
            r"\bpric(es|ed|ing)\b|upsized|successful|placed|completes|closes|"
            r"\bissues\b|\bémet\b|\bémise?s?\b|réussit|succès|fixe les modalités|"
            r"placement",
            re.I,
        ),
    ),
    (
        "offering",
        re.compile(
            r"propos|launch|announces? .*offering|intends|plans|to offer|"
            r"to issue|decides|approves?|lance|annonce|émission|projet",
            re.I,
        ),
    ),
)
_VERBS = re.compile(
    r"\s+(announces?|announced|prices|priced|launches|launched|proposes|proposed|completes|"
    r"completed|closes|closed|upsizes|upsized|plans|intends|to offer|to issue|files|reports|"
    r"successfully|decides|approves?|issues|shareholders|board|lance|annonce|réussit|place|"
    r"émet|fixe)\b",
    re.I,
)
_TICKER = re.compile(r"\(\s*(?:[A-Za-z]+\s*:\s*)?([A-Z][A-Z0-9.\-]{0,9})\s*\)")
_AMOUNT = re.compile(
    r"(US\$|A\$|C\$|\$|€|£|¥|\b[A-Z]{3}\s?)\s?([\d][\d,.]*)\s?"
    r"(billion|bn|million|mn|m|milliards?|millions?|k)?\b",
    re.I,
)
_CURRENCY = {
    "$": "USD",
    "us$": "USD",
    "usd": "USD",
    "€": "EUR",
    "eur": "EUR",
    "£": "GBP",
    "chf": "CHF",
    "¥": "JPY",
    "jpy": "JPY",
    "a$": "AUD",
    "c$": "CAD",
}

LABELS = {
    "pricing": "Émission placée",
    "offering": "Émission annoncée",
    "redemption": "Remboursement anticipé",
    "repurchase": "Rachat / échange",
    "other": "Autre",
}


@dataclass(slots=True)
class Article:
    """Un article de presse."""

    title: str
    source: str
    source_url: str
    url: str
    published: str
    """Date ISO (UTC)."""
    category: str = "other"
    company: str = ""
    ticker: str = ""
    amount: str = ""
    """Montant lu dans le titre, par exemple ``"USD 500 m"``."""
    amount_usd_m: float | None = None
    official: bool = False
    others: list[dict[str, str]] = field(default_factory=list)
    """Autres articles sur la même opération (titre, source, lien)."""

    def as_dict(self) -> dict[str, Any]:
        """Forme JSON."""
        return asdict(self)


def rss_url(query: str, lang: str = "en", days: int = 3) -> str:
    """URL du flux de recherche Google News."""
    region = {"en": ("en-US", "US", "US:en"), "fr": ("fr", "FR", "FR:fr")}[lang]
    params = {"q": f"{query} when:{days}d", "hl": region[0], "gl": region[1], "ceid": region[2]}
    return f"{RSS_URL}?{urllib.parse.urlencode(params)}"


def search_url(text: str) -> str:
    """Lien vers une recherche Google News (pour lire la presse sur une entreprise)."""
    return "https://news.google.com/search?" + urllib.parse.urlencode({"q": text})


def parse_rss(xml_text: str | bytes) -> list[Article]:
    """Articles d'un flux RSS Google News."""
    root = ET.fromstring(xml_text)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        src = item.find("source")
        source = (src.text or "").strip() if src is not None else ""
        source_url = src.get("url", "") if src is not None else ""
        suffix = f" - {source}"
        if source and title.endswith(suffix):
            title = title[: -len(suffix)].strip()
        try:
            published = email.utils.parsedate_to_datetime(item.findtext("pubDate") or "")
            day = published.astimezone(UTC).isoformat(timespec="minutes")
        except (TypeError, ValueError):
            day = ""
        out.append(
            Article(
                title=title,
                source=source,
                source_url=source_url,
                url=(item.findtext("link") or "").strip(),
                published=day,
                official=any(d in source_url for d in OFFICIAL_SOURCES),
            )
        )
    return out


def classify(title: str) -> str:
    """Catégorie d'une annonce d'après son titre."""
    for name, pattern in _CATEGORIES:
        if pattern.search(title):
            return name
    return "other"


def company_of(title: str) -> tuple[str, str]:
    """Émetteur et ticker cités en tête de titre : ``"Acme Corp (NASDAQ: ACME) Prices …"``."""
    ticker_match = _TICKER.search(title)
    ticker = ticker_match.group(1) if ticker_match else ""
    m = _VERBS.search(title)
    head = title[: m.start()] if m else ""
    head = _TICKER.sub("", head).strip(" -:,")
    if len(head.split()) > 7:  # pas un nom d'entreprise
        head = ""
    return head, ticker


_AMOUNT_AFTER = re.compile(
    r"([\d][\d,.]*)\s?(milliards?|millions?|billion|million|bn|mn)\s?(?:d[e’']\s?)?"
    r"(euros?|dollars?|francs suisses|livres)",
    re.I,
)
_AFTER_CURRENCY = {"euro": "EUR", "dollar": "USD", "franc": "CHF", "livre": "GBP"}


def _number(text: str) -> float | None:
    """``1,5`` (virgule décimale française), ``1,500`` ou ``1.5`` en nombre."""
    text = text.rstrip(".,")
    decimal_comma = "," in text and "." not in text and len(text.split(",")[-1]) != 3
    try:
        return float(text.replace(",", ".") if decimal_comma else text.replace(",", ""))
    except ValueError:
        return None


def amount_of(title: str) -> tuple[str, float | None]:
    """Montant de l'opération lu dans le titre, et son équivalent approximatif en M USD."""
    m = _AMOUNT.search(title)
    after = _AMOUNT_AFTER.search(title)
    if after and (not m or not m.group(3)):
        cur = next(c for k, c in _AFTER_CURRENCY.items() if after.group(3).lower().startswith(k))
        number, unit = after.group(1), after.group(2).lower()
    elif m:
        raw = m.group(1).strip().lower()
        cur = _CURRENCY.get(raw, raw.upper())
        number, unit = m.group(2), (m.group(3) or "").lower()
    else:
        return "", None
    value = _number(number)
    if value is None:
        return "", None
    if unit.startswith(("b", "milliard")):
        millions = value * 1000.0
    elif unit.startswith("m"):
        millions = value
    elif unit == "k":
        millions = value / 1000.0
    else:  # montant en unités : « $250,000 »
        millions = value / 1e6
    rough_usd = {
        "USD": 1.0,
        "EUR": 1.1,
        "GBP": 1.3,
        "CHF": 1.15,
        "JPY": 0.0068,
        "AUD": 0.65,
        "CAD": 0.72,
        "KRW": 0.00072,
        "HKD": 0.13,
        "CNY": 0.14,
        "TWD": 0.031,
        "SGD": 0.75,
        "SEK": 0.095,
        "NOK": 0.093,
        "DKK": 0.15,
        "INR": 0.012,
    }.get(cur)
    if rough_usd is None:  # devise inconnue (ou mot en capitales pris pour une devise)
        return "", None
    text = f"{cur} {millions / 1000:g} md" if millions >= 1000 else f"{cur} {millions:g} m"
    return text, millions * rough_usd


def is_cb_deal(article: Article, min_amount_usd_m: float) -> bool:
    """Annonce d'une opération sur convertibles d'une taille institutionnelle."""
    title = article.title
    if not _STRONG.search(title) or _EXCLUDE.search(title):
        return False
    return article.amount_usd_m is None or article.amount_usd_m >= min_amount_usd_m


def _key(article: Article) -> str:
    """Clé de regroupement : l'émetteur (ou le début du titre) et la catégorie."""
    name = (article.ticker or article.company or " ".join(article.title.split()[:3])).lower()
    name = re.sub(r"[^a-z0-9]+", " ", name)
    name = re.sub(r"\b(inc|corp|corporation|ltd|plc|sa|se|ag|nv|co|group|holdings?)\b", "", name)
    return f"{' '.join(name.split())}|{article.category}"


def group(articles: Iterable[Article]) -> list[Article]:
    """Un article par opération : le communiqué officiel s'il y en a un, sinon le plus ancien."""
    groups: dict[str, list[Article]] = {}
    for a in articles:
        groups.setdefault(_key(a), []).append(a)
    out = []
    for items in groups.values():
        items.sort(key=lambda a: (not a.official, a.published))
        lead = items[0]
        seen = {lead.url}
        for other in items[1:]:
            if other.url not in seen and len(lead.others) < 3:
                lead.others.append({"title": other.title, "source": other.source, "url": other.url})
                seen.add(other.url)
        out.append(lead)
    return sorted(out, key=lambda a: a.published, reverse=True)


Fetcher = Callable[[str], bytes]


def _default_fetch(url: str) -> bytes:
    from cbwatch import net

    return net.get(url)


def cb_articles(
    days: int,
    min_amount_usd_m: float,
    fetch: Fetcher | None = None,
    queries: Sequence[tuple[str, str]] = CB_QUERIES,
) -> list[Article]:
    """Annonces de convertibles des ``days`` derniers jours, classées et regroupées."""
    get = fetch or _default_fetch
    found: dict[str, Article] = {}
    for query, lang in queries:
        for a in parse_rss(get(rss_url(query, lang, days))):
            a.category = classify(a.title)
            a.company, a.ticker = company_of(a.title)
            a.amount, a.amount_usd_m = amount_of(a.title)
            if is_cb_deal(a, min_amount_usd_m):
                found.setdefault(a.url, a)
    return group(found.values())


def macro_headlines(limit: int = 5, fetch: Fetcher | None = None) -> list[Article]:
    """Quelques grands titres macro du jour, de sources reconnues."""
    get = fetch or _default_fetch
    items: list[Article] = []
    for lang in ("en", "fr"):
        items += parse_rss(get(rss_url(MACRO_QUERY, lang, 1)))
    picked: list[Article] = []
    seen: set[str] = set()
    for a in sorted(items, key=lambda a: a.published, reverse=True):
        words = " ".join(a.title.lower().split()[:6])
        if words in seen or not any(d in a.source_url for d in MACRO_SOURCES):
            continue
        seen.add(words)
        picked.append(a)
        if len(picked) >= limit:
            break
    return picked


def parse_date(text: str) -> datetime | None:
    """Date ISO d'un article (``None`` si absente)."""
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None
