"""posts/queue の先頭の投稿を Instagram に公開し、posts/published へ移す。

必要な環境変数（GitHub Actions の Secrets / 自動で入るもの）:
    IG_TOKEN            Instagram のアクセストークン（Metaの統合ログインで発行・期限なし）
    GITHUB_REPOSITORY   owner/repo（Actions が自動で入れる）
    GITHUB_REF_NAME     ブランチ名（Actions が自動で入れる）
任意:
    IG_USER_ID          InstagramアカウントのID（既定: jsupport_jsdf の 17841480913144925）
    IG_API_HOST         既定 https://graph.facebook.com
    IG_API_VERSION      既定 "v24.0"
    DRY_RUN=1           Instagram には送らず、何を投稿するかだけ表示
    QUEUE               既定 posts/queue（哀愁リールは posts/reels_queue）
投稿はすべてカルーセル（スワイプで読む複数枚の画像）で出す。動画（リール）では出さない。
画像は投稿フォルダ直下の *.jpg（4:5。tiktok/ の 9:16 は使わない）。
"""
import datetime as dt
import glob
import json
import os
import shutil
import sys
import time
import urllib.parse
import urllib.request

JST = dt.timezone(dt.timedelta(hours=9))
VER = os.environ.get("IG_API_VERSION", "v24.0").strip()
# Metaの統合ログインで発行したシステムユーザートークン（EAA…、期限なし）は graph.facebook.com を使う
HOST = os.environ.get("IG_API_HOST", "https://graph.facebook.com").rstrip("/")
BASE = HOST + (f"/{VER}" if VER else "")
IG_USER_ID = os.environ.get("IG_USER_ID", "17841480913144925")


TRANSIENT_HTTP = (500, 502, 503, 504)


def _is_transient(code, body):
    """Metaの一時的なエラー（code 1/2 や is_transient）かどうか。"""
    if code not in TRANSIENT_HTTP:
        return False
    try:
        err = json.loads(body).get("error", {})
    except ValueError:
        return True
    return bool(err.get("is_transient")) or err.get("code") in (1, 2, None)


def api(method, path, params, retries=3):
    """Graph API を呼ぶ。一時的なエラー（500 など）は30秒・60秒…と間を空けて、合わせて retries 回まで試す。
    公開（media_publish）は二重投稿を防ぐため retries=1 で呼ぶこと。"""
    for n in range(1, retries + 1):
        try:
            return _api_once(method, path, params)
        except _Transient as e:
            if n == retries:
                raise SystemExit(str(e))
            print(f"一時的なエラーのため {30 * n} 秒後にやり直します（{n}/{retries}）: {e}")
            time.sleep(30 * n)


class _Transient(Exception):
    pass


def _api_once(method, path, params):
    token = os.environ["IG_TOKEN"]
    params = dict(params, access_token=token)
    url = f"{BASE}/{path.lstrip('/')}"
    data = None
    if method == "GET":
        url += "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        msg = f"Instagram API エラー {e.code} ({path}): {body}"
        if _is_transient(e.code, body):
            raise _Transient(msg)
        raise SystemExit(msg)
    except (urllib.error.URLError, TimeoutError) as e:
        raise _Transient(f"Instagram API につながりません ({path}): {e}")


def wait_ready(container_id, label, tries=30):
    for _ in range(tries):
        st = api("GET", container_id, {"fields": "status_code,status"})
        code = st.get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise SystemExit(f"{label} の準備に失敗しました: {st}")
        time.sleep(5)
    raise SystemExit(f"{label} の準備がタイムアウトしました")


def next_post(today):
    queue = os.environ.get("QUEUE", "posts/queue").rstrip("/")
    for d in sorted(glob.glob(f"{queue}/*/")):
        spec_path = os.path.join(d, "post.json")
        if not os.path.exists(spec_path):
            continue
        with open(spec_path, encoding="utf-8") as fp:
            spec = json.load(fp)
        if spec.get("hold"):
            print(f"保留中のためスキップ: {d}")
            continue
        if spec.get("publish_on", "0000-00-00") > today:
            continue
        return d.rstrip("/"), spec
    return None, None


def main():
    today = dt.datetime.now(JST).strftime("%Y-%m-%d")
    post_dir, spec = next_post(today)
    if not post_dir:
        print(f"{today} に投稿できるものはありません。")
        return

    if os.path.exists(os.path.join(post_dir, "reel.mp4")):
        raise SystemExit(
            f"{post_dir} は古い動画形式です。Instagram APIのカルーセルは 9:16 の画像を受け付けないため、"
            f"`python3 scripts/render_aishu.py {post_dir}` で作り直してください（4:5 の画像と tiktok/ の 9:16 ができます）。"
        )
    images = sorted(glob.glob(os.path.join(post_dir, "*.jpg")))[:10]
    if not images:
        raise SystemExit(f"画像がありません: {post_dir}（render.py / render_aishu.py を実行してください）")
    repo = os.environ["GITHUB_REPOSITORY"]
    branch = os.environ.get("GITHUB_REF_NAME", "main")
    urls = [f"https://raw.githubusercontent.com/{repo}/{branch}/{urllib.parse.quote(p)}" for p in images]
    caption = spec.get("caption", "")

    print(f"投稿: {post_dir}（{len(urls)}枚）")
    if os.environ.get("DRY_RUN") == "1":
        print("\n".join(urls))
        print(caption)
        if os.environ.get("IG_TOKEN"):
            me = api("GET", IG_USER_ID, {"fields": "username"})
            print(f"接続OK: @{me.get('username')}")
        return

    ig_id = IG_USER_ID
    me = api("GET", ig_id, {"fields": "username"})
    print(f"アカウント: @{me.get('username')}")

    if len(urls) == 1:
        c = api("POST", f"{ig_id}/media", {"image_url": urls[0], "caption": caption})
        creation = c["id"]
    else:
        children = []
        for i, u in enumerate(urls, 1):
            c = api("POST", f"{ig_id}/media", {"image_url": u, "is_carousel_item": "true"})
            wait_ready(c["id"], f"{i}枚目")
            children.append(c["id"])
        c = api("POST", f"{ig_id}/media", {
            "media_type": "CAROUSEL",
            "children": ",".join(children),
            "caption": caption,
        })
        creation = c["id"]
    wait_ready(creation, "投稿")
    pub = api("POST", f"{ig_id}/media_publish", {"creation_id": creation}, retries=1)
    media_id = pub["id"]
    print(f"公開しました: media_id={media_id}")

    spec["published_at"] = dt.datetime.now(JST).isoformat(timespec="seconds")
    spec["media_id"] = media_id
    with open(os.path.join(post_dir, "post.json"), "w", encoding="utf-8") as fp:
        json.dump(spec, fp, ensure_ascii=False, indent=2)
    queue = os.environ.get("QUEUE", "posts/queue").rstrip("/")
    done_dir = "posts/published_reels" if queue == "posts/reels_queue" else "posts/published"
    os.makedirs(done_dir, exist_ok=True)
    shutil.move(post_dir, os.path.join(done_dir, os.path.basename(post_dir)))


if __name__ == "__main__":
    sys.exit(main())
