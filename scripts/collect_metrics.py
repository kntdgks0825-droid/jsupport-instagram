"""投稿の伸び（再生数・保存数など）を毎日集めて data/metrics/ に書く。

- TikTok：Buffer 経由で出した投稿（post.json の tiktok.buffer_post_id）を Buffer API の post.metrics で読む。
  Buffer は数値を1日1回取りに行くので、投稿から最大24時間ほどは空のことがある。投稿から30日を過ぎると更新が止まる。
- Instagram：自動投稿した投稿（post.json の media_id）を Graph API の /{media_id}/insights で読む。
  トークンに insights の権限がないとエラーになるので、そのときは記録だけして先へ進む。
- 手で投稿したもの（Buffer も自動投稿も通っていないもの）は取れない。

出力：
  data/metrics/latest.json  … 投稿ごとの最新の数値
  data/metrics/history.csv  … 日付・投稿・場所・指標・値（毎日1行ずつ増える）
  data/metrics/summary.md   … 人とClaude向けの一覧（TikTokの再生数が多い順）

環境変数：BUFFER_TOKEN（任意）、IG_TOKEN（任意）、IG_API_HOST、IG_API_VERSION、DRY_RUN=1 で書き込まない
"""
import csv
import datetime as dt
import glob
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

JST = dt.timezone(dt.timedelta(hours=9))
OUT = "data/metrics"
FOLDERS = ["posts/published", "posts/published_reels"]
IG_HOST = os.environ.get("IG_API_HOST", "https://graph.facebook.com").rstrip("/")
IG_VER = os.environ.get("IG_API_VERSION", "v24.0").strip()
IG_METRICS = ["views", "reach", "saved", "shares", "likes", "comments", "total_interactions"]


def _get(url, headers=None, data=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode() or "{}"), None
    except urllib.error.HTTPError as e:
        return None, f"{e.code}: {e.read().decode(errors='replace')[:300]}"
    except Exception as e:  # noqa: BLE001
        return None, str(e)[:300]


def buffer_metrics(post_id):
    token = os.environ.get("BUFFER_TOKEN", "").strip()
    if not token:
        return None, "BUFFER_TOKEN なし"
    if not re.fullmatch(r"[A-Za-z0-9_-]+", post_id):
        return None, "post id の形が不正"
    q = 'query { post(input: { id: "%s" }) { id metrics { type name value unit } metricsUpdatedAt } }' % post_id
    body = json.dumps({"query": q}).encode()
    data, err = _get("https://api.buffer.com", {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, body)
    if err:
        return None, err
    if data.get("errors"):
        return None, json.dumps(data["errors"], ensure_ascii=False)[:300]
    post = (data.get("data") or {}).get("post") or {}
    vals = {m["type"]: m["value"] for m in (post.get("metrics") or [])}
    return {"values": vals, "updated_at": post.get("metricsUpdatedAt")}, None


def ig_metrics(media_id):
    token = os.environ.get("IG_TOKEN", "").strip()
    if not token:
        return None, "IG_TOKEN なし"
    base = IG_HOST + (f"/{IG_VER}" if IG_VER else "")
    vals, errs = {}, []
    # 指標によっては投稿の種類で使えないものがあるので、まとめて失敗したら1つずつ試す
    for group in [IG_METRICS] + [[m] for m in IG_METRICS]:
        if vals and len(group) == 1 and group[0] in vals:
            continue
        url = f"{base}/{media_id}/insights?" + urllib.parse.urlencode({"metric": ",".join(group), "access_token": token})
        data, err = _get(url)
        if err:
            errs.append(err)
            continue
        for item in data.get("data", []):
            v = (item.get("values") or [{}])[0].get("value")
            if v is None:
                v = (item.get("total_value") or {}).get("value")
            if v is not None:
                vals[item["name"]] = v
        if len(group) > 1:
            break
    if not vals:
        return None, errs[0] if errs else "値なし"
    return {"values": vals}, None


def cover_text(spec):
    for s in spec.get("slides", []):
        if s.get("kind") == "cover" or s is spec["slides"][0]:
            t = s.get("main") or s.get("text") or ""
            return re.sub(r"\s+", "", t.replace("==", "").replace("~~", ""))[:40]
    return ""


def main():
    today = dt.datetime.now(JST).date().isoformat()
    rows, latest, errors = [], [], []
    for folder in FOLDERS:
        for path in sorted(glob.glob(f"{folder}/*/post.json")):
            with open(path, encoding="utf-8") as fp:
                spec = json.load(fp)
            name = os.path.basename(os.path.dirname(path))
            entry = {
                "folder": f"{folder}/{name}",
                "kind": "哀愁" if folder.endswith("reels") else "通常",
                "publish_on": spec.get("publish_on"),
                "cover": cover_text(spec),
            }
            bid = (spec.get("tiktok") or {}).get("buffer_post_id")
            if bid:
                m, err = buffer_metrics(bid)
                entry["tiktok"] = m or {"error": err}
                if err:
                    errors.append(f"TikTok {name}: {err}")
            mid = spec.get("media_id")
            if mid:
                m, err = ig_metrics(mid)
                entry["instagram"] = m or {"error": err}
                if err:
                    errors.append(f"Instagram {name}: {err}")
            for plat in ("tiktok", "instagram"):
                for k, v in ((entry.get(plat) or {}).get("values") or {}).items():
                    rows.append([today, entry["folder"], plat, k, v])
            latest.append(entry)

    def tt_views(e):
        v = (e.get("tiktok") or {}).get("values") or {}
        return v.get("views") or v.get("impressions") or 0

    latest.sort(key=tt_views, reverse=True)
    lines = [f"# 投稿の伸び（{today} 時点・自動集計）", "",
             "TikTokはBuffer経由の投稿だけ、Instagramは自動投稿だけ。手動投稿は入らない。0や空は「まだ取れていない」こともある。", "",
             "| 投稿日 | 種類 | 表紙 | TikTok再生 | TikTokいいね | IG閲覧 | IG保存 | IGシェア |",
             "|---|---|---|---|---|---|---|---|"]
    for e in latest:
        t = (e.get("tiktok") or {}).get("values") or {}
        i = (e.get("instagram") or {}).get("values") or {}
        lines.append(f"| {e['publish_on']} | {e['kind']} | {e['cover']} | {t.get('views', t.get('impressions', ''))} | {t.get('likes', t.get('reactions', ''))} | {i.get('views', '')} | {i.get('saved', '')} | {i.get('shares', '')} |")
    if errors:
        lines += ["", "## 取れなかったもの", ""] + [f"- {x}" for x in errors[:20]]
    print("\n".join(lines))
    if os.environ.get("DRY_RUN") == "1":
        return
    os.makedirs(OUT, exist_ok=True)
    with open(f"{OUT}/latest.json", "w", encoding="utf-8") as fp:
        json.dump({"date": today, "posts": latest}, fp, ensure_ascii=False, indent=2)
    with open(f"{OUT}/summary.md", "w", encoding="utf-8") as fp:
        fp.write("\n".join(lines) + "\n")
    hist = f"{OUT}/history.csv"
    new = not os.path.exists(hist)
    with open(hist, "a", encoding="utf-8", newline="") as fp:
        w = csv.writer(fp)
        if new:
            w.writerow(["date", "folder", "platform", "metric", "value"])
        w.writerows(rows)


if __name__ == "__main__":
    main()
