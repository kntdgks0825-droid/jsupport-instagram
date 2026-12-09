"""哀愁リール：夜の家の写真＋白い明朝の一言 → 9:16 の画像と、BGM入りスライドショー動画（reel.mp4）を作る。

使い方:
    python3 scripts/render_aishu.py posts/reels_queue/<投稿フォルダ>

post.json の形:
{
  "type": "aishu",
  "publish_on": "2026-12-01",
  "caption": "キャプション",
  "bgm": "aishu_piano.m4a",              # 省略可。assets/bgm/ のファイル名
  "slides": [
    {"bg": "window", "zoom": 1.0, "cy": 0.5, "text": "自衛官だった僕が、\\n妻に我慢させてきたこと", "size": 76},
    {"bg": "genkan", "zoom": 1.4, "cy": 0.35, "text": "締めの一言", "size": 52,
     "small": "元自衛官に無料で相談できます\\nプロフィールのリンク（LINE）から"}
  ]
}
bg は assets/aishu/<名前>.jpg。zoom は寄り（1.0=全体）、cy は縦の中心（0〜1）。
"""
import glob, json, os, pathlib, subprocess, sys
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

W, H = 1080, 1920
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


def background(name, zoom, cy):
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


# TikTok・Instagramは右端に♡💬などのボタン、下にキャプションが重なる。
# 文字は左寄せの安全枠（幅 SAFE_W、中心 SAFE_CX）に収め、はみ出す行は文字サイズを縮める。
SAFE_W = 820
SAFE_CX = 500


def overlay_text(im, blocks):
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


def slide_seconds(s):
    n = len(s.get("text", "").replace("\n", "")) + len(s.get("small", "").replace("\n", "")) // 2
    return round(min(5.0, max(2.8, 1.6 + n * 0.11)), 2)


def render(post_dir):
    post_dir = pathlib.Path(post_dir)
    spec = json.loads((post_dir / "post.json").read_text(encoding="utf-8"))
    slides = spec["slides"]
    for old in glob.glob(str(post_dir / "*.jpg")) + glob.glob(str(post_dir / "reel.mp4")):
        os.remove(old)
    frames = []
    for i, s in enumerate(slides, 1):
        blocks = [(s["text"], s.get("size", 68))]
        if s.get("small"):
            blocks.append((s["small"], 40))
        p = post_dir / f"{i:02d}.jpg"
        overlay_text(background(s["bg"], s.get("zoom", 1.0), s.get("cy", 0.5)), blocks).save(p, quality=92)
        frames.append((p, slide_seconds(s)))

    # スライドショー動画（フェードで切り替え）＋BGM
    xf = 0.6
    inputs, filt = [], []
    for k, (p, sec) in enumerate(frames):
        inputs += ["-loop", "1", "-t", str(sec + xf), "-i", str(p)]
        filt.append(f"[{k}:v]fps=30,format=yuv420p,setsar=1[s{k}]")
    cur, t = "s0", frames[0][1] + xf
    for k in range(1, len(frames)):
        off = t - xf
        filt.append(f"[{cur}][s{k}]xfade=transition=fade:duration={xf}:offset={off:.2f}[x{k}]")
        cur, t = f"x{k}", off + frames[k][1] + xf
    total = t + 0.4
    bgm = ASSETS / "bgm" / spec.get("bgm", "aishu_piano.m4a")
    inputs += ["-i", str(bgm)]
    a = len(frames)
    filt.append(f"[{a}:a]atrim=0:{total:.2f},afade=t=out:st={total - 2.5:.2f}:d=2.5,volume=0.9[aud]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filt),
           "-map", f"[{cur}]", "-map", "[aud]", "-t", f"{total:.2f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(post_dir / "reel.mp4")]
    subprocess.run(cmd, check=True)
    print(f"rendered {len(frames)} slides + reel.mp4 ({total:.1f}s) -> {post_dir}")


if __name__ == "__main__":
    dirs = sorted(glob.glob("posts/reels_queue/*/")) if sys.argv[1:2] == ["--all"] else sys.argv[1:]
    for d in dirs:
        render(d)
