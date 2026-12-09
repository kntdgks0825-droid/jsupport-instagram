# Jサポート Instagram＋TikTok 自動投稿

**1つのキューから Instagram と TikTok の両方に出します。**

| 種類 | キュー | 時刻 | Instagram | TikTok（Buffer経由） |
| --- | --- | --- | --- | --- |
| カルーセル | `posts/queue` | 毎日21:00 | カルーセル | 写真投稿（`tiktok/*.jpg` 9:16。なければInstagram用の画像） |
| 哀愁リール | `posts/reels_queue` | 毎日22:30 | リール | 動画 |

- TikTok は Instagram より先に出し、成功すると post.json に `"tiktok": {...}` が入る（二重投稿しない）。TikTok が失敗しても Instagram は止まらない。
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

## 哀愁リール（毎日22:30）
- `posts/reels_queue/<番号_名前>/post.json`（`"type": "aishu"`）を作り、`python3 scripts/render_aishu.py posts/reels_queue/<フォルダ>` で 9:16 の画像9枚と BGM入りの `reel.mp4` ができる。
- `.github/workflows/reel.yml` が毎日22:30に `reel.mp4` をリールとして投稿し、`posts/published_reels` に移す。
- 背景は `assets/aishu/*.jpg`（人なし・夜の家）。BGMは `assets/bgm/`（既定は自作の `aishu_piano.m4a`。`scripts/make_bgm.py` で作成）。商用利用OKの曲に差し替えるときはファイルを置いて post.json の `"bgm"` に名前を書く。
- 文言は「本人の話ストック」にある中村さんの話だけで作る。
