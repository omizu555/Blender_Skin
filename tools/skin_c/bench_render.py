"""試験用の頭の場面(build_scene.py が保存した scene.blend)を開き、SkinC の肌を付けて決まった構図を描く。

  blender -b --factory-startup -P tools/skin_c/bench_render.py -- --blend <scene.blend> --out <dir> --name s1
      [--master '{"age":31,"tone":0.12}']   上の段のつまみ(params.MASTER)
      [--overrides '{"Pores":1.5}']         節点グループの入力を直に決める
      [--views face,cheek]                  構図(VIEWS)
      [--samples 128] [--res 100]
      [--keep]                              肌を差し替えず、場面の元の材質のまま描く(比べ用)
      [--save <blend>]                      描いた後の場面を保存する

出力: <dir>/<name>_<view>.png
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
for _p in (ROOT / "blender" / "addons", ROOT / "tools", ROOT / "tools" / "real_portrait"):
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
}


# 確かめ用の光(build_scene の LIGHTS に重ねる)。キーを小さめにして照りと凹凸を見やすく、縁の光は白に
BENCH_LIGHTS = {"key_size": 0.5, "key_w": 55.0, "fill_w": 12.0, "rim_l_w": 10.0, "rim_r_w": 14.0,
                "rim_color": (1.0, 0.95, 0.9), "top_w": 2.0, "world": 0.15, "exposure": -0.6}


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
    ap.add_argument("--keep-lights", action="store_true", help="場面の光をそのまま使う")
    ap.add_argument("--lights", default="{}", help="BENCH_LIGHTS に重ねる値(JSON)")
    ap.add_argument("--ev", type=float, default=0.0, help="露出の足し引き(段)")
    ap.add_argument("--no-denoise", action="store_true", help="ノイズ除去を切る(細部の確かめ用)")
    ap.add_argument("--prefilter", default="ACCURATE", help="ノイズ除去の補助の絵の前処理(ACCURATE、FAST、NONE)")
    ap.add_argument("--py", default="", help="肌を付けた後に実行する python(名前 bs、body、scene、bpy、api が使える)")
    a = ap.parse_args(argv)
    t0 = time.time()
    bpy.ops.wm.open_mainfile(filepath=str(Path(a.blend).resolve()))
    import build_scene as bs
    from skin_c import api
    scene = bpy.context.scene
    body = bpy.data.objects["FaceCHuman"]
    for o in bpy.data.objects:                         # 髪の毛は描かない(額を隠す。地肌の覆いだけ残す)
        if o.type == "CURVES" and o.name.startswith("FaceCHair"):
            o.hide_render = True
    if not a.keep_lights:
        L = {**bs.LIGHTS, **BENCH_LIGHTS, **json.loads(a.lights)}
        bs.setup_lighting(scene, body, L=L)
        bs.eye_catchlight(body, L=L)
        scene.view_settings.exposure = L["exposure"] + a.ev
    if not a.keep:
        master = json.loads(a.master)
        mat = api.apply(body, overrides=json.loads(a.overrides), **master)
        st = api.get_state(mat)
        log(f"肌: {mat.name} master={ {k: v for k, v in st['master'].items() if k in master} }")
        log(f"入力: { {k: round(v, 3) for k, v in st['applied'].items() if k not in ('Scale',)} }")
    if a.py:
        code = Path(a.py).read_text(encoding="utf-8")
        exec(compile(code, a.py, "exec"), {"bs": bs, "body": body, "scene": scene, "bpy": bpy, "api": api,
                                           "__name__": "bench"})
    vs = scene.view_settings
    saved = {k: getattr(vs, k) for k in ("view_transform", "look", "exposure", "gamma")}
    bs.setup_render(scene, a.samples, a.res, a.prefilter)
    for k, v in saved.items():
        setattr(vs, k, v)
    if a.no_denoise:
        scene.cycles.use_denoising = False
    _crown, eye = bs.head_points(body)
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    key = bpy.data.objects.get("RealKey")
    key_home = (key.location.copy(), key.rotation_euler.copy()) if key is not None else None
    for name in [v for v in a.views.split(",") if v]:
        place_camera(scene, eye, VIEWS[name])
        if key is not None:
            key.location, key.rotation_euler = key_home[0].copy(), key_home[1].copy()
            if VIEWS[name].get("key_flip") and not a.keep_lights:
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
