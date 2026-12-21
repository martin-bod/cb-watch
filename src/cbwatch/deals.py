"""Veille des opérations sur convertibles : dépôts SEC et presse réunis en fiches.

Une fiche donne l'opération (émission annoncée ou placée, remboursement anticipé,
rachat ou échange), l'émetteur avec un court pitch, les modalités quand elles sont
lisibles, et des liens : communiqué officiel, dépôt auprès du régulateur (SEC),
article de presse, site de l'entreprise.
"""

import time
from collections.abc import Callable, Iterable, MutableMapping
from typing import Any

from cbwatch import companies, edgar, news
from cbwatch.companies import Lookup, Profile

Deal = dict[str, Any]
DocFetcher = Callable[[str], bytes]

CATEGORY_MAP = {
    "offering": "offering",
    "pricing": "pricing",
    "redemption": "redemption",
    "repurchase": "repurchase",
    "exchange": "repurchase",
    "other": "other",
}
LABELS = news.LABELS


def _link(label: str, url: str) -> dict[str, str]:
    return {"label": label, "url": url}


def _profile_fields(p: Profile | None) -> dict[str, Any]:
    if not p:
        return {}
    return {
        "pitch": p.get("pitch", ""),
        "sector": p.get("sector", ""),
        "market_cap_usd": p.get("market_cap_usd"),
        "website": p.get("website", ""),
        "ticker_yahoo": p.get("ticker", ""),
    }


def sec_deal(f: edgar.Filing, details: dict[str, str], prof: Profile | None) -> Deal:
    """Fiche d'un dépôt EDGAR (communiqué lu si possible)."""
    category = CATEGORY_MAP.get(f.category, "other")
    links = []
    if f.document:
        links.append(_link("Communiqué officiel (pièce du 8-K)", f.document))
    links.append(_link(f"Dépôt {f.form} à la SEC", f.url))
    deal: Deal = {
        "key": f"sec:{f.adsh}",
        "source": "SEC",
        "category": category,
        "label": LABELS.get(category, category),
        "company": f.company,
        "ticker": f.ticker,
        "title": details.get("title") or f"{f.company} : {f.label.lower()}",
        "date": f.filed,
        "tracked": f.tracked,
        "terms": {k: details[k] for k in edgar.TERMS if k in details},
        **_profile_fields(prof),
    }
    if details.get("about"):
        deal["pitch"] = companies.pitch_of(details["about"])
    if deal.get("website"):
        links.append(_link("Site de l'entreprise", deal["website"]))
    links.append(_link("Presse", news.search_url(f"{f.company} convertible")))
    deal["links"] = links
    return deal


def press_deal(a: news.Article, prof: Profile | None) -> Deal:
    """Fiche d'un article de presse."""
    company = (prof or {}).get("name") or a.company
    ticker = (prof or {}).get("ticker") or a.ticker
    links = [_link(("Communiqué officiel" if a.official else "Article") + f" ({a.source})", a.url)]
    links += [_link(f"Article ({o['source']})", o["url"]) for o in a.others]
    deal: Deal = {
        "key": f"press:{a.url}",
        "source": "Presse",
        "category": a.category,
        "label": LABELS.get(a.category, a.category),
        "company": company or a.title.split(" ")[0],
        "ticker": ticker,
        "title": a.title,
        "date": a.published[:10],
        "tracked": False,
        "terms": {"amount": a.amount} if a.amount else {},
        **_profile_fields(prof),
    }
    if deal.get("website"):
        links.append(_link("Site de l'entreprise", deal["website"]))
    if ticker and "." not in ticker:
        links.append(
            _link(
                "Dépôts SEC",
                "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&type=8-K&CIK=" + ticker,
            )
        )
    if company:
        links.append(_link("Plus de presse", news.search_url(f"{company} convertible")))
    deal["links"] = links
    return deal


def build(
    filings: Iterable[edgar.Filing],
    articles: Iterable[news.Article],
    *,
    details_cache: MutableMapping[str, dict[str, str]],
    profile_cache: MutableMapping[str, Profile],
    fetch_doc: DocFetcher | None = None,
    lookup: Lookup | None = None,
    min_market_cap_usd: float = 5e8,
    min_amount_usd_m: float = 100.0,
    limit: int = 30,
) -> list[Deal]:
    """Fiches des opérations, suivies d'abord puis les plus récentes."""
    deals: list[Deal] = []
    sec_by_ticker: dict[tuple[str, str], Deal] = {}
    for f in filings:
        prof = companies.profile(f.company, f.ticker, profile_cache, lookup)
        cap = (prof or {}).get("market_cap_usd")
        if not f.tracked and cap is not None and cap < min_market_cap_usd:
            continue  # micro-capitalisation ou coquille (SPAC) : bruit, pas une CB institutionnelle
        details = details_cache.get(f.adsh)
        if details is None and fetch_doc is not None and f.document:
            try:
                details = edgar.document_details(fetch_doc(f.document).decode("utf-8", "replace"))
            except Exception:
                details = None  # nouvel essai au prochain passage
            else:
                details_cache[f.adsh] = details
            time.sleep(edgar.PAUSE)
        deal = sec_deal(f, details or {}, prof)
        deals.append(deal)
        if f.ticker:
            sec_by_ticker[(f.ticker.upper(), deal["category"])] = deal

    for a in articles:
        prof = companies.profile(a.company, a.ticker, profile_cache, lookup)
        cap = (prof or {}).get("market_cap_usd")
        if cap is not None and cap < min_market_cap_usd:
            continue  # petite capitalisation : hors du marché des CB institutionnelles
        if cap is None and (a.amount_usd_m is None or a.amount_usd_m < min_amount_usd_m):
            continue  # émetteur inconnu et montant faible ou absent
        deal = press_deal(a, prof)
        twin = sec_by_ticker.get((str(deal["ticker"]).upper(), deal["category"]))
        if twin is not None:  # même opération que le dépôt SEC : on ajoute juste l'article
            twin["links"].insert(1, deal["links"][0])
            continue
        deals.append(deal)

    deals.sort(key=lambda d: d["date"], reverse=True)
    deals.sort(key=lambda d: not d["tracked"])
    return deals[:limit]
