"""5 opsi icon Anemo berbentuk kelopak saja. Hasil: assets/options-petal/"""
import math
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).parent / "options-petal"
OUT.mkdir(exist_ok=True)

def petal(bx, by, L, W, deg, half=None, n=60):
    """Poligon kelopak: pangkal (bx,by), panjang L, setengah lebar W, arah deg (0 = ke atas).
    half = 'L'/'R' untuk separuh kelopak saja."""
    a = math.radians(deg)
    def pt(u, v):  # u sepanjang kelopak, v ke samping
        return (bx + u * math.sin(a) + v * math.cos(a), by - u * math.cos(a) + v * math.sin(a))
    w = lambda t: W * math.sin(math.pi * t ** 0.85) ** 0.9
    ts = [i / n for i in range(n + 1)]
    right = [pt(L * t, w(t)) for t in ts]
    left = [pt(L * t, -w(t)) for t in reversed(ts)]
    if half == "R": return right + [pt(0, 0)]
    if half == "L": return [pt(0, 0)] + list(reversed(left))[::-1][::-1] and left + [pt(0, 0)]
    return right + left

def base(size, ss, bg):
    im = Image.new("RGBA", (size * ss,) * 2, (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle([0, 0, size * ss - 1, size * ss - 1], 56 * size * ss / 256, fill=bg)
    return im

def draw(im, pts, fill, k):
    ImageDraw.Draw(im).polygon([(x * k, y * k) for x, y in pts], fill=fill)

def sh(size, bg, items, gap=0, ss=4):
    k = size * ss / 256
    im = base(size, ss, bg)
    g = gap if size > 40 else gap * 1.8
    for (bx, by, L, W, deg, col, half) in items:
        if g: draw(im, petal(bx, by, L + g * 1.2, W + g, deg), bg, k) if False else None
        draw(im, petal(bx, by, L, W, deg, half), col, k)
    return im.resize((size, size), Image.LANCZOS)

def gapped(size, bg, items, gap, ss=4):
    k = size * ss / 256
    im = base(size, ss, bg)
    g = gap if size > 40 else gap * 1.8
    for (bx, by, L, W, deg, col) in items:
        a = math.radians(deg)
        # petal pemisah (warna latar) sedikit lebih besar, geser sedikit ke pangkal
        draw(im, petal(bx - g * math.sin(a), by + g * math.cos(a), L + 2 * g, W + g, deg), bg, k)
        draw(im, petal(bx, by, L, W, deg), col, k)
    return im.resize((size, size), Image.LANCZOS)

def o1(s):  # satu kelopak besar miring
    return sh(s, "#2A1458", [(86, 214, 190, 62, 28, "#C9A0FF", None)])

def o2(s):  # dua kelopak menyilang
    return gapped(s, "#2A1458", [(128, 220, 170, 48, -38, "#C9A0FF"), (128, 220, 170, 48, 38, "#FF4DA6")], 5)

def o3(s):  # tiga kelopak bertumpuk, gelap ke terang
    return sh(s, "#1B0B3F", [(128, 222, 178, 52, -34, "#6E3BD6", None),
                              (128, 222, 178, 52, 34, "#9B6BFF", None),
                              (128, 222, 190, 52, 0, "#E3CCFF", None)])

def o4(s):  # satu kelopak terbelah dua warna (lipatan)
    return sh(s, "#2B0A3D", [(128, 224, 190, 66, 0, "#FF4DA6", "L"),
                              (128, 224, 190, 66, 0, "#FFB3D9", "R")])

def o5(s):  # dua kelopak saling bersandar membentuk huruf A
    return gapped(s, "#F2542D", [(66, 222, 186, 44, 20, "#FFF1E0"), (190, 222, 186, 44, -20, "#3B1E6E")], 5)

OPTS = [o1, o2, o3, o4, o5]
if __name__ == "__main__":
    sheet = Image.new("RGBA", (5 * 276 + 10, 256 + 10 + 32 + 20 + 16 + 20), "#1e1e1e")
    for i, f in enumerate(OPTS):
        f(1024).save(OUT / f"petal-{i+1}.png")
        x = 10 + i * 276
        for s, y in ((256, 5), (32, 270), (16, 270)):
            im = f(s); xx = x if s != 16 else x + 50
            sheet.paste(im, (xx, y), im)
    sheet.save(OUT / "sheet.png")
    print("ok")
