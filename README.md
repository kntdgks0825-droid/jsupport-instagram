# Jサポート Instagram＋TikTok 自動投稿

**1つのキューから Instagram と TikTok の両方に出します。どちらも、お客さんが自分のペースでスワイプして読めるカルーセル（複数枚の画像）で出します。動画では出しません。**

> 2026-12-12 に方針変更：TikTok でスライド（写真）型は5,000回台、動画で完結する型は100回前後だったため、哀愁リールの動画（reel.mp4）をやめてカルーセルに統一しました。

| 種類 | キュー | 時刻 | Instagram | TikTok（Buffer経由） |
| --- | --- | --- | --- | --- |
| カルーセル | `posts/queue` | 毎日21:00 | カルーセル | 写真投稿（`tiktok/*.jpg` 9:16。なければInstagram用の画像） |
| 哀愁スライド | `posts/reels_queue` | 毎日22:30 | カルーセル（4:5） | 写真投稿（`tiktok/*.jpg` 9:16） |

- TikTok は Buffer の予約で、表の時刻（日本時間 21:00／22:30）ちょうどに出す。GitHub の定期実行は大きく遅れる日がある（夜の予定が翌日の昼すぎに動くこともある）ため、実行された時点で Buffer に予約を入れておく形にしている。その日の時刻を過ぎていたら、すぐに出す。時刻は Variables の `TIKTOK_SLOT`（例 `21:00`）でも変えられる。
- Buffer に渡すと post.json に `"tiktok": {...}` が入る（二重投稿しない）。予約済みの投稿を止めたいときは、`hold` だけでなく Buffer の予約も消す。TikTok が失敗しても Instagram は止まらない。
- TikTok 写真投稿のタイトルは post.json の `"tiktok_title"`、なければ表紙の一言。
- Instagram は Graph API に予約の仕組みがないので、ワークフローが動いた時刻に出る（遅れるとその分遅れる）。
- TikTok 用のキャプションは post.json の `"tiktok_caption"`（なければ `"caption"`）。
- 必要な Secrets：`IG_TOKEN`、`BUFFER_TOKEN`（Buffer の API キー。期限があるので切れたら作り直す）。
- 任意の Variables：`TIKTOK_SINCE`（この日付以降の publish_on だけ TikTok に出す。既定 2026-12-10）。


毎日21時（日本時間）に、`posts/queue` の先頭の投稿を Instagram に自動で出します。

## しくみ

- `posts/queue/<番号_名前>/post.json` … 投稿日・キャプション・スライドの文言
- `posts/queue/<番号_名前>/01.jpg …` … `scripts/render.py` で作ったカルーセル画像
- `.github/workflows/post.yml` … 毎日21時に `scripts/publish.py` を動かす
- 投稿が終わると、そのフォルダは `posts/published` に移ります
- `publish_on` の日付より前は投稿しません。投稿が1日に2本出ることはありません
- `post.json` に `"hold": true` と書くと、その投稿は止めておけます

## 最初の設定（1回だけ）

### 1. Instagram のトークンを作る
1. https://developers.facebook.com/ にログイン →「マイアプリ」→「アプリを作成」
2. ユースケースで「Instagramでメッセージやコンテンツを管理」を選ぶ
3. 「Instagramログインを使用したAPI設定」→「アクセストークンを生成する」でJサポートのアカウントを追加
4. 表示されたトークンをコピー（人に見せない・チャットに貼らない）

### 2. GitHub の Secrets に入れる
リポジトリの「Settings」→「Secrets and variables」→「Actions」→「New repository secret」

| 名前 | 中身 |
| --- | --- |
| `IG_TOKEN` | 1でコピーしたトークン |

トークンはMetaの統合ログインで発行したシステムユーザートークンなので、期限切れになりません。

### 3. 動作確認
「Actions」→「Instagram 自動投稿」→「Run workflow」で `dry_run` を `1` にして実行。
エラーが出なければ、本番は毎日21時に勝手に動きます。

## 新しい投稿を足すとき
`posts/queue` に `004_xxx/post.json` を作って `python3 scripts/render.py posts/queue/004_xxx` を実行し、コミットするだけです（デザインは「野帳メモ風」。画像作成には playwright と Chrome が必要。表紙の決めの一文を `==…==` で囲むと蛍光ペンが引かれます。1投稿1か所まで）。

## 哀愁スライド（毎日22:30）
- `posts/reels_queue/<番号_名前>/post.json`（`"type": "aishu"`）を作り、`python3 scripts/render_aishu.py posts/reels_queue/<フォルダ>` を実行すると、Instagram 用の 4:5 画像（`01.jpg …`）と TikTok 用の 9:16 画像（`tiktok/01.jpg …`）ができる。動画は作らない。
- Instagram API のカルーセルは 4:5〜1.91:1 の画像しか受け付けないので、Instagram には 4:5 を出す。TikTok は 9:16 の写真投稿。
- `.github/workflows/reel.yml` が毎日22:30に1本ずつ出し、`posts/published_reels` に移す。
- 古い形式（`reel.mp4` が入ったフォルダ）は Instagram 側で止まるので、`render_aishu.py` で作り直す。
- 背景は `assets/aishu/*.jpg`（人なし・夜の家）。
- BGM は付かない（Buffer の API に、TikTok の写真投稿へ音を付ける設定がないため）。`assets/bgm/` と `scripts/make_bgm.py` は今は使っていない。
- 文言は「本人の話ストック」にある中村さんの話だけで作る。
