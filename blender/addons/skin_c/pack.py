"""場所の重み(頂点グループ skc_*)としわの属性(skc_wr_*)を、3 つずつベクトルの属性 skc_pk0、skc_pk1 ... に詰める。

EEVEE(普段の表示と Material Preview)は、1 つの材質が読める頂点の属性が 14 個までである(頂点の入力 16 個から、
位置と法線を引いた数)。場所の重み 10 個 + しわの属性 4 個 + 元の形の位置 1 個を 1 つずつ読むと 15 個になり、材質が
作れずに肌が紫色になった(Cycles には上限がないので、描いた絵では気づかなかった)。

そこで、体の物体にジオメトリノードのモディファイア "SkinC Pack" を足し、頂点グループと属性を 3 つずつベクトルの属性に
詰めて、材質はそれを読む(元の形の位置と合わせて 6 個)。
  - 塗るのは、今までどおり頂点グループ skc_cheek など。モディファイアが毎回詰め直すので、ウェイトペイントで塗ると
    そのまま肌に出る(詰めた属性を手で作り直す手順は要らない)。
  - 頂点グループや属性が無い名前は 0 になる(場所の差のない肌)。
  - 場所や属性を足すときは params.INPUTS(型 Z)か params.ATTR_INPUTS に足せば、詰め方(params.packs)が変わり、
    ノードも材質のつなぎも作り直される。
  - モディファイアは、細分化(Subdivision Surface、Multires)があればその前に入れる。細分化がいちばん後ろにあると
    画面が GPU で細分化できるので、後ろには足さない。メッシュの形は変えない。
"""
import json

import bpy

from . import params

GROUP = "SkinCPack"
MOD = "SkinC Pack"
SIG = "skin_c_pack"            # ノードのグループの独自の欄(詰め方の一覧。違えば作り直す)


def signature():
    return json.dumps(params.packs())


def _sock(socks, name):
    """同じ名前のソケットが型ごとにある版でも、今の型で使えるものを返す。"""
    for s in socks:
        if s.name == name and s.enabled:
            return s
    return socks[name]


def _find_group():
    for g in bpy.data.node_groups:
        if g.bl_idname == "GeometryNodeTree" and g.get(SIG) is not None:
            return g
    return None


def ensure_group():
    """詰めるノードのグループ(無ければ作る。詰め方が変わっていれば中身を作り直す)。"""
    ng = _find_group()
    sig = signature()
    if ng is not None and ng.get(SIG) == sig:
        return ng
    if ng is None:
        ng = bpy.data.node_groups.new(GROUP, "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        ng.is_modifier = True
    for n in list(ng.nodes):
        ng.nodes.remove(n)
    gin = ng.nodes.new("NodeGroupInput")
    gout = ng.nodes.new("NodeGroupOutput")
    gin.location = (-600, 0)
    geo = gin.outputs[0]
    for k, (name, sources, _inputs) in enumerate(params.packs()):
        x = 300 * k
        cx = ng.nodes.new("ShaderNodeCombineXYZ")
        cx.location = (x - 180, -200)
        for j, src in enumerate(sources):
            na = ng.nodes.new("GeometryNodeInputNamedAttribute")
            na.data_type = "FLOAT"
            na.inputs["Name"].default_value = src
            na.label = src
            na.location = (x - 380, -200 - 140 * j)
            na.hide = True
            ng.links.new(_sock(na.outputs, "Attribute"), cx.inputs[j])
        st = ng.nodes.new("GeometryNodeStoreNamedAttribute")
        st.data_type = "FLOAT_VECTOR"
        st.domain = "POINT"
        st.inputs["Name"].default_value = name
        st.label = name
        st.location = (x, 0)
        ng.links.new(geo, st.inputs["Geometry"])
        ng.links.new(cx.outputs[0], _sock(st.inputs, "Value"))
        geo = st.outputs["Geometry"]
    gout.location = (300 * len(params.packs()) + 100, 0)
    ng.links.new(geo, gout.inputs[0])
    ng[SIG] = sig
    return ng


def find(obj):
    """obj に付いている、詰めるモディファイア(無ければ None)。"""
    for m in obj.modifiers:
        if m.type == "NODES" and m.node_group is not None and m.node_group.get(SIG) is not None:
            return m
    return None


def ensure(obj):
    """obj に詰めるモディファイアを用意する(あれば中身だけ新しくする)。足せない物体(ほかのファイルから
    リンクした物体など)では None を返す(場所の差のない肌になる)。"""
    ng = ensure_group()
    m = find(obj)
    if m is None:
        try:
            m = obj.modifiers.new(MOD, "NODES")
        except (RuntimeError, AttributeError):
            return None
        if m is None:
            return None
        m.node_group = ng
        m.show_expanded = False
        last = len(obj.modifiers) - 1
        first = next((i for i, x in enumerate(obj.modifiers) if x.type in ("SUBSURF", "MULTIRES")), None)
        if first is not None and first < last:
            obj.modifiers.move(last, first)
    elif m.node_group != ng:
        m.node_group = ng
    m.show_viewport = m.show_render = True
    return m


def remove(obj):
    m = find(obj)
    if m is None:
        return False
    obj.modifiers.remove(m)
    ng = _find_group()
    if ng is not None and ng.users == 0:
        bpy.data.node_groups.remove(ng)
    return True
