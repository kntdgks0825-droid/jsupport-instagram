"""Jサポート カルーセル画像を post.json から作る (1080x1350 JPEG)

使い方:
    python3 scripts/render.py posts/queue/<投稿フォルダ>
    python3 scripts/render.py --all          # queue 内の全投稿を作り直す

post.json の形:
{
  "publish_on": "2026-11-29",          # この日以降に投稿（日本時間）
  "caption": "キャプション本文",
  "slides": [
    {"kind": "cover", "main": "大見出し\\n改行OK", "sub": "小見出し"},
    {"kind": "body",  "main": "本文",     "sub": "補足（省略可）"},
    {"kind": "cta",   "main": "締めの一言", "sub": "誘導文"}
  ]
}
"""
import glob
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
NAVY = (21, 38, 79)
YELLOW = (245, 197, 24)
WHITE = (255, 255, 255)
LIGHT = (190, 200, 225)

FONT_DIRS = [
    "/usr/share/fonts/opentype/noto",
    "/usr/share/fonts/opentype/noto-cjk",
    "/usr/share/fonts/noto-cjk",
]


def find_font(name):
    for d in FONT_DIRS:
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    raise FileNotFoundError(f"{name} が見つかりません（fonts-noto-cjk / fonts-noto-cjk-extra を入れてください）")


BLACK = find_font("NotoSansCJK-Black.ttc")
BOLD = find_font("NotoSansCJK-Bold.ttc")


def font(path, size):
    return ImageFont.truetype(path, size, index=0)  # index 0 = 日本語 (JP)


def wrap(text, f, maxw, d):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for ch in para:
            if d.textlength(cur + ch, font=f) > maxw and cur:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        lines.append(cur)
    return lines


def logo(d, x, y, r=34):
    d.ellipse((x - r, y - r, x + r, y + r), fill=WHITE)
    d.text((x, y - 2), "J", font=font(BLACK, int(r * 1.3)), fill=NAVY, anchor="mm")
    d.text((x + r + 18, y), "Jサポート", font=font(BOLD, 34), fill=WHITE, anchor="lm")


def slide(kind, main, sub, idx, total, path):
    img = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(img)
    logo(d, 110, 110)
    d.text((W - 80, 110), f"{idx}/{total}", font=font(BOLD, 34), fill=LIGHT, anchor="rm")
    maxw = W - 180

    if kind == "cover":
        f = font(BLACK, 96)
        lines = wrap(main, f, maxw, d)
        lh = 135
        y = H // 2 - len(lines) * lh // 2 - 60
        d.rectangle((90, y - 50, 190, y - 38), fill=YELLOW)
        for ln in lines:
            d.text((90, y), ln, font=f, fill=WHITE, anchor="la")
            y += lh
        if sub:
            fs = font(BOLD, 44)
            for ln in wrap(sub, fs, maxw, d):
                d.text((90, y + 40), ln, font=fs, fill=YELLOW, anchor="la")
                y += 64
        d.text((W - 80, H - 90), "スワイプ →", font=font(BOLD, 40), fill=LIGHT, anchor="rm")
    else:
        f = font(BLACK, 84)
        lines = wrap(main, f, maxw, d)
        lh = 125
        fs = font(BOLD, 44)
        slines = wrap(sub, fs, maxw, d) if sub else []
        total_h = len(lines) * lh + (60 + len(slines) * 72 if slines else 0)
        y = H // 2 - total_h // 2 - (80 if kind == "cta" else 0)
        for ln in lines:
            d.text((90, y), ln, font=f, fill=WHITE, anchor="la")
            y += lh
        if slines:
            y += 60
            for ln in slines:
                d.text((90, y), ln, font=fs, fill=YELLOW if kind == "cta" else LIGHT, anchor="la")
                y += 72
        if kind == "cta":
            bw, bh = 620, 120
            bx, by = (W - bw) // 2, H - 230
            d.rounded_rectangle((bx, by, bx + bw, by + bh), radius=60, fill=YELLOW)
            d.text((W // 2, by + bh // 2), "プロフィールのリンクから", font=font(BLACK, 46), fill=NAVY, anchor="mm")

    img.save(path, "JPEG", quality=92)


def render(post_dir):
    with open(os.path.join(post_dir, "post.json"), encoding="utf-8") as fp:
        spec = json.load(fp)
    for old in glob.glob(os.path.join(post_dir, "*.jpg")):
        os.remove(old)
    slides = spec["slides"]
    if not 1 <= len(slides) <= 10:
        raise ValueError("スライドは1〜10枚にしてください")
    for i, s in enumerate(slides, 1):
        slide(s["kind"], s["main"], s.get("sub", ""), i, len(slides), os.path.join(post_dir, f"{i:02d}.jpg"))
    print(f"rendered {len(slides)} slides -> {post_dir}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--all":
        for d in sorted(glob.glob("posts/queue/*/")):
            render(d)
    else:
        for d in sys.argv[1:]:
            render(d)
