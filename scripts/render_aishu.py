"""哀愁スライド：夜の家の写真＋白い明朝の一言 → スワイプで読むカルーセル画像を作る。

- Instagram 用: <投稿フォルダ>/01.jpg … （1080x1350・4:5。Instagram APIのカルーセルは 4:5〜1.91:1 しか受け付けない）
- TikTok 用:    <投稿フォルダ>/tiktok/01.jpg … （1080x1920・9:16 の写真投稿）
動画（reel.mp4）は作らない。動画で完結する型は伸びず、スワイプ型が伸びたため（2026-12-12）。

使い方:
    python3 scripts/render_aishu.py posts/reels_queue/<投稿フォルダ>

post.json の形:
{
  "type": "aishu",
  "publish_on": "2026-12-01",
  "caption": "キャプション",
  "slides": [
    {"bg": "window", "zoom": 1.0, "cy": 0.5, "text": "自衛官だった僕が、\\n妻に我慢させてきたこと", "size": 76},
    {"bg": "genkan", "zoom": 1.4, "cy": 0.35, "text": "締めの一言", "size": 52,
     "small": "元自衛官に無料で相談できます\\nプロフィールのリンク（LINE）から"}
  ]
}
bg は assets/aishu/<名前>.jpg。zoom は寄り（1.0=全体）、cy は縦の中心（0〜1）。
"""
import glob, json, os, pathlib, shutil, sys
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

IG_SIZE = (1080, 1350)      # Instagram カルーセル（4:5）
TIKTOK_SIZE = (1080, 1920)  # TikTok 写真投稿（9:16）
ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SERIF_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto-cjk/NotoSerifCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSerifCJK-Bold.ttc",
]
SERIF = next((p for p in SERIF_CANDIDATES if os.path.exists(p)), None)
if not SERIF:
    raise SystemExit("NotoSerifCJK-Bold.ttc が見つかりません（fonts-noto-cjk を入れてください）")


def background(name, zoom, cy, size):
    W, H = size
    im = Image.open(ASSETS / "aishu" / f"{name}.jpg").convert("RGB")
    s = max(W / im.width, H / im.height) * zoom
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x = (im.width - W) // 2
    y = int(min(max(cy * im.height - H / 2, 0), im.height - H))
    im = im.crop((x, y, x + W, y + H))
    im = ImageEnhance.Brightness(im).enhance(0.72)
    im = ImageEnhance.Color(im).enhance(0.78)
    v = Image.new("L", (W, H), 0)
    ImageDraw.Draw(v).ellipse((-W * 0.25, -H * 0.15, W * 1.25, H * 1.15), fill=255)
    v = v.filter(ImageFilter.GaussianBlur(220))
    im = Image.composite(im, Image.new("RGB", (W, H), (8, 10, 16)), v)
    return Image.blend(im, Image.effect_noise((W, H), 18).convert("RGB"), 0.05)


# TikTok は右端に♡💬などのボタン、下にキャプションが重なるので、文字は左寄せの安全枠に収める。
# Instagram のカルーセルは画像の上に何も重ならないので、中央にそろえる。
# はみ出す行は文字サイズを縮める。
SAFE = {TIKTOK_SIZE: (820, 500), IG_SIZE: (900, 540)}  # (幅, 中心x)


def overlay_text(im, blocks):
    W, H = im.size
    SAFE_W, SAFE_CX = SAFE[(W, H)]
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt)
    fitted = []
    for t, sz in blocks:
        widest = max(d.textlength(ln, font=ImageFont.truetype(SERIF, sz, index=0)) for ln in t.split("\n"))
        if widest > SAFE_W:
            sz = int(sz * SAFE_W / widest)
        fitted.append((t, sz))
    blocks = fitted
    heights = [sz * 1.5 * (t.count("\n") + 1) for t, sz in blocks]
    gap = 70
    y = (H - (sum(heights) + gap * (len(blocks) - 1))) / 2
    for (t, sz), h in zip(blocks, heights):
        f = ImageFont.truetype(SERIF, sz, index=0)
        for i, ln in enumerate(t.split("\n")):
            w = d.textlength(ln, font=f)
            d.text((SAFE_CX - w / 2, y + i * sz * 1.5), ln, font=f, fill=(255, 255, 255, 255))
        y += h + gap
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(txt.split()[3].filter(ImageFilter.GaussianBlur(12)).point(lambda v: min(255, int(v * 1.8))))
    base = im.convert("RGBA")
    base.alpha_composite(sh, (3, 5))
    base.alpha_composite(txt)
    return base.convert("RGB")


def render(post_dir):
    post_dir = pathlib.Path(post_dir)
    spec = json.loads((post_dir / "post.json").read_text(encoding="utf-8"))
    slides = spec["slides"]
    for old in glob.glob(str(post_dir / "*.jpg")) + glob.glob(str(post_dir / "reel.mp4")):
        os.remove(old)
    shutil.rmtree(post_dir / "tiktok", ignore_errors=True)
    (post_dir / "tiktok").mkdir()
    for i, s in enumerate(slides, 1):
        blocks = [(s["text"], s.get("size", 68))]
        if s.get("small"):
            blocks.append((s["small"], 40))
        for size, out in ((IG_SIZE, post_dir), (TIKTOK_SIZE, post_dir / "tiktok")):
            bg = background(s["bg"], s.get("zoom", 1.0), s.get("cy", 0.5), size)
            overlay_text(bg, blocks).save(out / f"{i:02d}.jpg", quality=92)
    print(f"rendered {len(slides)} slides (Instagram 4:5 + TikTok 9:16) -> {post_dir}")


if __name__ == "__main__":
    dirs = sorted(glob.glob("posts/reels_queue/*/")) if sys.argv[1:2] == ["--all"] else sys.argv[1:]
    for d in dirs:
        render(d)
