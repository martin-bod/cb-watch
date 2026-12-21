from pathlib import Path

from cbwatch import news

FIXTURE = (Path(__file__).parent / "fixtures" / "news_rss.xml").read_bytes()


def test_parse_rss_strips_the_source_and_flags_official_wires() -> None:
    items = news.parse_rss(FIXTURE)
    assert items[0].title.endswith("Convertible Senior Notes Offering")
    assert items[0].source == "GlobeNewswire" and items[0].official
    assert items[0].published == "2026-12-21T12:00+00:00"
    assert not items[1].official


def test_classify_company_and_amount() -> None:
    t = "Acme Corp (NASDAQ: ACME) Announces Pricing of $750 Million Convertible Senior Notes"
    assert news.classify(t) == "pricing"
    assert news.company_of(t) == ("Acme Corp", "ACME")
    assert news.amount_of(t) == ("USD 750 m", 750.0)
    assert news.classify("Exemple SA lance une émission d'OCEANE") == "offering"
    assert news.classify("Acme Calls for Redemption of its 2027 Convertible Notes") == "redemption"
    assert news.classify("Acme Announces Repurchase of Convertible Notes") == "repurchase"
    assert news.amount_of("1,5 milliard d'euros d'OCEANE")[0] == "EUR 1.5 md"
    assert news.amount_of("KRW 150 Billion Convertible Bonds") == ("KRW 150 md", 108.0)
    assert news.amount_of("Raises $250,000") == ("USD 0.25 m", 0.25)


def test_cb_articles_filters_and_groups() -> None:
    arts = news.cb_articles(3, 50.0, fetch=lambda url: FIXTURE, queries=(("q", "en"),))
    assert [a.company for a in arts] == ["Acme Corp", "Exemple SA"]
    acme = arts[0]
    # le communiqué officiel mène, les deux autres articles sont rattachés
    assert acme.source == "GlobeNewswire" and len(acme.others) == 2
    assert arts[1].category == "offering" and arts[1].amount == "EUR 1.5 md"


def test_macro_headlines_keep_known_sources_only() -> None:
    items = news.macro_headlines(5, fetch=lambda url: FIXTURE)
    assert [a.source for a in items] == ["Reuters"]


def test_rss_url() -> None:
    url = news.rss_url('"convertible bonds"', "fr", 2)
    assert "when%3A2d" in url and "hl=fr" in url and "ceid=FR%3Afr" in url
