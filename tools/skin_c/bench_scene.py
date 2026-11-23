"""確かめ用の頭の場面(tmp/skin_c/bench/<名前>/scene.blend)を描くための設定。Blender の中で使う。

場面には、確かめ用の光と、頭の点(目の中間と頭頂)が焼き込んである(tools/skin_c/bench_build.py が作る)。
描く台本(bench_render.py、gallery.py、demo.py)は、肌を付けてカメラを置き、描画の設定をするだけでよい。
頭を作る道具 Real_G(face_c、tools/real_portrait/build_scene.py。元は TOOL_C にあった)は要らない。

光と頭の点は、Real_G の build_scene.py の setup_lighting、eye_catchlight、head_points で作る。値は BENCH_LIGHTS を
build_scene の LIGHTS に重ねたもの。ここの setup_render は、build_scene の setup_render と同じ描画の設定をする
(ただし、色の変換(view transform)には触らない。場面に保存された値を使う)。
"""
import json

import bpy

PROP = "skc_bench"          # 場面の独自の欄(JSON): {"eye", "crown", "exposure", "lights"}
LIGHTS_VERSION = "bench_v1"

# 確かめ用の光(Real_G の build_scene.py の LIGHTS に重ねる)。キーを小さめにして照りと凹凸を見やすく、縁の光は白に
BENCH_LIGHTS = {"key_size": 0.5, "key_w": 55.0, "fill_w": 12.0, "rim_l_w": 10.0, "rim_r_w": 14.0,
                "rim_color": (1.0, 0.95, 0.9), "top_w": 2.0, "world": 0.15, "exposure": -0.6}


def info(scene=None):
    """場面に焼き込んだ値(辞書)。無ければ、作り方を書いた例外を出す。"""
    scene = scene or bpy.context.scene
    raw = scene.get(PROP)
    if raw is None:
        raise RuntimeError(f"この場面には確かめ用の光と頭の点がありません({bpy.data.filepath})。"
                           "python tools/skin_c/bench_build.py --bake-only で焼き込んでください")
    return json.loads(raw)


def points(scene=None):
    """(頭頂, 目の中間) の位置(ワールド、m。倍精度の数の組。Vector にすると単精度に丸まる)。"""
    d = info(scene)
    return tuple(float(x) for x in d["crown"]), tuple(float(x) for x in d["eye"])


def exposure(scene=None):
    """場面の露出の基準(段)。描く台本は、これに足し引きする。"""
    return float(info(scene)["exposure"])


def hide_hair():
    """髪の毛を描かない(額を隠すので。地肌の覆いだけ残す)。"""
    for o in bpy.data.objects:
        if o.type == "CURVES" and o.name.startswith("FaceCHair"):
            o.hide_render = True


def hide_scalp(viewport=False):
    """頭の地肌の覆い(FaceCScalp。髪の下に敷く暗い帽子のような面)を隠し、はげ頭にする。見本の絵用。
    確かめの絵(bench_render.py)では隠さない(前の版の絵と比べられなくなる)。"""
    for o in bpy.data.objects:
        if o.name.startswith("FaceCScalp"):
            o.hide_render = True
            if viewport:
                o.hide_viewport = True


def use_gpu():
    """OptiX、無ければ CUDA を使う。どちらも無ければ None(CPU で描く)。"""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            return kind
    return None


def setup_render(scene, samples, res, prefilter="ACCURATE"):
    """Cycles の描画の設定(枚数、ノイズ除去、跳ね返りの回数、GPU、絵の大きさ)。prefilter は ACCURATE、FAST、NONE。"""
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 12
    scene.cycles.transmission_bounces = 8
    scene.cycles.denoising_prefilter = prefilter
    ng = bpy.data.node_groups.get("RealDenoiseMix")       # 合成のノイズ除去(build_scene の MIX)は使わない
    if ng is not None and scene.compositing_node_group == ng:
        scene.compositing_node_group = None
    scene.cycles.device = "GPU" if use_gpu() else "CPU"
    scene.render.resolution_x, scene.render.resolution_y = 1200, 1800
    scene.render.resolution_percentage = res
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False


def bake(blend, tool_c):
    """場面に、確かめ用の光と頭の点を焼き込んで保存する。Real_G の build_scene.py を使う(tool_c はその根のフォルダ)。"""
    import sys
    from pathlib import Path
    tool_c = Path(tool_c)
    for p in (tool_c / "blender" / "addons", tool_c / "tools", tool_c / "tools" / "real_portrait"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    bpy.ops.wm.open_mainfile(filepath=str(Path(blend).resolve()))
    import build_scene as bs
    scene = bpy.context.scene
    body = bpy.data.objects["FaceCHuman"]
    crown, eye = bs.head_points(body)
    L = {**bs.LIGHTS, **BENCH_LIGHTS}
    bs.setup_lighting(scene, body, L=L)
    bs.eye_catchlight(body, L=L)
    scene.view_settings.exposure = L["exposure"]
    scene[PROP] = json.dumps({"eye": [float(x) for x in eye], "crown": [float(x) for x in crown],
                              "exposure": float(L["exposure"]), "lights": LIGHTS_VERSION})
    bpy.ops.wm.save_mainfile()
    return [o.name for o in bpy.data.objects if o.type == "LIGHT"]
