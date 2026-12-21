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


def test_one_failing_query_does_not_stop_the_others(edgar_payload: dict[str, Any]) -> None:
    import io
    import urllib.error
    from email.message import Message

    calls: list[str] = []

    def fetch(url: str) -> bytes:
        calls.append(url)
        if len(calls) == 1:
            raise urllib.error.HTTPError(
                url, 500, "Internal Server Error", Message(), io.BytesIO(b"<h1>Oops</h1>")
            )
        return json.dumps(edgar_payload).encode()

    errors: list[str] = []
    out = edgar.search("x", date(2026, 12, 21), 3, fetch=fetch, errors=errors)
    assert len(out) == 3 and len(calls) == len(edgar.QUERIES)
    assert len(errors) == 1 and "pricing" in errors[0] and "HTTP 500 (Oops)" in errors[0]

    def always_fail(url: str) -> bytes:
        raise OSError("hors ligne")

    with pytest.raises(RuntimeError, match="toutes les requêtes"):
        edgar.search("x", date(2026, 12, 21), 3, fetch=always_fail)


def test_search_detects_sec_refusal() -> None:
    with pytest.raises(PermissionError, match="SEC_USER_AGENT"):
        edgar.search(
            "x", date(2026, 12, 21), 3, fetch=lambda _: b"<html>Undeclared Automated Tool</html>"
        )
