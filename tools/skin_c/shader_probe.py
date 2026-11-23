"""つまみの値によって、EEVEE がシェーダーを組み立て直さないかを確かめる。40 秒ほど。

  python tools/skin_c/shader_probe.py [--verbose]

Blender は、定数だけの計算(つながっていない入力と、そこから計算した値)を先に済ませ、その結果によって節点を省く
(割合がちょうど 0 か 1 の Mix、照りの色がちょうど白の Principled BSDF など)。省かれ方が変わるとシェーダーが別物になり、
EEVEE は組み立て直す(1 回 約 10 秒。その間、3D ビューの肌は白く表示される)。肌の節点グループは、どの値でも同じ
シェーダーになるように組んである。節点を足したり組み替えたりしたら、この台本で確かめる。

測り方: 1 つの Blender の中で、球に肌を付けて EEVEE で小さく描き、値を変えては描き直して、描画の時間を見る。
シェーダーが同じなら使い回されて約 1 秒、別物なら組み立てが入って約 10 秒かかる。
グラフィックスのドライバーは、一度組み立てたシェーダーをディスクに覚える。前に測ったときのシェーダーが使い回されない
ように、毎回、材質に何もしない節点を足して(数は起動のたびに変える)、今までに無いシェーダーから始める。
最後に、節点を 1 つ足して「別物なら本当に時間がかかる」ことも確かめる(かからなければ、測定をやり直す)。
最後の行に、組み立て直しの起きた状態の数を出す。0 でなければ、終了コード 1 で終わる。

この台本は 2 役を持つ。PATH の python で動かすと Blender を呼ぶ。Blender の中(-P)では、測って結果を JSON で出す。
"""
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"

# 確かめる状態: 名前、上の段のつまみ(基準からの違い)、節点グループの入力(じかに入れる値)
STATES = [
    ("基準をもう一度", {}, {}),
    ("子ども(8 歳)", {"age": 8}, {}),
    ("10 代(15 歳)", {"age": 15}, {}),
    ("高齢(85 歳、とても色白)", {"age": 85, "tone": 0.0}, {}),
    ("褐色(肌の色 0.6)", {"tone": 0.6}, {}),
    ("とても濃い肌(1.0)、男性、70 歳", {"tone": 1.0, "sex": 1.0, "age": 70}, {}),
    ("つまみを全部 0", {k: 0.0 for k in ("blood", "oil", "freckles", "moles", "sun", "blemish", "smooth")}, {}),
    ("つまみを全部 1", {k: 1.0 for k in ("blood", "warmth", "oil", "freckles", "moles", "sun", "blemish", "smooth")}, {}),
    ("凹凸の入力を全部 0", {}, {k: 0.0 for k in ("Pores", "Micro Relief", "Fine Wrinkles", "Wrinkles", "Lip Lines",
                                              "Bump Strength", "Diffuse Detail", "Rough Variation")}),
    ("照りの入力を 0 と 1", {}, {"Oil": 0.0, "Specular": 0.0, "Fuzz": 0.0, "Edge Specular": 1.0, "Backface Dark": 0.0,
                             "Oil Roughness": 0.0, "Roughness": 1.0}),
    ("色の入力を 0 と 1", {}, {"Flush Break": 0.0, "Flush": 0.0, "Mottle": 0.0, "Saturation": 1.0, "Albedo Mix": 1.0,
                           "Lip Color": 0.0, "Lip Melanin": 1.2, "SSS Anisotropy": 0.0}),
    ("しみの入力を 0 と 1", {}, {"Freckles": 0.0, "Age Spots": 1.0, "Moles": 0.0, "Redness Spots": 1.0, "Capillaries": 1.0,
                            "Beard": 1.0, "Beard Gray": 1.0, "Veins": 0.0}),
]


def measure_in_blender(extra):
    """Blender の中: 球に肌を付け、余分な節点を extra 個足し、状態を順に入れて EEVEE で描く。時間を JSON で出す。"""
    import bpy
    sys.path.insert(0, str(ROOT / "blender" / "addons"))
    from skin_c import api, params
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.1, segments=32, ring_count=16)
    ob = bpy.context.object
    mat = api.apply(ob, hair=False)
    nt = mat.node_tree
    out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial" and n.is_active_output)

    def pad(n):
        """何もしない節点を n 個、出口の手前に足す(シェーダーを別物にする)。"""
        src = out.inputs["Surface"].links[0].from_socket
        for _ in range(n):
            mx = nt.nodes.new("ShaderNodeMixShader")
            df = nt.nodes.new("ShaderNodeBsdfDiffuse")
            mx.inputs[0].default_value = 0.0
            nt.links.new(src, mx.inputs[1])
            nt.links.new(df.outputs[0], mx.inputs[2])
            src = mx.outputs[0]
        nt.links.new(src, out.inputs["Surface"])

    pad(extra)
    sc = bpy.context.scene
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.location = (0.0, -1.0, 0.0)
    cam.rotation_euler = (1.5707963, 0.0, 0.0)
    sc.collection.objects.link(bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")))
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 4
    sc.render.resolution_x = sc.render.resolution_y = 64
    sc.render.resolution_percentage = 100

    def render():
        t = time.perf_counter()
        bpy.ops.render.render(write_still=False)
        return round(time.perf_counter() - t, 2)

    res = {"first": render(), "states": []}
    for name, master, inputs in STATES:
        api.update(ob, reset=True, **{**params.MASTER, **master})
        if inputs:
            api.set_inputs(ob, inputs)
        res["states"].append([name, render()])
    pad(1)
    res["check"] = render()
    print("[probe-json] " + json.dumps(res, ensure_ascii=False), flush=True)


def main():
    if "--" in sys.argv:
        measure_in_blender(int(sys.argv[sys.argv.index("--") + 1]))
        return
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    verbose = "--verbose" in sys.argv
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    rng = random.Random()
    for attempt in range(3):
        # 余分な節点の数(起動のたびに変える)。前に測ったときと同じ数だと、ドライバーが覚えているシェーダーが使い回され、
        # 最初の組み立てが速すぎて判定できない。そのときは数を変えてやり直す
        extra = 3 + rng.randrange(200)
        cmd = [BLENDER, "-b", "--factory-startup", "-P", str(Path(__file__).resolve()), "--", str(extra)]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        lines = [ln for ln in r.stdout.splitlines() if ln.startswith("[probe-json] ")]
        if r.returncode != 0 or not lines:
            print(r.stdout[-1500:], r.stderr[-1500:])
            raise SystemExit("測れませんでした")
        res = json.loads(lines[-1][len("[probe-json] "):])
        first, check = res["first"], res["check"]
        if first >= 3.0 and check >= 0.5 * first:
            break
        print(f"[probe] シェーダーが使い回された(最初の組み立て {first:.1f} 秒)。数を変えてやり直す", flush=True)
    if verbose:
        for name, t in res["states"]:
            print(f"  {name}: {t:.2f} 秒")
    ts = [t for _n, t in res["states"]]
    print(f"[probe] 最初の組み立て {first:.1f} 秒、値を変えた {len(ts)} 状態は {min(ts):.1f}〜{max(ts):.1f} 秒、"
          f"節点を 1 つ足すと {check:.1f} 秒")
    if first < 3.0 or check < 0.5 * first:
        print("[probe] 判定できません(3 回ともシェーダーが使い回されたか、組み立てが速すぎる)")
        raise SystemExit(2)
    redo = [(n, t) for n, t in res["states"] if t > 0.5 * first]
    for n, t in redo:
        print(f"[probe] 組み立て直し: {n}({t:.1f} 秒)")
    print(f"[probe] 組み立て直しの起きた状態 {len(redo)}")
    raise SystemExit(1 if redo else 0)


if __name__ == "__main__":
    main()
