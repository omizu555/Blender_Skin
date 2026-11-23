"""Skin C を試すための場面を作る(Blender で開いて、画面のつまみを動かして試す)。1 人 30 秒ほど。

  python tools/skin_c/demo.py [--only s1,s4] [--out output/skin_c] [--bench tmp/skin_c/bench] [--shading MATERIAL]

確かめ用の頭(<bench>/<名前>/scene.blend。無ければ先に python tools/skin_c/bench_build.py で作る)に、その人物の
つまみで肌を付け、確かめの絵と同じ光とカメラにして、<out>/skin_c_demo_<名前>.blend に保存する。
開くと、3D ビューがカメラからの「マテリアルプレビュー」(EEVEE。場面の光で照らす)になっていて、体が選ばれている。
N キーの「Skin C」の欄のつまみは、付けた肌の値になっている。
仕上げの見え方(Cycles)は、開いてから 3D ビューの表示を「レンダー」に切り替えて見る。Blender は、ファイルを開く
ときに「レンダー」表示を「ソリッド」へ戻すので、「レンダー」表示のままでは保存できない。

この台本は 2 役を持つ。
  - PATH の python で動かすと、人物ごとに Blender を呼ぶ。
  - Blender の中(-P)で動かすと、1 人分の場面を作って保存する。
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"


def parse(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="作る人物(例 s1,s4)。空なら全員")
    ap.add_argument("--out", default=str(ROOT / "output" / "skin_c"))
    ap.add_argument("--bench", default=str(ROOT / "tmp" / "skin_c" / "bench"))
    ap.add_argument("--shading", default="MATERIAL", choices=["MATERIAL", "SOLID"])
    ap.add_argument("--preview-samples", type=int, default=48, help="3D ビューの Cycles の枚数")
    ap.add_argument("--name", default="", help="(Blender の中だけ)作る人物")
    ap.add_argument("--master", default="{}", help="(Blender の中だけ)上の段のつまみ(JSON)")
    return ap.parse_args(argv)


def set_viewport(body, shading):
    """保存する画面の 3D ビューを、カメラからの表示にして、体を選ぶ。返り値は変えた 3D ビューの数。"""
    import bpy
    for o in bpy.data.objects:
        o.select_set(False)
        if o.type == "ARMATURE":                        # 骨の線が顔の前を横切るので、3D ビューでは隠す(動きには効いたまま)
            o.hide_set(True)
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    n = 0
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            for space in area.spaces:
                if space.type != "VIEW_3D":
                    continue
                space.shading.type = shading
                space.shading.use_scene_lights = True             # マテリアルプレビューでも、場面の光と背景で見る
                space.shading.use_scene_world = True
                space.show_region_ui = True                       # N キーの欄を開いておく
                space.overlay.show_extras = False                 # 光やカメラの線が顔の前を横切るので、出さない
                space.overlay.show_relationship_lines = False
                if space.region_3d is not None:
                    space.region_3d.view_perspective = "CAMERA"
                n += 1
    return n


def build_in_blender(a):
    import bpy
    for p in (ROOT / "blender" / "addons", ROOT / "tools", ROOT / "tools" / "real_portrait", ROOT / "tools" / "skin_c"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    bpy.ops.wm.open_mainfile(filepath=str(Path(a.bench).resolve() / a.name / "scene.blend"))
    import bench_render as br
    import build_scene as bs
    from skin_c import api
    scene = bpy.context.scene
    body = bpy.data.objects["FaceCHuman"]
    for o in bpy.data.objects:                         # 確かめの絵と同じく、髪の毛は隠す(額を見せる)
        if o.type == "CURVES" and o.name.startswith("FaceCHair"):
            o.hide_render = True
            o.hide_viewport = True
    L = {**bs.LIGHTS, **br.BENCH_LIGHTS}
    bs.setup_lighting(scene, body, L=L)
    bs.eye_catchlight(body, L=L)
    vs = scene.view_settings
    saved = {k: getattr(vs, k) for k in ("view_transform", "look", "gamma")}
    bs.setup_render(scene, 128, 100, "ACCURATE")
    for k, v in saved.items():
        setattr(vs, k, v)
    vs.exposure = L["exposure"]
    scene.cycles.preview_samples = a.preview_samples
    scene.cycles.use_preview_denoising = True
    mat = api.apply(body, **json.loads(a.master))
    _crown, eye = bs.head_points(body)
    br.place_camera(scene, eye, br.VIEWS["face"])
    n = set_viewport(body, a.shading)
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"skin_c_demo_{a.name}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    print(f"[demo] {path.name}: 肌 {mat.name}、3D ビュー {n} 個を {a.shading} に", flush=True)


def main():
    if "--" in sys.argv:                               # Blender の中
        build_in_blender(parse(sys.argv[sys.argv.index("--") + 1:]))
        return
    a = parse(sys.argv[1:])
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}     # Blender の中の出力も UTF-8 にする
    subjects = json.loads((Path(a.bench) / "subjects.json").read_text(encoding="utf-8"))
    names = [n for n in a.only.split(",") if n] or list(subjects)
    for name in names:
        cmd = [BLENDER, "-b", "--factory-startup", "-P", str(Path(__file__).resolve()), "--",
               "--name", name, "--master", json.dumps(subjects[name]["master"]), "--out", a.out, "--bench", a.bench,
               "--shading", a.shading, "--preview-samples", str(a.preview_samples)]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        lines = [ln for ln in r.stdout.splitlines() if ln.startswith("[demo]")]
        if r.returncode != 0 or not lines:
            print(r.stdout[-2000:], r.stderr[-2000:])
            raise SystemExit(f"{name}: 場面を作れませんでした")
        print(lines[-1] + f"({subjects[name]['label']})", flush=True)


if __name__ == "__main__":
    main()
