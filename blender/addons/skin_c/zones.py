"""顔の場所の重み(頬、鼻、額、顎、目のまわり、目の下、唇、耳、爪)を、頂点グループ skc_* に書く。

材質は Attribute 節点で頂点グループ skc_cheek などを名前で読む(Cycles も EEVEE も読める。無ければ 0 で、場所の差の
ない肌になる)。頂点グループなので、ウェイトペイントでそのまま塗り直せる。
  - MakeHuman / MPFB の素体(hm08。頂点 19158 個、助けの形を除くと 13380 個)は自動で作る。形はモーフで変わっても
    頂点の番号と元の形(Basis)は同じなので、元の形の上の位置で決める。唇・耳・爪は MPFB が付ける頂点グループ
    (lips、ears、fingernails、toenails)があればそれを使う。
  - ほかのメッシュは、同じ名前の頂点グループ(skc_cheek など)を作って重みで塗る。
"""
import bpy
import numpy as np

from . import params

HM08_VERTS = (19158, 13380)
ATTRS = list(params.ZONE_ATTR.values())

# 元の形(hm08 の Basis。m、+x は体の左、-y が顔の前、+z が上)の上の場所。中心 (x, z) と半径 (rx, rz)、前向きの限界 y
# 左右のあるものは x の符号を両方とる。図は tmp/skin_c/hm08/basis_head.png で確かめた
_BLOBS = {
    "skc_cheek": {"c": (0.046, 1.512), "r": (0.024, 0.022), "y": -0.085, "both": True},
    "skc_nose": {"c": (0.0, 1.514), "r": (0.017, 0.019), "y": -0.125, "extra": ((0.0, 1.536), (0.008, 0.018), 0.5)},
    "skc_forehead": {"c": (0.0, 1.600), "r": (0.058, 0.030), "y": -0.095},
    "skc_chin": {"c": (0.0, 1.452), "r": (0.022, 0.015), "y": -0.115},
    "skc_eye": {"c": (0.033, 1.550), "r": (0.026, 0.019), "y": -0.09, "both": True, "pow": 4.0},
    "skc_under_eye": {"c": (0.031, 1.534), "r": (0.018, 0.008), "y": -0.10, "both": True},
}
_LIPS = {"c": (0.0, 1.481), "r": (0.027, 0.013), "y": -0.13}
_HEAD_Z = 1.40


def is_hm08(obj):
    return obj.type == "MESH" and len(obj.data.vertices) in HM08_VERTS


def _basis(obj):
    me = obj.data
    n = len(me.vertices)
    co = np.zeros(n * 3, np.float32)
    kb = me.shape_keys.key_blocks.get("Basis") if me.shape_keys else None
    (kb.data if kb is not None else me.vertices).foreach_get("co", co)
    return co.reshape(n, 3)


def _smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _blob(co, c, r, y, both=False, power=2.0):
    x = np.abs(co[:, 0]) if both else co[:, 0]
    d = ((x - c[0]) / r[0]) ** 2 + ((co[:, 2] - c[1]) / r[1]) ** 2
    w = np.exp(-0.5 * d ** (power / 2.0) * 2.0)
    front = _smooth((y + 0.03 - co[:, 1]) / 0.03)          # y より前(−y 側)で 1
    return w * front * (co[:, 2] > _HEAD_Z)


def _group(obj, names):
    idx = {g.index for g in obj.vertex_groups if g.name in names}
    if not idx:
        return None
    w = np.zeros(len(obj.data.vertices), np.float32)
    for v in obj.data.vertices:
        for g in v.groups:
            if g.group in idx:
                w[v.index] = max(w[v.index], g.weight)
    return w


def _write(obj, name, w):
    """重み w(頂点ごと)を頂点グループ name に書く(作り直す)。8 ビットに丸めて、同じ値の頂点をまとめて入れる。"""
    me = obj.data
    a = me.attributes.get(name)
    if a is not None:                                     # 前の版が書いた同じ名前の属性
        me.attributes.remove(a)
    g = obj.vertex_groups.get(name)
    if g is not None:
        obj.vertex_groups.remove(g)
    g = obj.vertex_groups.new(name=name)
    q = np.round(np.clip(w, 0.0, 1.0) * 255.0).astype(np.int32)
    for val in np.unique(q):
        if val > 0:
            g.add(np.nonzero(q == val)[0].tolist(), val / 255.0, "REPLACE")


def ensure(obj, force=False):
    """場所の頂点グループを用意する。返り値は {名前: 重みのある頂点の数(今あるものは -1)}。hm08 でなければ今あるものだけ。"""
    have = {n: -1 for n in ATTRS if obj.vertex_groups.get(n) is not None}
    if not is_hm08(obj):
        return have
    if not force and len(have) == len(ATTRS):
        return have
    co = _basis(obj)
    zmin = float(co[:, 2].min())
    co = co.copy()
    co[:, 2] -= zmin + 0.02414                             # 元の形の足の裏は z = −0.024。置き方が違っても同じ高さに
    out = {}
    for name, b in _BLOBS.items():
        w = _blob(co, b["c"], b["r"], b["y"], b.get("both", False), b.get("pow", 2.0))
        if "extra" in b:
            c2, r2, k = b["extra"]
            w = np.maximum(w, k * _blob(co, c2, r2, b["y"]))
        _write(obj, name, w)
        out[name] = int((w > 0.05).sum())
    lips = _group(obj, ("lips",))
    if lips is None:
        lips = _smooth(_blob(co, _LIPS["c"], _LIPS["r"], _LIPS["y"]) * 1.6 - 0.3)
    ears = _group(obj, ("ears",))
    if ears is None:
        ears = ((np.abs(co[:, 0]) > 0.071) & (co[:, 2] > 1.50) & (co[:, 2] < 1.56) & (co[:, 1] < -0.015)
                & (co[:, 1] > -0.085)).astype(np.float32)
    nails = _group(obj, ("fingernails", "toenails"))
    if nails is None:
        nails = np.zeros(len(co), np.float32)
    for name, w in (("skc_lips", lips), ("skc_ear", ears), ("skc_nail", nails)):
        _write(obj, name, w)
        out[name] = int((w > 0.05).sum())
    return out


def clear(obj):
    for name in ATTRS:
        g = obj.vertex_groups.get(name)
        if g is not None:
            obj.vertex_groups.remove(g)
