"""哀愁リール用の簡易BGM（自作・著作権の心配なし）を作る。
静かなピアノ風のアルペジオ（Am→F→C→G）。本格的な曲に差し替えたいときは
assets/bgm/ に商用利用OKの曲（mp3/m4a）を置けば render_aishu.py がそちらを使う。
使い方: python3 scripts/make_bgm.py assets/bgm/aishu_piano.m4a
"""
import subprocess, sys, tempfile, wave
import numpy as np

SR = 44100
BPM = 66
BEAT = 60 / BPM
LEN = 40.0

def note(freq, dur, vel=0.5):
    t = np.arange(int(SR * dur)) / SR
    env = np.exp(-t * 2.2) * (1 - np.exp(-t * 300))
    tone = sum(a * np.sin(2 * np.pi * freq * k * t + 0.3 * k) for k, a in [(1, 1.0), (2, 0.42), (3, 0.18), (4, 0.08), (5, 0.04)])
    tone += 0.35 * np.sin(2 * np.pi * freq * 1.003 * t)
    return vel * env * tone

def midi(m):
    return 440 * 2 ** ((m - 69) / 12)

# A minor: Am, F, C, G  (低音＋アルペジオ)
chords = [(45, [57, 60, 64, 69]), (41, [57, 60, 65, 69]), (48, [55, 60, 64, 67]), (43, [55, 59, 62, 67])]
melody = [76, None, 74, None, 72, None, 71, None, 69, None, 72, None, 71, None, 67, None]

out = np.zeros(int(SR * (LEN + 4)))
def add(sig, at):
    i = int(at * SR); out[i:i + len(sig)] += sig[: len(out) - i]

t = 0.0; bar = 0
while t < LEN:
    bass, arp = chords[bar % 4]
    add(note(midi(bass), 4.0, 0.32), t)
    for k, m in enumerate(arp + arp[1:3][::-1]):
        add(note(midi(m), 3.0, 0.16), t + k * BEAT * 0.66)
    if bar >= 4:  # 2周目からメロディ
        for k in range(2):
            mm = melody[(bar * 2 + k) % len(melody)]
            if mm:
                add(note(midi(mm), 3.0, 0.22), t + k * BEAT * 2)
    t += BEAT * 4; bar += 1

# リバーブ
ir_t = np.arange(int(SR * 2.8)) / SR
rng = np.random.default_rng(1)
ir = rng.standard_normal(len(ir_t)) * np.exp(-ir_t * 2.4)
ir[0] = 6
wet = np.convolve(out, ir, mode="full")[: len(out)]
mix = 0.55 * out + 0.06 * wet
mix /= np.max(np.abs(mix)) * 1.15
# フェードイン・アウト
n = len(mix); f = np.ones(n)
f[: SR * 2] = np.linspace(0, 1, SR * 2)
f[-SR * 4:] = np.linspace(1, 0, SR * 4)
mix *= f
pcm = (mix * 32767).astype(np.int16)
stereo = np.stack([pcm, pcm], axis=1)

with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
    with wave.open(tmp.name, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(stereo.tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp.name, "-c:a", "aac", "-b:a", "160k", sys.argv[1]], check=True)
print("bgm ->", sys.argv[1])
