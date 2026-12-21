import json
from datetime import date
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest

from cbwatch import edgar


def test_split_display_name() -> None:
    assert edgar.split_display_name("Strategy Inc  (MSTR)  (CIK 0001050446)") == (
        "Strategy Inc",
        "MSTR",
    )
    assert edgar.split_display_name("Ex Corp  (EXWD, EXWDW)  (CIK 0000999999)") == (
        "Ex Corp",
        "EXWD",
    )
    assert edgar.split_display_name("Private LLC  (CIK 0000888888)") == ("Private LLC", "")


def test_parse_hits(edgar_payload: dict[str, Any]) -> None:
    out = edgar.parse_hits(edgar_payload, "pricing", tracked_ciks=["0001050446"])
    assert len(out) == 3
    mstr = out[0]
    assert mstr.tracked and mstr.ticker == "MSTR" and mstr.label == "Émission placée"
    assert mstr.url == (
        "https://www.sec.gov/Archives/edgar/data/1050446/000105044626000210/"
        "0001050446-26-000210-index.htm"
    )
    assert not out[1].tracked


def test_merge_dedupes_keeps_first_category_and_puts_tracked_first(
    edgar_payload: dict[str, Any],
) -> None:
    a = edgar.parse_hits(edgar_payload, "pricing", ["0001050446"])
    b = edgar.parse_hits(edgar_payload, "redemption", ["0001050446"])
    out = edgar.merge([a, b], limit=10)
    assert len(out) == 3
    assert {f.category for f in out} == {"pricing"}
    assert out[0].ticker == "MSTR"  # suivi, en tête
    assert [f.filed for f in out[1:]] == ["2026-12-19", "2026-12-17"]  # puis du plus récent


def test_search_builds_queries_and_merges(edgar_payload: dict[str, Any]) -> None:
    urls: list[str] = []

    def fetch(url: str) -> bytes:
        urls.append(url)
        return json.dumps(edgar_payload).encode()

    out = edgar.search("Nom test@example.com", date(2026, 12, 21), 3, fetch=fetch)
    assert len(urls) == len(edgar.QUERIES) and len(out) == 3
    q = parse_qs(urlparse(urls[0]).query)
    assert q["forms"] == ["8-K"] and q["startdt"] == ["2026-12-18"] and q["enddt"] == ["2026-12-21"]


def test_search_detects_sec_refusal() -> None:
    with pytest.raises(RuntimeError, match="SEC_USER_AGENT"):
        edgar.search(
            "x", date(2026, 12, 21), 3, fetch=lambda _: b"<html>Undeclared Automated Tool</html>"
        )
