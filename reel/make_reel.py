"""添付の警備員映像（15秒・音声つき）に、ブランド表示とCTAを重ね、自作BGMを足して縦型リールにする。

使い方: python3 -I make_reel.py <元映像.m4v> <出力.mp4> <作業ディレクトリ>
"""
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SRC = Path(sys.argv[1])
OUT = Path(sys.argv[2])
WORK = Path(sys.argv[3])

W, H, FPS, DUR = 1080, 1920, 30, 15
FONT = "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"
BRAND = (31, 122, 83)
WHITE = (255, 255, 255)
LINE_GREEN = (6, 199, 85)
CTA_AT = 12.8   # CTAを出し始める秒（最後の字幕「保存して試してみてね」は残し、その上に出す）
TAG_OUT = 12.8  # ブランド表示を消す秒


def clamp(x):
    return max(0.0, min(1.0, x))


def ease_out(t):
    return 1 - (1 - clamp(t)) ** 3


def ease_back(t):
    t = clamp(t)
    return 1 + 2.70158 * (t - 1) ** 3 + 1.70158 * (t - 1) ** 2


def text(img, cx, cy, s, size, fill, alpha=1.0, scale=1.0):
    if alpha <= 0:
        return
    f = ImageFont.truetype(FONT, size)
    sw = max(1, size // 28)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    l, t, r, b = d.textbbox((0, 0), s, font=f, stroke_width=sw)
    pad = sw + 4
    layer = Image.new("RGBA", (r - l + pad * 2, b - t + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((pad - l, pad - t), s, font=f, fill=fill + (255,),
                               stroke_width=sw, stroke_fill=fill + (255,))
    if scale != 1.0:
        layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))), Image.LANCZOS)
    if alpha < 1:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    img.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))


def rrect(img, box, radius, fill, alpha=1.0):
    if alpha <= 0:
        return
    x0, y0, x1, y1 = [int(v) for v in box]
    layer = Image.new("RGBA", (x1 - x0 + 2, y1 - y0 + 2), (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle((0, 0, x1 - x0, y1 - y0), radius, fill=fill + (255,))
    if alpha < 1:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    img.alpha_composite(layer, (x0, y0))


def overlay(t):
    """透明な重ね画像。映像の字幕（y=1440〜1560付近）の上下に出す。"""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    # ブランド表示（字幕の少し上）
    a = ease_out((t - 0.3) / 0.4) * (1 - ease_out((t - (TAG_OUT - 0.3)) / 0.3))
    rrect(img, (250, 1335, 830, 1415), 40, BRAND, alpha=a * 0.95)
    text(img, W / 2, 1375, "AIビジネスサポート宮崎", 40, WHITE, alpha=a)
    # CTA（最後の字幕の上に出す。字幕は隠さない）
    p = (t - CTA_AT) / 0.4
    if p > 0:
        e = ease_out(p)
        rrect(img, (60, 1130, 1020, 1390), 44, (16, 36, 26), alpha=e * 0.95)
        text(img, W / 2, 1210, "初回相談 無料", 84, (255, 214, 77), alpha=e, scale=0.85 + 0.15 * ease_back(p))
        rrect(img, (170, 1272, 910, 1362), 45, LINE_GREEN, alpha=e)
        text(img, W / 2, 1317, "LINEで相談", 56, WHITE, alpha=e)
    return img


def make_bgm(path):
    """やさしい自作BGM（コード進行 C-Am-F-G、パッド＋アルペジオ）。著作権の問題はありません。"""
    sr = 44100
    n = sr * DUR
    tt = np.arange(n) / sr
    left = np.zeros(n)
    right = np.zeros(n)
    bpm = 96
    beat = 60 / bpm
    chords = [(60, 64, 67), (57, 60, 64), (53, 57, 60), (55, 59, 62)]  # C, Am, F, G(MIDI)
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    chord_len = 4 * beat
    k = 0
    while k * chord_len < DUR:
        c = chords[k % 4]
        s0 = int(k * chord_len * sr)
        s1 = min(n, int((k + 1) * chord_len * sr + 0.5 * sr))
        seg = np.arange(s1 - s0) / sr
        dur = (s1 - s0) / sr
        env = np.minimum(1, seg / 0.5) * np.minimum(1, (dur - seg) / 0.5)
        pad = np.zeros(s1 - s0)
        for m in c:
            for det in (-0.4, 0.4):
                f = hz(m - 12) * 2 ** (det / 1200 * 10)
                pad += np.sin(2 * np.pi * f * seg) + 0.3 * np.sin(2 * np.pi * 2 * f * seg)
        pad *= env * 0.05
        left[s0:s1] += pad
        right[s0:s1] += pad
        # アルペジオ（8分音符）
        step = beat / 2
        for i in range(int(chord_len / step)):
            m = c[[0, 1, 2, 1][i % 4]] + 12
            st = int((k * chord_len + i * step) * sr)
            ln = int(0.7 * sr)
            if st >= n:
                break
            e = min(ln, n - st)
            x = np.arange(e) / sr
            f = hz(m)
            note = (np.sin(2 * np.pi * f * x) + 0.25 * np.sin(4 * np.pi * f * x)) * np.exp(-5.5 * x) * 0.06
            note *= np.minimum(1, x / 0.01)
            pan = 0.35 + 0.3 * ((i % 4) / 3)
            left[st:st + e] += note * (1 - pan)
            right[st:st + e] += note * pan
        k += 1
    fade = np.minimum(1, tt / 0.8) * np.minimum(1, (DUR - tt) / 1.2)
    stereo = np.stack([left * fade, right * fade], axis=1)
    stereo /= np.max(np.abs(stereo)) + 1e-9
    stereo *= 0.8
    pcm = (stereo * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def main():
    ov = WORK / "overlay"
    ov.mkdir(parents=True, exist_ok=True)
    for k in range(DUR * FPS):
        overlay(k / FPS).save(ov / f"o{k:04d}.png", compress_level=1)
    bgm = WORK / "bgm.wav"
    make_bgm(bgm)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    flt = (
        "[0:v]scale=1080:1920:flags=lanczos[b];[b][1:v]overlay=0:0:format=auto[v];"
        "[0:a]apad,atrim=0:15,asetpts=N/SR/TB[a0];"
        "[2:a]volume=0.11[a1];"
        "[a0][a1]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(SRC), "-framerate", str(FPS), "-i", str(ov / "o%04d.png"), "-i", str(bgm),
        "-filter_complex", flt, "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-crf", "18", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "160k", "-t", str(DUR), str(OUT),
    ], check=True)


if __name__ == "__main__":
    main()
