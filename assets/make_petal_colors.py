"""5 palet warna untuk kelopak 1 (satu kelopak) dan 5 (dua kelopak). Hasil: assets/options-color/"""
from pathlib import Path
from PIL import Image
from make_petals import sh, gapped

OUT = Path(__file__).parent / "options-color"
OUT.mkdir(exist_ok=True)

# nama, latar, kelopak utama, kelopak kedua
PALETTES = [
    ("A-ungu",    "#2A1458", "#C9A0FF", "#FF4DA6"),
    ("B-teal",    "#0E3B43", "#FF7A59", "#FFD2A8"),
    ("C-senja",   "#F2542D", "#FFF1E0", "#3B1E6E"),
    ("D-mint",    "#10281E", "#7EE0A0", "#F2F7C8"),
    ("E-krem",    "#FFF4E6", "#D61F69", "#2B0A3D"),
]

def shape1(s, p): return sh(s, p[1], [(86, 214, 190, 62, 28, p[2], None)])
def shape5(s, p): return gapped(s, p[1], [(66, 222, 186, 44, 20, p[2]), (190, 222, 186, 44, -20, p[3])], 5)

if __name__ == "__main__":
    W, H = 5 * 196 + 10, 2 * 224 + 10
    sheet = Image.new("RGBA", (W, H), "#1e1e1e")
    for row, f in enumerate((shape1, shape5)):
        for i, p in enumerate(PALETTES):
            f(1024, p).save(OUT / f"opsi{1 if row == 0 else 5}-{p[0]}.png")
            x, y = 10 + i * 196, 8 + row * 224
            for s, dx, dy in ((176, 0, 0), (32, 0, 182), (16, 50, 182)):
                im = f(s, p); sheet.paste(im, (x + dx, y + dy), im)
    sheet.save(OUT / "sheet.png")
    print("ok")
