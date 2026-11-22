"""年齢 × 肌の色の一覧の絵を作る(1 つの頭に、つまみだけを変えた肌を付けて並べる)。

  python tools/skin_c/gallery.py [--blend tmp/skin_c/bench/s3/scene.blend] [--out tmp/skin_c/gallery]
      [--ages 8,22,40,60,80] [--tones 0,0.25,0.5,0.75,1] [--sex 0] [--view face] [--samples 64] [--res 50]

この台本は 2 役を持つ。
  - PATH の python で動かすと、Blender を呼んで升目の絵を描かせ、PIL で 1 枚に並べる(<out>/gallery.jpg)。
  - Blender の中(-P)で動かすと、升目の絵を描く。
頭の形は変えない(肌だけを変える)。年齢の形の変化は face_c の役目である。
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"


def parse(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=str(ROOT / "tmp" / "skin_c" / "bench" / "s3" / "scene.blend"))
    ap.add_argument("--out", default=str(ROOT / "tmp" / "skin_c" / "gallery"))
    ap.add_argument("--ages", default="8,22,40,60,80")
    ap.add_argument("--tones", default="0,0.25,0.5,0.75,1")
    ap.add_argument("--sex", type=float, default=0.0)
    ap.add_argument("--view", default="face")
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--res", type=int, default=50)
    ap.add_argument("--extra", default="{}", help="上の段のつまみに重ねる値(JSON。例 {\"freckles\":0.5})")
    return ap.parse_args(argv)


def cells(a):
    return [(float(x), float(y)) for x in a.ages.split(",") for y in a.tones.split(",")]


def cell_name(age, tone):
    return f"a{age:g}_t{tone:g}".replace(".", "p")


def render_in_blender(a):
    import bpy
    for p in (ROOT / "blender" / "addons", ROOT / "tools", ROOT / "tools" / "real_portrait", ROOT / "tools" / "skin_c"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    bpy.ops.wm.open_mainfile(filepath=str(Path(a.blend).resolve()))
    import bench_render as br
    import build_scene as bs
    from skin_c import api
    scene = bpy.context.scene
    body = bpy.data.objects["FaceCHuman"]
    for o in bpy.data.objects:
        if o.type == "CURVES" and o.name.startswith("FaceCHair"):
            o.hide_render = True
    L = {**bs.LIGHTS, **br.BENCH_LIGHTS}
    bs.setup_lighting(scene, body, L=L)
    bs.eye_catchlight(body, L=L)
    exposure = L["exposure"]
    vs = scene.view_settings
    saved = {k: getattr(vs, k) for k in ("view_transform", "look", "gamma")}
    bs.setup_render(scene, a.samples, a.res, "ACCURATE")
    for k, v in saved.items():
        setattr(vs, k, v)
    vs.exposure = exposure
    _crown, eye = bs.head_points(body)
    br.place_camera(scene, eye, br.VIEWS[a.view])
    scene.render.resolution_percentage = a.res
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    extra = json.loads(a.extra)
    for i, (age, tone) in enumerate(cells(a)):
        master = {"age": age, "tone": tone, "sex": a.sex, "seed": 3.0, **extra}
        if i == 0:
            api.apply(body, **master)
        else:
            api.update(body, **master)
        scene.render.filepath = str(out / f"{cell_name(age, tone)}.png")
        bpy.ops.render.render(write_still=True)
        print(f"[gallery] {cell_name(age, tone)}", flush=True)


def sheet(a):
    from PIL import Image, ImageDraw, ImageFont

    def font(sz):
        for f in (r"C:\Windows\Fonts\meiryo.ttc", r"C:\Windows\Fonts\msgothic.ttc"):
            try:
                return ImageFont.truetype(f, sz)
            except OSError:
                pass
        return ImageFont.load_default()

    out = Path(a.out).resolve()
    ages = [float(x) for x in a.ages.split(",")]
    tones = [float(x) for x in a.tones.split(",")]
    first = Image.open(out / f"{cell_name(ages[0], tones[0])}.png")
    w, h = first.size
    scale = min(1.0, 360.0 / w)
    w, h = int(w * scale), int(h * scale)
    left, top = 110, 60
    img = Image.new("RGB", (left + w * len(tones), top + h * len(ages)), (20, 20, 20))
    d = ImageDraw.Draw(img)
    f1, f2 = font(22), font(18)
    tone_names = {0.0: "とても色白", 0.25: "色白〜中間", 0.5: "褐色", 0.75: "濃い褐色", 1.0: "とても濃い"}
    for j, t in enumerate(tones):
        d.text((left + j * w + 10, 8), f"肌の色 {t:g}", font=f1, fill=(235, 235, 235))
        d.text((left + j * w + 10, 34), tone_names.get(t, ""), font=f2, fill=(170, 170, 170))
    for i, age in enumerate(ages):
        d.text((10, top + i * h + h // 2 - 14), f"{age:g} 歳", font=f1, fill=(235, 235, 235))
        for j, t in enumerate(tones):
            im = Image.open(out / f"{cell_name(age, t)}.png").convert("RGB").resize((w, h), Image.LANCZOS)
            img.paste(im, (left + j * w, top + i * h))
    img.save(out / "gallery.jpg", quality=90)
    print(out / "gallery.jpg")


def main():
    try:
        import bpy  # noqa: F401
        inside = True
    except ModuleNotFoundError:
        inside = False
    if inside:
        render_in_blender(parse(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
        return
    argv = sys.argv[1:]
    a = parse(argv)
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "-P", str(Path(__file__).resolve()), "--"] + argv,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    Path(a.out).mkdir(parents=True, exist_ok=True)
    (Path(a.out) / "render_log.txt").write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
    missing = [cell_name(x, y) for x, y in cells(a) if not (Path(a.out) / f"{cell_name(x, y)}.png").exists()]
    if missing:
        print("描けなかった升目:", missing)
        sys.exit(1)
    sheet(a)


if __name__ == "__main__":
    main()
