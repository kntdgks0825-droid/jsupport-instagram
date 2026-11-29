"""Jサポート カルーセル画像を post.json から作る（野帳メモ風・1080x1350 JPEG）

使い方:
    python3 scripts/render.py posts/queue/<投稿フォルダ>
    python3 scripts/render.py --all          # queue 内の全投稿を作り直す

必要なもの: playwright（pip install playwright）と Chrome/Chromium。
フォント Klee One（SIL OFL）は scripts/fonts/ に同梱。

post.json の形:
{
  "publish_on": "2026-11-29",
  "caption": "キャプション本文",
  "slides": [
    {"kind": "cover", "main": "大見出し\\n==蛍光ペンを引く部分==", "sub": "小見出し"},
    {"kind": "body",  "main": "本文 ~~打ち消し~~", "sub": "補足（省略可）",
     "checks": ["チェック項目（省略可）"]},
    {"kind": "cta",   "main": "締めの一言", "sub": "誘導文"}
  ]
}
書き方の決まり:
- 蛍光ペン（==…==）は1投稿につき1か所だけ。表紙の決めの一文に使う。
- ①②③、絵文字、一単語だけの色替えは使わない。
"""
import glob
import html
import json
import os
import pathlib
import re
import shutil
import sys

from playwright.sync_api import sync_playwright

W, H = 1080, 1350
HERE = pathlib.Path(__file__).resolve().parent
FONT_CSS = (HERE / "fonts" / "klee-one-600.css").as_uri()

CSS = """
*{margin:0;padding:0;box-sizing:border-box}
body{width:1080px;height:1350px;overflow:hidden}
.page{position:relative;width:1080px;height:1350px;background:#F6F8F6;
 background-image:linear-gradient(#DCE3EE 1.5px,transparent 1.5px),linear-gradient(90deg,#DCE3EE 1.5px,transparent 1.5px);
 background-size:54px 54px;background-position:-1px 26px;
 font-family:'Klee One',serif;font-weight:600;color:#15264F;padding:150px 100px 0 130px}
.margin{position:absolute;left:96px;top:0;bottom:0;width:3px;background:#15264F;opacity:.18}
.no{position:absolute;top:58px;right:84px;font-size:34px;color:#5E6B7D}
.foot{position:absolute;left:130px;bottom:60px;font-family:'Noto Sans CJK JP',sans-serif;font-weight:500;font-size:26px;color:#5E6B7D;letter-spacing:.04em}
.swipe{position:absolute;right:90px;bottom:54px;font-size:36px;color:#5E6B7D}
h1{font-size:96px;line-height:1.5;letter-spacing:.02em}
h2{font-size:78px;line-height:1.5}
.sub{font-size:44px;color:#5E6B7D;line-height:1.8;margin-top:60px}
.cover .sub{margin-top:90px}
.mark{background:linear-gradient(transparent 52%,#F5C518 52%,#F5C518 90%,transparent 90%);padding:0 6px}
.strike{position:relative;display:inline-block;color:#5E6B7D}
.strike::after{content:"";position:absolute;left:-6px;right:-6px;top:52%;height:5px;background:#15264F;transform:rotate(-2deg);border-radius:3px}
.list{list-style:none;margin-top:40px}
.list li{font-size:52px;line-height:2;padding-left:58px;position:relative}
.list li::before{content:"";position:absolute;left:4px;top:34px;width:30px;height:30px;border:4px solid #15264F;border-radius:4px;transform:rotate(-4deg)}
.note{position:absolute;right:100px;bottom:150px;width:560px;background:#F5C518;padding:46px 40px 40px;transform:rotate(2.5deg);
 box-shadow:0 14px 22px rgba(21,38,79,.18);font-size:46px;line-height:1.6;text-align:center}
.note::before{content:"";position:absolute;top:-22px;left:200px;width:160px;height:44px;background:rgba(255,255,255,.65);transform:rotate(-3deg)}
"""


def fmt(text):
    t = html.escape(text)
    t = re.sub(r"==(.+?)==", lambda m: '<span class=mark>' + m.group(1) + '</span>', t, flags=re.S)
    t = re.sub(r"~~(.+?)~~", r"<span class=strike>\1</span>", t, flags=re.S)
    return t.replace("\n", "<br>")


def slide_html(s, idx, total):
    kind = s["kind"]
    main, sub = s.get("main", ""), s.get("sub", "")
    parts = [f"<div class=no>{idx}/{total}</div>"]
    if kind == "cover":
        parts.append(f"<h1>{fmt(main)}</h1>")
    else:
        parts.append(f"<h2>{fmt(main)}</h2>")
    if s.get("checks"):
        parts.append("<ul class=list>" + "".join(f"<li>{fmt(c)}</li>" for c in s["checks"]) + "</ul>")
    if sub:
        parts.append(f"<p class=sub>{fmt(sub)}</p>")
    if kind == "cta":
        parts.append("<div class=note>プロフィールのリンク<br>（LINE）から<br>無料で相談できます</div>")
    if kind == "cover":
        parts.append("<div class=swipe>めくってね →</div>")
    else:
        parts.append("<div class=foot>Jサポート｜元自衛官の退職・転職相談</div>")
    body = "".join(parts)
    return (f"<!doctype html><html lang=ja><head><meta charset=utf-8>"
            f"<link rel=stylesheet href='{FONT_CSS}'><style>{CSS}</style></head>"
            f"<body><div class='page {kind}'><div class=margin></div>{body}</div></body></html>")


def find_chrome():
    for c in ("google-chrome", "chromium", "chromium-browser"):
        p = shutil.which(c)
        if p:
            return p
    return None


def render(post_dir, page):
    with open(os.path.join(post_dir, "post.json"), encoding="utf-8") as fp:
        spec = json.load(fp)
    slides = spec["slides"]
    if not 1 <= len(slides) <= 10:
        raise ValueError("スライドは1〜10枚にしてください")
    for old in glob.glob(os.path.join(post_dir, "*.jpg")):
        os.remove(old)
    tmp = pathlib.Path(post_dir) / "_tmp.html"
    for i, s in enumerate(slides, 1):
        tmp.write_text(slide_html(s, i, len(slides)), encoding="utf-8")
        page.goto(tmp.resolve().as_uri())
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(300)
        page.screenshot(path=os.path.join(post_dir, f"{i:02d}.jpg"), type="jpeg", quality=92)
    tmp.unlink()
    print(f"rendered {len(slides)} slides -> {post_dir}")


if __name__ == "__main__":
    dirs = sorted(glob.glob("posts/queue/*/")) if sys.argv[1:2] == ["--all"] else sys.argv[1:]
    with sync_playwright() as p:
        exe = find_chrome()
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page(viewport={"width": W, "height": H})
        for d in dirs:
            render(d, pg)
        b.close()
