"""Bikin icon Anemo: bunga anemone 6 kelopak. Hasil: anemo.svg, anemo-1024.png, anemo.ico.
Jalankan: python assets/make_icon.py
Proporsi pakai golden ratio: lebar kelopak = panjang / PHI, pusat = tengah kelopak / PHI^2."""
import math
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).parent
PHI = (1 + 5 ** 0.5) / 2
BG, PETAL, CENTER = "#3B1E6E", "#F7EAFF", "#FF4DA6"
N = 6                # jumlah kelopak
REACH = 98           # jarak ujung kelopak dari pusat (kanvas 256)
A = 49               # setengah panjang kelopak
B = A / PHI          # setengah lebar kelopak
D = REACH - A        # jarak titik tengah kelopak dari pusat
CR = D / PHI ** 2 * 1.6   # radius pusat
GAP = 5              # garis pemisah antar kelopak (warna latar)
RADIUS = 56          # sudut membulat latar

def petal_pts(i, grow=0, steps=90):
    ang = math.tau * i / N - math.pi / 2
    pts = []
    for s in range(steps):
        t = math.tau * s / steps
        x, y = (A + grow) * math.cos(t), (B + grow) * math.sin(t)
        x += D
        pts.append((128 + x * math.cos(ang) - y * math.sin(ang),
                    128 + x * math.sin(ang) + y * math.cos(ang)))
    return pts

def render(size, gap=GAP, ss=4):
    k = size * ss / 256
    im = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, size * ss - 1, size * ss - 1], RADIUS * k, fill=BG)
    for i in range(N):
        d.polygon([(x * k, y * k) for x, y in petal_pts(i, gap)], fill=BG)
        d.polygon([(x * k, y * k) for x, y in petal_pts(i)], fill=PETAL)
    d.ellipse([(128 - CR) * k, (128 - CR) * k, (128 + CR) * k, (128 + CR) * k], fill=CENTER)
    return im.resize((size, size), Image.LANCZOS)

def svg():
    g = []
    for i in range(N):
        deg = 360 * i / N - 90
        g.append(f'<g transform="rotate({deg:.1f} 128 128)">'
                 f'<ellipse cx="{128 + D}" cy="128" rx="{A + GAP}" ry="{B + GAP:.2f}" fill="{BG}"/>'
                 f'<ellipse cx="{128 + D}" cy="128" rx="{A}" ry="{B:.2f}" fill="{PETAL}"/></g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
            f'<rect width="256" height="256" rx="{RADIUS}" fill="{BG}"/>' + "".join(g) +
            f'<circle cx="128" cy="128" r="{CR:.2f}" fill="{CENTER}"/></svg>')

if __name__ == "__main__":
    (OUT / "anemo.svg").write_text(svg(), encoding="utf-8")
    render(1024).save(OUT / "anemo-1024.png")
    # ukuran kecil: pemisah lebih tebal agar kelopak tetap terpisah
    sizes = {256: GAP, 128: GAP, 64: GAP, 48: GAP + 1, 32: GAP + 3, 24: GAP + 4, 16: GAP + 5}
    imgs = [render(s, g) for s, g in sizes.items()]
    imgs[0].save(OUT / "anemo.ico", sizes=[(s, s) for s in sizes], append_images=imgs[1:])
    # lembar kontak untuk dicek manual
    sheet = Image.new("RGBA", (256 + 20 + 128 + 20 + 64 + 20 + 32 + 20 + 16, 270), "#1e1e1e")
    x = 5
    for s in (256, 128, 64, 32, 16):
        sheet.paste(imgs[list(sizes).index(s)], (x, 5), imgs[list(sizes).index(s)]); x += s + 20
    sheet.save(OUT / "preview.png")
    print("ok")
