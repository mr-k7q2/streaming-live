#!/usr/bin/env bash
# 毎日の更新：テスト → 台帳の確認と書き出し → 件数チェック → 変化があればコミットして push（GitHub Pages が自動で表示を更新）
# 台帳 data/festivals.json の中身の更新（新しい発表の反映）は、この前に毎日の定期実行の Claude が行う。
set -euo pipefail
cd "$(dirname "$0")"
python3 -m pip install -q pytest >/dev/null 2>&1 || true
python3 -m pytest -q tests
python3 scraper/build.py
python3 - <<'PY'
import json, sys
d = json.load(open("docs/data/events.json", encoding="utf-8"))
print(f"events={len(d['events'])} festivals={d['festivals']} counts={d['counts']}")
if len(d["events"]) < 10:
    sys.exit("掲載が10件未満。異常とみなして送らない")
PY
git add -A data docs/data
if git diff --cached --quiet; then
  echo "変化なし"
  exit 0
fi
git -c user.name="streaming-live-bot" -c user.email="noreply@anthropic.com" commit -qm "データ更新 $(TZ=Asia/Tokyo date '+%Y-%m-%d %H:%M')"
for i in 1 2 3 4; do git -c push.negotiate=true push -u origin HEAD:main && break || sleep $((2**i)); done
