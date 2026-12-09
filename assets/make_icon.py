"""Icon Anemo: dua kelopak saling bersandar, palet krem + magenta.
Hasil: assets/anemo.svg, assets/anemo-1024.png, ../icon.ico (dipakai Tauri; lihat src-tauri/icons).
Jalankan: python assets/make_icon.py"""
import math
from pathlib import Path
from PIL import Image, ImageDraw

HERE = Path(__file__).parent
BG, PETAL_A, PETAL_B = "#FFF4E6", "#D61F69", "#2B0A3D"
GAP = 5
RADIUS = 56
# (pangkal x, pangkal y, panjang, setengah lebar, sudut, warna)
PETALS = [(66, 222, 186, 44, 20, PETAL_A), (190, 222, 186, 44, -20, PETAL_B)]


def petal(bx, by, L, W, deg, n=60):
    """Poligon kelopak: pangkal (bx,by), panjang L, setengah lebar W, arah deg (0 = ke atas)."""
    a = math.radians(deg)
    pt = lambda u, v: (bx + u * math.sin(a) + v * math.cos(a), by - u * math.cos(a) + v * math.sin(a))
    w = lambda t: W * math.sin(math.pi * t ** 0.85) ** 0.9
    ts = [i / n for i in range(n + 1)]
    return [pt(L * t, w(t)) for t in ts] + [pt(L * t, -w(t)) for t in reversed(ts)]


def outline(bx, by, L, W, deg, g):
    """Kelopak pemisah (warna latar): sedikit lebih besar dan digeser ke pangkal."""
    a = math.radians(deg)
    return petal(bx - g * math.sin(a), by + g * math.cos(a), L + 2 * g, W + g, deg)


def render(size, gap=GAP, ss=4):
    k = size * ss / 256
    im = Image.new("RGBA", (size * ss,) * 2, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, size * ss - 1, size * ss - 1], RADIUS * k, fill=BG)
    for bx, by, L, W, deg, col in PETALS:
        d.polygon([(x * k, y * k) for x, y in outline(bx, by, L, W, deg, gap)], fill=BG)
        d.polygon([(x * k, y * k) for x, y in petal(bx, by, L, W, deg)], fill=col)
    return im.resize((size, size), Image.LANCZOS)


def path(pts):
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + "Z"


def svg():
    parts = [f'<rect width="256" height="256" rx="{RADIUS}" fill="{BG}"/>']
    for bx, by, L, W, deg, col in PETALS:
        parts.append(f'<path d="{path(outline(bx, by, L, W, deg, GAP))}" fill="{BG}"/>')
        parts.append(f'<path d="{path(petal(bx, by, L, W, deg))}" fill="{col}"/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">{"".join(parts)}</svg>'


if __name__ == "__main__":
    (HERE / "anemo.svg").write_text(svg(), encoding="utf-8")
    render(1024).save(HERE / "anemo-1024.png")
    # ukuran kecil: pemisah lebih tebal agar dua kelopak tetap terpisah
    sizes = {256: GAP, 128: GAP, 64: GAP, 48: GAP + 1, 32: GAP + 3, 24: GAP + 4, 16: GAP + 5}
    imgs = [render(s, g) for s, g in sizes.items()]
    imgs[0].save(HERE.parent / "icon.ico", sizes=[(s, s) for s in sizes], append_images=imgs[1:])
    # tanda kecil untuk header aplikasi (tanpa latar), pakai warna tema
    mark = "".join(f'<path d="{path(petal(bx, by, L, W, deg))}" fill="{c}"/>'
                   for (bx, by, L, W, deg, _), c in zip(PETALS, ("var(--accent)", "currentColor")))
    print(mark)
