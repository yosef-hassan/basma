# -*- coding: utf-8 -*-
"""يرسم أيقونة البرنامج وصور معالج التثبيت من شعار الدرع (بدون مكتبات SVG).

البصمة: التصميم «أ» (أقواس متوازية) بنفس إحداثيات basma/ui/logo.svg.
"""
import math
import os

from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "art")
os.makedirs(OUT, exist_ok=True)
C1, C2 = (124, 92, 255), (34, 211, 238)
BG = (12, 14, 26)
STROKE = 3.2  # نفس سمك الخط بـ logo.svg (من مربع 120)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def bezier(p0, p1, p2, p3, n=24):
    pts = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t ** 2 * p2[0] + t ** 3 * p3[0]
        y = (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t ** 2 * p2[1] + t ** 3 * p3[1]
        pts.append((x, y))
    return pts


def shield_points():
    # M60 8 l42 15 v30 c0 28 -18 50 -42 59 C36 103 18 81 18 53 V23 z
    pts = [(60, 8), (102, 23), (102, 53)]
    pts += bezier((102, 53), (102, 81), (84, 103), (60, 112))[1:]
    pts += bezier((60, 112), (36, 103), (18, 81), (18, 53))[1:]
    pts += [(18, 23)]
    return pts


def arch(r, left_end, right_end, cx=60, cy=60, n=40):
    """M(cx-r) left_end V cy  A r r 0 0 1 (cx+r) cy  V right_end"""
    pts = [(cx - r, left_end), (cx - r, cy)]
    pts += [(cx - r * math.cos(math.pi * i / n), cy - r * math.sin(math.pi * i / n)) for i in range(1, n + 1)]
    pts += [(cx + r, right_end)]
    return pts


def finger_strokes():
    return [arch(24, 74, 68), arch(18, 86, 78), arch(12, 92, 86), arch(6, 90, 82), [(60, 62), (60, 96)]]


def draw_logo(size, pad=0.0, stroke=STROKE):
    S = size * 4  # رسم بدقة أعلى ثم تصغير لنعومة الحواف
    scale = S * (1 - 2 * pad) / 120
    off = S * pad

    def tr(p):
        return (off + p[0] * scale, off + p[1] * scale)

    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for i in range(S * 2):
        gd.line([(i, 0), (0, i)], fill=lerp(C1, C2, min(1, i / (S * 2))) + (255,), width=2)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).polygon([tr(p) for p in shield_points()], fill=255)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    w = max(2, round(stroke * scale))
    for st in finger_strokes():
        pts = [tr(p) for p in st]
        d.line(pts, fill=(255, 255, 255, 255), width=w, joint="curve")
        for p in (pts[0], pts[-1]):  # أطراف دائرية
            d.ellipse([p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2], fill=(255, 255, 255, 255))
    return img.resize((size, size), Image.LANCZOS)


def main():
    # الأحجام الصغيرة بخط أعرض شوي عشان ما تختفي البصمة بشريط المهام
    frames = [draw_logo(s, 0.02, STROKE if s >= 48 else 4.6) for s in (16, 24, 32, 48, 64, 128, 256)]
    frames[-1].save(os.path.join(OUT, "basma.ico"), sizes=[f.size for f in frames], append_images=frames[:-1])
    frames[-1].save(os.path.join(OUT, "basma.png"))
    for scale, suf in ((1, ""), (2, "_2x")):
        W, H = 164 * scale, 314 * scale
        side = Image.new("RGBA", (W, H))
        g = ImageDraw.Draw(side)
        for y in range(H):
            g.line([(0, y), (W, y)], fill=lerp((40, 30, 92), (20, 16, 44), y / H) + (255,))
        lg = draw_logo(int(96 * scale))
        side.alpha_composite(lg, ((W - lg.width) // 2, int(H * 0.30)))
        side.convert("RGB").save(os.path.join(OUT, f"wizard{suf}.png"))
        sm = draw_logo(55 * scale, 0.04)
        bgsm = Image.new("RGBA", sm.size, BG + (255,))
        bgsm.alpha_composite(sm)
        bgsm.convert("RGB").save(os.path.join(OUT, f"small{suf}.png"))
    print("art ready:", sorted(os.listdir(OUT)))


if __name__ == "__main__":
    main()
