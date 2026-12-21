from pathlib import Path

from cbwatch import notify
from cbwatch.alerts import Alert
from cbwatch.edgar import Filing
from cbwatch.state import State


def test_state_tracks_new_keys_and_filings(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    s = State.load(path)
    assert s.new_alert_keys({"a", "b"}) == {"a", "b"}
    assert s.new_filings(["x"]) == {"x"}
    s.save(path)
    s = State.load(path)
    assert s.new_alert_keys({"b", "c"}) == {"c"}
    assert s.new_alert_keys({"a", "b", "c"}) == {"a"}  # « a » revenue : de nouveau notifiable
    assert s.new_filings(["x", "y"]) == {"y"}


def _filing(tracked: bool) -> Filing:
    return Filing(
        "1", "pricing", "Émission placée", "Ex Corp", "EX", "1", "8-K", "2026-12-19", "u", tracked
    )


def test_messages_and_summary() -> None:
    alerts = [Alert(str(i), "warn", f"t{i}", "b") for i in range(7)]
    msgs = notify.build_messages("topic", alerts, [_filing(True)], click="https://site")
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
