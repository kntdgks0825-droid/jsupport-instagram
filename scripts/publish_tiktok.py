"""哀愁リール（reel.mp4）を Buffer 経由で TikTok に投稿する。

Instagram と同じ posts/reels_queue（と投稿済みの posts/published_reels）から、
まだ TikTok に出していないリールを1本選び、Buffer にアップロードして即時投稿する。
投稿したら post.json に "tiktok": {...} を書き込む（次回からスキップ）。

必要な環境変数:
    BUFFER_TOKEN        Buffer の API キー（publish.buffer.com/settings/api で発行）
    GITHUB_REPOSITORY   owner/repo（Actions が自動で入れる）
    GITHUB_SHA          チェックアウトしたコミット（Actions が自動で入れる）
任意:
    BUFFER_CHANNEL_ID   TikTok チャンネルのID（未設定なら Buffer から TikTok を自動で探す）
    TIKTOK_SINCE        この日付以降の publish_on のリールだけ対象（既定 2026-12-10）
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
FOLDERS = ["posts/reels_queue", "posts/published_reels"]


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
            if not (os.path.exists(spec_path) and os.path.exists(os.path.join(d, "reel.mp4"))):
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


def upload_video(org_id, video_url, name):
    status, asset = _post_json(
        UPLOAD_URL,
        {"url": video_url, "metadata": {"name": name, "organizationId": org_id}},
        {"Prefer": "wait=60"},
    )
    asset_id = asset.get("id")
    st = asset.get("status", "ready" if status == 200 else "processing")
    wait = 5
    for _ in range(12):
        if st == "ready":
            return asset_id
        if st == "failed":
            raise SystemExit(f"動画のアップロードに失敗しました: {asset}")
        time.sleep(wait)
        wait = min(wait * 2, 60)
        res = gql(
            "query($o: OrganizationId!, $i: [AssetId!]!) { assets(input: {organizationId: $o, ids: $i}) { edges { node { id status } } } }",
            {"o": org_id, "i": [asset_id]},
        )
        edges = res["assets"]["edges"]
        st = edges[0]["node"].get("status") if edges else "processing"
    raise SystemExit("動画の準備がタイムアウトしました")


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
        print(f"{today}: TikTok に出すリールはありません。")
        return

    repo = os.environ["GITHUB_REPOSITORY"]
    sha = os.environ.get("GITHUB_SHA", "main")
    rel = os.path.join(post_dir, "reel.mp4")
    video_url = f"https://raw.githubusercontent.com/{repo}/{sha}/{urllib.parse.quote(rel)}"
    caption = spec.get("caption", "")
    title = caption.split("\n", 1)[0][:90]

    print(f"TikTok 投稿: {post_dir}")
    org_id, chan = find_tiktok_channel()
    print(f"Buffer チャンネル: {chan['name']}（{chan['service']}）")
    if os.environ.get("DRY_RUN") == "1":
        print(video_url)
        print(caption)
        return

    asset_id = upload_video(org_id, video_url, f"{os.path.basename(post_dir)}.mp4")
    res = gql(CREATE, {"input": {
        "channelId": chan["id"],
        "text": caption,
        "schedulingType": "automatic",
        "mode": "shareNow",
        "assets": [{"video": {"id": asset_id, "metadata": {"thumbnailOffset": 500}}}],
        "metadata": {"tiktok": {"title": title, "isAiGenerated": True}},
    }})["createPost"]
    if res["__typename"] != "PostActionSuccess":
        raise SystemExit(f"TikTok 投稿に失敗しました（{res['__typename']}）: {res.get('message')}")

    spec["tiktok"] = {
        "buffer_post_id": res["post"]["id"],
        "sent_at": dt.datetime.now(JST).isoformat(timespec="seconds"),
    }
    with open(os.path.join(post_dir, "post.json"), "w", encoding="utf-8") as fp:
        json.dump(spec, fp, ensure_ascii=False, indent=2)
    print(f"Buffer に渡しました: post_id={res['post']['id']}")


if __name__ == "__main__":
    sys.exit(main())
