"""SkinC を台本から使う入口。

    from skin_c import api
    mat = api.apply(obj, age=45, tone=0.4)              # 年齢と肌の色から肌を付ける
    api.update(obj, age=70)                             # 上の段のつまみを変える
    api.set_inputs(obj, {"Pores": 1.5})                 # 下の段(節点グループの入力)を直に変える
    api.remove(obj)                                     # 元の材質に戻す(うぶ毛も消す)
    api.apply(obj, age=45, hair=False)                  # うぶ毛(細い毛の物体)を生やさない
    api.set_hair(obj, True)                             # 付いている肌の、うぶ毛だけを生やす・消す
    api.apply(obj, age=24, closeup=True)                # 接写の細部(高さを本物の形の変位に回す。Cycles 向け)
    api.set_closeup(obj, False)                         # 付いている肌の、接写の細部だけを入り切りする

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
CLOSE = "skin_c_closeup"   # 物体の独自の欄(接写の細部を入れる前の、細分化のモディファイアの設定)
DISP = "SkinC Displacement"        # 接写の細部の、変位の節点の名前
SUBDIV = "SkinC Subdiv"            # 接写の細部が足す、細分化のモディファイアの名前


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


def _subdiv(obj, on):
    """接写の細部の細分化。入: いちばん後ろの細分化のモディファイアを、描く画素に合わせて割る設定(1 画素)にして、
    モディファイアの最後へ移す(Cycles は、最後の細分化だけを画素に合わせて割る)。細分化が無い体には、形を丸めない
    細分化を足す。切: 入れる前の設定と並びに戻す。入れる前の設定は、物体の独自の欄 CLOSE に書き残す。"""
    prev = json.loads(obj.get(CLOSE) or "null")
    if on:
        subs = [m for m in obj.modifiers if m.type == "SUBSURF"]
        sub = subs[-1] if subs else None
        if prev is None or sub is None:
            if sub is None:
                sub = obj.modifiers.new(SUBDIV, "SUBSURF")
                sub.subdivision_type = "SIMPLE"
                sub.levels = sub.render_levels = 0
                prev = {"added": True}
            else:
                prev = {"added": False, "name": sub.name, "index": list(obj.modifiers).index(sub),
                        "adaptive": bool(sub.use_adaptive_subdivision), "space": sub.adaptive_space,
                        "pixel": float(sub.adaptive_pixel_size)}
            obj[CLOSE] = json.dumps(prev)
        last = len(obj.modifiers) - 1
        if obj.modifiers[last] != sub:
            obj.modifiers.move(list(obj.modifiers).index(sub), last)
        sub.use_adaptive_subdivision = True
        sub.adaptive_space = "PIXEL"
        sub.adaptive_pixel_size = 1.0
    elif prev is not None:
        if prev.get("added"):
            sub = obj.modifiers.get(SUBDIV)
            if sub is not None:
                obj.modifiers.remove(sub)
        else:
            sub = obj.modifiers.get(prev.get("name", ""))
            if sub is not None and sub.type == "SUBSURF":
                sub.use_adaptive_subdivision = prev["adaptive"]
                sub.adaptive_space = prev["space"]
                sub.adaptive_pixel_size = prev["pixel"]
                i = min(int(prev["index"]), len(obj.modifiers) - 1)
                if list(obj.modifiers).index(sub) != i:
                    obj.modifiers.move(list(obj.modifiers).index(sub), i)
        del obj[CLOSE]


def _closeup(obj, mat, on, lips=True):
    """接写の細部を入れる(on が真)か切る。節点グループを差し替え、材質に変位の節点を足し(消し)、細分化を整える。
    lips が真なら、唇の重みも作り直す(入: 縁を今の形に合わせる。切: 頂点グループの縁のまま)。
    差し替えの後、入力の値は _apply_state で入れ直すこと。"""
    nt = mat.node_tree
    gn = group_node(mat)
    tree = nodes.ensure_group(closeup=bool(on))
    if gn.node_tree != tree:
        gn.node_tree = tree
        wire(mat, force=True)
    out = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial" and n.is_active_output), None)
    d = nt.nodes.get(DISP)
    if on:
        if d is None:
            d = nt.nodes.new("ShaderNodeDisplacement")
            d.name = d.label = DISP
            d.location = (360, -160)
        d.inputs["Midlevel"].default_value = 0.0
        d.inputs["Scale"].default_value = 0.001 * nodes.CLOSEUP_GAIN / _unit(obj)     # 高さは mm
        nt.links.new(gn.outputs["Height"], d.inputs["Height"])
        if out is not None:
            nt.links.new(d.outputs[0], out.inputs["Displacement"])
        mat.displacement_method = "DISPLACEMENT"
    else:
        if d is not None:
            nt.nodes.remove(d)
        mat.displacement_method = "BUMP"
    _subdiv(obj, on)
    if lips:
        zones.fit_lips(obj, bool(on))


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


def _apply_state(obj, mat, master, overrides, hair=None, closeup=None):
    """上の段のつまみ master と個別の直し overrides から入力の値を決めて材質に入れ、材質の独自の欄に書き残す。
    hair は、うぶ毛を生やすかどうか(None なら前の値のまま)。closeup は、接写の細部(同じ)。"""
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
    if closeup is None:
        closeup = get_state(mat).get("closeup")
    if closeup:
        st["closeup"] = True
    mat[PROP] = json.dumps(st)
    return vals


def _sync_panel(obj):
    """画面のつまみ(拡張機能を登録したときだけある obj.skin_c)を、今の肌の値に合わせる。合わせないと、台本で付けた
    肌を人が画面で直すときに、つまみを 1 つ動かしただけで、ほかのつまみの値(画面の既定)まで肌に書かれてしまう。"""
    if hasattr(bpy.types.Object, "skin_c"):
        from . import ui                                    # ui は api を読むので、ここで読む
        ui.sync(obj)


def apply(obj, preset=None, slots=None, make_zones=True, overrides=None, hair=True, closeup=None, **master):
    """obj に SkinC の肌を付ける。返り値は材質。

    preset は params.PRESETS の名前。master は上の段のつまみ(age、tone、sex、blood、oil、freckles ...)。
    slots は差し替える材質の欄の番号(既定は 0 番だけ)。overrides は節点グループの入力を直に決める辞書。
    hair が真なら、うぶ毛(顔の細く短い毛。毛のカーブの物体 "SkinCFuzz <体の名前>")も生やす(fuzz.py)。
    生える場所の属性 skc_fuzz がある体(hm08 の素体は自動で付く)だけに生える。
    closeup が真なら、接写の細部を入れる(set_closeup を見よ)。None なら前のまま(新しい肌は切)。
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
        was = False
    else:
        was = bool(get_state(mat).get("closeup"))
    if closeup is None:
        closeup = was
    # 人が直に変えた入力は、節点グループを差し替える前に読む(差し替えると、入力の値が既定に戻ることがある)
    ov = {**get_state(mat).get("overrides", {}), **_hand_edits(mat)}
    ov.update(overrides or {})
    gn = group_node(mat)
    gn.node_tree = nodes.ensure_group(closeup=was)
    wire(mat)
    if make_zones:
        zones.ensure(obj)
    pack.ensure(obj)
    write_rest(obj)
    if closeup or was:
        _closeup(obj, mat, closeup, lips=make_zones)
    vals = _apply_state(obj, mat, m, ov, hair=bool(hair), closeup=bool(closeup))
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


def set_closeup(obj, on):
    """付いている肌の、接写の細部だけを入れる(on が真)か切る。上の段のつまみと、模様の位置は変えない。

    切(既定)では、凹凸は法線だけ。顔全体から胸像までの距離では、これで足りる。入では、
      - 高さ(毛穴、きめ、しわ、唇の筋)を、本物の形の変位に回す。体の細分化のモディファイアを、描く画素に合わせて
        割る設定にして最後へ移す(無ければ足す)。切れば元に戻す。
      - きめと唇の筋の模様を、接写に耐える作りに替える(nodes.CLOSEUP_MICRO、CLOSEUP_LIP)。唇は、何も塗っていない
        唇の照りにする。
      - 唇の縁を、今の形に合わせる(zones.fit_lips)。
    Cycles 向け(EEVEE は形の変位を描かない)。描く時間とメモリが増える。"""
    mat = skin_material(obj)
    if mat is None:
        raise ValueError("SkinC の肌が付いていません(先に apply)")
    st = get_state(mat)
    m = {**params.MASTER, **st.get("master", {})}
    ov = {**st.get("overrides", {}), **_hand_edits(mat)}
    _closeup(obj, mat, bool(on))
    _apply_state(obj, mat, m, ov, closeup=bool(on))
    _sync_panel(obj)


def remove(obj):
    """元の材質に戻す(元が無ければ欄を空にする)。うぶ毛と、属性を詰めるモディファイアも消す。接写の細部の細分化も
    元に戻す。"""
    fuzz.remove(obj)
    _subdiv(obj, False)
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
