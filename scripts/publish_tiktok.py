"""Instagram と同じキューの投稿を、Buffer 経由で TikTok にも出す。

どちらのキューも写真投稿（スワイプで読む複数枚の画像）で出す。動画では出さない。
    tiktok/*.jpg（9:16）があればそれを、なければ Instagram 用の *.jpg を使う（最大10枚）
    ※ 写真投稿に BGM を付ける設定は Buffer の API にないので、音なしで出る
    キャプションは post.json の "tiktok_caption"、なければ "caption"
キューと、その投稿済みフォルダから、まだ TikTok に出していないものを1本選んで即時投稿し、
post.json に "tiktok": {...} を書き込む（次回からスキップ）。

必要な環境変数:
    BUFFER_TOKEN        Buffer の API キー（publish.buffer.com/settings/api で発行）
    GITHUB_REPOSITORY   owner/repo（Actions が自動で入れる）
    GITHUB_SHA          チェックアウトしたコミット（Actions が自動で入れる）
任意:
    BUFFER_CHANNEL_ID   TikTok チャンネルのID（未設定なら Buffer から TikTok を自動で探す）
    TIKTOK_SINCE        この日付以降の publish_on のリールだけ対象（既定 2026-12-10）
    TIKTOK_SLOT         TikTok に出す時刻（日本時間 HH:MM）。既定はカルーセル 21:00、哀愁 22:30
                        GitHub の定期実行は大きく遅れる（夜の予定が翌日の昼すぎに動く日がある）ので、
                        実行がいつでも、Buffer の予約（customScheduled）でこの時刻ちょうどに出す。
                        その日の時刻を過ぎていたら、すぐに出す。
    DRY_RUN=1           Buffer には送らず、何を投稿するかと接続確認だけ
"""
import datetime as dt
import glob
import json
import os
import sys
import time
import urllib.parse
import urllib.request

JST = dt.timezone(dt.timedelta(hours=9))
API = "https://api.buffer.com"
UPLOAD_URL = "https://uploads.buffer.com/uploads/url"
QUEUE = os.environ.get("QUEUE", "posts/reels_queue").rstrip("/")
FOLDERS = [QUEUE, {"posts/reels_queue": "posts/published_reels", "posts/queue": "posts/published"}.get(QUEUE, QUEUE)]


def _post_json(url, payload, extra_headers=None):
    if not os.environ.get("BUFFER_TOKEN", "").strip().isascii():
        raise SystemExit("BUFFER_TOKEN に英数字以外が入っています（伏せ字の●をコピーした可能性）。キーを作り直して登録してください。")
    headers = {
        "Authorization": f"Bearer {os.environ['BUFFER_TOKEN'].strip()}",
        "Content-Type": "application/json",
    }
    headers.update(extra_headers or {})
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise SystemExit(f"Buffer エラー {e.code} ({url}): {body}")


def gql(query, variables=None):
    _, data = _post_json(API, {"query": query, "variables": variables or {}})
    if data.get("errors"):
        raise SystemExit(f"Buffer API エラー: {json.dumps(data['errors'], ensure_ascii=False)}")
    return data["data"]


def find_tiktok_channel():
    orgs = gql("query { account { organizations { id name } } }")["account"]["organizations"]
    want = os.environ.get("BUFFER_CHANNEL_ID", "").strip()
    for org in orgs:
        chans = gql(
            "query($o: OrganizationId!) { channels(input: {organizationId: $o}) { id name service isQueuePaused } }",
            {"o": org["id"]},
        )["channels"]
        for c in chans:
            if (want and c["id"] == want) or (not want and c["service"].lower() == "tiktok"):
                return org["id"], c
    raise SystemExit("Buffer に TikTok チャンネルが見つかりません。Buffer で TikTok を接続してください。")


def next_reel(today, since):
    cands = []
    for folder in FOLDERS:
        for d in glob.glob(f"{folder}/*/"):
            spec_path = os.path.join(d, "post.json")
            if not (os.path.exists(spec_path) and media_files(d)):
                continue
            with open(spec_path, encoding="utf-8") as fp:
                spec = json.load(fp)
            day = spec.get("publish_on", "0000-00-00")
            if spec.get("hold") or spec.get("tiktok") or spec.get("tiktok_skip"):
                continue
            if day > today or day < since:
                continue
            cands.append((day, os.path.basename(d.rstrip("/")), d.rstrip("/"), spec))
    if not cands:
        return None, None
    cands.sort()
    _, _, d, spec = cands[0]
    return d, spec


def media_files(d):
    """写真投稿に使う画像の一覧を返す（2枚未満なら空リスト）。動画（reel.mp4）は使わない。"""
    imgs = sorted(glob.glob(os.path.join(d, "tiktok", "*.jpg"))) or sorted(glob.glob(os.path.join(d, "*.jpg")))
    return imgs[:10] if len(imgs) >= 2 else []


def upload(org_id, file_url, name):
    status, asset = _post_json(
        UPLOAD_URL,
        {"url": file_url, "metadata": {"name": name, "organizationId": org_id}},
        {"Prefer": "wait=60"},
    )
    asset_id = asset.get("id")
    st = asset.get("status", "ready" if status == 200 else "processing")
    wait = 5
    for _ in range(12):
        if st == "ready":
            return asset_id
        if st == "failed":
            raise SystemExit(f"アップロードに失敗しました（{name}）: {asset}")
        time.sleep(wait)
        wait = min(wait * 2, 60)
        res = gql(
            "query($o: OrganizationId!, $i: [AssetId!]!) { assets(input: {organizationId: $o, ids: $i}) { edges { node { id status } } } }",
            {"o": org_id, "i": [asset_id]},
        )
        edges = res["assets"]["edges"]
        st = edges[0]["node"].get("status") if edges else "processing"
    raise SystemExit(f"準備がタイムアウトしました（{name}）")


def slot_due(spec, now):
    """Buffer に予約する時刻（UTC の ISO 文字列）。過ぎていれば None（すぐ出す）。"""
    default = "22:30" if QUEUE == "posts/reels_queue" else "21:00"
    hh, mm = (os.environ.get("TIKTOK_SLOT", "").strip() or default).split(":")
    day = max(spec.get("publish_on", "0000-00-00"), now.strftime("%Y-%m-%d"))
    due = dt.datetime.strptime(day, "%Y-%m-%d").replace(hour=int(hh), minute=int(mm), tzinfo=JST)
    if due <= now + dt.timedelta(minutes=10):
        return None
    return due.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def tiktok_title(spec, caption):
    """写真投稿のタイトル。tiktok_title があればそれ、なければ表紙の一言（記号や改行を除く）。"""
    if spec.get("tiktok_title"):
        return spec["tiktok_title"][:90]
    first = (spec.get("slides") or [{}])[0]
    cover = (first.get("text") or first.get("main") or "").replace("==", "").replace("~~", "").replace("\n", "")
    return (cover or caption.split("\n", 1)[0])[:90]


CREATE = """
mutation($input: CreatePostInput!) {
  createPost(input: $input) {
    __typename
    ... on PostActionSuccess { post { id status } }
    ... on MutationError { message }
  }
}
"""


def main():
    today = dt.datetime.now(JST).strftime("%Y-%m-%d")
    since = os.environ.get("TIKTOK_SINCE", "").strip() or "2026-12-10"
    post_dir, spec = next_reel(today, since)
    if not post_dir:
        if os.environ.get("DRY_RUN") == "1":
            _, chan = find_tiktok_channel()
            print(f"接続OK: {chan['name']}（{chan['service']}）")
        print(f"{today}: TikTok に出す投稿はありません。")
        return

    repo = os.environ["GITHUB_REPOSITORY"]
    sha = os.environ.get("GITHUB_SHA", "main")
    files = media_files(post_dir)
    urls = [f"https://raw.githubusercontent.com/{repo}/{sha}/{urllib.parse.quote(f)}" for f in files]
    caption = spec.get("tiktok_caption") or spec.get("caption", "")
    title = tiktok_title(spec, caption)
    due = slot_due(spec, dt.datetime.now(JST))

    print(f"TikTok 投稿: {post_dir}（写真{len(files)}枚）／タイトル: {title}／{'予約 ' + due + '（UTC）' if due else 'すぐ投稿'}")
    org_id, chan = find_tiktok_channel()
    print(f"Buffer チャンネル: {chan['name']}（{chan['service']}）")
    if os.environ.get("DRY_RUN") == "1":
        print("\n".join(urls))
        print(caption)
        return

    base = os.path.basename(post_dir)
    ids = [upload(org_id, u, f"{base}_{os.path.basename(f)}") for u, f in zip(urls, files)]
    assets = [{"image": {"id": i}} for i in ids]
    res = gql(CREATE, {"input": {
        "channelId": chan["id"],
        "text": caption,
        "schedulingType": "automatic",
        **({"mode": "customScheduled", "dueAt": due} if due else {"mode": "shareNow"}),
        "assets": assets,
        "metadata": {"tiktok": {"title": title, "isAiGenerated": bool(spec.get("ai_generated", spec.get("type") == "aishu"))}},
    }})["createPost"]
    if res["__typename"] != "PostActionSuccess":
        raise SystemExit(f"TikTok 投稿に失敗しました（{res['__typename']}）: {res.get('message')}")

    spec["tiktok"] = {
        "buffer_post_id": res["post"]["id"],
        "sent_at": dt.datetime.now(JST).isoformat(timespec="seconds"),
    }
    if due:
        spec["tiktok"]["scheduled_for"] = due
    with open(os.path.join(post_dir, "post.json"), "w", encoding="utf-8") as fp:
        json.dump(spec, fp, ensure_ascii=False, indent=2)
    print(f"Buffer に渡しました: post_id={res['post']['id']}")


if __name__ == "__main__":
    sys.exit(main())
