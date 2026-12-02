"""5 opsi icon Anemo. Hasil: assets/options/opsi-1..5.png dan sheet.png"""
import math
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).parent / "options"
OUT.mkdir(exist_ok=True)
PHI = (1 + 5 ** 0.5) / 2

def ell(d, k, cx, cy, a, b, ang, fill):
    pts = []
    for s in range(80):
        t = math.tau * s / 80
        x, y = a * math.cos(t), b * math.sin(t)
        pts.append(((cx + x * math.cos(ang) - y * math.sin(ang)) * k,
                    (cy + x * math.sin(ang) + y * math.cos(ang)) * k))
    d.polygon(pts, fill=fill)

def circ(d, k, cx, cy, r, fill):
    d.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=fill)

def base(size, ss, bg):
    k = size * ss / 256
    im = Image.new("RGBA", (size * ss,) * 2, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, size * ss - 1, size * ss - 1], 56 * k, fill=bg)
    return im, d, k

def fin(im, size): return im.resize((size, size), Image.LANCZOS)

def o1(size, ss=4):  # anemone klasik: 8 kelopak lebar + pusat gelap bercincin titik
    bg = "#2A1458"; gap = 4 if size > 40 else 7
    im, d, k = base(size, ss, bg)
    for i in range(8):
        a = math.tau * i / 8 - math.pi / 2
        c = (128 + 62 * math.cos(a), 128 + 62 * math.sin(a))
        ell(d, k, *c, 40 + gap, 33 + gap, a, bg); ell(d, k, *c, 40, 33, a, "#C9A0FF")
    circ(d, k, 128, 128, 30, "#12062E")
    for i in range(10):
        a = math.tau * i / 10
        circ(d, k, 128 + 21 * math.cos(a), 128 + 21 * math.sin(a), 4.5, "#FF4DA6")
    return fin(im, size)

def o2(size, ss=4):  # anemone laut: rumbai tentakel
    bg = "#0E3B43"
    im, d, k = base(size, ss, bg)
    n = 14; w = 9 if size > 40 else 13
    for i in range(n):
        a = math.tau * i / n
        x0, y0 = 128 + 24 * math.cos(a), 128 + 24 * math.sin(a)
        x1, y1 = 128 + 94 * math.cos(a), 128 + 94 * math.sin(a)
        d.line([x0 * k, y0 * k, x1 * k, y1 * k], fill="#FF7A59", width=int(2 * w * k / 2))
        circ(d, k, x1, y1, w / 2, "#FF7A59"); 
    circ(d, k, 128, 128, 38, "#FFD2A8")
    circ(d, k, 128, 128, 15, "#0E3B43")
    return fin(im, size)

def o3(size, ss=4):  # buket/kipas 5 kelopak dari satu titik
    bg = "#F2542D"; gap = 4 if size > 40 else 7
    im, d, k = base(size, ss, bg)
    for ang in (-60, -30, 0, 30, 60):
        a = math.radians(ang - 90)
        c = (128 + 62 * math.cos(a), 205 + 62 * math.sin(a))
        ell(d, k, *c, 62 + gap, 27 + gap, a, bg); ell(d, k, *c, 62, 27, a, "#FFF1E0")
    circ(d, k, 128, 205, 18, "#3B1E6E")
    return fin(im, size)

def o4(size, ss=4):  # lingkaran bertumpuk geometris
    bg = "#0B2545"; gap = 4 if size > 40 else 7
    im, d, k = base(size, ss, bg)
    for i in range(6):
        a = math.tau * i / 6 - math.pi / 2
        c = (128 + 48 * math.cos(a), 128 + 48 * math.sin(a))
        circ(d, k, *c, 48 + gap, bg); circ(d, k, *c, 48, "#3DDBD9")
    circ(d, k, 128, 128, 26, "#FFD166")
    return fin(im, size)

def o5(size, ss=4):  # latar terang, 5 kelopak bulat magenta
    bg = "#FFF4E6"
    im, d, k = base(size, ss, bg)
    for i in range(5):
        a = math.tau * i / 5 - math.pi / 2
        circ(d, k, 128 + 52 * math.cos(a), 128 + 52 * math.sin(a), 40, "#D61F69")
    circ(d, k, 128, 128, 25, "#2B0A3D")
    return fin(im, size)

OPTS = [o1, o2, o3, o4, o5]
if __name__ == "__main__":
    sheet = Image.new("RGBA", (5 * 276 + 10, 256 + 10 + 32 + 20 + 16 + 20), "#1e1e1e")
    for i, f in enumerate(OPTS):
        f(1024).save(OUT / f"opsi-{i+1}.png")
        x = 10 + i * 276
        for s, y in ((256, 5), (32, 270), (16, 270)):
            im = f(s); xx = x if s != 16 else x + 50
            sheet.paste(im, (xx, y), im)
    sheet.save(OUT / "sheet.png")
    print("ok")
