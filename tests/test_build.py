import copy
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))
import build  # noqa: E402

JST = build.JST
NOW = datetime(2026, 12, 4, 6, 30, tzinfo=JST)


def base(**kw):
    f = {
        "id": "x-2027", "name": "X Fest", "edition": "2027", "kind": "フェス", "scale": "大規模", "country": "アメリカ",
        "city": "インディオ", "venue": "", "tz": "America/Los_Angeles", "start": "2027-04-09", "end": "2027-04-11",
        "status": "配信決定", "platforms": ["YouTube"], "modes": ["生配信"],
        "watch": [{"label": "YouTube", "url": "https://www.youtube.com/@x"}],
        "access": "free", "timetable": False, "archive": "あり", "artists": [],
        "sources": [{"label": "公式", "url": "https://example.com/news"}],
    }
    f.update(kw)
    return f


def test_real_ledger_is_valid():
    ledger = json.loads(build.LEDGER.read_text(encoding="utf-8"))
    out = build.build(ledger, NOW)
    assert len(out["events"]) >= 10


def test_us_dates_shift_to_next_day_in_jst():
    ev = build.build({"festivals": [base()]}, NOW)["events"][0]
    # 現地 4/9 昼 → 日本 4/10 早朝、現地 4/11 夜 → 日本 4/12 夕方
    assert ev["jst_start"].startswith("2027-04-10")
    assert ev["jst_end"].startswith("2027-04-12")
    assert ev["jst_exact"] is False
    assert ev["month"] == "2027-04"


def test_exact_time_converts():
    f = base(tz="Asia/Tokyo", start="2026-12-13", end="2026-12-13", time="18:00")
    ev = build.build({"festivals": [f]}, NOW)["events"][0]
    assert ev["jst_start"] == "2026-12-13T18:00+09:00" and ev["jst_exact"]


def test_past_events_are_dropped():
    f = base(start="2026-11-14", end="2026-11-15")
    assert build.build({"festivals": [f]}, NOW)["events"] == []


@pytest.mark.parametrize("bad", [
    {"platforms": ["WOWOW"]},
    {"platforms": ["Hulu"]},
    {"watch": [{"label": "転載", "url": "https://www.youtube.example.net/live"}]},
    {"watch": [{"label": "非公式", "url": "http://www.youtube.com/@x"}]},
    {"status": "配信決定", "watch": []},
    {"status": "未発表"},
    {"status": "日程のみ判明"},
    {"end": "2027-04-01"},
    {"sources": []},
])
def test_rules_reject(bad):
    with pytest.raises(build.LedgerError):
        build.validate(base(**bad))


def test_unknown_stream_uses_previous_platforms():
    prev = {"year": 2026, "platforms": ["Twitch"], "access": "free",
            "watch": [{"label": "Twitch", "url": "https://www.twitch.tv/amazonmusic"}], "source": "https://example.com/a"}
    f = base(status="日程のみ判明", platforms=[], watch=[], access="unknown", previous=prev)
    ev = build.build({"festivals": [f]}, NOW)["events"][0]
    assert ev["show_platforms"] == ["Twitch"] and ev["platforms_are_previous"] and ev["free"]


def test_tbd_is_not_listed_but_kept_as_candidate():
    prev = {"year": 2026, "dates": "2026-07-24〜26", "platforms": ["Twitch"], "access": "free",
            "watch": [], "source": "https://example.com/a"}
    tbd = base(id="t", status="未発表", start=None, end=None, platforms=[], watch=[], sources=[], modes=[], previous=prev)
    out = build.build({"festivals": [tbd, base()]}, NOW)
    assert [e["id"] for e in out["events"]] == ["x-2027"] and out["candidates"] == 1



def test_official_site_allowed_only_for_that_entry():
    prev = {"year": 2026, "platforms": ["YouTube"], "access": "free",
            "watch": [{"label": "公式", "url": "https://ultra.example.org/"}], "source": "https://example.com/a"}
    f = base(status="日程のみ判明", platforms=[], watch=[], previous=prev)
    with pytest.raises(build.LedgerError):
        build.validate(f)
    build.validate(dict(f, official_site="https://ultra.example.org/"))


def test_duplicate_id():
    with pytest.raises(build.LedgerError):
        build.build({"festivals": [base(), copy.deepcopy(base())]}, NOW)


def test_prime_member_counts_as_free_but_is_distinct():
    ev = build.build({"festivals": [base(platforms=["Prime Video"], access="prime",
                                         watch=[{"label": "PV", "url": "https://www.primevideo.com/x"}])]}, NOW)["events"][0]
    assert ev["free"] and ev["show_access"] == "prime"


def test_archive_keeps_ended_event_until_deadline():
    f = base(start="2026-11-14", end="2026-11-15", modes=["生配信", "アーカイブ"], archive_until="2026-12-31")
    ev = build.build({"festivals": [f]}, NOW)["events"][0]
    assert ev["ended"] is True
    f2 = dict(f, archive_until="2026-12-01")
    assert build.build({"festivals": [f2]}, NOW)["events"] == []


@pytest.mark.parametrize("bad", [
    {"scale": "小規模"},
    {"modes": ["録画"]},
    {"modes": []},
    {"access": "paid"},
    {"archive_until": "2027-01-01"},
])
def test_new_rules_reject(bad):
    with pytest.raises(build.LedgerError):
        build.validate(base(**bad))


# ---- 単独公演（フェーズ2, 2026-12-06） ----
def solo(**kw):
    f = base(id="s-2026", name="Artist Live", kind="単独公演", scale="スタジアム", start="2026-12-12", end="2026-12-12")
    f.update(kw)
    return f


def test_solo_is_listed_in_its_own_section():
    out = build.build({"festivals": [base(), solo()]}, NOW)
    secs = {e["id"]: e["section"] for e in out["events"]}
    assert secs == {"x-2027": "fest", "s-2026": "solo"}
    assert out["sections"]["solo"] == {"events": 1, "go": 1, "names": 1}
    assert out["festivals"] == 1  # 見出しの「フェス」数に単独は数えない


def test_solo_without_announced_stream_is_candidate_only():
    s = solo(status="日程のみ判明", platforms=[], watch=[], access="unknown", modes=[])
    out = build.build({"festivals": [base(), s]}, NOW)
    assert [e["id"] for e in out["events"]] == ["x-2027"] and out["candidates"] == 1


def test_solo_follows_festival_rules():
    for bad in ({"scale": "大規模"}, {"scale": "ホール"}, {"platforms": ["WOWOW"]}, {"access": "paid"},
                {"watch": [{"label": "転載", "url": "https://example.net/live"}]}, {"sources": []}, {"modes": []}):
        with pytest.raises(build.LedgerError):
            build.validate(solo(**bad))
    with pytest.raises(build.LedgerError):
        build.validate(base(scale="アリーナ"))  # フェスにアリーナ級は使わない


def test_solo_tbd_is_never_listed():
    s = solo(status="未発表", start=None, end=None, platforms=[], watch=[], modes=[])
    out = build.build({"festivals": [base(), s]}, NOW)
    assert [e["id"] for e in out["events"]] == ["x-2027"]


# ---- アーカイブタブ（2026-12-06） ----
def test_ended_with_open_archive_goes_to_archive_tab_for_a_year():
    f = solo(start="2026-10-29", end="2026-10-29", modes=["生配信", "アーカイブ"], archive_open=True, access="prime",
             platforms=["Prime Video"], watch=[{"label": "PV", "url": "https://www.primevideo.com/x"}])
    out = build.build({"festivals": [f, base()]}, NOW)
    ev = {e["id"]: e for e in out["events"]}["s-2026"]
    assert ev["section"] == "archive" and ev["ended"]
    assert out["sections"]["archive"]["events"] == 1
    later = datetime(2027, 11, 1, 6, 30, tzinfo=JST)  # 開催から1年を過ぎたら外す
    assert "s-2026" not in [e["id"] for e in build.build({"festivals": [f]}, later)["events"]]


def test_upcoming_event_with_archive_stays_in_its_section():
    f = solo(modes=["生配信", "アーカイブ"], archive_open=True)
    assert build.build({"festivals": [f]}, NOW)["events"][0]["section"] == "solo"


def test_ended_festival_archive_moves_to_archive_tab():
    f = base(start="2026-11-14", end="2026-11-15", modes=["生配信", "アーカイブ"], archive_until="2026-12-31")
    assert build.build({"festivals": [f]}, NOW)["events"][0]["section"] == "archive"


@pytest.mark.parametrize("bad", [
    {"archive_open": True},  # modes に アーカイブ がない
    {"archive_open": "yes", "modes": ["アーカイブ"]},
    {"archive_open": True, "modes": ["アーカイブ"], "archive_until": "2027-01-01"},
])
def test_archive_open_rules(bad):
    with pytest.raises(build.LedgerError):
        build.validate(solo(**bad))
