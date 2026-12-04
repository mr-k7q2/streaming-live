# 配信フェスまとめ

YouTube・Twitch・Prime Video で配信される音楽フェス（大規模・中規模）を、日本時間の順に並べるページ。
公開先：https://mr-k7q2.github.io/streaming-live/

## 構成
- `data/festivals.json` 台帳。1件＝1回の開催（週末が分かれるフェスは週末ごとに1件）。人か毎日の更新の Claude が、公式発表・報道を確かめて書く
- `scraper/build.py` 台帳の決まりを確かめ、日本時間に直し、終わった開催を外して `docs/data/events.json` を作る
- `docs/index.html` 画面（`data/events.json` を読むだけの静的ページ）。デザインは `DESIGN.md`
- `tests/` 台帳の決まりと日本時間の換算のテスト、画面のテスト（`python3 -m pytest -q tests`）
- `update.sh` テスト → 書き出し → 件数チェック（10件未満なら送らない）→ commit → push

## 載せる決まり（2026-12-04 改定：規模の拡大・無料の定義・配信の種別・自動追加）
- 規模（`scale`）：1日の来場者がおよそ2万人以上なら `大規模`、それより少ない1万人前後なら `中規模`。数字は公式発表か報道に出たものを使う。5千人に満たないものは載せない
- 無料（`access`）：`free`＝登録不要の完全無料、`prime`＝Prime Video で Prime 会員なら追加料金なし。どちらも「無料」に数え、画面では言葉で分ける。`paid`（有料配信だけ）は載せない
- 配信の種別（`modes`）：`生配信`／`再放送`（国際向けの再放送・特番）／`アーカイブ`（期間限定の見逃し配信）。見られる期限が分かれば `archive_until`。開催が終わっても期限までは載せ続ける
- 追加：配信が公式に発表された開催（`配信決定`）は、毎日の更新でそのまま台帳に足してよい。配信が未発表で前回の実績しかないものは、足さずに候補として報告する
- 日程（2026-12-04 決定）：画面に載せるのは日程が決まった開催だけ。`未発表`（日程未発表）の開催は台帳に候補として残すが、画面には出さない（`build.py` が外す）。日程が発表されたら `日程のみ判明` にすると載る。`hold` はユーザーの判断待ちのあいだ表示を保つ一時的な印
- 配信が YouTube / Twitch / Prime Video のどれか。配信実績の無いフェス、ほかのサービス（WOWOW・Hulu・ABEMA・Globoplay など）だけのフェスは載せない
- 視聴リンクは配信サービスの公式ドメインか、その開催の `official_site` だけ（`build.py` が弾く）。非公式の転載は載せない
- ステータスは3つ
  - `配信決定`：今回の配信が公式に発表済み。`platforms` と `watch` が必須
  - `日程のみ判明`：日程は発表済み、配信は未発表。前回の配信実績を `previous` に書く
  - `未発表`：次の日程も未発表。`start`/`end` は空、`previous` 必須。画面には出ない（候補の記録）
- 日付は現地の日付と `tz`（IANA）で書く。配信時刻が分かれば `time`（現地）。分からなければ現地の昼〜夜として日本時間の目安を出す
- 出演者は公式発表・報道に出た名前だけ。推測で足さない

## 台帳の書き方（1件の例）
`id, name, edition, kind（フェス/特番/単独公演）, scale（大規模/中規模）, modes（生配信/再放送/アーカイブ）, archive_until, country, city, venue, tz, start, end, time, status, platforms, watch[{label,url}], access（free=登録不要で無料 / prime=Prime 会員は追加料金なし / unknown）, access_note, timetable, archive（あり/なし/未発表）, archive_note, artists, previous{year, dates, platforms, modes, access, note, watch, source}, sources[{label,url}], checked`

## 公開と自動更新
- 公開：GitHub Pages（main ブランチの `/docs`）。GitHub Actions は使わない（データ集めを Actions でしない）
- 自動更新：Claude のクラウド定期実行が毎朝1回（日本時間 06:30 ごろ）、台帳の各フェスの新しい発表（日程・配信・タイムテーブル・出演者）を調べて `data/festivals.json` を直し、`./update.sh` を動かす
- 来日公演まとめ（05:43）・福岡ライブ情報（04:47）と時刻をずらしている

## フェーズ2（予定）
大きな単独公演の公式ライブ配信を `kind: 単独公演` として同じ台帳に足し、画面で区分を分ける。

### GitHub が使えなくなったときの別の道
`python3 scraper/build.py` を手元で動かし、`docs/` フォルダをそのまま別の静的ホスティング（Cloudflare Pages など）や claude.ai の Artifact に置けば同じ画面になる。
