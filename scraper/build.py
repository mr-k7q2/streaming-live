#!/usr/bin/env python3
"""台帳 data/festivals.json を確かめて、画面用の docs/data/events.json を作る。

- 台帳は人（または毎日の更新を担当する Claude）が公式発表・報道を確かめて書く。
- ここでは中身を推測しない。形と決まり（公式リンクだけ・3サービスだけ）を確かめ、
  日本時間への換算・並べ替え・終わった開催の除外だけを行う。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "data" / "festivals.json"
OUT = ROOT / "docs" / "data" / "events.json"
JST = ZoneInfo("Asia/Tokyo")

PLATFORMS = ("YouTube", "Twitch", "Prime Video")
STATUSES = ("配信決定", "日程のみ判明", "未発表")
KINDS = ("フェス", "特番", "単独公演")
# free＝登録不要の完全無料、prime＝Prime 会員なら追加料金なし（どちらも「無料」に数える）、paid は載せない
ACCESS = ("free", "prime", "paid", "unknown")
FREE_ACCESS = ("free", "prime")
SCALES = ("大規模", "中規模")
# 単独公演（フェーズ2, 2026-12-06）：アリーナ級／スタジアム級（ドームを含む）だけ載せる
SOLO = "単独公演"
SOLO_SCALES = ("スタジアム", "アリーナ")
# 配信の種別：生配信／再放送（国際リブロードキャスト・特番）／期間限定アーカイブ
MODES = ("生配信", "再放送", "アーカイブ")
ARCHIVE = ("あり", "なし", "未発表")
# 視聴リンクに使ってよいのは、配信サービスの公式ドメインか、その開催の official_site だけ
PLATFORM_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be",
    "twitch.tv", "www.twitch.tv",
    "primevideo.com", "www.primevideo.com", "link.amazon",
    "www.amazon.co.jp", "www.amazon.com", "music.amazon.com", "music.amazon.co.jp", "music.amazon.co.uk",
}
# 時刻が未発表のとき、現地のこの時間帯に配信があるとみなして日本時間の日付を出す（目安）
DEFAULT_LOCAL_FROM = time(12, 0)
# アーカイブタブ（2026-12-06）：終わった開催で、見逃し配信の期限が未発表のまま公式に見られるもの（archive_open）は、
# 開催から1年まで「アーカイブ」タブに残す。毎朝の更新で見られなくなったら archive_open を外す。
ARCHIVE_OPEN_DAYS = 365
DEFAULT_LOCAL_TO = time(23, 59)


class LedgerError(ValueError):
    pass


def host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def check_url(url: str, where: str) -> None:
    if not isinstance(url, str) or urlparse(url).scheme != "https" or not host(url):
        raise LedgerError(f"{where}: https の URL ではない: {url!r}")


def check_watch(links: list, official_site: str | None, where: str) -> None:
    allowed = set(PLATFORM_HOSTS)
    if official_site:
        allowed.add(host(official_site))
    for w in links:
        check_url(w.get("url"), where)
        if host(w["url"]) not in allowed:
            raise LedgerError(f"{where}: 公式でない視聴リンク {w['url']}（配信サービスか official_site のみ）")
        if not w.get("label"):
            raise LedgerError(f"{where}: 視聴リンクに label がない")


def check_platforms(ps: list, where: str) -> None:
    for p in ps:
        if p not in PLATFORMS:
            raise LedgerError(f"{where}: 対象外のプラットフォーム {p!r}（{', '.join(PLATFORMS)} のみ）")


def check_modes(ms: list, where: str) -> None:
    for m in ms:
        if m not in MODES:
            raise LedgerError(f"{where}: modes は {MODES} から選ぶ: {m!r}")


def validate(f: dict) -> None:
    w = f.get("id") or "?"
    for k in ("id", "name", "kind", "scale", "country", "city", "tz", "status"):
        if not f.get(k):
            raise LedgerError(f"{w}: {k} がない")
    solo = f["kind"] == SOLO
    if solo and f["scale"] not in SOLO_SCALES:
        raise LedgerError(f"{w}: 単独公演の scale は {SOLO_SCALES} のどれか（アリーナ級未満は載せない）")
    if not solo and f["scale"] not in SCALES:
        raise LedgerError(f"{w}: scale は {SCALES} のどれか")
    check_modes(f.get("modes", []), w)
    if f.get("archive_open") not in (None, True, False):
        raise LedgerError(f"{w}: archive_open は true か false")
    if f.get("archive_open") and "アーカイブ" not in f.get("modes", []):
        raise LedgerError(f"{w}: archive_open なら modes に アーカイブ を入れる")
    if f.get("archive_open") and f.get("archive_until"):
        raise LedgerError(f"{w}: 期限が分かっているなら archive_until だけ書く（archive_open は期限未発表のとき）")
    if f.get("archive_until"):
        date.fromisoformat(f["archive_until"])
        if "アーカイブ" not in f.get("modes", []):
            raise LedgerError(f"{w}: archive_until があるなら modes に アーカイブ を入れる")
    if f.get("access") == "paid" or (f.get("previous") or {}).get("access") == "paid":
        raise LedgerError(f"{w}: 有料配信だけのものは載せない")
    if f["kind"] not in KINDS:
        raise LedgerError(f"{w}: kind は {KINDS} のどれか")
    if f["status"] not in STATUSES:
        raise LedgerError(f"{w}: status は {STATUSES} のどれか")
    ZoneInfo(f["tz"])
    if f.get("access", "unknown") not in ACCESS:
        raise LedgerError(f"{w}: access は {ACCESS} のどれか")
    if f.get("archive", "未発表") not in ARCHIVE:
        raise LedgerError(f"{w}: archive は {ARCHIVE} のどれか")
    if f.get("official_site"):
        check_url(f["official_site"], w)
    check_platforms(f.get("platforms", []), w)
    check_watch(f.get("watch", []), f.get("official_site"), w)
    if f["status"] == "未発表":
        if f.get("start") or f.get("end"):
            raise LedgerError(f"{w}: 未発表なのに日程がある（日程が出たら 日程のみ判明 に）")
        if not f.get("previous") and not solo:
            raise LedgerError(f"{w}: 未発表の開催には前回の配信実績 previous が要る")
    else:
        if not (f.get("start") and f.get("end")):
            raise LedgerError(f"{w}: 日程（start, end）がない")
        s, e = date.fromisoformat(f["start"]), date.fromisoformat(f["end"])
        if e < s:
            raise LedgerError(f"{w}: end が start より前")
        if f.get("time"):
            time.fromisoformat(f["time"])
        if not f.get("sources"):
            raise LedgerError(f"{w}: 日程の情報源 sources がない")
    if f["status"] == "配信決定":
        if not f.get("modes"):
            raise LedgerError(f"{w}: 配信決定には modes（生配信・再放送・アーカイブ）が要る")
        if not f.get("platforms") or not f.get("watch"):
            raise LedgerError(f"{w}: 配信決定には platforms と watch（公式の視聴リンク）が要る")
    elif f.get("platforms"):
        raise LedgerError(f"{w}: 配信が未発表なら platforms は空（前回分は previous に書く）")
    for s in f.get("sources", []):
        check_url(s.get("url"), w)
    prev = f.get("previous")
    if prev:
        check_platforms(prev.get("platforms", []), f"{w}.previous")
        check_modes(prev.get("modes", []), f"{w}.previous")
        if not prev.get("platforms"):
            raise LedgerError(f"{w}.previous: 前回のプラットフォームがない（配信実績の無いフェスは載せない）")
        check_watch(prev.get("watch", []), f.get("official_site"), f"{w}.previous")
        check_url(prev.get("source"), f"{w}.previous.source")
        if prev.get("access", "unknown") not in ACCESS:
            raise LedgerError(f"{w}.previous: access は {ACCESS} のどれか")
    elif f["status"] != "配信決定" and not solo:
        # 単独公演は前回の実績で載せない（配信決定だけ載せる）ので previous は要らない
        raise LedgerError(f"{w}: 配信が未発表の開催には前回の配信実績 previous が要る")


def jst_range(f: dict) -> tuple[datetime, datetime, bool]:
    """(日本時間の始まり, 終わり, 時刻が確定か)。時刻が無いときは現地の昼〜夜を目安にする。"""
    tz = ZoneInfo(f["tz"])
    s, e = date.fromisoformat(f["start"]), date.fromisoformat(f["end"])
    if f.get("time"):
        t = time.fromisoformat(f["time"])
        a = datetime.combine(s, t, tz)
        b = datetime.combine(e, t, tz)
        return a.astimezone(JST), b.astimezone(JST), True
    a = datetime.combine(s, DEFAULT_LOCAL_FROM, tz)
    b = datetime.combine(e, DEFAULT_LOCAL_TO, tz)
    return a.astimezone(JST), b.astimezone(JST), False


def to_event(f: dict) -> dict:
    ev = {k: f.get(k) for k in (
        "id", "name", "edition", "kind", "scale", "archive_until", "archive_open", "country", "city", "venue", "tz", "start", "end", "time",
        "status", "watch", "access", "access_note", "timetable", "archive", "archive_note",
        "artists", "sources", "checked", "official_site")}
    prev = f.get("previous")
    ev["previous"] = prev
    ev["section"] = section(f)
    if f["status"] == "配信決定":
        ev["show_platforms"], ev["platforms_are_previous"] = f["platforms"], False
        ev["show_access"], ev["show_modes"] = f.get("access", "unknown"), f.get("modes", [])
    else:
        ev["show_platforms"], ev["platforms_are_previous"] = prev["platforms"], True
        ev["show_access"], ev["show_modes"] = prev.get("access", "unknown"), prev.get("modes", [])
    ev["free"] = ev["show_access"] in FREE_ACCESS
    if f.get("start"):
        a, b, exact = jst_range(f)
        ev["jst_start"] = a.isoformat(timespec="minutes")
        ev["jst_end"] = b.isoformat(timespec="minutes")
        ev["jst_exact"] = exact
        ev["month"] = a.strftime("%Y-%m")
        ev["sort"] = a.isoformat()
    else:
        ev["jst_start"] = ev["jst_end"] = None
        ev["jst_exact"] = False
        ev["month"] = None
        # 未発表は一覧の最後。前回の開催月の順に並べる
        ev["sort"] = "9999-" + (prev.get("dates") or "")[5:10]
    return ev


def is_over(f: dict, today: date) -> bool:
    """終わった開催は外す。ただし期間限定アーカイブが見られるあいだは残す。"""
    if f.get("archive_until") and date.fromisoformat(f["archive_until"]) >= today:
        return False
    if not f.get("end"):
        return False
    _, b, _ = jst_range(f)
    if f.get("archive_open") and b.date() + timedelta(days=ARCHIVE_OPEN_DAYS) >= today:
        return False
    return b.date() < today


def is_listed(f: dict) -> bool:
    """載せるのは日程が決まった開催だけ（2026-12-04 決定、例外なし）。日程未発表のものは台帳に候補として残し、画面には出さない。
    単独公演は配信が公式発表されたもの（配信決定）だけ載せる。それ以外は台帳の候補。"""
    if f["kind"] == SOLO:
        return f["status"] == "配信決定"
    return f["status"] != "未発表"


def section(f: dict) -> str:
    """画面の区分：単独公演は solo、フェスと特番は fest。"""
    return "solo" if f["kind"] == SOLO else "fest"


def build(ledger: dict, now: datetime) -> dict:
    today = now.astimezone(JST).date()
    seen = set()
    events = []
    for f in ledger["festivals"]:
        validate(f)
        if f["id"] in seen:
            raise LedgerError(f"{f['id']}: id が重複")
        seen.add(f["id"])
        if is_over(f, today) or not is_listed(f):
            continue
        events.append(to_event(f))
    events.sort(key=lambda e: (e["sort"], e["name"]))
    counts = {s: sum(e["status"] == s for e in events) for s in STATUSES}
    for e in events:
        e["ended"] = bool(e.get("jst_end")) and e["jst_end"][:10] < today.isoformat()
        # 終わっていて見逃し配信が見られるものは「アーカイブ」タブへ
        if e["ended"] and (e.get("archive_until") or e.get("archive_open")):
            e["section"] = "archive"
    candidates = sum(not is_listed(f) for f in ledger["festivals"])
    sections = {}
    for sec in ("fest", "solo", "archive"):
        es = [e for e in events if e["section"] == sec]
        sections[sec] = {"events": len(es), "go": sum(e["status"] == "配信決定" for e in es),
                         "names": len({e["name"] for e in es})}
    return {
        "candidates": candidates,
        "sections": sections,
        "generated_at": now.astimezone(JST).isoformat(timespec="seconds"),
        "counts": counts,
        "festivals": sections["fest"]["names"],
        "events": events,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="台帳を確かめるだけで書き出さない")
    args = ap.parse_args(argv)
    ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
    try:
        out = build(ledger, datetime.now(JST))
    except LedgerError as e:
        print(f"台帳の誤り: {e}", file=sys.stderr)
        return 1
    print(f"events={len(out['events'])} festivals={out['festivals']} candidates={out['candidates']} "
          f"fest={out['sections']['fest']['events']} solo={out['sections']['solo']['events']} archive={out['sections']['archive']['events']} " +
          " ".join(f"{k}={v}" for k, v in out["counts"].items()))
    if not args.check:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
