"""うぶ毛(顔の細く短い毛)を、毛のカーブの物体として生やす。

肌の材質だけでは、寄りの絵で面がきれいすぎ、輪郭が硬く見える(確かめ役が毎回「うぶ毛がない」と書いた)。
実際の顔には、太さ 0.02 mm、長さ 1 mm ほどの色の薄い毛が 1 cm2 に数十本あり、斜めの光と輪郭で見える。

作り:
  - 毛は、体のメッシュの元の形(細分化の前、形のキーと骨の前)の面の上に作る。毛根ごとに面の UV を持たせ
    (カーブの属性 surface_uv_coordinate)、Deform Curves on Surface のノードで、今の体の面へ運ぶ。
    形のキー・骨・細分化のどれで体が動いても、毛は面に付いていく(face_c の眉とまつ毛と同じ仕組み)。
  - 生える場所と密度は、頂点の属性 skc_fuzz(zones.py が hm08 の素体に書く。0〜1)で決める。属性が無ければ生やさない。
    ほかの体では、同じ名前の頂点の属性(FLOAT、POINT)を書けば生える。
  - 本数・長さ・太さ・色は、年齢・性別・肌の色から決める(params.fuzz_spec)。
  - 体に rest_position(元の形の位置)の属性を書く。face_c の眉とまつ毛が書くものと同じ中身。
  - 毛は Cycles(「レンダー」表示と仕上げの絵)にだけ出す。普段の表示(ソリッド表示と EEVEE)は、毛を 1 画素の幅の
    線で描く。実際の毛は 1 画素の 1/10 より細いので、見せると顔が毛で覆われる。ソリッド表示では顔じゅうが灰色の
    毛になり、EEVEE では 22 歳の女性の顎に「ひげの影」が出て、体全体を映す引いた絵では顔だけが暗くなった
    (濃さ 0.10 のとき。0.03 まで薄めても、顎の線に汚れが残った)。
"""
import bpy
import numpy as np

from . import params

NAME = "SkinCFuzz "                 # 物体と材質の名前の頭(後ろに体の名前)
DENSITY_ATTR = "skc_fuzz"
UV_ATTR = "surface_uv_coordinate"
REST = "rest_position"
DEFORM_GROUP = "SkinCFuzzDeform"
POINTS = 7                          # 毛 1 本の点の数
EEVEE_OPACITY = 0.0                 # EEVEE(普段の表示)での毛の濃さ。0 で見せない(上の説明)


def spec(master, vals):
    """上の段のつまみ master と下の段の値 vals から、うぶ毛の作り(本数・長さ・太さ・色)を決める(params.fuzz_spec)。"""
    return params.fuzz_spec(master, vals)


def _rest_co(me):
    """元の形(形のキーがあれば基準のキー)の頂点の位置 (n, 3)。"""
    n = len(me.vertices)
    co = np.zeros(n * 3, np.float32)
    kb = me.shape_keys.reference_key if me.shape_keys else None
    (kb.data if kb is not None else me.vertices).foreach_get("co", co)
    return co.reshape(n, 3)


def find(obj):
    """obj に付いているうぶ毛の物体(無ければ None)。"""
    ob = bpy.data.objects.get(NAME + obj.name)
    if ob is not None and ob.type == "CURVES" and ob.parent == obj:
        return ob
    return None


def remove(obj):
    ob = find(obj)
    if ob is None:
        return False
    data = ob.data
    mats = [m for m in data.materials if m is not None]
    bpy.data.objects.remove(ob, do_unlink=True)
    if data.users == 0:
        bpy.data.hair_curves.remove(data)
    for m in mats:
        if m.users == 0:
            bpy.data.materials.remove(m)
    return True


def _deform_group():
    """Deform Curves on Surface だけを入れたジオメトリノードのグループ。"""
    ng = bpy.data.node_groups.get(DEFORM_GROUP)
    if ng is not None:
        return ng
    ng = bpy.data.node_groups.new(DEFORM_GROUP, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gin = ng.nodes.new("NodeGroupInput")
    gout = ng.nodes.new("NodeGroupOutput")
    df = ng.nodes.new("GeometryNodeDeformCurvesOnSurface")
    gin.location, df.location, gout.location = (-220, 0), (0, 0), (220, 0)
    ng.links.new(gin.outputs[0], df.inputs[0])
    ng.links.new(df.outputs[0], gout.inputs[0])
    return ng


def fiber_color(melanin, redness=0.6, radial_roughness=0.75):
    """毛のメラニンの量から、毛 1 本の見かけの色(線形の RGB)。Principled Hair BSDF の式(吸収 → 色)の逆を使い、
    1 本の細い毛は束より明るく見えるので平方根をとる。EEVEE の画面の毛の色に使う。"""
    q = -np.log(max(1.0 - float(melanin), 1e-4))
    eu, ph = q * (1.0 - redness), q * redness
    sigma = eu * np.array([0.419, 0.697, 1.37]) + ph * np.array([0.187, 0.4, 1.05])
    b = radial_roughness
    k = 5.969 - 0.215 * b + 2.532 * b ** 2 - 10.73 * b ** 3 + 5.574 * b ** 4 + 0.245 * b ** 5
    return tuple(float(c) for c in np.sqrt(np.exp(-k * np.sqrt(sigma))))


def _material(name, melanin):
    """毛の材質。Cycles は Principled Hair BSDF。EEVEE(普段の表示と Material Preview)は別の出口にする。
    うぶ毛は 1 画素よりずっと細いが、EEVEE は毛を 1 画素の幅の線で描くので、そのままでは太く黒い毛に見えた。
    EEVEE の出口では透明を混ぜる(濃さ EEVEE_OPACITY。0 なら見えない)。ソリッド表示でも見えないように、
    画面の表示の色(Viewport Display)を透明にする。"""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*fiber_color(melanin), 0.0)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    hb = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    hb.parametrization = "MELANIN"
    hb.inputs["Melanin"].default_value = melanin
    hb.inputs["Melanin Redness"].default_value = 0.6
    # 毛の表面の白い照りを少し弱く、広くする(粗さを上げ、屈折率を下げる)。陰の中の毛が、後ろからの光で白く浮いて
    # 引っかき傷・糸くずに見えた(確かめ役 r2_6〜r2_10)
    hb.inputs["Roughness"].default_value = 0.7
    hb.inputs["Radial Roughness"].default_value = 0.8
    hb.inputs["IOR"].default_value = 1.45
    hb.inputs["Random Color"].default_value = 0.2
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.name = "Cycles"
    out.target = "CYCLES"
    out.location = (300, 0)
    nt.links.new(hb.outputs[0], out.inputs["Surface"])
    df = nt.nodes.new("ShaderNodeBsdfDiffuse")
    df.inputs["Color"].default_value = (*fiber_color(melanin), 1.0)
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    mx.inputs[0].default_value = EEVEE_OPACITY
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(df.outputs[0], mx.inputs[2])
    oe = nt.nodes.new("ShaderNodeOutputMaterial")
    oe.name = "EEVEE"
    oe.target = "EEVEE"
    oe.is_active_output = False
    df.location, tr.location, mx.location, oe.location = (-200, -320), (-200, -220), (60, -260), (300, -260)
    nt.links.new(mx.outputs[0], oe.inputs["Surface"])
    return mat


def _ensure_rest_position(me):
    """体のメッシュに rest_position(元の形の位置)を書く。ノードが、元の形の上の毛の向きを求めるのに使う。"""
    co = _rest_co(me).reshape(-1)
    a = me.attributes.get(REST)
    if a is not None and (a.domain != "POINT" or a.data_type != "FLOAT_VECTOR"):
        me.attributes.remove(a)
        a = None
    if a is None:
        a = me.attributes.new(REST, "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", co)


def _step(v):
    v = np.clip(v, 0.0, 1.0)
    return v * v * (3.0 - 2.0 * v)


def flow(P, x0, half_width, z0, z1):
    """毛の流れの向き(毛根の位置 P ごとのベクトル。元の形の座標: +x が体の左、−y が前、+z が上)。

    x0 は顔の真ん中、half_width は顔の幅の半分、z0〜z1 は毛の生える高さの範囲。
    真ん中(鼻筋、口の上下、顎)は真下へ、左右へ離れるほど外へ開く(真ん中から扇の形)。頬は下〜外へ、顔の横は
    下〜後ろ(耳の側)へ、額は外へ。"""
    dx = (P[:, 0] - x0) / max(half_width, 1e-6)
    ax = np.abs(dx)
    top = _step(((P[:, 2] - z0) / max(z1 - z0, 1e-6) - 0.72) / 0.15)          # 額で 1
    out = np.zeros((len(P), 3))
    out[:, 0] = np.tanh(dx / 0.15) * (0.2 + 0.55 * _step(ax / 0.6)) * (1.0 + 0.6 * top)
    out[:, 1] = 0.12 + 0.55 * _step((ax - 0.6) / 0.3)
    out[:, 2] = -(0.85 - 0.5 * top)
    return out


def strands(co, tri, dens, sp, rng=None):
    """元の形の頂点の位置 co、三角形の頂点の番号 tri (m, 3)、頂点ごとの密度 dens から、毛を作る(bpy を使わない)。

    返り値: (点 (本数, POINTS, 3)、半径 (本数, POINTS)、毛根のある三角形の番号、毛根の重心座標 (本数, 3))。
    毛根は、面積 x 密度に比例して散らす。向きは流れ(flow)に沿わせ、ゆるいうねり(25 mm と 9 mm)と 1 本ごとのずれ
    (12 度)を足す。面から 22 度ほど起こして、先を面へ寝かせ、横へゆるく曲げる。1 本ごとに 28 度ばらつかせた短い
    まっすぐな毛は「向きがそろわず、短い線分をばらまいたよう。糸くず・ひっかき傷」と言われた(確かめ役 r2_6〜r2_10)。
    本数を変えずに細く短くすると見えなくなり、「何も載っていない面」「まばら」と言われた(r2_7、r2_10)ので、細くする
    ぶん、長く多くする(params.fuzz_spec)。"""
    rng = np.random.default_rng(sp["seed"]) if rng is None else rng
    p0, p1, p2 = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    area = 0.5 * np.linalg.norm(fn, axis=1)
    wt = area * dens[tri].mean(1)
    total = float(wt.sum())
    n = int(round(sp["density"] * total * 1e4))
    if n <= 0 or total <= 0.0:
        return np.zeros((0, POINTS, 3), np.float32), np.zeros((0, POINTS), np.float32), np.zeros(0, np.int64), np.zeros((0, 3))
    vn = np.zeros_like(co)                                  # 頂点の法線(面積の重みつき)
    for k in range(3):
        np.add.at(vn, tri[:, k], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    pick = rng.choice(len(tri), size=n, p=wt / total)
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1.0
    u[flip], v[flip] = 1.0 - u[flip], 1.0 - v[flip]
    bary = np.stack([1.0 - u - v, u, v], 1)
    t = tri[pick]
    P = (co[t] * bary[:, :, None]).sum(1)
    N = (vn[t] * bary[:, :, None]).sum(1)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    on = co[dens > 0.0]
    x0 = float(np.median(on[:, 0]))
    f = flow(P, x0, float(np.abs(on[:, 0] - x0).max()), float(on[:, 2].min()), float(on[:, 2].max()))
    T = f - (f * N).sum(1, keepdims=True) * N
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
    B = np.cross(N, T)
    # 向きのうねり(となりの毛とはそろい、顔の上でゆるく変わる)と、1 本ごとのずれ
    ph = rng.random(2) * 6.283
    ang = (0.20 * np.sin(P @ np.array([190.0, 60.0, 150.0]) + ph[0])
           + 0.14 * np.sin(P @ np.array([-400.0, 130.0, 560.0]) + ph[1]) + rng.normal(0.0, np.radians(12.0), n))
    T = T * np.cos(ang)[:, None] + B * np.sin(ang)[:, None]
    B = np.cross(N, T)
    elev = np.radians(np.clip(rng.normal(22.0, 8.0, n), 8.0, 45.0))
    length = np.clip(rng.lognormal(np.log(sp["length"]), 0.38, n), 0.3 * sp["length"], 2.6 * sp["length"])
    length = length * (0.75 + 0.5 * dens[t].mean(1) / max(float(dens.max()), 1e-6))     # 密な所(頬・顎)は長め
    curl = rng.normal(0.0, 0.3, n)
    s = np.linspace(0.0, 1.0, POINTS)[None, :, None]
    pts = (P[:, None, :] - N[:, None, :] * 2e-5
           + length[:, None, None] * (T[:, None, :] * (s * np.cos(elev)[:, None, None])
                                      + N[:, None, :] * (np.sin(elev)[:, None, None] * (s - 0.5 * s * s))
                                      + B[:, None, :] * (curl[:, None, None] * s * s)))
    thick = np.clip(rng.normal(1.0, 0.22, n), 0.55, 1.6)
    rad = thick[:, None] * np.linspace(sp["radius"], 0.3 * sp["radius"], POINTS)[None, :]
    return pts.astype(np.float32), rad.astype(np.float32), pick, bary


def build(obj, master, vals):
    """obj にうぶ毛を生やす(前のものは作り直す)。返り値は毛の物体。生える場所の属性か UV が無ければ None。"""
    remove(obj)
    me = obj.data
    da = me.attributes.get(DENSITY_ATTR)
    if da is None or da.domain != "POINT" or da.data_type != "FLOAT" or not me.uv_layers or not me.polygons:
        return None
    nv = len(me.vertices)
    dens = np.zeros(nv, np.float32)
    da.data.foreach_get("value", dens)
    if float(dens.max()) <= 0.0:
        return None
    co = _rest_co(me).astype(np.float64)
    me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    tri = np.zeros(nt * 3, np.int32)
    loops = np.zeros(nt * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tri)
    me.loop_triangles.foreach_get("loops", loops)
    tri, loops = tri.reshape(nt, 3), loops.reshape(nt, 3)
    keep = (dens[tri] > 0.0).all(1)                         # 3 つの頂点すべてに密度がある面だけ
    tri, loops = tri[keep], loops[keep]
    sp = spec(master, vals)
    pts, rad, pick, bary = strands(co, tri, dens.astype(np.float64), sp)
    n = len(pts)
    if n == 0:
        return None
    uvl = me.uv_layers.active or me.uv_layers[0]
    uv = np.zeros(len(me.loops) * 2, np.float32)
    uvl.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    root_uv = (uv[loops[pick]] * bary[:, :, None]).sum(1).astype(np.float32)

    name = NAME + obj.name
    cu = bpy.data.hair_curves.new(name)
    cu.add_curves([POINTS] * n)
    cu.position_data.foreach_set("vector", pts.reshape(-1))
    cu.attributes.new("radius", "FLOAT", "POINT").data.foreach_set("value", rad.reshape(-1))
    cu.attributes.new(UV_ATTR, "FLOAT2", "CURVE").data.foreach_set("vector", root_uv.reshape(-1))
    cu.materials.append(_material(name, sp["melanin"]))
    ob = bpy.data.objects.new(name, cu)
    for c in (obj.users_collection or [bpy.context.scene.collection]):
        c.objects.link(ob)
    ob.parent = obj
    ob.color = (1.0, 1.0, 1.0, 0.0)                         # ソリッド表示(物体の色)でも見せない
    ob.hide_select = True                                   # 3D ビューで、うっかり選んで動かさない
    _ensure_rest_position(me)
    cu.surface = obj
    cu.surface_uv_map = uvl.name
    mod = ob.modifiers.new(DEFORM_GROUP, "NODES")
    mod.node_group = _deform_group()
    ob["skin_c_fuzz"] = n
    return ob


def update(obj, master, vals):
    """肌のつまみが変わったとき、毛の色だけを合わせる(本数と長さは、肌を付け直すと変わる)。"""
    ob = find(obj)
    if ob is None:
        return None
    _material(NAME + obj.name, spec(master, vals)["melanin"])
    return ob
