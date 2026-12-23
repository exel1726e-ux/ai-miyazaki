"""15秒の縦型リール動画（1080x1920, 30fps）を PIL で描画し、ffmpeg で mp4 にする。"""
import math
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, FPS, DUR = 1080, 1920, 30, 15
FONT = "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"
GUARD = Path(sys.argv[1])  # 添付映像の10〜13秒のコマ（g001.png〜）
HOOK = Path(sys.argv[4])  # 添付映像の冒頭のコマ（g001.png〜）
OUT = Path(sys.argv[2])
FRAMES = Path(sys.argv[3])

BRAND = (31, 122, 83)
LIGHT = (230, 247, 238)
DARK = (16, 36, 26)
WHITE = (255, 255, 255)
RED = (214, 69, 65)
YELLOW = (255, 214, 77)
GRAY = (90, 100, 95)

_fonts = {}


def font(size):
    if size not in _fonts:
        _fonts[size] = ImageFont.truetype(FONT, size)
    return _fonts[size]


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_back(t):
    t = clamp(t)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def prog(t, start, length=0.35):
    return clamp((t - start) / length)


def text(img, cx, cy, s, size, fill, alpha=1.0, dy=0, scale=1.0, bold=True):
    """中心 (cx, cy) に文字を描く。scale は拡大縮小、alpha は不透明度。"""
    if alpha <= 0:
        return
    f = font(size)
    sw = max(1, size // 28) if bold else 0
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    l, t, r, b = d.textbbox((0, 0), s, font=f, stroke_width=sw)
    pad = sw + 4
    layer = Image.new("RGBA", (r - l + pad * 2, b - t + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((pad - l, pad - t), s, font=f, fill=fill + (255,),
                               stroke_width=sw, stroke_fill=fill + (255,))
    if scale != 1.0:
        layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))),
                             Image.LANCZOS)
    if alpha < 1:
        a = layer.getchannel("A").point(lambda v: int(v * alpha))
        layer.putalpha(a)
    img.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2 + dy)))


def rrect(img, box, radius, fill, alpha=1.0, outline=None, width=0):
    if alpha <= 0:
        return
    x0, y0, x1, y1 = [int(v) for v in box]
    layer = Image.new("RGBA", (x1 - x0 + 2, y1 - y0 + 2), (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle((0, 0, x1 - x0, y1 - y0), radius, fill=fill + (255,),
                                            outline=(outline + (255,)) if outline else None, width=width)
    if alpha < 1:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    img.alpha_composite(layer, (x0, y0))


def bg(color):
    return Image.new("RGBA", (W, H), color + (255,))


def blend(a, b, k):
    return Image.blend(a, b, clamp(k))


# ---------- 各シーン ----------
def hook_frame(t):
    n = len(list(HOOK.glob("g*.png")))
    idx = min(n, max(1, int(t * FPS) + 1))
    return Image.open(HOOK / f"g{idx:03d}.png").convert("RGBA").resize((W, H), Image.LANCZOS)


def scene1(t):  # 0-2s フック（添付映像）
    img = hook_frame(t)
    # 映像に焼き込まれた字幕（y=1440〜1560付近）を隠す暗いパネル。上端はなだらかに。
    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(panel)
    for y in range(1230, 1380):
        d.line((0, y, W, y), fill=DARK + (int(255 * (y - 1230) / 150),))
    d.rectangle((0, 1380, W, H), fill=DARK + (255,))
    img.alpha_composite(panel)
    p1 = prog(t, 0.15, 0.4)
    text(img, W / 2, 1445, "日報の集計、", 92, WHITE, alpha=ease_out(p1), dy=40 * (1 - ease_out(p1)))
    p2 = prog(t, 0.5, 0.4)
    s = 0.85 + 0.15 * ease_back(p2)
    text(img, W / 2, 1560, "まだ手作業ですか？", 86, YELLOW, alpha=ease_out(p2), scale=s)
    return img


def scene2(t):  # 2-5s 課題
    img = bg(LIGHT)
    labels = [("日報", 0.0), ("給与", 0.7), ("請求書", 1.4)]
    for i, (lab, st) in enumerate(labels):
        p = prog(t, st, 0.4)
        e = ease_back(p)
        y = 560 + i * 230
        x_off = (1 - ease_out(p)) * -300
        rrect(img, (140 + x_off, y, 940 + x_off, y + 180), 34, WHITE, alpha=ease_out(p),
              outline=BRAND, width=4)
        text(img, 540 + x_off, y + 90, lab + "の集計", 78, DARK, alpha=ease_out(p))
        if p >= 1:
            pass
    p = prog(t, 2.1, 0.4)
    s = 0.8 + 0.2 * ease_back(p)
    shake = math.sin(t * 40) * 6 * (1 - prog(t, 2.5, 0.5)) if p > 0 else 0
    text(img, W / 2 + shake, 1370, "毎月、月末が大変…", 96, RED, alpha=ease_out(p), scale=s)
    return img


def scene3(t):  # 5-10s 解決
    img = bg(WHITE)
    p = prog(t, 0.0, 0.4)
    text(img, W / 2, 330, "スマホ入力から、", 78, GRAY, alpha=ease_out(p), dy=30 * (1 - ease_out(p)))
    text(img, W / 2, 440, "AIが自動で。", 108, BRAND, alpha=ease_out(p), dy=30 * (1 - ease_out(p)))
    steps = [
        ("STEP 1", "スマホで日報を入力"),
        ("STEP 2", "AIが日報を作成"),
        ("STEP 3", "勤務時間を自動集計"),
        ("STEP 4", "請求データを整理"),
    ]
    for i, (a, b) in enumerate(steps):
        st = 0.5 + i * 1.05
        p = prog(t, st, 0.4)
        y = 560 + i * 255
        x_off = (1 - ease_out(p)) * 220
        rrect(img, (110 + x_off, y, 970 + x_off, y + 200), 36, LIGHT, alpha=ease_out(p),
              outline=BRAND, width=4)
        rrect(img, (140 + x_off, y + 36, 360 + x_off, y + 164), 26, BRAND, alpha=ease_out(p))
        text(img, 250 + x_off, y + 100, a, 52, WHITE, alpha=ease_out(p))
        text(img, 665 + x_off, y + 100, b, 58, DARK, alpha=ease_out(p))
        if i < 3:
            pa = prog(t, st + 0.45, 0.25)
            text(img, W / 2, y + 227, "▼", 36, BRAND, alpha=ease_out(pa))
    return img


def circle_frame(size, t):
    """添付映像のコマを、字幕の出る下部を除いた正方形で切り出して円形にする。"""
    n = len(list(GUARD.glob("g*.png")))
    idx = min(n, max(1, int(t * FPS) + 1))
    ph = Image.open(GUARD / f"g{idx:03d}.png").convert("RGBA")
    ph = ph.crop((10, 60, 710, 760)).resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    ph.putalpha(mask)
    return ph


def scene4(t):  # 10-13s 人柄
    img = bg(LIGHT)
    size = 520
    p = prog(t, 0.0, 0.5)
    s = 0.7 + 0.3 * ease_back(p)
    ph = circle_frame(size, t)
    if s != 1:
        ph = ph.resize((int(size * s), int(size * s)), Image.LANCZOS)
    if p < 1:
        ph.putalpha(ph.getchannel("A").point(lambda v: int(v * ease_out(p))))
    ring = Image.new("RGBA", (size + 36, size + 36), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((0, 0, size + 35, size + 35), outline=BRAND + (255,), width=12)
    ring = ring.resize((int((size + 36) * s), int((size + 36) * s)), Image.LANCZOS)
    cy = 640
    img.alpha_composite(ring, (int(W / 2 - ring.width / 2), int(cy - ring.height / 2)))
    img.alpha_composite(ph, (int(W / 2 - ph.width / 2), int(cy - ph.height / 2)))
    lines = [("元運行管理者・元警備", 66, DARK, 0.4), ("現場出身だから", 84, BRAND, 0.8), ("定着まで伴走します", 84, BRAND, 1.2)]
    for i, (s_, sz, col, st) in enumerate(lines):
        pp = prog(t, st, 0.4)
        text(img, W / 2, 1130 + i * 130, s_, sz, col, alpha=ease_out(pp), dy=36 * (1 - ease_out(pp)))
    pp = prog(t, 1.6, 0.4)
    text(img, W / 2, 1560, "榎木 茂｜AIビジネスサポート宮崎", 46, GRAY, alpha=ease_out(pp), bold=False)
    return img


def scene5(t):  # 13-15s CTA
    img = bg(BRAND)
    p = prog(t, 0.0, 0.4)
    text(img, W / 2, 480, "AIビジネスサポート宮崎", 68, WHITE, alpha=ease_out(p), dy=30 * (1 - ease_out(p)))
    p = prog(t, 0.2, 0.4)
    text(img, W / 2, 640, "AIで仕事にゆとりを。", 80, YELLOW, alpha=ease_out(p), dy=30 * (1 - ease_out(p)))
    p = prog(t, 0.45, 0.4)
    s = 0.8 + 0.2 * ease_back(p)
    rrect(img, (140, 800, 940, 1020), 44, WHITE, alpha=ease_out(p))
    text(img, W / 2, 910, "初回相談 無料", 110, BRAND, alpha=ease_out(p), scale=s)
    p = prog(t, 0.8, 0.4)
    pulse = 1 + 0.03 * math.sin(t * 9)
    rrect(img, (140, 1110, 940, 1300), 44, (6, 199, 85), alpha=ease_out(p))
    text(img, W / 2, 1205, "LINEで相談", 92, WHITE, alpha=ease_out(p), scale=pulse)
    p = prog(t, 1.1, 0.4)
    text(img, W / 2, 1440, "宮崎・都城 地元密着", 52, LIGHT, alpha=ease_out(p), bold=False)
    return img


SCENES = [(0, 2, scene1), (2, 5, scene2), (5, 10, scene3), (10, 13, scene4), (13, 15, scene5)]
XFADE = 0.25


def frame(tg):
    for i, (a, b, fn) in enumerate(SCENES):
        if a <= tg < b:
            img = fn(tg - a)
            # 次シーンへのクロスフェード
            if i + 1 < len(SCENES) and tg > b - XFADE:
                nxt = SCENES[i + 1][2](0.0)
                img = blend(img, nxt, (tg - (b - XFADE)) / XFADE)
            return img
    return SCENES[-1][2](DUR - SCENES[-1][0])


def main():
    FRAMES.mkdir(parents=True, exist_ok=True)
    n = DUR * FPS
    for k in range(n):
        frame(k / FPS).convert("RGB").save(FRAMES / f"f{k:04d}.png", compress_level=1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(FRAMES / "f%04d.png"),
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-crf", "18", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "128k", "-t", str(DUR), str(OUT),
    ], check=True)


if __name__ == "__main__":
    main()
