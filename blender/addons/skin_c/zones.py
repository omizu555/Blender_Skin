"""顔の場所の重み(頬、鼻、額、顎、目のまわり、目の下、唇、耳、爪、ひげ)を、頂点グループ skc_* に書く。

材質は、頂点グループ skc_cheek などを 3 つずつ詰めた属性 skc_pk0 ...(pack.py のモディファイアが毎回詰める)で読む
(無ければ 0 で、場所の差のない肌になる)。頂点グループなので、ウェイトペイントでそのまま塗り直せる。
  - MakeHuman / MPFB の素体(hm08。頂点 19158 個、助けの形を除くと 13380 個)は自動で作る。形はモーフで変わっても
    頂点の番号と元の形(Basis)は同じなので、元の形の上の位置で決める。唇・耳・爪は MPFB が付ける頂点グループ
    (lips、ears、fingernails、toenails)があればそれを使う。
  - ほかのメッシュは、同じ名前の頂点グループ(skc_cheek など)を作って重みで塗る。
  - 唇の重み skc_lips は、0.5 が唇の縁(肌との境)、1 が唇の奥(口の合わせ目の側)と読む(lip_depth)。
    skc_lip_upper は上唇で 1(上唇は下唇より色が濃い。濃い肌で差が大きい)。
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


# ---- 唇の奥行き(hm08)---------------------------------------------------------
# 唇の重み skc_lips は、唇の縁(肌との境)で 0.5、口の合わせ目のほうへ入るほど 1 に近づく値にする。材質は、0.5 を
# 超えた分を「縁からの奥行き」として読み、縁は肌に近い薄い色、奥は血の透けた濃い色にする(一様な色の唇は、口紅か
# プラスチックに見えた)。手で塗る形でも同じ読み方になる(塗りの縁のぼけが奥行きになる)。
# MPFB の頂点グループは 0 か 1 で、そのまま使うと色が縁の外の面へ 2〜3 mm にじむ。
_LIP_DEPTH_MM = 12.0        # 口の中央で、縁から合わせ目までの道のり(元の形で上唇 14 mm、下唇 15 mm)より少し短く
_LIP_HALF_WIDTH = 0.0285    # 口角までの幅の半分(m)。口角へ向けて奥行きの物差しを縮める


def shape_now(obj):
    """今の形(形のキーを混ぜた後、モディファイアの前)の頂点の位置と法線。頂点の数が変わっていれば None。"""
    n = len(obj.data.vertices)
    shown = [(m, m.show_viewport) for m in obj.modifiers]
    try:
        for m, _ in shown:
            m.show_viewport = False
        ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        if len(ev.data.vertices) != n:
            return None
        cur = np.zeros(n * 3, np.float32)
        nrm = np.zeros(n * 3, np.float32)
        ev.data.vertices.foreach_get("co", cur)
        ev.data.vertex_normals.foreach_get("vector", nrm)
    finally:
        for m, v in shown:
            m.show_viewport = v
    return cur.reshape(n, 3), nrm.reshape(n, 3)


# 形の上の唇の縁とみなす、法線の上下の成分の値(上唇, 下唇)。依頼者のモデル(薄い唇)の色分けの絵を見て決めた
_LIP_CUT = (-0.12, -0.35)


def lip_border_shift(pc, nz, dist, up, xmid):
    """頂点グループの縁から、形の上の唇の縁までの道のり(m)。上唇と下唇で別々に求める。
    上唇は、鼻の下の肌(前へせり出しながら下がる。法線は上向き)から、赤い唇(奥へ引きながら下がる。法線は下向き)へ
    変わる所が縁。下唇はその逆で、顎の上のくぼみ(法線は下向き)から、唇のふくらみ(法線は上向き)へ変わる所が縁。
    口の中央(幅 24 mm)の頂点を、縁からの道のり 1 mm ごとに分け、法線の上下の成分 nz の中央値が境の値をまたぐ道のりを
    縁とする。pc は今の形の位置、nz は法線の z、dist は {頂点: 縁からの道のり}、up は上唇の印。"""
    cut_up, cut_lo = _LIP_CUT
    idx = np.array(list(dist.keys()))
    dd = np.array([dist[i] for i in idx.tolist()], np.float32)
    mid = np.abs(pc[idx, 0] - xmid) < 0.012
    out = []
    for side in (True, False):
        sel = mid & (up[idx] == side) & (dd < 0.011)
        prof = []
        for k in range(11):
            b = sel & (dd >= k * 0.001 - 0.0005) & (dd < k * 0.001 + 0.0005)
            if int(b.sum()) >= 2:
                prof.append((k * 0.001, float(np.median(nz[idx[b]]))))
        # 上唇は nz が cut_up より下がる所、下唇は nz が cut_lo より上がる所
        sign, cut = (-1.0, cut_up) if side else (1.0, cut_lo)
        s = 0.0
        if len(prof) >= 3 and sign * (prof[0][1] - cut) < 0:
            for (d0, v0), (d1, v1) in zip(prof, prof[1:]):
                if sign * (v1 - cut) >= 0:
                    s = d0 + (d1 - d0) * (cut - v0) / (v1 - v0 if abs(v1 - v0) > 1e-9 else 1e-9)
                    break
        out.append(float(min(max(s, 0.0), 0.009)))
    return out[0], out[1]


def lip_depth(co, lips, edges, shape=None):
    """唇の頂点グループの重み lips(頂点ごと)から、縁で 0.5、奥で 1 の重みを作る。
    co は元の形の頂点の位置、edges は辺の両端の頂点の番号 (m, 2)。唇の頂点が辺でつながっていなければ lips を返す。"""
    import heapq
    inl = lips > 0.5
    e = np.asarray(edges)
    if not inl.any() or not len(e):
        return lips
    e = e[inl[e[:, 0]] | inl[e[:, 1]]]
    nb = {}
    for i, j in e.tolist():
        nb.setdefault(i, []).append(j)
        nb.setdefault(j, []).append(i)
    border = [i for i in np.nonzero(inl)[0].tolist() if any(not inl[j] for j in nb.get(i, ()))]
    if not border:
        return lips
    # 縁の頂点は、肌との境の輪と、口の中の側の輪に分かれる。前(−y)にあるほうが肌との境
    comp, rings = {}, []
    bset = set(border)
    for s in border:
        if s in comp:
            continue
        ring, stack = [], [s]
        comp[s] = len(rings)
        while stack:
            i = stack.pop()
            ring.append(i)
            for j in nb[i]:
                if j in bset and j not in comp:
                    comp[j] = len(rings)
                    stack.append(j)
        rings.append(ring)
    outer = min(rings, key=lambda r: float(co[r, 1].mean()))
    if shape is not None:                                  # 道のりは今の形の上で測る
        co = shape[0]
    dist = {i: 0.0 for i in outer}
    heap = [(0.0, i) for i in outer]
    while heap:                                            # 肌との境からの道のり(唇の頂点の中だけを通る)
        d, i = heapq.heappop(heap)
        if d > dist[i]:
            continue
        for j in nb[i]:
            if not inl[j]:
                continue
            nd = d + float(np.linalg.norm(co[i] - co[j]))
            if nd < dist.get(j, 1e9):
                dist[j] = nd
                heapq.heappush(heap, (nd, j))
    out = np.array(lips, np.float32)
    xmid = float(co[inl, 0].mean())
    s_up = s_lo = 0.0
    up = np.zeros(len(lips), bool)
    if shape is not None:
        # 上唇か下唇か: 縁からいちばん遠い頂点(口の合わせ目の近く)の高さより上か下か
        far = [i for i, d in dist.items() if d > 0.8 * max(dist.values())]
        k = np.polyfit(np.abs(co[far, 0] - xmid), co[far, 2], 2 if len(far) >= 6 else 0)
        up = co[:, 2] > np.polyval(k, np.abs(co[:, 0] - xmid))
        s_up, s_lo = lip_border_shift(co, shape[1][:, 2], dist, up, xmid)
    for i, d in dist.items():
        taper = np.sqrt(max(0.06, 1.0 - ((co[i, 0] - xmid) / _LIP_HALF_WIDTH) ** 2))
        s = (s_up if up[i] else s_lo) * taper
        if s <= 0.0:                                       # 頂点グループの縁のまま(元の作り)
            out[i] = lips[i] * (0.5 + 0.5 * min(1.0, d / (_LIP_DEPTH_MM * 0.001 * taper)))
        elif d >= s:
            out[i] = lips[i] * (0.5 + 0.5 * min(1.0, (d - s) / max(_LIP_DEPTH_MM * 0.001 * taper - s, 0.002)))
        else:                                              # 形の上の縁の外: 1.5 mm で 0 へ
            out[i] = lips[i] * 0.5 * max(0.0, 1.0 - (s - d) / 0.0015)
    return out


def lip_upper(co, lips):
    """上唇の重み(頂点ごと、0〜1)。co は元の形の頂点の位置、lips は lip_depth の重み(縁 0.5、奥 1)。
    口の合わせ目の高さを、唇の奥の頂点(重み 0.9 より大きい)の高さから横の位置の 2 次式で求め、それより上を上唇とする。"""
    on = lips > 0.05
    deep = lips > 0.9
    out = np.zeros(len(lips), np.float32)
    if int(deep.sum()) < 6:
        return out
    k = np.polyfit(np.abs(co[deep, 0]), co[deep, 2], 2)
    line = np.polyval(k, np.abs(co[:, 0]))
    out[on] = _smooth((co[on, 2] - line[on]) / 0.0016 + 0.5)
    return out


FUZZ_ATTR = "skc_fuzz"              # うぶ毛の生える密度(頂点の属性。fuzz.py が読む)


def fuzz_density(co, lips, ears, body=None):
    """うぶ毛の生える密度(頂点ごと、0〜1)。co は元の形(hm08 の Basis)の頂点の位置、lips と ears は唇と耳の重み、
    body は体の頂点の印(MPFB の頂点グループ body。眼球や歯などの助けの形を除く。無ければ None)。
    顔の前と横、首の前に生える。頬と顎で多く、鼻筋で少ない。目・唇・小鼻の穴・耳には生えない。"""
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    ax = np.abs(x)
    front = _smooth((-y - 0.02) / 0.05)                               # 耳より前
    head = _smooth((z - 1.335) / 0.045) * _smooth((1.665 - z) / 0.03)       # 首から生え際まで
    eye = np.exp(-0.5 * (((ax - 0.033) / 0.022) ** 2 + ((z - 1.550) / 0.014) ** 2))
    nostril = np.exp(-0.5 * ((x / 0.014) ** 2 + ((z - 1.508) / 0.006) ** 2)) * _smooth((-y - 0.12) / 0.01)
    d = (front * head * (1.0 - np.clip(1.6 * eye, 0.0, 1.0)) * (1.0 - np.clip(2.0 * lips, 0.0, 1.0))
         * (1.0 - np.clip(ears, 0.0, 1.0)) * (1.0 - 0.7 * np.clip(1.5 * nostril, 0.0, 1.0)))
    cheek = np.exp(-0.5 * (((ax - 0.050) / 0.030) ** 2 + ((z - 1.500) / 0.035) ** 2))
    jaw = np.exp(-0.5 * (((ax - 0.045) / 0.035) ** 2 + ((z - 1.455) / 0.025) ** 2))
    ridge = np.exp(-0.5 * (x / 0.010) ** 2) * _smooth((z - 1.505) / 0.015) * _smooth((1.60 - z) / 0.02)
    neck = 1.0 - _smooth((z - 1.40) / 0.03)
    d = d * np.clip(0.55 + 0.8 * np.clip(cheek + jaw, 0.0, 1.0) - 0.4 * ridge, 0.0, 1.0) * (1.0 - 0.5 * neck)
    if body is not None:
        d = d * (body > 0.5)
    return d.astype(np.float32)


def beard_density(co, lips, ears, body=None):
    """ひげの生える場所の重み(頂点ごと、0〜1。頂点グループ skc_beard)。co は元の形(hm08 の Basis)の頂点の位置、
    lips と ears は唇と耳の重み、body は体の頂点の印(MPFB の頂点グループ body。無ければ None)。

    鼻の下と顎で 1、口角の外で 0.7、顎の線で 0.8、頬の下半分で 0.4 ほど。頬の線(小鼻の付け根の高さから、もみあげへ
    上がる線)のあたりで 2.5 cm ほどかけて薄れ、首は喉仏のあたりまで。唇・小鼻・耳には無い。材質は、この重みを毛の
    密度と青みの強さに使う(入力 Beard が 0 の肌 = 女性と子どもには、ひげは出ない。濃い肌の口のまわりの濃さにも使う)。
    頬は薄く、口のまわり・顎・顎の線に集める(頬の下半分まで同じ密度だと「頬骨の下まで同じ密度の点がある」と
    言われた。確かめ役 r3_1)。鼻の下から口角の外・顎へは、なだらかにつなぐ(口角の外の重みが 0.2 しかなく、
    「ひげ跡が鼻の下と口角で急に終わり、顎や頬の下へ続かない」と言われた。確かめ役 r3_2、fork2 の直接の比べ)。"""
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    ax = np.abs(x)
    front = _smooth((-y - 0.025) / 0.045)                             # 耳より前
    # 頬の線: 口のまわり(横 34 mm まで)は小鼻の付け根の高さ(1.500)、そこから、もみあげ(横 64 mm、高さ 1.518)へ
    # 上がる。その下がひげの場所
    line = np.minimum(1.500 + 0.60 * np.clip(ax - 0.034, 0.0, None), 1.518)
    below = _smooth((line + 0.004 - z) / 0.026)
    neck = _smooth((z - 1.388) / 0.040)                               # 首の下へ薄れる
    area = below * neck * front
    # 鼻の下(小鼻の付け根から上唇の縁まで)と、下唇の下から顎の先まで
    # 横は、口角の外へ 13 mm かけて薄れる(8 mm では、ほうれい線の所で「青灰の帯の縁が硬い」「帯が縦に区切れる」と
    # 言われた。確かめ役 r3_4)
    must = _win(z, 1.487, 1.5035, 0.0035) * _win(ax, 0.0, 0.027, 0.013) * _smooth((-0.118 - y) / 0.02)
    chin = _win(z, 1.434, 1.470, 0.008) * _win(ax, 0.0, 0.026, 0.014) * _smooth((-0.095 - y) / 0.03)
    jaw = _win(z, 1.425, 1.462, 0.012) * _smooth((-0.03 - y) / 0.04)        # 顎の線と顎の下
    mouth = np.exp(-0.5 * ((ax / 0.036) ** 2 + ((z - 1.478) / 0.020) ** 2))    # 口のまわり(口角の外と下唇の下)
    dens = np.clip(0.38 + 0.62 * np.maximum(np.maximum(chin, 0.9 * jaw), 0.9 * mouth), 0.0, 1.0)
    d = np.maximum(area * dens, must)
    nostril = np.exp(-0.5 * ((x / 0.016) ** 2 + ((z - 1.510) / 0.0035) ** 2)) * _smooth((-y - 0.12) / 0.01)
    d = (d * (1.0 - np.clip(2.0 * lips, 0.0, 1.0)) * (1.0 - np.clip(ears, 0.0, 1.0))
         * (1.0 - np.clip(1.5 * nostril, 0.0, 1.0)) * (z > 1.36))
    if body is not None:
        d = d * (body > 0.5)
    return d.astype(np.float32)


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


# ---- しわの向き(hm08)---------------------------------------------------------
# しわは「位相」の等高線に沿って走る(nodes.py)。位相は、しわを横切る向きに、しわ 1 本ごとに 1 増える値で、
# 位相 + 0.5 が整数になる所が溝になる。場所ごとに、位相・重み(深さの倍率)・出はじめ(入力 Wrinkles がこの値を
# 超えると出る)・乱れを、元の形(Basis)の上の位置から決め、頂点の属性 skc_wr_u / skc_wr_w / skc_wr_on / skc_wr_k に書く。
# 座標は m。x は左右(絶対値で両側)、z は高さ、y は前後(−y が前)
WRINKLE_ATTRS = ("skc_wr_u", "skc_wr_w", "skc_wr_on", "skc_wr_k")
_NASOLABIAL = ((0.0135, 1.512), (0.0200, 1.500), (0.0290, 1.484), (0.0340, 1.468), (0.0340, 1.456))


def _win(v, lo, hi, soft):
    """lo〜hi で 1、外へ soft の幅で 0 に落ちる窓。"""
    return _smooth((v - (lo - soft)) / soft) * _smooth(((hi + soft) - v) / soft)


def _polyline(px, pz, pts):
    """点から折れ線までの符号つきの距離(進む向きの左が正)と、折れ線に沿った位置 0〜1。"""
    best = np.full(px.shape, 1e9)
    sign = np.ones(px.shape)
    along = np.zeros(px.shape)
    segs = list(zip(pts, pts[1:]))
    total = sum(np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segs)
    acc = 0.0
    for (x0, z0), (x1, z1) in segs:
        dx, dz = x1 - x0, z1 - z0
        ln = np.hypot(dx, dz)
        t = np.clip(((px - x0) * dx + (pz - z0) * dz) / (ln * ln), 0.0, 1.0)
        d = np.hypot(px - (x0 + t * dx), pz - (z0 + t * dz))
        sel = d < best
        best[sel] = d[sel]
        sign[sel] = np.where(dx * (pz - z0) - dz * (px - x0) >= 0.0, 1.0, -1.0)[sel]
        along[sel] = (acc + t[sel] * ln) / total
        acc += ln
    return best * sign, along


def wrinkle_fields(co, edges=None, faces=None, with_owner=False):
    """元の形の頂点の位置 co から、しわの位相・重み・出はじめ・乱れを返す(頂点ごと)。

    位相は場所ごとに別の式なので、受け持つ場所の違う頂点が 1 つの面にあると、その面の中で位相が飛び、細かい縞が
    詰まって面の形の色の斑になる。faces(面ごとの頂点の番号。(m, 4) で、三角形は最後を −1 に)を渡すと、
      - 重みのある場所の頂点と同じ面にある、重みのない頂点(重みが半分より小さい別の場所の頂点も)を、その場所の
        受け持ちに入れる(その場所の式の位相と重みを入れる。重みの式が 0 になる所まで、受け持ちが面をつたって広がる)
      - それでも場所の違う頂点が残る面(2 つの場所の同じくらいの重みが重なる所)は、面の頂点の重みを全部 0 にする。
    edges(辺の両端の頂点の番号、(m, 2))だけを渡すと、場所の違う頂点をつなぐ辺の両端の重みを 0 にする(前の作り。
    四角い面の対角の頂点は辺でつながらないので、斑が残る)。
    with_owner が真なら、受け持つ場所の番号(無い頂点は −1)も返す。"""
    n = len(co)
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    ax = np.abs(x)
    head = z > _HEAD_Z
    zs = []                                                   # 場所ごとの (重み, 位相, 出はじめ, 受け持つ広さ, 乱れ)

    def put(weight, phase, onset, reach, warp=1.0):
        """reach は、この場所が位相を受け持つ広さ(重みより広い窓)。いちばん大きい場所が頂点を受け持つ。
        onset は数か頂点ごとの配列。warp は波打ち・深さの差・途切れの強さ。"""
        o = onset if isinstance(onset, np.ndarray) else np.full(n, onset)
        zs.append((np.asarray(weight, np.float32), np.asarray(phase, np.float32), np.asarray(o, np.float32),
                   np.asarray(reach, np.float32), float(warp)))

    front = _smooth((-0.10 - y) / 0.03)                       # 顔の前の面
    # 左右で別のしわにする: 位相に、体の左(+x)だけ整数を足す(材質は位相の整数部で 1 本ごとの乱数を引く。左右が
    # 同じ番号だと、深さも長さも鏡写しになる)。額・眉間・口のまわり・首のしわは左右につながるので足さない
    lr = np.where(x > 0.0, 17.0, 0.0).astype(np.float32)
    # 額の横じわ(周期 9 mm。外側で少し上がる。年齢とともに外へ伸びる)
    put(1.15 * _win(z, 1.580, 1.626, 0.008) * _win(ax, 0.0, 0.045, 0.010) * front * head,
        (z - 0.12 * ax - 1.580) / 0.009, 0.10 + 0.22 * np.clip(ax / 0.05, 0.0, 1.0), _win(z, 1.583, 1.70, 0.012) * head)
    # 眉間の縦じわ(左右 4 mm に 1 本ずつ)
    gl = np.exp(-0.5 * ((x / 0.011) ** 2 + ((z - 1.571) / 0.008) ** 2))
    put(0.9 * gl * front * head, (x - 0.15 * np.sign(x) * (z - 1.571)) / 0.0085, 0.22,
        1.2 * np.exp(-0.5 * ((x / 0.016) ** 2 + ((z - 1.571) / 0.012) ** 2)) * head, 0.4)
    # 目尻のしわ(目尻から外へ放射。14 度ごと。目尻で深く、外へ浅くなり、年齢とともに外へ伸びる)
    dx, dz = ax - 0.0455, z - 1.5495
    r, th = np.hypot(dx, dz), np.arctan2(dz, dx)
    far = np.clip((r - 0.006) / 0.016, 0.0, 1.0)
    side = _smooth((-0.06 - y) / 0.03) * head
    # 扇は −42〜38 度に狭め、外へ行くほど水平から離れる向きに曲げる(広い扇のまっすぐな放射は、熊手・引っかき傷に
    # 見えた)
    thc = th - 0.3 * far * np.sin(th)
    put((1.0 - 0.3 * far) * _win(r, 0.005, 0.021, 0.004) * _win(th, np.radians(-42), np.radians(38), np.radians(12)) * side,
        thc / np.radians(14.0) + lr, 0.28 * far, 1.5 * _win(r, 0.0, 0.026, 0.008) * _smooth(dx / 0.004) * side, 1.0)
    # 目の下の細いしわ(目を囲む弧。周期 4 mm)
    dx2, dz2 = (ax - 0.032) * 0.8, z - 1.549
    r2 = np.hypot(dx2, dz2)
    put(0.42 * _win(r2, 0.010, 0.019, 0.003) * _smooth((-0.004 - dz2) / 0.004) * _win(ax, 0.014, 0.046, 0.006) * front * head,
        r2 / 0.004 + lr, 0.05, 1.3 * _win(r2, 0.0, 0.024, 0.005) * _smooth(-dz2 / 0.004) * head)
    # ほうれい線(小鼻の横から口角の外へ。1 本の溝。年齢とともに下へ伸びる)
    d, t = _polyline(ax, z, _NASOLABIAL)
    # 重みは小鼻の横(折れ線の始まり)で 0 から立ち上げる(始まりで重みが残ると、折れ線の端のまわりに丸い重みが付き、
    # 小鼻の上に短い溝と光る粒が出た)
    put(1.3 * _win(np.abs(d), 0.0, 0.0025, 0.002) * _win(t, 0.12, 0.9, 0.12) * front * head, d / 0.008 + 0.5 + lr,
        0.12 + 0.35 * t, 2.0 * _win(np.abs(d), 0.0, 0.004, 0.004) * _win(t, 0.0, 1.0, 0.1) * head, 0.3)
    # 口角から下の溝(マリオネットの線)は、別の場所にしない。ほうれい線の下の端(口角の外から顎の横へ伸びる所)が
    # その役をする。別の場所にすると、ほうれい線から 4〜6 mm しか離れず、面の大きさ(4〜5 mm)では受け持ちを
    # 分けられなかった(口角の溝の頂点は 8 個しか残らず、境の面でほうれい線の下の端の重みが消えた)
    # 口のまわりの縦じわ(上唇の上と下唇の下。周期 3.6 mm)
    lipv = _win(ax, 0.0, 0.019, 0.006) * _smooth((-0.125 - y) / 0.02) * head
    put(0.45 * _win(z, 1.4960, 1.505, 0.002) * lipv, x / 0.0036, 0.50, 1.6 * _win(z, 1.4955, 1.5065, 0.003) * lipv)
    put(0.35 * _win(z, 1.4585, 1.466, 0.002) * lipv, x / 0.0036 + 0.3, 0.55, 1.6 * _win(z, 1.4575, 1.467, 0.002) * lipv)
    # 頬の縦のしわ(高齢。口の横の 2〜3 本の弧。周期 8 mm)
    put(0.3 * _win(ax, 0.040, 0.056, 0.006) * _win(z, 1.470, 1.508, 0.010) * _smooth((-0.075 - y) / 0.03) * head,
        (ax + 0.25 * (z - 1.49)) / 0.008 + lr, 0.55,
        0.8 * _win(ax, 0.040, 0.060, 0.010) * _win(z, 1.465, 1.515, 0.012) * head)
    # 首の横じわ(周期 16 mm。11 mm では木目に見えた)
    put(0.6 * _win(z, 1.350, 1.428, 0.012) * _smooth((0.0 - y) / 0.03) * _win(ax, 0.0, 0.06, 0.02), z / 0.016, 0.25,
        _win(z, 1.30, 1.446, 0.004))
    W = np.stack([s[0] for s in zs])
    R = np.stack([s[3] for s in zs])
    owner = np.where(R.max(0) > 0.0, R.argmax(0), -1).astype(np.int32)
    mixed, f = None, None
    if faces is not None and len(faces):
        f = np.asarray(faces)
        f = np.where(f < 0, f[:, :1], f)                      # 三角形の 4 つ目は 1 つ目で埋める
        for _ in range(16):
            o = owner[f]
            mixed = (o != o[:, :1]).any(1)
            fm, om = f[mixed], o[mixed]
            wm = np.where(om >= 0, W[np.maximum(om, 0), fm], 0.0)         # 頂点ごとの、自分の場所の重み
            top = wm.max(1)
            lead = om[np.arange(len(fm)), wm.argmax(1)]       # 面の中で重みがいちばん大きい頂点の場所
            # 重みのない頂点(と、いちばん大きい重みの半分より小さい頂点)を、その場所の受け持ちに入れる
            take = (om != lead[:, None]) & (wm <= np.maximum(0.02, 0.5 * top)[:, None]) & (top > 0.02)[:, None]
            if not take.any():
                break
            owner[fm[take]] = np.broadcast_to(lead[:, None], fm.shape)[take]
        o = owner[f]
        mixed = (o != o[:, :1]).any(1)
    u, w, on, k = (np.zeros(n, np.float32) for _ in range(4))
    for i, (wz, pz, oz, _rz, kz) in enumerate(zs):
        sel = owner == i
        u[sel], w[sel], on[sel], k[sel] = pz[sel], wz[sel], oz[sel], kz
    if mixed is not None:
        w[f[mixed].ravel()] = 0.0
    elif edges is not None and len(edges):
        e = np.asarray(edges)
        cut = owner[e[:, 0]] != owner[e[:, 1]]
        w[e[cut].ravel()] = 0.0
    return (u, w, on, k, owner) if with_owner else (u, w, on, k)


def _faces(me):
    """面ごとの頂点の番号を (m, 4) で返す(三角形は最後が −1。5 角形より多い面は初めの 4 つ)。"""
    m = len(me.polygons)
    start = np.zeros(m, np.int32)
    total = np.zeros(m, np.int32)
    me.polygons.foreach_get("loop_start", start)
    me.polygons.foreach_get("loop_total", total)
    lv = np.zeros(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", lv)
    out = np.full((m, 4), -1, np.int32)
    for j in range(4):
        ok = total > j
        out[ok, j] = lv[start[ok] + j]
    return out


def _write_attr(obj, name, values):
    me = obj.data
    a = me.attributes.get(name)
    if a is not None and (a.domain != "POINT" or a.data_type != "FLOAT"):
        me.attributes.remove(a)
        a = None
    if a is None:
        a = me.attributes.new(name, "FLOAT", "POINT")
    a.data.foreach_set("value", np.asarray(values, np.float32))


def fit_lips(obj, fit=True):
    """唇の重み(skc_lips、skc_lip_upper)だけを作り直す。fit が真なら、縁を今の形に合わせる(lip_border_shift)。
    MPFB の頂点グループ lips は、形を変えても同じ頂点を指すので、薄い唇の顔では、縁が肌の上へ 5 mm ほどはみ出す。
    偽なら、頂点グループの縁のまま(元の作り)。頂点グループ lips の無い体では何もしない。返り値は、作り直したか。"""
    if not is_hm08(obj):
        return False
    lips = _group(obj, ("lips",))
    if lips is None:
        return False
    co = _basis(obj).copy()
    co[:, 2] -= float(co[:, 2].min()) + 0.02414
    me = obj.data
    edges = np.zeros(len(me.edges) * 2, np.int32)
    me.edges.foreach_get("vertices", edges)
    lips = lip_depth(co, lips, edges.reshape(-1, 2), shape=shape_now(obj) if fit else None)
    _write(obj, "skc_lips", lips)
    _write(obj, "skc_lip_upper", lip_upper(co, lips))
    return True


def ensure(obj, force=False, lip_fit=False):
    """場所の頂点グループとしわの向きの属性を用意する。返り値は {名前: 重みのある頂点の数(今あるものは -1)}。
    hm08 でなければ今あるものだけを返す。lip_fit が真なら、唇の縁を今の形に合わせる(fit_lips)。"""
    have = {n: -1 for n in ATTRS if obj.vertex_groups.get(n) is not None}
    if not is_hm08(obj):
        return have
    if (not force and len(have) == len(ATTRS) and obj.data.attributes.get(FUZZ_ATTR) is not None
            and all(obj.data.attributes.get(a) is not None for a in WRINKLE_ATTRS)):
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
    me = obj.data
    edges = np.zeros(len(me.edges) * 2, np.int32)
    me.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    lips = _group(obj, ("lips",))
    if lips is None:
        lips = _smooth(_blob(co, _LIPS["c"], _LIPS["r"], _LIPS["y"]) * 1.6 - 0.3)
    else:
        lips = lip_depth(co, lips, edges, shape=shape_now(obj) if lip_fit else None)
    ears = _group(obj, ("ears",))
    if ears is None:
        ears = ((np.abs(co[:, 0]) > 0.071) & (co[:, 2] > 1.50) & (co[:, 2] < 1.56) & (co[:, 1] < -0.015)
                & (co[:, 1] > -0.085)).astype(np.float32)
    nails = _group(obj, ("fingernails", "toenails"))
    if nails is None:
        nails = np.zeros(len(co), np.float32)
    body = _group(obj, ("body",))
    for name, w in (("skc_lips", lips), ("skc_lip_upper", lip_upper(co, lips)), ("skc_ear", ears),
                    ("skc_nail", nails), ("skc_beard", beard_density(co, lips, ears, body))):
        _write(obj, name, w)
        out[name] = int((w > 0.05).sum())
    for name, vals in zip(WRINKLE_ATTRS, wrinkle_fields(co, faces=_faces(me))):
        _write_attr(obj, name, vals)
    _write_attr(obj, FUZZ_ATTR, fuzz_density(co, lips, ears, body))
    return out


def clear(obj):
    for name in ATTRS:
        g = obj.vertex_groups.get(name)
        if g is not None:
            obj.vertex_groups.remove(g)
    for name in WRINKLE_ATTRS + (FUZZ_ATTR,):
        a = obj.data.attributes.get(name)
        if a is not None:
            obj.data.attributes.remove(a)
