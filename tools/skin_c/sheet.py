"""確かめ用の絵(runs/<tag>)を 1 枚に並べる。  python tools/skin_c/sheet.py <tag> [<tag2> ...]"""
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def sheet(tag):
    d = ROOT / "tmp" / "skin_c" / "runs" / tag
    for view, size in (("face", (480, 600)), ("cheek", (560, 400))):
        ims = [Image.open(p).convert("RGB").resize(size) for p in sorted(d.glob(f"s*_{view}.png"))]
        if not ims:
            continue
        cols = 3
        rows = (len(ims) + cols - 1) // cols
        c = Image.new("RGB", (size[0] * cols, size[1] * rows), "white")
        for i, im in enumerate(ims):
            c.paste(im, ((i % cols) * size[0], (i // cols) * size[1]))
        c.save(d / f"sheet_{view}.jpg", quality=90)
        print(d / f"sheet_{view}.jpg")


for t in sys.argv[1:]:
    sheet(t)
