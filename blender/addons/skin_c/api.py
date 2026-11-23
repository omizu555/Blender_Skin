"""SkinC を台本から使う入口。

    from skin_c import api
    mat = api.apply(obj, age=45, tone=0.4)              # 年齢と肌の色から肌を付ける
    api.update(obj, age=70)                             # 上の段のつまみを変える
    api.set_inputs(obj, {"Pores": 1.5})                 # 下の段(節点グループの入力)を直に変える
    api.remove(obj)                                     # 元の材質に戻す(うぶ毛も消す)
    api.apply(obj, age=45, hair=False)                  # うぶ毛(細い毛の物体)を生やさない
    api.set_hair(obj, True)                             # 付いている肌の、うぶ毛だけを生やす・消す

拡張機能を登録してあれば、ここで付けた値は画面のつまみ(obj.skin_c)にも映る(ui.sync)。
"""
import json

import bpy

from . import fuzz, nodes, pack, params, zones

MAT_PREFIX = "SkinC "
NODE = "SkinC"
PROP = "skin_c"            # 材質の独自の欄(上の段の値と、個別に直した入力を JSON で持つ)
PREV = "skin_c_prev"       # 物体の独自の欄(元の材質の名前)
WIRE = "skin_c_wire"       # 材質の独自の欄(属性の節点のつなぎ方。params.packs() と違えば、つなぎ直す)


def write_rest(obj):
    """変形の前の位置(形のキーを混ぜた後、モディファイアの前。物体の座標)を頂点の属性 skc_rest に書く。"""
    import numpy as np
    me = obj.data
    n = len(me.vertices)
    co = np.zeros(n * 3, np.float32)
    shown = [(m, m.show_viewport) for m in obj.modifiers]
    try:
        for m, _ in shown:
            m.show_viewport = False
        ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        if len(ev.data.vertices) == n:
            ev.data.vertices.foreach_get("co", co)
        else:
            me.vertices.foreach_get("co", co)
    finally:
        for m, v in shown:
            m.show_viewport = v
    a = me.attributes.get(params.REST_ATTR)
    if a is not None and (a.domain != "POINT" or a.data_type != "FLOAT_VECTOR"):
        me.attributes.remove(a)
        a = None
    if a is None:
        a = me.attributes.new(params.REST_ATTR, "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", co)
    return n


def _unit(obj):
    """物体の座標 1 が何メートルか(場面の単位の倍率と物体の拡大)。"""
    sc = bpy.context.scene
    u = sc.unit_settings.scale_length if sc and sc.unit_settings.system != "NONE" else 1.0
    s = sum(abs(x) for x in obj.scale) / 3.0
    return max(u * s, 1e-6)


def skin_material(obj):
    """物体に付いている SkinC の材質(無ければ None)。"""
    for m in obj.data.materials:
        if m is not None and m.get(PROP) is not None:
            return m
    return None


def group_node(mat):
    return mat.node_tree.nodes.get(NODE)


def _build_material(name):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    gn = nt.nodes.new("ShaderNodeGroup")
    gn.name = gn.label = NODE
    gn.node_tree = nodes.ensure_group()
    gn.width = 260
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (360, 0)
    nt.links.new(gn.outputs["BSDF"], out.inputs["Surface"])
    wire(mat)
    mat.displacement_method = "BUMP"
    return mat


def _attr_node(nt, name, y):
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_type = "GEOMETRY"
    a.attribute_name = name
    a.name = a.label = name
    a.location = (-560, y)
    a.hide = True
    return a


def wire(mat, force=False):
    """材質の中で、頂点の属性の節点を節点グループの入力につなぐ(つなぎ方が今と同じなら何もしない)。

    場所の重みとしわの属性は、3 つずつ詰めたベクトルの属性 skc_pk0 ...(pack.py のモディファイアが作る)を
    Attribute 節点で読み、Separate XYZ で分けてつなぐ。元の形の位置は skc_rest。読む属性は合わせて 6 個で、
    EEVEE の上限(14 個)に収まる。前の版の材質(場所ごとに Attribute 節点が 1 個)は、ここでつなぎ直す。
    人がほかの節点をつないだ入力は、そのままにする。"""
    sig = json.dumps(params.packs())
    nt = mat.node_tree
    gn = group_node(mat)
    if not force and mat.get(WIRE) == sig and nt.nodes.get(params.REST_ATTR) is not None:
        return False
    for n in list(nt.nodes):                                  # 自分で作った節点(名前が skc_ で始まる)を作り直す
        if n.name.startswith("skc_") and n.bl_idname in ("ShaderNodeAttribute", "ShaderNodeSeparateXYZ"):
            nt.nodes.remove(n)
    for k, (name, _sources, inputs) in enumerate(params.packs()):
        a = _attr_node(nt, name, -60 * k)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep.name = sep.label = name + "_xyz"
        sep.location = (-360, -60 * k)
        sep.hide = True
        nt.links.new(a.outputs["Vector"], sep.inputs[0])
        for j, inp in enumerate(inputs):
            s = gn.inputs.get(inp)
            if s is not None and not s.is_linked:
                nt.links.new(sep.outputs[j], s)
    rest = _attr_node(nt, params.REST_ATTR, 60)
    if not gn.inputs["Position"].is_linked:
        nt.links.new(rest.outputs["Vector"], gn.inputs["Position"])
    mat[WIRE] = sig
    return True


def set_inputs(obj_or_mat, values):
    """節点グループの入力に値を入れる(場所の重みなど、つないである入力は飛ばす)。"""
    mat = obj_or_mat if isinstance(obj_or_mat, bpy.types.Material) else skin_material(obj_or_mat)
    gn = group_node(mat)
    for k, v in values.items():
        s = gn.inputs.get(k)
        if s is None or s.is_linked:
            continue
        if isinstance(v, (tuple, list)):
            for i in range(min(len(v), len(s.default_value))):
                s.default_value[i] = v[i]
        else:
            s.default_value = float(v)


def get_state(mat):
    return json.loads(mat.get(PROP) or "{}")


_SETUP = ("Scale", "Seed")


def _hand_edits(mat):
    """画面や節点の編集で人が直に変えた入力(前に入れた値と今の値が違うもの)。"""
    last = get_state(mat).get("applied") or {}
    gn = group_node(mat)
    out = {}
    for k, v in last.items():
        s = gn.inputs.get(k)
        if s is None or s.is_linked or k in _SETUP:
            continue
        if abs(float(s.default_value) - v) > 1e-5:
            out[k] = float(s.default_value)
    return out


def _apply_state(obj, mat, master, overrides, hair=None):
    """上の段のつまみ master と個別の直し overrides から入力の値を決めて材質に入れ、材質の独自の欄に書き残す。
    hair は、うぶ毛を生やすかどうか(None なら前の値のまま)。"""
    vals = params.derive(master)
    vals.update(overrides)
    vals["Scale"] = _unit(obj)
    set_inputs(mat, vals)
    applied = {k: round(float(v), 6) for k, v in vals.items() if isinstance(v, (int, float))}
    st = {"master": master, "overrides": overrides, "applied": applied}
    if hair is None:
        hair = get_state(mat).get("hair")
    if hair is not None:
        st["hair"] = bool(hair)
    mat[PROP] = json.dumps(st)
    return vals


def _sync_panel(obj):
    """画面のつまみ(拡張機能を登録したときだけある obj.skin_c)を、今の肌の値に合わせる。合わせないと、台本で付けた
    肌を人が画面で直すときに、つまみを 1 つ動かしただけで、ほかのつまみの値(画面の既定)まで肌に書かれてしまう。"""
    if hasattr(bpy.types.Object, "skin_c"):
        from . import ui                                    # ui は api を読むので、ここで読む
        ui.sync(obj)


def apply(obj, preset=None, slots=None, make_zones=True, overrides=None, hair=True, **master):
    """obj に SkinC の肌を付ける。返り値は材質。

    preset は params.PRESETS の名前。master は上の段のつまみ(age、tone、sex、blood、oil、freckles ...)。
    slots は差し替える材質の欄の番号(既定は 0 番だけ)。overrides は節点グループの入力を直に決める辞書。
    hair が真なら、うぶ毛(顔の細く短い毛。毛のカーブの物体 "SkinCFuzz <体の名前>")も生やす(fuzz.py)。
    生える場所の属性 skc_fuzz がある体(hm08 の素体は自動で付く)だけに生える。
    """
    if obj.type != "MESH":
        raise TypeError("メッシュの物体を選んでください")
    m = dict(params.MASTER)
    if preset:
        m.update(params.PRESETS[preset][1])
    m.update(master)
    mat = skin_material(obj)
    if mat is None:
        mat = _build_material(MAT_PREFIX + obj.name)
        me = obj.data
        if not me.materials:
            me.materials.append(mat)
        else:
            slots = [0] if slots is None else list(slots)
            obj[PREV] = json.dumps({str(i): (me.materials[i].name if me.materials[i] else "") for i in slots})
            for i in slots:
                me.materials[i] = mat
    else:
        gn = group_node(mat)
        gn.node_tree = nodes.ensure_group()
        wire(mat)
    if make_zones:
        zones.ensure(obj)
    pack.ensure(obj)
    write_rest(obj)
    ov = {**get_state(mat).get("overrides", {}), **_hand_edits(mat)}
    ov.update(overrides or {})
    vals = _apply_state(obj, mat, m, ov, hair=bool(hair))
    if hair:
        fuzz.build(obj, m, vals)
    else:
        fuzz.remove(obj)
    _sync_panel(obj)
    return mat


def update(obj, overrides=None, reset=False, **master):
    """付いている肌の、上の段のつまみ(と個別の直し)を変える。

    人が画面で直に変えた入力は、上の段を動かしても保つ(reset=True で捨てて、年齢と肌の色から決めた値に戻す)。
    """
    mat = skin_material(obj)
    if mat is None:
        raise ValueError("SkinC の肌が付いていません(先に apply)")
    st = get_state(mat)
    m = {**params.MASTER, **st.get("master", {}), **master}
    ov = {} if reset else {**st.get("overrides", {}), **_hand_edits(mat)}
    ov.update(overrides or {})
    vals = _apply_state(obj, mat, m, ov)
    fuzz.update(obj, m, vals)
    _sync_panel(obj)
    return vals


def set_hair(obj, on):
    """付いている肌の、うぶ毛だけを生やす(on が真)か消す。上の段のつまみと、模様の位置は変えない。"""
    mat = skin_material(obj)
    if mat is None:
        raise ValueError("SkinC の肌が付いていません(先に apply)")
    st = get_state(mat)
    if on:
        zones.ensure(obj)                                   # 生える場所の属性(hm08 の素体は自動)
        m = {**params.MASTER, **st.get("master", {})}
        vals = {**params.derive(m), **st.get("overrides", {}), **_hand_edits(mat)}
        fuzz.build(obj, m, vals)
    else:
        fuzz.remove(obj)
    st["hair"] = bool(on)
    mat[PROP] = json.dumps(st)
    _sync_panel(obj)


def remove(obj):
    """元の材質に戻す(元が無ければ欄を空にする)。うぶ毛と、属性を詰めるモディファイアも消す。"""
    fuzz.remove(obj)
    pack.remove(obj)
    mat = skin_material(obj)
    prev = json.loads(obj.get(PREV) or "{}")
    me = obj.data
    for i in range(len(me.materials)):
        if me.materials[i] is not None and me.materials[i] == mat:
            me.materials[i] = bpy.data.materials.get(prev.get(str(i), "")) if prev.get(str(i)) else None
    if PREV in obj:
        del obj[PREV]
    if mat is not None and mat.users == 0:
        bpy.data.materials.remove(mat)
