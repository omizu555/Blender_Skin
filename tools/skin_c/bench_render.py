"""確かめ用の頭の場面(tmp/skin_c/bench/<名前>/scene.blend)を開き、SkinC の肌を付けて決まった構図を描く。

  blender -b --factory-startup -P tools/skin_c/bench_render.py -- --blend <scene.blend> --out <dir> --name s1
      [--master '{"age":31,"tone":0.12}']   上の段のつまみ(params.MASTER)
      [--overrides '{"Pores":1.5}']         節点グループの入力を直に決める
      [--views face,cheek]                  構図(VIEWS)
      [--samples 128] [--res 100]
      [--keep]                              肌を差し替えず、場面の元の材質のまま描く(比べ用)
      [--save <blend>]                      描いた後の場面を保存する
      [--ev 0]                              露出の足し引き(段)

出力: <dir>/<name>_<view>.png
光と頭の点は、場面に焼き込んだもの(bench_scene.py)を使う。頬の寄り(cheek)は、キーを顔の反対側へ移して描く。
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "blender" / "addons", ROOT / "tools" / "skin_c"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# 構図: 目の高さの点からのずれ(m。+x は人物の左、+z は上)、縦の画角(m)、焦点距離、カメラの方位(度。正で人物の左側から)
VIEWS = {
    "face": {"off": (0.0, 0.0, -0.035), "h": 0.245, "lens": 85.0, "yaw": 0.0, "res": (1200, 1500)},
    # 頬の寄りは、キーを顔の反対側へ移して描く(光が鼻を越えて頬を斜めに照らし、凹凸が見える。正面からの光では
    # 明るい肌の凹凸がほとんど見えなかった)
    "cheek": {"off": (0.040, 0.0, -0.047), "h": 0.070, "lens": 200.0, "yaw": 32.0, "res": (1400, 1000), "key_flip": True},
    "q34": {"off": (0.0, 0.0, -0.03), "h": 0.30, "lens": 85.0, "yaw": 42.0, "res": (1200, 1500)},
    # 光の当たらない側の頬の寄り(キーが斜めから当たり、凹凸が見える)
    "rake": {"off": (-0.040, 0.0, -0.047), "h": 0.070, "lens": 200.0, "yaw": -32.0, "res": (1400, 1000)},
    "brow": {"off": (0.0, 0.0, 0.035), "h": 0.070, "lens": 200.0, "yaw": 0.0, "res": (1400, 1000)},
    # 頭の全体(頭頂から首まで)。はげ頭の見本の絵用
    "portrait": {"off": (0.0, 0.0, 0.012), "h": 0.33, "lens": 85.0, "yaw": 0.0, "res": (1200, 1500)},
}


def log(msg):
    print(f"[bench] {time.strftime('%H:%M:%S')} {msg}", flush=True)


def place_camera(scene, eye, v):
    cam = scene.camera
    if cam is None:
        cam = bpy.data.objects.new("BenchCam", bpy.data.cameras.new("BenchCam"))
        scene.collection.objects.link(cam)
        scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = v["res"]
    cd = cam.data
    cd.type = "PERSP"
    cd.shift_x = cd.shift_y = 0.0
    cd.lens = v["lens"]
    cd.sensor_fit = "VERTICAL"
    cd.sensor_height = 36.0
    cd.clip_start, cd.clip_end = 0.01, 20.0
    cd.dof.use_dof = False
    center = Vector(eye) + Vector(v["off"])
    dist = v["lens"] * v["h"] / 36.0
    yaw = math.radians(v["yaw"])
    cam.location = center + Vector((math.sin(yaw) * dist, -math.cos(yaw) * dist, 0.0))
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    return cam


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="s")
    ap.add_argument("--master", default="{}")
    ap.add_argument("--overrides", default="{}")
    ap.add_argument("--views", default="face,cheek")
    ap.add_argument("--samples", type=int, default=128)
    ap.add_argument("--res", type=int, default=100)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--save", default="")
    ap.add_argument("--ev", type=float, default=0.0, help="露出の足し引き(段)")
    ap.add_argument("--no-denoise", action="store_true", help="ノイズ除去を切る(細部の確かめ用)")
    ap.add_argument("--prefilter", default="ACCURATE", help="ノイズ除去の補助の絵の前処理(ACCURATE、FAST、NONE)")
    ap.add_argument("--py", default="", help="肌を付けた後に実行する python(名前 bsc、body、scene、bpy、api が使える)")
    a = ap.parse_args(argv)
    t0 = time.time()
    bpy.ops.wm.open_mainfile(filepath=str(Path(a.blend).resolve()))
    import bench_scene as bsc
    from skin_c import api
    scene = bpy.context.scene
    body = bpy.data.objects["FaceCHuman"]
    _crown, eye = bsc.points(scene)
    bsc.hide_hair()
    scene.view_settings.exposure = bsc.exposure(scene) + a.ev
    if not a.keep:
        master = json.loads(a.master)
        mat = api.apply(body, overrides=json.loads(a.overrides), **master)
        st = api.get_state(mat)
        log(f"肌: {mat.name} master={ {k: v for k, v in st['master'].items() if k in master} }")
        log(f"入力: { {k: round(v, 3) for k, v in st['applied'].items() if k not in ('Scale',)} }")
    if a.py:
        code = Path(a.py).read_text(encoding="utf-8")
        exec(compile(code, a.py, "exec"), {"bsc": bsc, "body": body, "scene": scene, "bpy": bpy, "api": api,
                                           "__name__": "bench"})
    bsc.setup_render(scene, a.samples, a.res, a.prefilter)
    if a.no_denoise:
        scene.cycles.use_denoising = False
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    key = bpy.data.objects.get("RealKey")
    key_home = (key.location.copy(), key.rotation_euler.copy()) if key is not None else None
    for name in [v for v in a.views.split(",") if v]:
        place_camera(scene, eye, VIEWS[name])
        if key is not None:
            key.location, key.rotation_euler = key_home[0].copy(), key_home[1].copy()
            if VIEWS[name].get("key_flip"):
                key.location.x = 2.0 * eye[0] - key.location.x
                key.rotation_euler = (Vector(eye) - key.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.resolution_percentage = a.res
        scene.render.filepath = str(out / f"{a.name}_{name}.png")
        bpy.ops.render.render(write_still=True)
        log(f"描画: {a.name}_{name}.png({time.time() - t0:.0f} 秒)")
    if a.save:
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(a.save).resolve()))
        log(f"保存: {a.save}")


if __name__ == "__main__":
    main()
