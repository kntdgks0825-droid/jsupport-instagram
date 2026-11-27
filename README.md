# Jサポート Instagram 自動投稿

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
| `GH_PAT` | GitHub の Fine-grained トークン（このリポジトリだけ・Secrets を Read and write） |

`GH_PAT` は、60日で切れる Instagram のトークンを毎週自動で延長するために使います。

### 3. 動作確認
「Actions」→「Instagram 自動投稿」→「Run workflow」で `dry_run` を `1` にして実行。
エラーが出なければ、本番は毎日21時に勝手に動きます。

## 新しい投稿を足すとき
`posts/queue` に `004_xxx/post.json` を作って `python3 scripts/render.py posts/queue/004_xxx` を実行し、コミットするだけです。
