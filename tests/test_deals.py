from pathlib import Path
from typing import Any

from cbwatch import companies, deals, edgar, news

RELEASE = (Path(__file__).parent / "fixtures" / "press_release.htm").read_text()


def test_document_details() -> None:
    d = edgar.document_details(RELEASE)
    assert (
        d["title"]
        == "Acme Corp Announces Pricing of $750 Million Convertible Senior Notes Offering"
    )
    assert d["about"].startswith("Acme Corp designs and manufactures widgets")
    assert d["amount"] == "$750 million"
    assert d["coupon"] == "0.50%"
    assert d["maturity"] == "December 15, 2031"
    assert d["premium"] == "32.5%"
    assert d["conversion_price"] == "$125.40"


def test_pitch_and_profile() -> None:
    text = "Acme makes widgets. It sells them worldwide to many, many industrial customers. " * 5
    pitch = companies.pitch_of(text)
    assert pitch.startswith("Acme makes widgets. It sells them") and len(pitch) <= 320
    p = companies.profile_from_info(
        {
            "longName": "Acme",
            "longBusinessSummary": "Acme makes widgets.",
            "marketCap": 2e9,
            "currency": "EUR",
            "website": "https://acme.example",
        },
        "ACM.PA",
    )
    assert p["market_cap_usd"] == 2.2e9 and p["website"] == "https://acme.example"
    cache: dict[str, Any] = {}
    calls: list[str] = []

    def lookup(name: str, ticker: str) -> dict[str, Any] | None:
        calls.append(name)
        return None

    assert companies.profile("Nobody", "", cache, lookup) is None
    assert companies.profile("Nobody", "", cache, lookup) is None
    assert calls == ["Nobody"]  # l'échec est mis en cache aussi


def _filing() -> edgar.Filing:
    return edgar.Filing(
        "0001-26-1",
        "pricing",
        "Émission placée",
        "Acme Corp",
        "ACME",
        "1",
        "8-K",
        "2026-12-21",
        "https://sec/index",
        document="https://sec/ex99.htm",
    )


def _article(**kw: Any) -> news.Article:
    base: dict[str, Any] = dict(
        title="Acme Corp Prices $750 Million Convertible Senior Notes",
        source="Daily",
        source_url="",
        url="https://news/acme",
        published="2026-12-21T12:00+00:00",
        category="pricing",
        company="Acme Corp",
        ticker="ACME",
        amount="USD 750 m",
        amount_usd_m=750.0,
    )
    base.update(kw)
    return news.Article(**base)


def test_build_reads_the_release_and_merges_the_press_twin() -> None:
    docs: dict[str, Any] = {}
    fetched: list[str] = []

    def fetch(url: str) -> bytes:
        fetched.append(url)
        return RELEASE.encode()

    out = deals.build(
        [_filing()],
        [_article()],
        details_cache=docs,
        profile_cache={},
        fetch_doc=fetch,
        lookup=lambda n, t: {
            "name": n,
            "ticker": t,
            "pitch": "Yahoo pitch",
            "market_cap_usd": 1e10,
            "website": "https://acme.example",
            "sector": "Industrials",
        },
    )
    assert len(out) == 1  # l'article de presse rejoint la fiche SEC
    d = out[0]
    assert d["source"] == "SEC" and d["terms"]["coupon"] == "0.50%"
    assert d["pitch"].startswith("Acme Corp designs")  # le communiqué prime sur Yahoo
    labels = [link["label"] for link in d["links"]]
    assert labels[:3] == [
        "Communiqué officiel (pièce du 8-K)",
        "Article (Daily)",
        "Dépôt 8-K à la SEC",
    ]
    assert "Site de l'entreprise" in labels
    assert fetched == ["https://sec/ex99.htm"] and "0001-26-1" in docs
    # deuxième passage : le communiqué vient du cache
    deals.build(
        [_filing()],
        [],
        details_cache=docs,
        profile_cache={},
        fetch_doc=fetch,
        lookup=lambda n, t: None,
    )
    assert len(fetched) == 1


def test_small_sec_issuers_are_dropped_unless_tracked() -> None:
    tiny = {"name": "Tiny", "ticker": "ACME", "market_cap_usd": 1e7}
    common: dict[str, Any] = dict(details_cache={}, profile_cache={}, lookup=lambda n, t: tiny)
    assert deals.build([_filing()], [], **common) == []
    tracked = edgar.Filing(**{**_filing().as_dict(), "tracked": True})
    assert [d["company"] for d in deals.build([tracked], [], **common)] == ["Acme Corp"]


def test_title_must_be_about_notes() -> None:
    html = (
        "<p>2.2 Initial Exercise Price; Exercise of Rights</p><p>Acme Announces Notes Offering</p>"
    )
    assert edgar.document_details(html)["title"] == "Acme Announces Notes Offering"


def test_build_drops_small_or_unknown_issuers() -> None:
    small = _article(url="https://n/s", company="Small", ticker="SML", amount_usd_m=500.0)
    unknown_small = _article(
        url="https://n/u", company="Who", ticker="", amount="", amount_usd_m=None
    )
    unknown_big = _article(url="https://n/b", company="Big", ticker="", amount_usd_m=900.0)

    def lookup(name: str, ticker: str) -> dict[str, Any] | None:
        return (
            {"name": "Small Inc", "ticker": "SML", "market_cap_usd": 1e8}
            if name == "Small"
            else None
        )

    out = deals.build(
        [], [small, unknown_small, unknown_big], details_cache={}, profile_cache={}, lookup=lookup
    )
    assert [d["company"] for d in out] == ["Big"]
    assert out[0]["links"][-1]["label"] == "Plus de presse"
