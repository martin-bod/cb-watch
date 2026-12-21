from pathlib import Path

from cbwatch import notify
from cbwatch.alerts import Alert
from cbwatch.state import MAX_CACHE, State


def test_state_tracks_new_keys_and_items(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    s = State.load(path)
    assert s.new_alert_keys({"a", "b"}) == {"a", "b"}
    assert s.new_items(["sec:x"]) == {"sec:x"}
    s.profiles["acme"] = {"name": "Acme"}
    s.save(path)
    s = State.load(path)
    assert s.new_alert_keys({"b", "c"}) == {"c"}
    assert s.new_alert_keys({"a", "b", "c"}) == {"a"}  # « a » revenue : de nouveau notifiable
    assert s.new_items(["sec:x", "press:y"]) == {"press:y"}
    assert s.profiles == {"acme": {"name": "Acme"}}


def test_state_reads_the_previous_format_and_trims_caches(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    path.write_text('{"active_alerts": ["a"], "seen_filings": ["old"]}')
    s = State.load(path)
    assert s.seen == ["old"] and s.active_alerts == {"a"}
    s.documents = {str(i): {} for i in range(MAX_CACHE + 50)}
    s.save(path)
    assert len(State.load(path).documents) == MAX_CACHE


def _deal(tracked: bool) -> dict[str, object]:
    return {
        "company": "Ex Corp",
        "ticker": "EX",
        "label": "Émission placée",
        "title": "Ex Corp Prices $500 Million Convertible Senior Notes",
        "terms": {"amount": "$500 million", "coupon": "0.5%"},
        "pitch": "Ex makes widgets.",
        "tracked": tracked,
        "links": [{"label": "Communiqué", "url": "https://example.com/pr"}],
    }


def test_deal_message() -> None:
    msg = notify.deal_message("topic", _deal(True))
    assert msg["title"] == "CB · Émission placée : Ex Corp (EX)"
    assert "$500 million · 0.5%" in msg["message"] and "Ex makes widgets." in msg["message"]
    assert msg["click"] == "https://example.com/pr" and msg["priority"] == 4


def test_messages_and_summary() -> None:
    alerts = [Alert(str(i), "warn", f"t{i}", "b") for i in range(7)]
    msgs = notify.build_messages("topic", alerts, [_deal(False)], click="https://site")
    assert len(msgs) == notify.MAX_SINGLE
    assert msgs[0]["priority"] == 4 and msgs[0]["click"] == "https://site"
    assert msgs[-1]["title"] == "cb-watch · 4 autres nouveautés"
    assert "• CB · Émission placée : Ex Corp (EX)" in msgs[-1]["message"]


def test_send_counts_successes() -> None:
    sent: list[dict[str, object]] = []

    def post(url: str, msg: dict[str, object]) -> int:
        sent.append(msg)
        return 200 if len(sent) == 1 else 500

    assert notify.send([{"a": 1}, {"b": 2}], post) == 1
    assert len(sent) == 2
