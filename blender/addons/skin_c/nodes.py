"""SkinC の材質の節点グループを組み立てる。

作り:
  - 模様はすべて「元の形の上の位置(mm)」で作る。入力 Position に、変形の前の位置を書いた頂点の属性 skc_rest を
    つなぐ(api.apply が書く)。骨や表情で動かしても模様が流れない。大きさは実寸(毛穴の間隔 0.8 mm など)。
    Generated 座標は使わない(face_c の頭ではゆがんだ升目になった。tmp/skin_c/t0/dbgc_all.png)。
  - 色は、メラニン(横)と血(縦)の色の表(biophys.build_lut の絵)を引く。場所の重み、まだら、そばかす、しみ、ほくろは
    メラニンと血の量を動かす(色そのものは塗らない)。唇とまぶたは、表皮の薄い表と混ぜる。
  - 凹凸は高さ(mm)で作り、Bump の法線にする。肌の色の陰には細かい凹凸を弱く、照りには全部出す
    (肌の中で散る光は細かい凹凸をぼかす。tools/real_portrait/skin_body.py の split_diffuse_normal で確かめた作り)。
  - 照りは、広い照り(角質)と鋭い照り(皮脂の膜。Coat)の 2 つ。毛穴と溝の中は照りを下げ、粗くする。
"""
import bpy

from . import biophys, params

GROUP = "SkinC"
VERSION = 32
LUT = "SkinC LUT"
LUT_THIN = "SkinC LUT Thin"
LUT_N = 64

# ---- 接写の細部(入り切り。api.apply(closeup=True))----
# 切のとき(既定)は、高さを Bump の法線にする。顔全体から胸像までの距離では、これで足りる。
# 入のときは、別の節点グループ GROUP_CLOSEUP を使い、高さを本物の形の変位に回す(api が Displacement 節点と、描く画素に
# 合わせた細分化を足す)。法線だけの凹凸は、接写で「面に描いた模様」に見えるため。きめと唇の筋の模様も、接写に耐える
# 作りに替える(値は、依頼者のモデルの接写を、依頼者と見比べて決めた。2026-12-11〜12)
GROUP_CLOSEUP = "SkinC Closeup"
CLOSEUP_GAIN = 1.2            # 高さ(mm)を形の変位にするときの倍率
# きめ: 元の模様(同じ大きさ・同じ高さの升目)を変位で立てると、網目のタイツをかぶったように見えた。升目を不ぞろいの
# 多角形にし、皮丘ごとに高さを変え、溝の深さを場所ごとに変える
CLOSEUP_MICRO = {"warp_len": 5.0, "warp": 1.6, "stretch": 0.55, "stretch2": 0.7, "cell": 0.55, "cell2": 1.5, "rand": 1.0,
                 "groove": 0.2, "lm0": 0.25, "lm1": 0.6, "line_w": 0.07, "amp_len": 5.0, "amp_var": 1.6,
                 "cell_var": 0.02, "plateau": 0.025, "cell_off": 0.004, "line": 0.035, "hill": 0.04, "grain": 0.006}
# 唇: 実際の唇の筋は、幅 0.1 mm ほどの細い割れ目で、枝分かれして横の筋とつながり、細長い升目(縦横 1:3 ほど)の網に
# なる。口の合わせ目に直角に走り、波打たない。面は細かくざらつき、照りは小さな点に砕ける。太く丸い畝が波打つ作りは
# 「しわに違和感」、鋭く強い照りは「リップグロスを塗ったよう」と言われた(依頼者)。何も塗っていない唇に合わせる
CLOSEUP_LIP = {"blur": 0.08, "rim": 0.45, "rim_d": 0.4, "warp_len": 3.0, "warp": 0.5, "uv": 12.0, "fan": 0.3,
               "w1": 0.45, "zs": 0.17, "g1": 0.2, "w2": 1.5, "zs2": 0.06, "g2": 0.10, "vary": 0.9,
               "d1": 0.03, "d2": 0.06, "mg": 0.012, "mg_len": 0.15, "upk": 0.3, "streak": 0.10, "gcol": 0.12,
               "blood": 0.12, "thin": 0.4, "rough": 0.0, "gloss": 0.6, "crough": 0.30}

_SOCK = {"F": "NodeSocketFloat", "Z": "NodeSocketFloat", "C": "NodeSocketColor", "V": "NodeSocketVector",
         "P": "NodeSocketVector", "A": "NodeSocketFloat"}


# ---- 色の表の絵 ---------------------------------------------------------------
def ensure_lut(force=False):
    """色の表の絵(普通の表皮、薄い表皮)を作る。あれば使う。場面に埋め込む(pack)。"""
    import numpy as np
    out = []
    for name, kw in ((LUT, {}), (LUT_THIN, {"epidermis_mm": biophys.THIN_MM, "carotene": 0.2, "blood_gain": 1.6})):
        img = bpy.data.images.get(name)
        if img is not None and not force and img.size[0] == LUT_N and img.get("skin_c_version") == VERSION:
            out.append(img)
            continue
        if img is None:
            img = bpy.data.images.new(name, LUT_N, LUT_N, alpha=False, float_buffer=True)
        # 色空間は画素を入れる前に決める(後で変えると、作った絵が初期の黒に作り直される)
        img.colorspace_settings.name = "Non-Color"
        lut = biophys.build_lut(LUT_N, **kw)
        rgba = np.ones((LUT_N, LUT_N, 4), np.float32)
        rgba[..., :3] = lut
        img.pixels.foreach_set(rgba.ravel())
        img.update()
        img["skin_c_version"] = VERSION
        img.use_fake_user = True
        try:
            img.pack()
        except RuntimeError:
            pass
        out.append(img)
    return out


# ---- 節点を足す道具 -----------------------------------------------------------
class Graph:
    """節点の木に節点を足す。引数は数・組(ベクトル、色)・ソケットのどれでもよい。返り値は出力のソケット。"""

    def __init__(self, tree):
        self.t = tree
        self.frame = None
        self._gin = {}

    def section(self, title):
        f = self.t.nodes.new("NodeFrame")
        f.label = title
        f.label_size = 28
        self.frame = f
        return f

    def node(self, kind, **props):
        n = self.t.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        n.parent = self.frame
        return n

    def put(self, sock, val):
        if val is None:
            return
        if isinstance(val, bpy.types.NodeSocket):
            self.t.links.new(val, sock)
        elif isinstance(val, (tuple, list)):
            dv = sock.default_value
            for i in range(min(len(val), len(dv))):
                dv[i] = val[i]
        else:
            sock.default_value = val

    def inp(self, name):
        key = self.frame
        n = self._gin.get(key)
        if n is None:
            n = self.node("NodeGroupInput")
            self._gin[key] = n
        return n.outputs[name]

    # 数
    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            self.put(n.inputs[i], v)
        return n.outputs[0]

    def add(self, *xs):
        out = xs[0]
        for x in xs[1:]:
            out = self.math("ADD", out, x)
        return out

    def mul(self, *xs):
        out = xs[0]
        for x in xs[1:]:
            out = self.math("MULTIPLY", out, x)
        return out

    def sub(self, a, b):
        return self.math("SUBTRACT", a, b)

    def div(self, a, b):
        return self.math("DIVIDE", a, b)

    def clamp01(self, x):
        return self.math("ADD", x, 0.0, clamp=True)

    def madd(self, a, b, c):
        return self.math("MULTIPLY_ADD", a, b, c)

    def inv(self, x):
        return self.math("SUBTRACT", 1.0, x)

    def mx(self, a, b):
        return self.math("MAXIMUM", a, b)

    def mn(self, a, b):
        return self.math("MINIMUM", a, b)

    def mix(self, t, a, b):
        """a と b を、割合 t(0〜1 に収める)で混ぜる: a + (b − a) t。

        Mix 節点は使わない。Blender は、割合が定数(つながっていない入力や、定数だけから計算した値)でちょうど 0 か 1 の
        Mix(数とベクトル)を省いて、別のシェーダーを作る。つまみを動かして、ある入力が 0 や 1 をまたぐたびに、EEVEE の
        組み立て直し(1 回 約 10 秒。その間は肌が白い)が起きた(肌の色 0.22 → 0.9、年齢 22 → 8 など)。数の節点だけで
        作れば、どの値でも同じシェーダーになる。色の Mix(mixc)は省かれないので、そのまま使う。"""
        return self.madd(self.clamp01(t), self.sub(b, a), a)

    def mixc(self, t, a, b, blend="MIX"):
        n = self.node("ShaderNodeMix", data_type="RGBA", blend_type=blend, clamp_factor=True)
        self.put(n.inputs[0], t)
        self.put(n.inputs[6], a)
        self.put(n.inputs[7], b)
        return n.outputs[2]

    def mixv(self, t, a, b):
        """ベクトル a と b を、割合 t(0〜1 に収める)で混ぜる: a + (b − a) t(Mix 節点を使わない理由は mix と同じ)。"""
        return self.vmath("ADD", a, self.vmath("SCALE", self.vmath("SUBTRACT", b, a), scale=self.clamp01(t)))

    def smooth(self, x, e0, e1):
        """e0 で 0、e1 で 1 のなめらかな段(e0 > e1 なら逆向き)。"""
        n = self.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP", clamp=True)
        self.put(n.inputs[0], x)
        self.put(n.inputs[1], e0)
        self.put(n.inputs[2], e1)
        return n.outputs[0]

    def centered(self, x):
        """0〜1 を −1〜1 に。"""
        return self.madd(x, 2.0, -1.0)

    # ベクトル
    def vmath(self, op, a, b=None, scale=None, out=0):
        """out は出力の番号(0 ベクトル、1 数。内積や長さは 1)。"""
        n = self.node("ShaderNodeVectorMath", operation=op)
        self.put(n.inputs[0], a)
        if b is not None:
            self.put(n.inputs[1], b)
        if scale is not None:
            self.put(n.inputs[3], scale)
        return n.outputs[out]

    def offset(self, v, o):
        return self.vmath("ADD", v, o)

    def rotate(self, v, euler):
        n = self.node("ShaderNodeVectorRotate", rotation_type="EULER_XYZ")
        self.put(n.inputs["Vector"], v)
        self.put(n.inputs["Rotation"], euler)
        return n.outputs[0]

    def sep(self, v):
        n = self.node("ShaderNodeSeparateXYZ")
        self.put(n.inputs[0], v)
        return n.outputs[0], n.outputs[1], n.outputs[2]

    def comb(self, x, y, z=0.0):
        n = self.node("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            self.put(n.inputs[i], v)
        return n.outputs[0]

    # 模様
    def noise(self, vec, scale, detail=2.0, rough=0.5, out="Factor", dist=0.0):
        n = self.node("ShaderNodeTexNoise", noise_dimensions="3D")
        self.put(n.inputs["Vector"], vec)
        self.put(n.inputs["Scale"], scale)
        self.put(n.inputs["Detail"], detail)
        self.put(n.inputs["Roughness"], rough)
        self.put(n.inputs["Distortion"], dist)
        return n.outputs[out]

    def voronoi(self, vec, scale, feature="F1", rand=1.0):
        n = self.node("ShaderNodeTexVoronoi", voronoi_dimensions="3D", feature=feature)
        self.put(n.inputs["Vector"], vec)
        self.put(n.inputs["Scale"], scale)
        self.put(n.inputs["Randomness"], rand)
        return n

    def arrange(self):
        """節点を、出力からの深さの列に並べる(見やすさのため)。"""
        t = self.t
        depth = {}
        outs = [n for n in t.nodes if n.bl_idname == "NodeGroupOutput"]
        stack = [(n, 0) for n in outs]
        while stack:
            n, d = stack.pop()
            if depth.get(n.name, -1) >= d:
                continue
            depth[n.name] = d
            for s in n.inputs:
                for l in s.links:
                    stack.append((l.from_node, d + 1))
        rows = {}
        for n in t.nodes:
            if n.bl_idname == "NodeFrame":
                continue
            d = depth.get(n.name, 0)
            k = rows.get(d, 0)
            rows[d] = k + 1
            n.parent = None
            n.location = (-d * 220.0, -k * 190.0)
            n.hide = n.bl_idname not in ("NodeGroupOutput", "ShaderNodeBsdfPrincipled", "ShaderNodeTexImage")
        for n in t.nodes:
            if n.bl_idname == "NodeGroupInput":
                for s in n.outputs:
                    s.hide = not s.is_linked
        for n in [n for n in t.nodes if n.bl_idname == "NodeFrame"]:
            t.nodes.remove(n)


# ---- 入出力 -------------------------------------------------------------------
def _interface(g):
    it = g.interface
    it.new_socket(name="BSDF", in_out="OUTPUT", socket_type="NodeSocketShader")
    for nm, st in (("Height", "NodeSocketFloat"), ("Albedo", "NodeSocketColor"), ("Roughness", "NodeSocketFloat"),
                   ("Normal", "NodeSocketVector")):
        it.new_socket(name=nm, in_out="OUTPUT", socket_type=st)
    panels = {key: it.new_panel(f"{key} / {ja}", default_closed=key in ("Zones", "Setup")) for key, ja in params.PANELS}
    for name, kind, default, lo, hi, panel, ja, desc in params.INPUTS:
        s = it.new_socket(name=name, in_out="INPUT", socket_type=_SOCK[kind], parent=panels[panel])
        s.description = f"{ja}。{desc}" if desc else ja
        if kind in ("F", "Z"):
            s.default_value = default
            s.min_value, s.max_value = lo, hi
            if lo == 0.0 and hi == 1.0:
                s.subtype = "FACTOR"
            if kind == "Z":
                s.hide_value = True
        elif kind == "A":
            s.default_value = default
            s.hide_value = True
        else:
            s.default_value = default
            if kind == "P":
                s.hide_value = True


# ---- 版を上げるときの引き継ぎ ---------------------------------------------------
def _snapshot_users(tree):
    """tree を使っているグループ節点の、入力の値とつなぎを名前で控える。

    節点グループを差し替えると(user_remap)、Blender は入力を名前でなく識別子(作った順の番号)で引き継ぐ。入力を
    一覧の途中に足した版へ上げると、値とつなぎが 1 つずつずれる(場所の重みの属性が隣の入力につながる)。
    名前で控えておき、差し替えた後に _restore_users で戻す。"""
    out = []
    owners = [m.node_tree for m in bpy.data.materials if m.node_tree is not None]
    owners += [g for g in bpy.data.node_groups if g != tree and g.bl_idname == "ShaderNodeTree"]
    for nt in owners:
        for n in nt.nodes:
            if n.bl_idname != "ShaderNodeGroup" or n.node_tree != tree:
                continue
            vals, ins, outs = {}, [], []
            for s in n.inputs:
                if s.is_linked:
                    ins += [(l.from_node.name, list(l.from_node.outputs).index(l.from_socket), s.name) for l in s.links]
                elif hasattr(s, "default_value"):
                    v = s.default_value
                    vals[s.name] = v if isinstance(v, (int, float)) else tuple(v)
            for s in n.outputs:
                outs += [(s.name, l.to_node.name, list(l.to_node.inputs).index(l.to_socket)) for l in s.links]
            out.append((nt, n.name, vals, ins, outs))
    return out


def _restore_users(snap, tree):
    """差し替えた後のグループ節点に、控えた値とつなぎを名前で戻す。新しく増えた入力は既定の値にする。"""
    defaults = {s.name: s.default_value for s in tree.interface.items_tree
                if s.item_type == "SOCKET" and s.in_out == "INPUT" and hasattr(s, "default_value")}
    for nt, node_name, vals, ins, outs in snap:
        n = nt.nodes[node_name]
        for s in list(n.inputs) + list(n.outputs):
            for l in list(s.links):
                nt.links.remove(l)
        for frm, idx, name in ins:
            s = n.inputs.get(name)
            if s is not None and frm in nt.nodes:
                nt.links.new(nt.nodes[frm].outputs[idx], s)
        for name, to, idx in outs:
            s = n.outputs.get(name)
            if s is not None and to in nt.nodes:
                nt.links.new(s, nt.nodes[to].inputs[idx])
        for s in n.inputs:
            if s.is_linked or not hasattr(s, "default_value"):
                continue
            v = vals.get(s.name, defaults.get(s.name))
            if v is None:
                continue
            if isinstance(v, (int, float)):
                s.default_value = v
            else:
                for i in range(min(len(v), len(s.default_value))):
                    s.default_value[i] = v[i]


# ---- 本体 ---------------------------------------------------------------------
def build_group(name=None, closeup=False):
    """節点グループを作って返す(同じ名前があれば作り直す)。closeup が真なら、接写の細部の作り(GROUP_CLOSEUP)。"""
    if name is None:
        name = GROUP_CLOSEUP if closeup else GROUP
    old = bpy.data.node_groups.get(name)
    g = bpy.data.node_groups.new(name, "ShaderNodeTree")
    g["skin_c_version"] = VERSION
    _interface(g)
    lut, lut_thin = ensure_lut()
    G = Graph(g)

    # ---- 座標(元の形の上の位置 mm)----
    G.section("座標")
    mm = G.math("MULTIPLY", G.inp("Scale"), 1000.0)
    p0 = G.vmath("SCALE", G.inp("Position"), scale=mm)
    seedv = G.vmath("SCALE", (127.1, 311.7, 74.7), scale=G.inp("Seed"))
    P = G.vmath("ADD", p0, seedv)

    def zin(n):
        return G.inp(n)

    # ---- 場所の重み ----
    G.section("場所")
    cheek, nose, forehead, chin = zin("Zone Cheek"), zin("Zone Nose"), zin("Zone Forehead"), zin("Zone Chin")
    eye, under, lipw, ear, nail = zin("Zone Eye"), zin("Zone Under Eye"), zin("Zone Lips"), zin("Zone Ear"), zin("Zone Nail")
    lip_up = zin("Zone Lip Upper")
    beard = zin("Zone Beard")
    # 唇: 重み 0.5 が縁(肌との境)、1 が奥(口の合わせ目の側)。zones.lip_depth が作る。重みをそのまま色に使うと、
    # 唇の色が縁の外へ 2〜3 mm にじんで口紅に見えた(確かめ役 i06)。縁は、縦に長い帯と細かい雑音でずらす(まっすぐな
    # 縁は口紅の輪郭に見える)。境のぼけの幅は、若い唇で狭く(0.025)、縦じわの多い高齢の唇で広い(0.08)。
    # 色は縁で 7 割、3.5 mm ほど奥で全部出る(lip_amt)。縁まで同じ濃さの唇は口紅に見え(確かめ役 r2_2)、縁で半分・
    # 5 mm かけて濃くすると「輪郭がぼけ」と言われた(確かめ役 r2_4)
    LX = dict(CLOSEUP_LIP) if closeup else {}                 # 接写の細部の唇の値(空なら元の作り)
    ln = G.centered(G.noise(G.vmath("MULTIPLY", P, (1.0, 1.0, 0.12)), 1 / 0.7, 2.0, 0.5))   # 上下に長い雑音(唇の縦の筋)
    lstreak = G.centered(G.noise(G.vmath("MULTIPLY", G.offset(P, (71.0, 3.0, 0.0)), (1.0, 1.0, 0.15)), 1 / 1.6, 2.0, 0.55))
    lgrain = G.centered(G.noise(G.offset(P, (15.0, 3.0, 44.0)), 1 / 0.7, 2.0, 0.5))
    ljit = G.mul(G.add(G.mul(lstreak, 0.5), G.mul(lgrain, 0.5)), G.madd(G.inp("Lip Lines"), 0.06, 0.02))
    # 境のぼけは、若い唇でも 0.4 mm ほど(重みで ±0.04)。±0.012(0.1 mm)では、どの確かめ役にも「唇の縁が線で分かれる」
    # 「肌との境がくっきり」と言われた(r2_6〜r3_5)
    lblur = G.mx(G.madd(G.inp("Lip Lines"), 0.05, -0.02), LX.get("blur", 0.04))
    # 色の出る境は、縁(0.5)のすぐ外(0.455)。0.39 では、唇の色が縁の外へ 1 mm ほど出て、肌の中で散って「輪郭の外に
    # 薄いピンクのにじみ」になった(確かめ役 r2_5)
    lips = G.smooth(G.add(lipw, ljit), G.sub(0.455, lblur), G.add(0.455, lblur))
    lip_d = G.clamp01(G.madd(lipw, 2.0, -1.0))                    # 縁からの奥行き 0〜1
    _rim = LX.get("rim", 0.6)
    lip_amt = G.mul(lips, G.madd(G.smooth(lip_d, 0.0, LX.get("rim_d", 0.35)), 1.0 - _rim, _rim))   # 唇の色の出かた(縁 0.6 → 奥 1)
    # 縦じわ: 細かい筋(ln の谷)と、まばらで深い筋(1.6 mm の帯の谷)。深さは 2.5 mm の雑音で強弱をつける
    lip_lines = G.smooth(G.math("ABSOLUTE", ln), 0.3, 0.0)
    lip_deep = G.smooth(G.math("ABSOLUTE", lstreak), 0.16, 0.0)
    lip_vary = G.madd(G.noise(G.offset(P, (55.0, 23.0, 91.0)), 1 / 2.5, 2.0, 0.5), 1.4, 0.3)       # 0.3〜1.7
    if LX:
        # 細い割れ目の網(細長い升目の縁が溝)。細かい升目と、まばらで深い溝
        wvl = G.noise(G.offset(P, (5.0, 9.0, 2.0)), 1 / LX.get("warp_len", 4.0), 2.0, 0.5, out="Color")
        pl = G.vmath("ADD", P, G.vmath("SCALE", G.vmath("SUBTRACT", wvl, (0.5, 0.5, 0.5)), scale=LX.get("warp", 1.5)))
        if LX.get("uv"):
            # 唇の面に沿った座標: 横は x(合わせ目へ向かって扇の形に寄せる)、縦は縁からの奥行き。筋が、面の傾きに
            # 関わらず合わせ目に直角に走る(高さの方向に伸ばすと、面が上を向いた上唇で升目が角ばった多角形に崩れた)。
            # 奥行きの縮尺は、唇の厚みで変わる(厚い唇では升目が縦に長くなる)
            pl = G.comb(G.mul(G.sep(pl)[0], G.madd(lip_d, LX.get("fan", 0.0), 1.0)), 0.0, G.mul(lip_d, LX["uv"]))
        v1 = G.voronoi(G.vmath("MULTIPLY", pl, (1.0, 0.5, LX.get("zs", 0.07))), 1 / LX.get("w1", 0.8),
                       feature="DISTANCE_TO_EDGE", rand=1.0)
        v2 = G.voronoi(G.vmath("MULTIPLY", G.offset(pl, (71.0, 3.0, 0.0)), (1.0, 0.5, LX.get("zs2", 0.05))),
                       1 / LX.get("w2", 2.4), feature="DISTANCE_TO_EDGE", rand=1.0)
        lip_lines = G.smooth(v1.outputs["Distance"], LX.get("g1", 0.30), 0.0)
        lip_deep = G.smooth(v2.outputs["Distance"], LX.get("g2", 0.16), 0.0)
        lip_vary = G.madd(G.noise(G.offset(P, (55.0, 23.0, 91.0)), 1 / 2.5, 2.0, 0.5), LX.get("vary", 0.9), 1.0 - 0.5 * LX.get("vary", 0.9))
        lip_mg = G.centered(G.noise(G.offset(P, (3.0, 8.0, 1.0)), 1 / LX["mg_len"], 2.0, 0.5))    # 唇の面の細かいざらつき
    lip_cr = G.mul(G.add(G.mul(lip_lines, 0.5), lip_deep), lip_vary)          # 筋の量(色と照りに使う)
    not_lips = G.inv(lips)

    # ---- しわ(向きのある溝)----
    # 頂点の属性の位相(しわを横切る向きに、しわ 1 本ごとに 1 増える)から作る。溝は位相の等高線に沿って走る。
    # 場所ごとの出はじめ(Onset)を超えた分だけ出て、全体は Wrinkles に比例して深くなる。
    # 等間隔で同じ深さの線は、木目・指紋・櫛・罫線に見えた(確かめ役 i02、r2_2)。1 本ごとに位置・揺れ・深さ・幅・
    # 年の取り方を変え、何本かはごく浅くし、途中で途切れさせる
    G.section("しわ")
    wu, ww, won, wk = (G.inp("Wrinkle Phase"), G.inp("Wrinkle Weight"), G.inp("Wrinkle Onset"),
                       G.inp("Wrinkle Warp"))
    # 波打ち: 全部のしわに同じに掛かる、ゆるい大きな曲がり(22 mm)と細かい揺れ(4 mm)。番号を数える前に掛けるので
    # 線は切れない。12 mm で 1/4 周期ずらすと、額と首の線が波打つ帯に見えた(確かめ役 i06、r2_1)
    wwarp = G.mul(G.add(G.mul(G.centered(G.noise(G.offset(P, (5.0, 41.0, 77.0)), 1 / 22.0, 1.0, 0.5)), 0.24),
                        G.mul(G.centered(G.noise(G.offset(P, (31.0, 7.0, 55.0)), 1 / 4.0, 1.0, 0.5)), 0.035)), wk)
    wph = G.add(wu, wwarp)
    wf = G.math("FRACT", wph)
    wcell = G.math("FLOOR", wph)

    def line_rand(mul, add):
        """しわ 1 本ごとの乱数(0〜1)。"""
        n = G.node("ShaderNodeTexWhiteNoise", noise_dimensions="1D")
        G.put(n.inputs["W"], G.madd(wcell, mul, add))
        return n.outputs["Value"]

    # 1 本ごとの雑音の場所(しわの番号でずらす)。となりの線と別の揺れ・途切れになり、線どうしが平行でなくなる
    pl = G.offset(P, G.vmath("SCALE", (13.1, 7.7, 5.3), scale=wcell))
    wave1 = G.centered(G.noise(G.offset(pl, (25.0, 4.0, 37.0)), 1 / 14.0, 1.0, 0.5))
    # 溝の位置: 1 本ごとのずれ(±0.12)と 1 本ごとのゆるい揺れ(14 mm、±0.04 ほど)。周期の中の 0.3〜0.7 に収める(溝の
    # 裾が升目の境を越えると、そこで線が切れる)。揺れを 9 mm・±0.08 にすると、首と額の線がくねくねした(首は周期が
    # 16 mm と大きいので、同じ割合でも揺れが 1.3 mm になる)
    wc = G.add(0.5, G.mul(wk, G.add(G.mul(G.centered(line_rand(5.13, 3.0)), 0.12), G.mul(wave1, 0.08))))
    ws = G.sub(wf, wc)                                                       # 溝の底からの符号つきの距離(周期)
    wd = G.math("ABSOLUTE", ws)
    line_depth = G.mix(wk, 1.0, G.madd(line_rand(7.31, 0.0), 0.75, 0.45))    # 1 本ごとの深さ 0.45〜1.2
    # まばら: 並んだしわ(乱れの大きい場所)は、4 本に 1 本ほどをごく浅くする(全部の線が出ると罫線・櫛に見えた)
    drop = G.mix(G.smooth(wk, 0.5, 0.9), 1.0, G.madd(G.smooth(line_rand(9.07, 31.0), 0.08, 0.32), 0.7, 0.3))
    # 溝の半分の幅(周期の 9〜22%)。14〜26% では、額と首の横じわが「太さがそろって段々に見える」と言われた
    # (確かめ役 r2_5。首は周期が 16 mm なので、溝の幅が 4.5〜8 mm あった)
    half = G.mix(wk, 0.20, G.madd(line_rand(2.77, 17.0), 0.13, 0.09))
    # 途切れ: 1 本ごとに別の雑音(11 mm)で、途中で浅くなって消える
    fade = G.noise(G.offset(pl, (88.0, 12.0, 6.0)), 1 / 11.0, 1.0, 0.5)
    wbreak = G.mix(wk, 1.0, G.clamp01(G.madd(fade, 3.2, -0.75)))
    # 線に沿った深さの強弱(5 mm の雑音で 0.65〜1.35 倍)。1 本の線が端から端まで同じ深さだと、罫線・段に見える
    walong = G.mix(wk, 1.0, G.madd(G.noise(G.offset(pl, (3.0, 61.0, 29.0)), 1 / 5.0, 1.0, 0.5), 1.4, 0.3))
    # 1 本ごとの年の取り方(出はじめと、外へ伸びる長さが変わる)。Wrinkles の 0.75〜1.25 倍で出はじめを比べる
    wlvl = G.mul(G.inp("Wrinkles"), G.mix(wk, 1.0, G.madd(line_rand(3.17, 11.0), 0.5, 0.75)))
    wbase = G.mul(G.smooth(G.inp("Wrinkles"), won, G.add(won, 0.5)), G.inp("Wrinkles"))
    # 深さは Wrinkles に比例より少し急に増やす(0.65 + 0.6 × Wrinkles 倍。75 歳の顔が 65 歳に見えた。確かめ役 r2_3)
    wamt = G.mul(G.smooth(wlvl, won, G.add(won, 0.5)), G.inp("Wrinkles"), G.madd(G.inp("Wrinkles"), 0.6, 0.65),
                 ww, line_depth, drop, wbreak, walong)
    # 溝の幅を 1 本の中で変える: 線に沿って 7 mm の雑音で変え(式の上は 0.7〜1.3 倍。雑音の値は 0.5 のまわりに
    # 集まるので、実際の振れはこれより小さく、この幅の変化だけでは絵はほとんど変わらない)、浅い所(線の端、途切れる
    # 所)は 0.7 倍まで細くする(端が細く消える)。端から端まで同じ幅の溝は「彫った溝のように幅が一定」「同じ太さの
    # 彫り線」と言われ続けた(確かめ役 r2_5〜r3_8)。溝の形(なだらかな段の底に細い折れ目)は変えない(底の尖った谷
    # だけにすると、「幅のない細い線で、ひっかき傷」と言われた。r3_5)
    # 試したこと(r3_9 の後。確かめ役には見せていない): 雑音の値を引き伸ばして、幅を実際に 0.6〜1.4 倍、深さを
    # 0.5〜1.5 倍に振ると、額の横じわが 5〜7 mm おきにくびれて、数珠つなぎのへこみに見えた。溝の両脇に盛り上がり
    # (溝の深さの 3 割)を足すと、溝に沿って照りの白い線が乗り、額と眉間のしわが二重の線に見えた
    # (tmp/skin_c/r3/try/ss_s5_fh_g.png、ww_s5_fh_g4.png)
    half = G.mul(half, G.mix(wk, 1.0, G.madd(G.noise(G.offset(pl, (57.0, 9.0, 81.0)), 1 / 7.0, 1.0, 0.5), 0.6, 0.7)),
                 G.madd(G.smooth(wamt, 0.03, 0.4), 0.3, 0.7))
    # 溝の形: やわらかい広い溝の底に、細く鋭い折れ目を足す。広い溝だけ(底が丸い)だと、太い紐・血管・彫った溝に見えた
    # (確かめ役 i06、i07、r2_1)。細い折れ目だけにすると、顔全体の構図で、肌に鉛筆で引いた線に見えた(肌の中で散る光が
    # 浅い広いくぼみの陰を消すので、広い溝の陰は色でも足す)。折れ目は深いしわにだけ出す(浅いしわの細い折れ目は、
    # 描いた線・引っかき傷に見えた。確かめ役 r2_2)
    groove = G.smooth(wd, half, 0.0)
    ridge = G.smooth(wd, half, 0.5)                               # 溝と溝の間(盛り上がる所)
    crease = G.mul(G.math("POWER", G.clamp01(G.sub(1.0, G.div(wd, G.mul(half, G.mix(wk, 0.45, 0.28))))), 2.0),
                   G.smooth(wamt, 0.05, 0.35))                    # 幅は溝の 3〜4 割
    wr = G.mul(groove, wamt)
    # ひだ(ほうれい線、口角の溝。乱れの小さい 1 本の溝): 位相の大きい側(頬の側)の肉が、溝へかぶさる段にする。溝だけ
    # だと「細い 1 本の折れ線だけで、周りの肉のたるみと影がない」と言われた(確かめ役 r2_2)。かぶさる側は溝のきわで高く、
    # 4 mm ほどで元の高さへ戻る。反対の側(唇の側)には、やわらかい陰を 3 mm ほど広げる
    fold = G.smooth(wk, 0.38, 0.32)
    wfold = G.mul(G.mn(G.mul(wbase, ww), 1.2), fold)
    pad = G.mul(G.smooth(ws, -0.05, 0.22), G.smooth(ws, 0.5, 0.25))
    # ひだの底の折れ目は深く(ほうれい線が「溝の縁が丸く太く、粘土を押したよう」と言われた。確かめ役 r2_5)。溝の間の
    # 盛り上がりは小さく(並んだしわが段々・波板に見えた)
    h_wr = G.add(G.mul(G.add(G.mul(groove, -1.1), G.mul(crease, G.madd(fold, -0.14, -0.24))), wamt),
                 G.mul(ridge, wbase, ww, 0.08), G.mul(pad, wfold, 0.32))
    # 溝の中の陰(底の折れ目で濃く、両側へ薄れる)。広い溝を一様に暗くすると色の帯に見えた
    # 底の折れ目の暗さは 0.20 → 0.15(高齢の額の「畝の谷が、暗い茶色の線として色で描かれて見える」確かめ役 r3_5)
    # 塗りの陰は、さらに 4 割に(折れ目 0.15 → 0.06、溝 0.18 → 0.072)。その分、溝の中に散らない拡散を混ぜて、壁の向きの
    # 明暗で見せる(材質の節の Subsurface Weight の説明)。額・目尻・口の横・首のしわの見え方の量(1〜7 画素の明暗の
    # 強さ)は、光の側でも影の側でも前の ±5% に収まる(tmp/skin_c/r3/wr_sides.py)
    wshade = G.add(G.mul(G.add(G.mul(crease, 0.06), G.mul(groove, groove, 0.072)), G.mn(wamt, 1.0)),
                   G.mul(G.smooth(ws, -0.42, 0.02), G.smooth(ws, 0.06, -0.02), wfold, 0.13))
    # 小じわ: しわと同じ向きの、間隔も太さも不ぞろいな細い線(位相の 1 次元の雑音の谷)と、斜めに交わる細い線
    fn = G.node("ShaderNodeTexNoise", noise_dimensions="1D")
    G.put(fn.inputs["W"], G.add(G.mul(wu, 2.2), G.mul(wwarp, 2.5), 17.0))
    G.put(fn.inputs["Scale"], 1.0)
    G.put(fn.inputs["Detail"], 1.0)
    fmask = G.clamp01(G.madd(G.noise(G.offset(P, (33.0, 71.0, 9.0)), 1 / 7.0, 2.0, 0.5), 2.2, -0.5))
    # ひだ(ほうれい線)や眉間では出さない(溝に沿った細い平行の線が、櫛でひいた筋に見えた。確かめ役 r2_2)
    fine_dir = G.mul(G.smooth(G.math("ABSOLUTE", G.sub(fn.outputs["Factor"], 0.5)), 0.07, 0.0), G.clamp01(G.mul(ww, 1.5)), fmask,
                     G.smooth(wk, 0.45, 0.7))
    cwarp = G.mul(G.centered(G.noise(G.offset(P, (61.0, 39.0, 18.0)), 1 / 5.0, 2.0, 0.5)), 0.6)
    cn1 = G.node("ShaderNodeTexNoise", noise_dimensions="1D")
    G.put(cn1.inputs["W"], G.add(G.vmath("DOT_PRODUCT", P, (0.26, 0.0, 0.26), out=1), cwarp))
    G.put(cn1.inputs["Detail"], 1.0)
    cn2 = G.node("ShaderNodeTexNoise", noise_dimensions="1D")
    G.put(cn2.inputs["W"], G.add(G.vmath("DOT_PRODUCT", P, (-0.22, 0.0, 0.25), out=1), cwarp, 31.0))
    G.put(cn2.inputs["Detail"], 1.0)
    cmask = G.clamp01(G.madd(G.noise(G.offset(P, (7.0, 19.0, 91.0)), 1 / 9.0, 2.0, 0.5), 2.0, -0.5))
    cross = G.mul(G.add(G.smooth(G.math("ABSOLUTE", G.sub(cn1.outputs["Factor"], 0.5)), 0.045, 0.0),
                        G.smooth(G.math("ABSOLUTE", G.sub(cn2.outputs["Factor"], 0.5)), 0.045, 0.0)),
                  G.inp("Fine Wrinkles"), 0.4, cmask)
    fine_w = G.mul(G.add(fine_dir, cross), not_lips)
    h_fine = G.mul(fine_w, G.inp("Fine Wrinkles"), -0.14)
    # ちりめんじわ(高齢の薄い肌): 斜め下へ流れる細い溝の 2 組が浅い角度で交わり、細長い菱形になる。60 代から出はじめ、
    # 75 歳で全部出る。深いしわの間の面が若い肌のままだと「75 歳の頬が 50 代のなめらかさ」と言われた(確かめ役 r2_3)
    crepe_amt = G.smooth(G.inp("Fine Wrinkles"), 0.45, 1.0)
    # 向きは 16 mm の雑音でゆるく変え(まっすぐ平行だと木目・さざ波に見える)、6 mm の雑音で細かく揺らす
    kwarp = G.add(G.mul(G.centered(G.noise(G.offset(P, (21.0, 57.0, 33.0)), 1 / 6.0, 2.0, 0.5)), 0.9),
                  G.mul(G.centered(G.noise(G.offset(P, (63.0, 9.0, 81.0)), 1 / 16.0, 1.0, 0.5)), 3.0))

    def crepe_lines(vec, off):
        n = G.node("ShaderNodeTexNoise", noise_dimensions="1D")
        G.put(n.inputs["W"], G.add(G.vmath("DOT_PRODUCT", P, vec, out=1), kwarp, off))
        G.put(n.inputs["Scale"], 1.0)
        G.put(n.inputs["Detail"], 1.0)
        return G.smooth(G.math("ABSOLUTE", G.sub(n.outputs["Factor"], 0.5)), 0.10, 0.0)

    # 8 mm の雑音で出る所と出ない所を作り、2.5 mm の雑音で線を短く切る
    kmask = G.mul(G.clamp01(G.madd(G.noise(G.offset(P, (77.0, 13.0, 5.0)), 1 / 8.0, 2.0, 0.5), 2.2, -0.45)),
                  G.clamp01(G.madd(G.noise(G.offset(P, (9.0, 44.0, 71.0)), 1 / 2.5, 2.0, 0.5), 2.6, -0.5)))
    # 目の下と口のまわり(顎)に集め、頬の中央は弱める(頬全体に同じ深さで出ると、布目に見えた。確かめ役 r2_5)
    kzone = G.clamp01(G.sub(G.add(0.65, G.mul(under, 0.6), G.mul(chin, 0.5)),
                            G.add(lips, nail, G.mul(nose, 0.5), G.mul(forehead, 0.3), G.mul(eye, 0.2),
                                  G.mul(cheek, 0.3))))
    crepe = G.mul(G.add(crepe_lines((0.8, 0.0, 0.8), 0.0), G.mul(crepe_lines((0.28, 0.0, 1.0), 41.0), 0.7)),
                  crepe_amt, kmask, kzone)
    h_crepe = G.mul(crepe, -0.14)

    # ---- 色素(メラニン u と血 v)----
    G.section("色素")
    darkf = G.smooth(G.inp("Melanin"), 0.62, 0.85)               # 濃い肌の度合い
    c_tone = G.centered(G.noise(P, 1 / 30.0, 2.0, 0.5))
    c_mid = G.centered(G.noise(G.offset(P, (53.0, 17.0, 91.0)), 1 / 5.0, 3.0, 0.6))
    c_fine = G.centered(G.noise(G.offset(P, (27.0, 63.0, 11.0)), 1 / 1.3, 2.0, 0.5))
    c_grain = G.centered(G.noise(G.offset(P, (3.0, 88.0, 21.0)), 1 / 0.7, 3.0, 0.65))      # 1 mm より細かい色素の粒
    mel = G.add(G.inp("Melanin"), G.mul(G.inp("Tone Variation"),
                                        G.add(G.mul(c_tone, 0.12), G.mul(c_mid, 0.08), G.mul(c_fine, 0.035),
                                              G.mul(c_grain, 0.05))))
    # 場所ごとの濃淡: 額と口のまわり(顎)は濃く、頬と鼻は明るい。濃い肌で差が大きい(濃い肌の顔が「全体が一色で、
    # 額・頬・口まわりの濃淡が足りない」と言われた。確かめ役 r2_4)
    mel = G.add(mel, G.mul(G.inp("Tone Variation"), G.madd(darkf, 1.7, 0.4),
                           G.add(G.mul(forehead, 0.06), G.mul(chin, 0.05), G.mul(cheek, -0.06), G.mul(nose, -0.03))))

    # そばかす: 3.2 mm の升目に 1 つ、半径は乱数、頬と鼻に多い
    warp = G.vmath("SCALE", G.vmath("SUBTRACT", G.noise(P, 1 / 1.2, 1.0, 0.5, out="Color"), (0.5, 0.5, 0.5)), scale=0.9)
    vf = G.voronoi(G.offset(P, warp), 1 / 3.2)
    fr1, fr2, fr3 = G.sep(vf.outputs["Color"])
    cluster = G.smooth(G.noise(G.offset(P, (9.0, 81.0, 33.0)), 1 / 28.0, 1.0, 0.5), 0.35, 0.7)
    zone_f = G.clamp01(G.sub(G.add(0.35, G.mul(cheek, 0.9), G.mul(nose, 0.9), G.mul(forehead, 0.3)),
                             G.add(lips, G.mul(eye, 0.6), nail)))
    dens = G.mul(G.inp("Freckles"), zone_f, G.madd(cluster, 0.65, 0.35))
    present = G.smooth(fr1, dens, G.sub(dens, 0.08))
    rad = G.mul(G.inp("Freckle Size"), G.madd(fr2, 0.2, 0.14))
    freckle = G.mul(G.smooth(vf.outputs["Distance"], rad, G.mul(rad, 0.45)), present)
    mel = G.add(mel, G.mul(freckle, G.madd(fr3, 0.07, 0.11)))

    # しみ(年齢): 小さいもの(9 mm の升目、半径 0.6〜2.2 mm)と大きいもの(19 mm の升目、半径 2〜5 mm)。濃さは 1 つずつ
    # 変え、縁を雑音で崩す。大きさと濃さがそろうと「判で押したよう」に見えた(確かめ役 b0、i01)
    warp2 = G.vmath("SCALE", G.vmath("SUBTRACT", G.noise(P, 1 / 2.2, 2.0, 0.6, out="Color"), (0.5, 0.5, 0.5)), scale=4.0)
    # 試したこと(r3_6): 細かい雑音(2.2 mm の波で ±2 mm)でゆがめ、縁を 0.9 mm の波で崩す今の作りは、縁が尖って
    # 「星形・十字のスタンプ」と言われる(確かめ役 r3_1、r3_5)。しみの大きさほどの波長(4 mm の波で ±1.6 mm)でゆるく
    # ゆがめ、縁の崩しとぼけを半径に比例させると、星形は消えたが、75 歳が「濃い丸い点ばかりで均一。描いた点」と
    # 2 人とも言い、1 人は今の作りを「薄く不ぞろいで、老人の肌に近い」と選んだ。丸くするなら、薄く広い不定形の
    # しみと混ぜる必要がある
    vs = G.voronoi(G.offset(G.offset(P, warp2), (71.0, 13.0, 29.0)), 1 / 9.0)
    s1, s2, s3 = G.sep(vs.outputs["Color"])
    # 日の当たる頬・頬骨・額に多く、眉の陰になる目のまわり、鼻筋、鼻と下唇の陰になる顎は少ない。顔の外(首、耳の
    # まわり。場所の重みがどれも無い所)は、顔の半分にする(担当 G4 の作り。しみが「額・鼻筋・頬・首に均等に散り」と
    # 言われた)
    aspots = G.inp("Age Spots")
    in_face = G.clamp01(G.mul(G.add(cheek, forehead, nose, chin, eye), 2.5))
    zone_s = G.clamp01(G.sub(G.add(0.22, G.mul(in_face, 0.23), G.mul(cheek, 0.6), G.mul(forehead, 0.3), G.mul(under, 0.3)),
                             G.add(lips, nail, G.mul(eye, 0.5), G.mul(chin, 0.2), G.mul(nose, 0.25))))
    # 高齢の度合い(しみの量から。45 歳で 0、日に焼けた 75 歳で 1)。高齢ほど、濃いしみが増える。75 歳と 70 歳が
    # 「しわが深いのに色むらとしみが少なく、色だけ若い」「肌の表面が約 10 歳若い」と言われた(確かめ役 r3_2、fork2 の
    # 直接の比べ)
    sold = G.smooth(aspots, 0.3, 0.95)
    # 濃い肌の年齢のしみは、小さく濃い点が主(数を増やす)。大きいしみは出さない(濃い肌の頬の大きいしみが「濃い灰色の
    # 四角いスタンプ」「灰緑色の汚れ」に見えた。確かめ役 r2_2、fork1_r1_vs_r2)
    # しみの数を 1.5 倍に(60 歳と 70 歳の男性、75 歳の女性が「しみ・色素むらが年齢のわりに少ない」と言われた。確かめ役
    # r2_7、r2_10)。45 歳は、入力 Age Spots を下げて前と同じ数にしてある(params.derive)
    # しみは、集まる所がある(22 mm の雑音で 1〜1.5 倍)。大きいしみが 1 個だけ離れてあると「孤立した 1 個のにじんだ
    # 汚れ」に見えた(確かめ役 r3_1)。ごく小さいしみ(下の tspot)も濃くして、大小を混ぜる(「大きさと濃さがそろって
    # いて、大小の混ざりが無い」r3_1)。半径を小さいほうへ寄せると、見えるしみが減った
    scl = G.madd(G.smooth(G.noise(G.offset(P, (9.0, 55.0, 27.0)), 1 / 22.0, 1.0, 0.5), 0.35, 0.7), 0.5, 1.0)
    sdens = G.mul(aspots, zone_s, G.madd(darkf, 0.7, 1.45), scl)
    spresent = G.smooth(s1, sdens, G.sub(sdens, 0.1))
    # 半径 0.6〜2.2 mm。縁は 0.9 mm の雑音で ±0.9 mm 崩し、半径の 6.5 割をかけてぼかす
    srad = G.madd(s2, 0.17, 0.07)
    sedge = G.madd(G.noise(G.offset(P, (19.0, 3.0, 57.0)), 1 / 0.9, 3.0, 0.65), 0.2, -0.1)
    spot = G.mul(G.smooth(G.add(vs.outputs["Distance"], sedge), srad, G.mul(srad, 0.35)), spresent)
    mel = G.add(mel, G.mul(spot, G.add(G.madd(G.mul(s3, s3), 0.13, 0.03), G.mul(sold, 0.04))))
    # 大きいしみ: 位置のずらしを小さく(細かい雑音で 3 mm もずらすと、縁が星形に尖り「判を押したよう」に見えた。
    # 確かめ役 r3_1)。縁は 5 mm と 1.7 mm の雑音でゆるく崩し、中は 1 mm の雑音で濃淡を付ける(一様な色の斑は汚れに見える)
    vl = G.voronoi(G.offset(G.offset(P, G.vmath("SCALE", warp2, scale=0.5)), (3.0, 87.0, 51.0)), 1 / 19.0)
    l1, l2, l3 = G.sep(vl.outputs["Color"])
    ldens = G.mul(aspots, zone_s, 1.05)
    lrad = G.madd(l2, 0.16, 0.10)
    ledge = G.add(G.madd(G.noise(G.offset(P, (43.0, 9.0, 77.0)), 1 / 1.7, 3.0, 0.65), 0.12, -0.06),
                  G.madd(G.noise(G.offset(P, (15.0, 71.0, 39.0)), 1 / 5.0, 2.0, 0.5), 0.2, -0.1))
    lmot = G.madd(G.noise(G.offset(P, (67.0, 33.0, 5.0)), 1 / 1.0, 2.0, 0.6), 0.9, 0.5)
    lspot = G.mul(G.smooth(G.add(vl.outputs["Distance"], ledge), lrad, G.mul(lrad, 0.3)),
                  G.smooth(l1, ldens, G.sub(ldens, 0.1)), G.inv(darkf), lmot)
    mel = G.add(mel, G.mul(lspot, G.add(G.madd(l3, 0.08, 0.04), G.mul(sold, 0.025))))
    # 薄茶のまだら(光老化の色むら): 5 mm の雑音の山を切り出した、縁のぼけた不ぞろいな形の薄い斑。しみの量とともに出る
    # (担当 R4 の作り)
    dys = G.mul(G.smooth(G.noise(G.offset(P, (15.0, 83.0, 47.0)), 1 / 5.0, 3.0, 0.62), 0.52, 0.72), aspots, zone_s,
                G.inv(G.clamp01(G.add(lips, nail))))
    mel = G.add(mel, G.mul(dys, G.madd(darkf, 0.03, 0.045)))
    # ごく小さいしみ(4.5 mm の升目、半径 0.3〜0.9 mm)。大小と濃淡のある群れにする(高齢の肌に「しみを大小まぜて
    # 増やす」確かめ役 r2_3、r2_4)
    vt = G.voronoi(G.offset(G.offset(P, G.vmath("SCALE", warp2, scale=0.5)), (41.0, 9.0, 63.0)), 1 / 4.5)
    t1, t2, t3 = G.sep(vt.outputs["Color"])
    tdens = G.mul(aspots, zone_s, 1.05, scl)
    trad = G.madd(t2, 0.13, 0.07)
    tspot = G.mul(G.smooth(G.add(vt.outputs["Distance"], G.mul(sedge, 0.5)), trad, G.mul(trad, 0.3)),
                  G.smooth(t1, tdens, G.sub(tdens, 0.1)), G.madd(t3, 0.5, 0.2))
    mel = G.add(mel, G.mul(tspot, 0.18))

    # ほくろ: 7 mm の升目、半径 0.5〜1.35 mm(小さいものが多い)。出る升目は Moles × 0.12(Moles 0.2 で、顔の正面に
    # 2〜3 個。0.18 では「ほくろの数が多い」と言われた。確かめ役 r3_3)。濃さは 1 つごとに大きく変え、薄い茶色のものを
    # 多くする(どれも同じ濃さで縁の硬い黒い点は「判で押したよう」「黒い欠片・汚れ」に見えた。r3_3 の 2 人とも)。
    # しみやほくろは 3 次元の升目の点のまわりの丸なので、肌の面がその近くを通った升目にしか出ない。面 1 cm2 に
    # 見える数は 200 × 出る升目の割合 × 半径(升目の単位)÷ 升目(mm)の 2 乗。前の作り(38 mm の升目、半径 0.5〜1.6 mm)は、
    # 顔 1 枚に 0.1 個しか出ず、働いていなかった(担当 G4 の見積もりと作り。顔に 3〜4 個出すと、若い 2 人も含めて
    # 全員の点が上がった。確かめ役 g4_1)
    vm = G.voronoi(G.offset(P, (17.0, 59.0, 43.0)), 1 / 7.0)
    m1, m2, m3 = G.sep(vm.outputs["Color"])
    mr4 = G.math("FRACT", G.add(G.mul(m3, 7.31), G.mul(m2, 3.17)))           # 1 つごとの 4 つ目の乱数
    # 濃い肌の高齢は、頬骨と目の下に、小さく濃い盛り上がった点が増える(70 歳で、片方の頬に 3〜5 個)。15 mm の雑音で
    # 集まる所と無い所を作る(どの升目にも出すと、等間隔に並んで点描に見えた。確かめ役 fork2 の直接の比べ)。明るい肌の
    # 高齢は、盛り上がった茶色のいぼが少し増える
    dpn_zone = G.clamp01(G.add(0.05, cheek, G.mul(under, 0.7)))
    mclump = G.madd(G.smooth(G.noise(G.offset(P, (71.0, 3.0, 49.0)), 1 / 15.0, 1.0, 0.5), 0.35, 0.65), 1.3, 0.2)
    # 鼻の頭には出にくくする(照りの真ん中の濃い点は、汚れに見えた。確かめ役 g4_1)
    mdens = G.mul(G.add(G.mul(G.inp("Moles"), 0.12), G.mul(darkf, aspots, dpn_zone, mclump, 1.1),
                        G.mul(G.inv(darkf), aspots, aspots, 0.054)), G.madd(G.smooth(nose, 0.5, 0.9), -0.8, 1.0))
    mrad = G.madd(G.mul(m2, m2), G.madd(G.mul(G.clamp01(G.mul(aspots, 1.5)), darkf), 0.11, 0.125), 0.068)
    mpresent = G.mul(G.smooth(m1, mdens, G.mul(mdens, 0.7)), G.inv(G.clamp01(G.add(lips, nail))))
    # 形: 丸を 1.5 mm の雑音で少しいびつにする(楕円・豆の形)。細かい雑音の縁の崩しは小さく(0.5 mm の波で大きく
    # 崩すと、小さいほくろが星形になり、「毛羽立った輪郭」と言われた)。色は芯が濃く、縁へ薄くなる(ぼけの幅は 1 つごとに
    # 半径の 3.5〜7.5 割)
    # (濃い肌の高齢の大きい点が「縁がとげ状の黒い点」と言われた。確かめ役 r3_5。0.22 と 0.05 → 0.15 と 0.03)
    medge = G.mul(G.add(G.mul(G.centered(G.noise(G.offset(P, (61.0, 77.0, 3.0)), 1 / 1.5, 1.0, 0.5)), 0.15),
                        G.mul(G.centered(G.noise(G.offset(P, (25.0, 9.0, 47.0)), 1 / 0.6, 2.0, 0.6)), 0.03)), mrad)
    mdist = G.add(vm.outputs["Distance"], medge)
    mole_c = G.mul(G.smooth(mdist, mrad, G.mul(mrad, G.madd(mr4, 0.4, 0.25))), mpresent)
    # 盛り上がり: 縁から中央へなだらかに高くなる丸い山(高さは 1 つごとに 0.1〜0.4 mm)。凹凸の節が mole × m3 × 0.12 mm を
    # 高さに足すので、m3 を高さの乱数に置き換える
    mole = G.mul(G.smooth(mdist, mrad, 0.0), mpresent, 3.3)
    mstr = G.madd(G.mul(m3, m3), 0.75, 0.25)                      # 1 つごとの濃さ 0.25〜1.0(薄いものが多い)
    m3 = G.madd(G.math("FRACT", G.mul(mr4, 5.7)), 0.75, 0.25)
    mel = G.add(mel, G.mul(mole_c, mstr, 0.35))
    # しみ・そばかす・ほくろの茶色み(色の節で掛ける)。メラニンを足すだけだと、色の表の濃い側は彩度が落ち、濃い肌の
    # しみが灰色の楕円に見えた(確かめ役 i06、i07)。表皮のメラニンの斑は黄茶に寄る
    brown = G.clamp01(G.add(G.mul(freckle, 0.5), G.mul(spot, 0.8), G.mul(lspot, 0.8), G.mul(tspot, 0.7), mole_c,
                            G.mul(dys, 0.4)))

    # ひげの剃り跡(男性): 剃ったひげは、毛穴から出た太い毛の軸(太さ 0.1〜0.15 mm の焦茶の短い線)、肌の下に透ける毛
    # (線のまわりの青灰のにじみ)、毛の多い所の全体の青み(青ひげ)に見える。毛は下向きに生えるので、線は縦に長い。
    # 毛は 0.3 mm の升目(縦は 0.86 mm)に 1 本。升目ごとの乱数で、生えるかどうか・白い毛かどうか・太さを決める。
    # 点は、幅 0.08〜0.14 mm、長さ 0.25〜0.4 mm の短い線(毛の軸)。丸く真っ黒な点をまばらに打つと、「黒ごま」
    # 「黒ずんだ毛穴」「汚れ」に見えた(確かめ役 r3_1)。色は焦茶で、まわりの青灰のにじみと合わせて見せる
    # 白い毛は青みを出さず、明るい灰色の点になる(年齢とともに、焦茶の点がまばらになり青みが薄れる。濃い肌では白い点が
    # 見える)。濃い肌は、青みの代わりに色みを変えずに暗くする(青を掛けたりメラニンを足したりすると、灰色にくすむ)
    bamt = G.inp("Beard")
    bgray = G.inp("Beard Gray")
    bpatch = G.madd(G.noise(G.offset(P, (87.0, 29.0, 61.0)), 1 / 7.0, 2.0, 0.5), 1.0, 0.25)      # 密度のむら 0.25〜1.25
    # 場所の重みを 6 mm の雑音で ±3 割ゆらす(重みは面の大きさ 4〜5 mm でしか変わらないので、境がまっすぐ硬く出て
    # 「口角とほうれい線で急に切れる」と言われた。確かめ役 r3_2)
    # 濃い肌は、ゆらしを 4 割に(濃い肌の暗さのむらは、頬の横で「赤茶の縦長のむらが筋に並ぶ」「発疹か塗りむら」に
    # 見えた。確かめ役 r3_3 の 2 人とも)
    bzone = G.mul(G.clamp01(G.mul(beard, G.madd(G.centered(G.noise(G.offset(P, (87.0, 33.0, 52.0)), 1 / 6.0, 2.0, 0.5)),
                                              G.madd(darkf, -0.3, 0.5), 1.0))), not_lips)
    # 毛の出る升目は 8 割まで。1.6 mm の雑音で、まばらな所と密な所を作る(0.65〜1.35 倍。どの升目にも出すと、点の
    # 間隔がそろって「印刷の網点」に見えた。確かめ役 r3_2)
    bclump = G.madd(G.noise(G.offset(P, (13.0, 91.0, 27.0)), 1 / 1.6, 2.0, 0.5), 0.7, 0.65)
    bdens = G.mn(G.mul(bzone, bamt, bpatch, bclump, 1.5), 0.82)
    # 試したこと(r3_6): 「大きさと濃さのそろった黒い点で、毛の向きと長さがない」(確かめ役 r3_4、r3_5)に対して、升目を
    # 縦 1.0 mm に伸ばして毛の軸を長さ 0.5 mm の線にし、密度のむらを 0.5〜1.5 倍、濃さを 0.45〜1.0 に広げた。2 人とも
    # 「均一な黒い点で、胡椒をまいたよう」と言い、1 人は今の作りを「小さく茶色で、肌になじむ」と選んだ。毛を細く薄く
    # すると(半径 0.75 倍、濃さ 0.35〜1.0)、顔全体の構図(1 画素 0.2 mm)で、ひげの跡がほとんど見えなくなった
    pb = G.vmath("MULTIPLY", G.offset(P, (29.0, 53.0, 7.0)), (1.0, 1.0, 0.35))
    vb = G.voronoi(pb, 1 / 0.30)
    b1, b2, b3 = G.sep(vb.outputs["Color"])
    br4 = G.math("FRACT", G.add(G.mul(b1, 7.31), G.mul(b3, 3.17)))           # 1 本ごとの 4 つ目の乱数
    bpres = G.smooth(b1, bdens, G.sub(bdens, 0.06))
    # 色のある毛: 乱数が白い毛の割合より大きい毛。段の幅 0.06 は、白い毛の割合が 0 のとき全部の毛に色が付くように、
    # 割合の下に置く(割合の上に置くと、白髪 0 でも毛の 3% が白くなり、27 歳に「白い毛か砂粒」が出た。確かめ役 r3_2)
    bpig = G.smooth(b2, G.madd(bgray, 1.06, -0.06), G.mul(bgray, 1.06))
    bhair = G.mul(bpres, bpig)                                     # 色のある毛
    # 毛の半径(升目の 0.19〜0.39 = 0.055〜0.12 mm。細い毛が多い)。濃い肌は 1.4 倍(暗い肌の上の細い焦茶の線は、
    # 顔全体の構図で見えなくなった)。太さも濃さもそろうと「大きさと濃さがそろいすぎ」と言われた(確かめ役 r3_2)
    brad = G.mul(G.madd(G.mul(b3, b3), 0.20, 0.19), G.madd(darkf, 0.4, 1.0))
    bstr = G.madd(br4, 0.45, 0.55)                                 # 1 本ごとの濃さ 0.55〜1.0
    bdot = G.smooth(vb.outputs["Distance"], brad, G.mul(brad, 0.35))
    bcore = G.mul(bdot, bhair)
    bwhite = G.mul(bdot, bpres, G.inv(bpig))                       # 白い毛の断面(濃い肌の上で、明るい灰色の点に見える)
    # 肌の下の毛: 毛は下向きに生えるので、点の上の側 0.3 mm ほどに、肌の下の毛が青灰に透ける(同じ升目の模様を
    # 0.3 mm 上へずらして、ぼかして重ねる)
    vb2 = G.voronoi(G.offset(pb, (0.0, 0.0, -0.105)), 1 / 0.30)
    c1, c2, _c3 = G.sep(vb2.outputs["Color"])
    bhair2 = G.mul(G.smooth(c1, bdens, G.sub(bdens, 0.06)), G.smooth(c2, G.madd(bgray, 1.06, -0.06), G.mul(bgray, 1.06)))
    bhalo = G.mx(G.mul(G.smooth(vb.outputs["Distance"], 0.62, 0.14), bhair),
                 G.mul(G.smooth(vb2.outputs["Distance"], 0.62, 0.14), bhair2, 0.85))
    # 全体の青み(毛の多さ x 色のある毛の割合)。白い毛が増えても 3 割は残す(肌の下の毛根は白くなっても影を落とす)
    # 1.8 mm の雑音で濃さを崩す(一様だと「青灰色が平らな塗りに見える」と言われた。確かめ役 r3_2)
    bmot = G.mix(darkf, G.madd(G.noise(G.offset(P, (29.0, 71.0, 13.0)), 1 / 1.8, 2.0, 0.55), 0.7, 0.65), 1.0)
    bshade = G.clamp01(G.mul(bzone, bamt, G.madd(bgray, -0.7, 1.0), G.madd(bpatch, 0.4, 0.6), bmot))

    # 場所ごとのメラニン: 目のまわりは濃く、爪は減らす。
    # 唇のメラニンは、縁では肌のまま、奥で Lip Melanin の割合になる(縁でメラニンだけ先に減ると、明るい桃色の輪が出る)。
    # 濃い肌の唇は、奥(粘膜の側)でメラニンが少し減る
    # 7 mm の雑音で 0.55〜1.25 倍に崩す(濃い肌の目の下が「広く平らに暗い帯で、濃淡のむらがなくて塗ったよう」と
    # 言われた。確かめ役 r3_4、r3_5)
    ebreak = G.madd(G.noise(G.offset(P, (45.0, 83.0, 17.0)), 1 / 7.0, 2.0, 0.5), 0.7, 0.55)
    mel = G.add(mel, G.mul(G.inp("Eye Area Dark"), eye, ebreak, 0.25))
    lm = G.inp("Lip Melanin")
    lip_dark = darkf                                              # 濃い肌の唇(縁が肌より濃い茶、奥だけ赤い)
    mel = G.mix(G.mul(lips, G.smooth(lip_d, 0.0, 0.45)), mel, G.mul(mel, G.sub(lm, G.mul(lip_dark, lip_d, 0.12))))
    # 上唇は下唇より色が濃い(濃い肌で差が大きい。「濃い肌は上唇を暗く、下唇の中央だけ桃色に」確かめ役 r2_3、r2_4)
    mel = G.add(mel, G.mul(lips, lip_up, G.madd(lip_dark, 0.045, 0.015 * LX.get("upk", 1.0))))
    mel = G.mix(nail, mel, G.mul(mel, 0.4))

    # 血: まだら、場所の赤み、赤い点
    blot = G.centered(G.noise(G.offset(P, (11.0, 47.0, 5.0)), 1 / 11.0, 2.0, 0.5))
    mid = G.centered(G.noise(G.offset(P, (39.0, 14.0, 72.0)), 1 / 4.5, 3.0, 0.6))
    fine = G.centered(G.noise(G.offset(P, (91.0, 3.0, 60.0)), 1 / 1.6, 2.0, 0.5))
    # 場所の赤み(頬・鼻・耳・顎)。なめらかな丸い重みのままだと「肌色 1 色に薄い桃色をぼかしただけ」に見えた
    # (確かめ役 i06)。9 mm の雑音で濃い所と薄い所に崩す。強く崩すと(7 mm、幅 1.2)、高齢の頬が赤い地に黄色い島の
    # 浮く発疹に見えた
    # 崩し方は入力 Flush Break で決める(0 = 子どもの、境目のぼけたなめらかな丸い赤み。1 = 大人の、不ぞろいな形)。
    # 子どもの頬の赤みを大人と同じに崩すと、発疹・湿疹に見えた(依頼者の一覧の絵の 8 歳)
    fb = G.inp("Flush Break")
    n9 = G.centered(G.noise(G.offset(P, (67.0, 25.0, 49.0)), 1 / 9.0, 2.0, 0.5))
    fbreak = G.mx(G.madd(n9, G.madd(fb, 0.75, 0.15), 1.0), 0.0)
    # 耳の赤みは、色白で 0.40、濃い肌で 0.12(濃い肌の耳だけ橙に透けて顔と合わなかった。確かめ役 r2_5)
    # 頬の赤みの形: 場所の重みは丸いので、そのままだと「丸いぼかしを置いた化粧」「ほお紅」に見えた(確かめ役 r3_1 の
    # 2 人とも)。18 mm の雑音で輪郭をゆがめ(0.35〜1.65 倍)、4.5 mm の島で濃淡を付ける(0.7〜1.25 倍。島の縁は
    # やわらかく)。試したこと:
    #   - 島の縁を硬く、0.65〜1.3 倍に(r3_2): 「斑の縁がやや硬い」「炎症・肌荒れ寄り」と言われたが、下の形より良いと
    #     2 人とも言った
    #   - 重みに雑音を足してなだらかな段で切り、中は ±2 割の濃淡だけに(r3_3): 頬の真ん中が一様に濃くなり、「赤みが
    #     濃い丸い面で、頬紅か発疹に見える」と 2 人とも言った
    #   - 島の縁をやわらげ、0.7〜1.25 倍に(r3_4。今の作り): まだ「斑の縁が見えて、湿疹か打ち身のよう」「輪郭のある
    #     楕円の斑で、頬紅を塗ったよう」と言われる(r3_5 の 2 人とも)
    #   - 島で切り分けるのをやめ、4.5 mm と 1.3 mm の雑音のなだらかな濃淡にして、重みを 0.6 乗して広く薄く(r3_6):
    #     22 歳が「両頬の赤みが均一なピンクの面で、チークを吹いたよう」「濃く広すぎる」と 2 人とも言った
    # 島のない形は 2 回とも(r3_3、r3_6)、22 歳の頬が 2 人に「丸い面」「チーク」と言われたので、島の形を保つ
    # 左右の頬で濃さを変える(70 mm の雑音で ±2.5 割。「両頬の赤みが左右対称の丸で頬紅に見える」)
    fshape = G.mul(G.madd(G.noise(G.offset(P, (33.0, 5.0, 87.0)), 1 / 18.0, 2.0, 0.5), 1.3, 0.35),
                   G.madd(G.smooth(G.noise(G.offset(P, (57.0, 81.0, 13.0)), 1 / 4.5, 2.0, 0.5), 0.30, 0.70), 0.55, 0.70),
                   G.madd(G.centered(G.noise(G.offset(P, (5.0, 61.0, 23.0)), 1 / 70.0, 1.0, 0.5)), 0.5, 1.0))
    cheek_f = G.mul(cheek, G.mix(fb, 1.0, fshape))
    # 濃い肌の頬の赤みは 6 割に(血の赤は、濃い肌では橙の斑に見える。「頬に橙色の広い斑」確かめ役 r3_4)
    flush_z = G.mul(G.add(G.mul(cheek_f, G.mix(fb, 0.35, G.madd(darkf, -0.14, 0.35))), G.mul(nose, 0.47),
                          G.mul(ear, G.madd(darkf, -0.28, 0.40)),
                          G.mul(chin, 0.17)), fbreak)
    # まだらは頬・鼻・顎で強く、額で弱い
    mot_z = G.add(0.8, G.mul(cheek, 0.5), G.mul(nose, 0.4), G.mul(chin, 0.3), G.mul(forehead, -0.2))
    vr = G.voronoi(G.offset(P, (37.0, 91.0, 7.0)), 1 / 8.0)
    r1, r2, _r3 = G.sep(vr.outputs["Color"])
    rdens = G.mul(G.inp("Redness Spots"), 0.5)
    rrad = G.madd(r2, 0.11, 0.06)
    redspot = G.mul(G.smooth(vr.outputs["Distance"], rrad, G.mul(rrad, 0.2)), G.smooth(r1, rdens, G.sub(rdens, 0.05)),
                    not_lips)
    # 赤みの色は色の表から出る(血を浅い層に置く作り。biophys)。前の表は血を増やすと藤色に寄ったので、足した血の分だけ
    # 赤へ寄せる色を掛けていた。その分、血の足し方を 1.15 倍にした(同じ血で a* の上がりが 3/4 になる)
    speck = G.smooth(G.noise(G.offset(P, (9.0, 27.0, 65.0)), 1 / 0.9, 2.0, 0.6), 0.56, 0.80)   # 1 mm ほどの赤い粒
    # 毛細血管(高齢の色白の頬と小鼻に透ける細い赤い線): 横に長く伸ばした雑音の等高線(ゆるく波打つ細い線)を 2 つの
    # 向きで作り、7 mm の島で短く切る。伸ばさない雑音の等高線は輪や渦になり、糸くずに見える(担当 G2 の試し)
    pw = G.offset(P, warp)

    def vessel(tilt, off):
        q = G.vmath("MULTIPLY", G.rotate(pw, (0.0, tilt, 0.0)), (0.22, 0.22, 1.0))
        n = G.centered(G.noise(G.offset(q, off), 1 / 8.0, 1.0, 0.5))
        return G.smooth(G.math("ABSOLUTE", n), 0.016, 0.0)

    # 3 つの向きの線を重ね、出る島を広げて、色は薄くする(濃い線が 1 本だけ離れて出ると「赤い短い筋が 1 本だけ浮いて
    # 傷に見える」と言われた。確かめ役 fork2 の直接の比べ)
    cisl = G.smooth(G.noise(G.offset(P, (41.0, 7.0, 59.0)), 1 / 7.0, 1.0, 0.5), 0.46, 0.60)
    czone = G.clamp01(G.sub(G.add(cheek, G.mul(nose, 0.8)), G.mul(eye, 0.5)))
    cap = G.mul(G.mx(G.mx(vessel(0.35, (67.0, 31.0, 83.0)), vessel(-0.5, (15.0, 93.0, 37.0))),
                     vessel(0.9, (43.0, 57.0, 9.0))), cisl, czone, G.inp("Capillaries"), not_lips)
    blood = G.add(G.inp("Blood"),
                  G.mul(G.inp("Mottle"), mot_z, G.add(G.mul(blot, 0.18), G.mul(mid, 0.16), G.mul(fine, 0.16),
                                                    G.mul(speck, 0.28))),
                  G.mul(G.inp("Flush"), flush_z), G.mul(redspot, 0.25), G.mul(under, G.inp("Under Eye"), 0.15),
                  G.mul(eye, 0.08), G.mul(wshade, 0.3),
                  G.mul(crease, G.mn(wamt, 1.0), 0.07))          # 深いしわの底は少し赤黒い(0 では「溝の底に暗い
    # 赤みがない」、0.16 では「底が赤茶の線になっている」と言われた。確かめ役 r2_5、r2_6、r3_1)
    # 唇: 血は 0.55〜1.0。奥ほど多く、縦の帯と 3 mm ほどの斑でむらを付ける。表皮の薄さ(薄い表との混ぜ)も奥ほど
    # 大きい。メラニンの多い唇(濃い肌)は、縁が肌より濃い茶で、奥だけ粘膜の赤が透ける
    lipc = G.inp("Lip Color")
    lpatch = G.centered(G.noise(G.offset(P, (27.0, 61.0, 8.0)), 1 / 3.0, 2.0, 0.5))
    # 縦の帯と 3 mm の斑のむらを強める(「唇が均一なマットのピンク」「色むらを入れる」確かめ役 r3_2〜r3_5)
    lip_blood = G.add(0.55, G.mul(lipc, G.madd(G.smooth(lip_d, 0.0, 0.8), 0.36, 0.62), 0.45), G.mul(lstreak, LX.get("streak", 0.10)),
                      G.mul(lpatch, 0.13), G.mul(lip_cr, LX.get("gcol", 0.04)))
    if LX:
        lip_blood = G.add(lip_blood, G.mul(G.smooth(lip_d, 0.2, 0.9), LX["blood"]))      # 合わせ目の側は血色が濃い
    blood = G.mix(lip_amt, blood, lip_blood)
    blood = G.mix(G.mul(nail, 0.7), blood, 0.55)
    lk = G.clamp01(G.sub(1.15, lm))
    # 濃い肌は、下唇の奥だけ粘膜の赤が透ける(上唇は 2 割)。0.5 では「下唇の内側の赤みが弱く灰紫」と言われた
    # (確かめ役 r2_6、r2_10、r3_1)
    lip_thin = G.mul(lip_amt, lipc, G.add(G.mul(lk, 0.6), G.mul(G.add(G.mul(lk, 0.5),
                                                                     G.mul(lip_dark, 0.75, G.madd(lip_up, -0.8, 1.0))),
                                                               lip_d, lip_d)))
    if LX:
        lip_thin = G.mul(lip_thin, 1.0 + LX["thin"])
    thin = G.clamp01(G.add(lip_thin, G.mul(ear, G.madd(darkf, -0.16, 0.16)), G.mul(nail, 0.6)))

    # 色の表を引く
    G.section("色")
    uv = G.comb(G.clamp01(mel), G.clamp01(blood), 0.0)
    ta = G.node("ShaderNodeTexImage", image=lut, interpolation="Linear", extension="EXTEND")
    tb = G.node("ShaderNodeTexImage", image=lut_thin, interpolation="Linear", extension="EXTEND")
    G.put(ta.inputs["Vector"], uv)
    G.put(tb.inputs["Vector"], uv)
    col = G.mixc(thin, ta.outputs["Color"], tb.outputs["Color"])
    # 赤みと唇の赤は色の表から出る(血を浅い層に置く前の表は藤色に寄り、赤へ寄せる色を掛けて直していた)
    # しみ・そばかす・ほくろを黄茶へ寄せる
    # 明るい肌では、黄へ寄せすぎない(赤を保って緑と青だけ減らすと、「しみが彩度の高い橙色で、絵の具を置いたよう」と
    # 言われた。確かめ役 r3_2。実物は灰みの茶色)
    col = G.mixc(G.mul(brown, 0.8), col, G.mixc(darkf, (0.94, 0.83, 0.72, 1.0), (1.0, 0.85, 0.64, 1.0)),
                 blend="MULTIPLY")
    col = G.mixc(G.mul(cap, 0.5), col, (1.0, 0.62, 0.64, 1.0), blend="MULTIPLY")       # 毛細血管の赤い線
    # ほくろは焦茶に(メラニンを足すだけだと、濃い肌では色の表の端で彩度が落ち、灰緑の汚れに見えた。確かめ役 r2_2、r2_3)。
    # 色みは 1 つごとに、赤みの茶から灰みの焦茶まで変える
    col = G.mixc(G.mul(mole_c, mstr, 0.8), col, G.mixc(mr4, (0.60, 0.39, 0.27, 1.0), (0.46, 0.35, 0.29, 1.0)),
                 blend="MULTIPLY")
    # 濃い肌の目のまわりと口のまわりは暗い(色みを変えずに暗くする)。「濃い肌は赤茶 1 色に近く、目のまわり・口の
    # まわりの暗い所の差が形の影だけで出ている」と言われた(確かめ役 r3_1 の 2 人とも)
    col = G.mixc(G.mul(darkf, G.clamp01(G.add(G.mul(eye, ebreak, 0.30), G.mul(bzone, 0.3)))), col, (0.80, 0.75, 0.72, 1.0),
                 blend="MULTIPLY")
    # ひげの剃り跡: 全体の青み、毛のまわりの青灰のにじみ、毛の断面の焦茶の点、白い毛の断面の明るい灰色の点。
    # 濃い肌は、青みでなく、少し暖かい色で暗くする。色みを変えずに暗くすると(0.77, 0.76, 0.77)、その上に広い照りが
    # 乗って、頬から顎が「灰色の面が浮き、粉をふいたよう」「灰色にくすむ」と言われた(確かめ役 r3_2、r3_3)
    col = G.mixc(G.mul(bshade, 0.85), col, G.mixc(darkf, (0.76, 0.83, 0.94, 1.0), (0.84, 0.79, 0.76, 1.0)),
                 blend="MULTIPLY")
    col = G.mixc(G.mul(bhalo, 0.85), col, G.mixc(darkf, (0.66, 0.74, 0.87, 1.0), (0.74, 0.70, 0.68, 1.0)),
                 blend="MULTIPLY")
    # 毛の軸の色は、明るい肌では焦茶(真っ黒だと黒ごまに見える)、濃い肌では黒に近く(薄いと見えない)
    col = G.mixc(G.mul(bcore, bstr), col,
                 G.mixc(darkf, (0.28, 0.24, 0.23, 1.0), (0.14, 0.12, 0.115, 1.0)), blend="MULTIPLY")
    # 白い毛は、灰色の短い線にする(濃さは 1 本ごとに 0.18〜0.42)。明るい色の丸い点を 0.45 で混ぜると、濃い肌の顎が
    # 「砂をまぶしたようにざらつく」「粟粒」と言われ(確かめ役 r3_1、r3_2)、0.25 に下げると見えなくなって「70 歳なのに
    # 毛の点が黒だけ」と言われた(r3_2)
    col = G.mixc(G.mul(bwhite, G.madd(br4, 0.24, 0.18)), col, (0.50, 0.47, 0.45, 1.0))
    # 目の下の青み(薄い皮膚の下の静脈)。7 mm の雑音で濃さを崩す(左右同じ形の灰色の半月に見えた。確かめ役 fork1_r1_vs_r2)
    ubreak = G.madd(G.noise(G.offset(P, (49.0, 37.0, 21.0)), 1 / 7.0, 2.0, 0.5), 0.9, 0.3)
    # 濃い肌は、青でなく赤茶へ(青を掛けると「一様な灰茶の帯で、塗ったくまに見える」確かめ役 r2_7、r3_5)
    col = G.mixc(G.mul(under, G.inp("Under Eye"), ubreak, 0.8), col,
                 G.mixc(darkf, (0.82, 0.83, 0.99, 1.0), (0.90, 0.82, 0.79, 1.0)), blend="MULTIPLY")
    # 血管: 9 mm の升目の縁を青く(薄い肌で見える)
    ve = G.voronoi(G.offset(G.offset(P, warp2), (5.0, 23.0, 67.0)), 1 / 9.0, feature="DISTANCE_TO_EDGE")
    vmask = G.mul(G.smooth(ve.outputs["Distance"], 0.07, 0.0),
                  G.smooth(G.noise(G.offset(P, (61.0, 2.0, 44.0)), 1 / 22.0, 1.0, 0.5), 0.45, 0.7), not_lips)
    col = G.mixc(G.mul(vmask, G.inp("Veins"), 0.55), col, (0.78, 0.90, 0.98, 1.0), blend="MULTIPLY")
    # 唇は、まわりの肌より少し暗い(血の多い粘膜の色)。濃い肌の唇は、少し紫がかった茶(青を強く残すと「灰紫で均一」と
    # 言われた。確かめ役 r2_6、r2_10、r3_1)
    # 明るい肌の唇は、赤みの量(Lip Color)で色を変える: 多い唇(若い女性)はばら色、少ない唇(高齢、男性)は灰みの藤色。
    # どの唇にも同じ藤色(0.78, 0.705, 0.725)を掛けると、22 歳から 75 歳まで「同じ薄い桃灰色」「灰みのモーブで、若い人の
    # 血色がない」と言われた(確かめ役 r3_4、r3_5)。ばら色を (0.81, 0.695, 0.69)・彩度 +0.10 にすると、22 歳が「珊瑚色で
    # 22 歳らしいが、彩度がやや高く口紅に見える」と言われた(r3_5)ので、少し控える。濃い肌の唇には掛けない(下唇だけが
    # 橙赤になった。r3_5)
    lrose = G.mul(G.smooth(lipc, 0.45, 0.75), G.inv(lip_dark))
    col = G.mixc(lip_amt, col, G.mixc(lip_dark, G.mixc(lrose, (0.775, 0.70, 0.725, 1.0), (0.80, 0.70, 0.70, 1.0)),
                                      (0.76, 0.66, 0.68, 1.0)), blend="MULTIPLY")
    # 合わせ目の側(奥)は濃い(血の多い粘膜が近い。縁から奥まで同じ色だと、口紅を塗ったように見える)
    col = G.mixc(G.mul(lips, G.smooth(lip_d, 0.55, 1.0), G.madd(lip_dark, -0.3, 0.55)), col, (0.86, 0.79, 0.80, 1.0),
                 blend="MULTIPLY")
    col = G.mixc(G.mul(lips, lip_up, G.madd(lip_dark, 0.5, 0.5 * LX.get("upk", 1.0))), col, (0.92, 0.89, 0.91, 1.0), blend="MULTIPLY")
    # 黄みと彩度(唇には掛けない。濃い肌の黄みと彩度の増しが唇に掛かると、肌より明るい橙の唇になった。確かめ役 r2_2)。
    # 唇の彩度は、明るい肌で少し落とす(0.90。高いと口紅の珊瑚色に見えた)。濃い肌は 1.02
    w = G.mul(G.inp("Warmth"), not_lips)
    tint = G.node("ShaderNodeCombineColor")
    G.put(tint.inputs[0], G.madd(w, 0.03, 1.0))
    G.put(tint.inputs[1], 1.0)
    G.put(tint.inputs[2], G.madd(w, -0.10, 1.0))
    col = G.mixc(1.0, col, tint.outputs[0], blend="MULTIPLY")
    hsv = G.node("ShaderNodeHueSaturation")
    G.put(hsv.inputs["Saturation"], G.mix(lips, G.inp("Saturation"),
                                          G.add(G.madd(lip_dark, 0.13, 0.85), G.mul(lrose, 0.06), G.mul(lip_d, 0.06))))
    G.put(hsv.inputs["Color"], col)
    albedo = G.mixc(G.inp("Albedo Mix"), hsv.outputs["Color"], G.inp("Albedo Override"))

    # ---- 凹凸(高さ mm)----
    G.section("凹凸")
    # 毛穴: 0.75 mm の升目に 1 つ。出る升目は乱数で 4〜9 割(場所で変わる)、半径も乱数(0.08〜0.2 mm)。
    # 鼻・頬の内側・額・顎で深く多い。全部の升目に同じ大きさで置くと「等間隔の粒」に見えた(確かめ役 b0)
    # 場所の差を大きくする: 鼻・頬の内側・額・顎は大きく深く多い。頬の外側・顎の横・首は小さく浅くまばら(どこも同じ
    # 毛穴ときめだと「同じ革しぼ模様の一面張り」「毛穴の大小がない」と言われた。確かめ役 r2_4、r2_5)。6 mm の雑音で、
    # 大きい毛穴の集まる所と小さい所も作る
    pore_zone = G.clamp01(G.sub(G.add(0.30, G.mul(nose, 0.75), G.mul(cheek, 0.5), G.mul(forehead, 0.45),
                                      G.mul(chin, 0.5)), G.add(lips, G.mul(eye, 0.7), nail)))
    vp = G.voronoi(P, G.div(1.33, G.inp("Pore Size")))
    pr, pg, _pb = G.sep(vp.outputs["Color"])
    pvar = G.noise(G.offset(P, (71.0, 37.0, 13.0)), 1 / 6.0, 2.0, 0.5)
    prad = G.mul(G.madd(pr, 0.18, 0.12), G.madd(pore_zone, 0.5, 0.75), G.madd(pvar, 0.8, 0.6))
    pit = G.smooth(vp.outputs["Distance"], G.mul(prad, 1.25), 0.0)        # 縁をなだらかに(縁が立つと白い点に光った)
    ppresent = G.smooth(pg, G.madd(pore_zone, 0.6, 0.3), G.madd(pore_zone, 0.6, 0.2))
    pore = G.mul(pit, ppresent, G.madd(pore_zone, 0.7, 0.3))
    h_pore = G.mul(pore, G.inp("Pores"), -0.16)

    # きめ: 肌の凹凸は、平らな丘の間の浅い溝(皮溝)と毛穴のくぼみが主で、出っ張りは少ない。
    #   - 皮丘(0.42 mm の升目)。升目の縁へ向かって下がる、上が平らな丘。溝は升目の幅の 1/4 ほど
    #   - 主な皮溝(1.3 mm の升目の縁の細い線)。雑音で、ある所と無い所を作る。浅く(下の lgain の説明)
    #   - でこぼこ(0.9 mm の雑音)、粒(0.16 mm)
    # 試したこと: 升目の縁を細い線のまま深く彫ると、照りの中で干上がった泥や陶器のひびに見えた(t1、確かめ役 b0)。
    # 丘を丸く盛ると(1.1 mm の丸い丘)、斜めの光で鳥肌・紙やすりのような粒に見えた(tmp/skin_c/t5/kf_cmp.jpg)
    micro_zone = G.clamp01(G.sub(1.0, G.add(lips, nail, G.mul(eye, 0.3))))
    # 高齢の肌は、たるみできめが縦に流れる(皮丘が縦長になる。ちりめんじわの量で 1.5 倍まで)
    p_rot = G.rotate(G.vmath("MULTIPLY", P, G.comb(1.0, 1.0, G.madd(crepe_amt, -0.33, 1.0))), (0.5, 0.9, 0.3))
    X = dict(CLOSEUP_MICRO) if closeup else {}                # 接写の細部のきめの値(空なら元の作り)
    if X:
        wv = G.noise(G.offset(P, (11.0, 3.0, 7.0)), 1 / X.get("warp_len", 5.0), 2.0, 0.5, out="Color")
        pw = G.vmath("ADD", p_rot, G.vmath("SCALE", G.vmath("SUBTRACT", wv, (0.5, 0.5, 0.5)), scale=X.get("warp", 1.6)))
        pst = G.vmath("MULTIPLY", pw, G.comb(1.0, 1.0, X.get("stretch", 0.55)))
        c1 = G.voronoi(pst, 1 / X.get("cell", 0.55), feature="DISTANCE_TO_EDGE", rand=X.get("rand", 1.0))
        c1c = G.voronoi(pst, 1 / X.get("cell", 0.55), feature="F1", rand=X.get("rand", 1.0))
        cellr = G.sep(c1c.outputs["Color"])[0]
        c2 = G.voronoi(G.offset(G.vmath("MULTIPLY", pw, G.comb(1.0, 1.0, X.get("stretch2", 0.7))), (31.0, 7.0, 19.0)),
                       1 / X.get("cell2", 1.5), feature="DISTANCE_TO_EDGE", rand=1.0)
        plateau = G.smooth(c1.outputs["Distance"], 0.0, X.get("groove", 0.12))
        line_mask = G.smooth(G.noise(G.offset(P, (23.0, 45.0, 67.0)), 1 / 3.5, 2.0, 0.5), X.get("lm0", 0.25), X.get("lm1", 0.6))
        lines = G.mul(G.smooth(c2.outputs["Distance"], X.get("line_w", 0.07), 0.0), line_mask)
    else:
        c1 = G.voronoi(p_rot, 1 / 0.42, feature="DISTANCE_TO_EDGE", rand=0.6)
        c2 = G.voronoi(G.offset(p_rot, (31.0, 7.0, 19.0)), 1 / 1.3, feature="DISTANCE_TO_EDGE", rand=0.75)
        plateau = G.smooth(c1.outputs["Distance"], 0.0, 0.26)
        line_mask = G.smooth(G.noise(G.offset(P, (23.0, 45.0, 67.0)), 1 / 3.5, 2.0, 0.5), 0.35, 0.65)
        lines = G.mul(G.smooth(c2.outputs["Distance"], 0.09, 0.0), line_mask)
    # 主な皮溝の線は浅く(深さ 0.06 → 0.03 mm)、若い肌はその 0.65 倍。0.06 mm の線の網は、頬の寄りでも顔全体の
    # 構図の照りの中でも、多角形の「革のひび割れ」「型押しの革」に見え、毎回いちばん上の指摘だった(確かめ役 r2_6〜
    # r3_6。「22 歳にも同じ強さなので老けて見える」)。試したこと(確かめ役には見せていない。tmp/skin_c/r3/try/vv_*.png):
    #   - 線だけを半分にすると、網が消え、皮丘の細かいきめと毛穴の点は残った
    #   - 0.9 mm のでこぼこ(hill)を減らす、皮丘を 0.42 → 0.30 mm に小さくする、は逆に線の網を目立たせた
    #   - 線を 1/3 にして皮丘も 7 割にすると、蝋に近づいた(きめを細かく浅くした r2_8 は「照りの粒が消えて蝋」で負けた)
    # 若さは入力 Micro Relief から見る(22 歳 0.92、45 歳 1.2、60 歳 1.5。0.95 以下で若い、1.4 以上で高齢)
    # 浅くした後(r3_8)、「影の側の頬〜顎できめが消え、ぼかした塗りに見える」「口の横から顎は凹凸が弱く、ろうの
    # よう」と言われた。その手当てとして試して、やめたこと(確かめ役には見せていない):
    #   - 場所の重みで分ける(額・鼻・顎・頬骨は浅いまま、外側は 2 倍): 頬の寄りの絵は、照りの出る所も出ない所も
    #     頬の重みの中にあり、分けられなかった(浅いままにする場所を広く取ると絵がほとんど変わらず、狭く取ると
    #     照りの中の線も深くなった)
    #   - 肌の色の陰(拡散)の法線にだけ線を 2〜3 倍の深さで出す: 影の側は、目で見てほとんど変わらなかった
    #   - 散らない拡散を全体に 25% 混ぜる(Subsurface Weight 0.75): 影の側にもきめが出るが(細部の強さ +21%)、
    #     頬の赤みが灰色に寄り、顔全体が粉をはたいたように見えた
    #   - 数 mm のゆるい起伏(3 mm と 7 mm、高さ 0.06 と 0.08 mm)を足す: 22 歳の顔が、でこぼこの荒れた肌に見えた
    lgain = G.madd(G.smooth(G.inp("Micro Relief"), 0.95, 1.4), 0.35, 0.65)
    lines = G.mul(lines, lgain)
    furrow = G.clamp01(G.add(G.mul(G.inv(plateau), 0.5), G.mul(lines, 0.5)))
    hill = G.centered(G.noise(G.offset(P, (13.0, 29.0, 71.0)), 1 / 0.9, 3.0, 0.6))
    grain = G.centered(G.noise(G.offset(P, (83.0, 5.0, 41.0)), 1 / 0.16, 2.0, 0.5))
    # 場所ごとの強弱: 4 mm(0.6〜1.4 倍)と 14 mm(0.7〜1.3 倍)。どこも同じ強さだと、型押しの革に見える
    patch = G.mul(G.madd(G.noise(G.offset(P, (59.0, 67.0, 3.0)), 1 / 4.0, 2.0, 0.5), 0.8, 0.6),
                  G.madd(G.noise(G.offset(P, (17.0, 93.0, 51.0)), 1 / 14.0, 2.0, 0.5), 1.2, 0.4))
    # ちりめんじわの出る肌は、皮丘の丸い粒を弱める(細い溝の流れが主になる)
    # 皮丘の板と 0.9 mm のでこぼこは控えめに(皮脂の照りの中で、板の 1 枚ずつ・でこぼこの 1 つずつが白く光り、顔全体の
    # 構図で「粗く白く光る毛穴」、寄りの構図で「革しぼ」に見えた。確かめ役 r2_5)。高齢の肌は、升目の溝も弱める
    # (深さのそろった升目が頬全体に広がり、布目に見えた)
    if X:
        # 皮丘ごとに高さを変える(どの升目も同じ高さだと、編み目に見える)。溝の深さは 5 mm の雑音で場所ごとに変える
        amp = G.madd(G.noise(G.offset(P, (41.0, 2.0, 77.0)), 1 / X.get("amp_len", 5.0), 2.0, 0.5), X.get("amp_var", 1.4),
                     1.0 - 0.5 * X.get("amp_var", 1.4))
        h_micro = G.mul(G.add(G.mul(plateau, G.madd(cellr, X.get("cell_var", 0.03), X.get("plateau", 0.03)), amp),
                              G.mul(G.sub(cellr, 0.5), X.get("cell_off", 0.015)),
                              G.mul(lines, -X.get("line", 0.05)),
                              G.mul(hill, X.get("hill", 0.04)), G.mul(grain, X.get("grain", 0.006))),
                        micro_zone, patch, G.inp("Micro Relief"))
    else:
        h_micro = G.mul(G.add(G.mul(plateau, G.madd(crepe_amt, -0.02, 0.045)), G.mul(lines, G.madd(crepe_amt, 0.0125, -0.03)),
                              G.mul(hill, 0.04), G.mul(grain, 0.012)),
                        micro_zone, patch, G.inp("Micro Relief"))

    # 唇の縦の筋(場所の節で作った lip_lines と lip_deep)
    # 筋は唇の縁では浅く(縁の筋が後ろからの光で白く光り、濃い肌の口角に白い線が出た。確かめ役 i06)
    lip_core = G.smooth(lip_d, 0.0, 0.4)                          # 縁より内(濡れた照りと縦の筋はここで強い)
    h_lip0 = G.add(G.mul(lip_lines, LX.get("d1", 0.045)), G.mul(lip_deep, LX.get("d2", 0.065)))
    if LX:
        h_lip0 = G.add(h_lip0, G.mul(lip_mg, LX["mg"]))
    h_lip = G.mul(h_lip0, lip_vary, lips, G.madd(lip_core, 0.75, 0.25),
                  G.inp("Lip Lines"), -1.0)

    # 濃い肌の年齢のしみは、少し盛り上がった黒褐色の小さないぼ(頬骨とこめかみに多い)
    h_macro = G.mul(G.add(h_wr, G.mul(mole, m3, 0.12), G.mul(spot, darkf, G.madd(s3, 0.08, 0.03))), G.inp("Bump Strength"))
    height = G.add(h_macro, G.mul(G.add(h_pore, h_micro, h_fine, h_crepe, h_lip), G.inp("Bump Strength")))
    bump0 = G.node("ShaderNodeBump")
    G.put(bump0.inputs["Strength"], 1.0)
    G.put(bump0.inputs["Filter Width"], 0.5)
    G.put(bump0.inputs["Distance"], G.div(0.001, G.inp("Scale")))
    G.put(bump0.inputs["Height"], h_macro)
    n_macro = bump0.outputs["Normal"]
    bump = G.node("ShaderNodeBump")
    G.put(bump.inputs["Strength"], 1.0)
    G.put(bump.inputs["Filter Width"], 0.6)                  # 傾きを測る幅(画素)。1.0 では顔全体の構図で照りが一枚の膜に、
    # 0.3 では画素より細かい凹凸が照りを広げて乳白色の膜になった(確かめ役 i05)
    G.put(bump.inputs["Distance"], G.div(0.001, G.inp("Scale")))
    G.put(bump.inputs["Height"], height)
    n_detail = bump.outputs["Normal"]
    geo = G.node("ShaderNodeNewGeometry")
    n_diff = G.vmath("NORMALIZE", G.mixv(G.inp("Diffuse Detail"), n_macro, n_detail))
    # 毛穴の所では、照りの法線を平らに寄せる。法線だけの毛穴は、くぼみの縁が光の側で白い点に光る(濃い肌の頬の
    # 「毛穴の白い点」。確かめ役 i07〜r2_4)。実際の毛穴は、照りの中の暗い点に見える(照りは下の cav で下げる)
    # 真ん中へ向けてだんだん平らにする今の作りでは、くぼみの壁に細部が残り、濃い肌の額と鼻先で「白い粒が砂のように
    # 散る」と言われる(r3_8〜r3_10。毛穴を消すか皮脂を 0 にすると消える)。毛穴の縁から平らにすると(毛穴の量が
    # 0.22 を超えた所に細部を入れない。r3_10)、白い粒は消えたが、確かめ役の 1 人が「鼻の頭と小鼻に毛穴がなく、
    # 照りが滑らかで蝋っぽい」、もう 1 人が「額と頬の照りが均一でビニールのよう」「70 歳にしては滑らかで毛穴の
    # 開きがない」と言い、負けた(6.07 対 6.14)。照りの中の毛穴は、壁の法線がないと、くぼみに見えない
    pflat = G.madd(pore, -0.9, 1.0)
    n_coat = G.vmath("NORMALIZE", G.mixv(G.mul(pflat, 0.6), n_macro, n_detail))

    # ---- 照り ----
    G.section("照り")
    cav = G.clamp01(G.add(G.mul(pore, 0.9), G.mul(furrow, micro_zone, 0.25), G.mul(fine_w, G.inp("Fine Wrinkles"), 0.3),
                          G.mul(wr, 0.6), G.mul(crepe, 0.3), G.mul(lip_cr, lips, 0.45), G.mul(bcore, 0.8)))
    # 粗さと皮脂のむら(3 mm と 1.2 mm)。照りを一枚の膜にしない
    rv = G.centered(G.noise(G.offset(P, (7.0, 77.0, 13.0)), 1 / 3.2, 2.0, 0.5))
    rv2 = G.centered(G.noise(G.offset(P, (47.0, 21.0, 63.0)), 1 / 1.2, 2.0, 0.5))
    rough = G.add(G.inp("Roughness"), G.mul(G.inp("Rough Variation"), G.add(G.mul(rv, 0.10), G.mul(rv2, 0.06))),
                  G.mul(cav, 0.12))
    # 唇: 若い唇(Lip Color が大きい)はしっとり、年を取ると乾いて粗い(0.38〜0.44)
    rough = G.mix(G.mul(lips, 0.8), rough, G.madd(lipc, -0.16, 0.50 - LX.get("rough", 0.0)))
    rough = G.mix(nail, rough, 0.2)
    # 皮脂は額・鼻・顎(T ゾーン)で多く、頬骨に少し、ほかは少ない。全面が同じだと「全面つや消し」か「全面てかり」に見えた
    tzone = G.add(G.mul(nose, 0.9), G.mul(forehead, 0.65), G.mul(chin, 0.45))
    oilz = G.clamp01(G.sub(G.add(0.3, tzone, G.mul(cheek, 0.25)), G.mul(eye, 0.2)))
    # やわらかい広い照り: 皮脂でなめらかになる所(額・鼻・顎・頬骨)は、広い照りを皮脂の量だけ細かく強くする。鋭い照り
    # (皮脂の膜)だけだと「額・鼻筋・頬骨に広い照りがなく粉をはたいたよう。きめの粒だけが細かく光る」と言われた
    # (確かめ役 i06、r2_1)
    soft = G.mul(G.clamp01(G.add(G.mul(tzone, 0.8), G.mul(cheek, 0.5))), G.mn(G.inp("Oil"), 0.5))
    rough = G.sub(rough, G.add(G.mul(tzone, 0.05), G.mul(soft, G.madd(darkf, 0.10, 0.28))))
    # 皮脂の多い所は細かい凹凸が皮脂で埋まるので、広い照りの法線の細部を減らす(85% から、多い所で 4 割まで)。
    # 鋭い照り(皮脂の膜)は細部を保ち、きめで細かく割れる
    n_spec = G.vmath("NORMALIZE", G.mixv(G.mul(G.mx(G.madd(soft, -0.8, 0.85), 0.4), pflat), n_macro, n_detail))
    ov = G.smooth(G.noise(G.offset(P, (3.0, 5.0, 8.0)), 1 / 2.5, 3.0, 0.6), 0.3, 0.7)
    # 濃い肌は、鋭い白い照り(皮脂の膜)を減らし、その分、肌の色の付いた広い照りを細かくする(暗い肌の上の白い照りは、
    # きめで割れると「粗く白く光る毛穴」「白い粒」に見えた。確かめ役 r2_4、r2_5)
    coat = G.mul(G.inp("Oil"), oilz, G.madd(cav, -0.7, 1.0), G.mix(G.inp("Rough Variation"), 1.0, G.madd(ov, 1.4, 0.3)),
                 G.madd(darkf, -0.45, 1.0))
    # 唇の濡れた照りは、唇の赤み(若さ)とともに強く(0.08〜0.21)、奥(合わせ目の側)ほど強い
    lip_coat = G.mul(lips, G.madd(lip_core, 0.6, 0.4), G.madd(lipc, 0.50, -0.08), G.madd(lip_cr, -0.5, 1.0))
    if LX:
        lip_coat = G.mul(lip_coat, LX["gloss"])              # 素の唇は、鋭い照りを弱く(強いとリップグロスに見える)
    coat = G.mx(coat, lip_coat)
    coat = G.clamp01(G.mx(coat, G.mul(nail, 0.8)))
    # 唇は色が濃く縦の筋が立つので、広い照りが筋ごとに白く散って、霜が降りたように色を薄める。広い照りを下げ、濡れた
    # 照りは皮脂の膜で出す(4 割まで下げて膜も弱めると「つや消しの粘土」と言われた。確かめ役 r2_1)
    spec = G.mul(G.inp("Specular"), G.madd(cav, -0.45, 1.0), G.madd(lips, -0.35, 1.0), G.madd(soft, 1.4, 1.0))

    # ---- 材質 ----
    G.section("材質")
    fres = G.node("ShaderNodeFresnel")
    G.put(fres.inputs["IOR"], 1.4)
    G.put(fres.inputs["Normal"], n_diff)
    keep = G.inv(G.mn(fres.outputs[0], 0.2))                 # 照りに回る分だけ拡散を減らす(上限 0.2)
    base = G.vmath("SCALE", albedo, scale=G.mul(keep, G.inv(G.clamp01(G.add(G.mul(pore, G.inp("Pores"), 0.13), wshade, G.mul(fine_w, G.inp("Fine Wrinkles"), 0.03), G.mul(lip_cr, lips, 0.07))))))   # 毛穴の底は少し暗い(照りの外でも毛穴が見えるように)。谷まで暗くすると蜂の巣の模様に見えた

    a = G.node("ShaderNodeBsdfPrincipled", subsurface_method="RANDOM_WALK_SKIN")
    a.label = "SkinC 拡散と散乱"
    G.put(a.inputs["Base Color"], base)
    # しわの溝の中は、散らない拡散を 0.5 まで混ぜる(溝の壁の向きで明暗が付く)。肌の中で散る光は、法線だけの凹凸の
    # 陰をほとんど出さないので、しわは塗った陰の色(wshade)でしか見えず、「しわの谷が色の線で、形の陰でない」
    # 「溝の中が赤茶色に光る」「彫った溝」と言われ続けた(確かめ役 r3_5〜r3_8)
    G.put(a.inputs["Subsurface Weight"], G.madd(G.smooth(wr, 0.0, 0.7), -0.5, 1.0))
    G.put(a.inputs["Subsurface Radius"], G.inp("SSS Radius"))
    # 耳は薄いので、後ろからの光で全体が橙に光る(「耳が均一なオレンジピンクで、蝋のように透けている」確かめ役 r2_4)。
    # 耳の散乱の距離を半分にする
    # 唇とそのまわりも短く(唇の赤が、縁の外の肌へ広くにじんだ)
    G.put(a.inputs["Subsurface Scale"],
          G.div(G.mul(G.inp("SSS Scale"), 0.001, G.madd(ear, G.madd(darkf, -0.25, -0.5), 1.0),
                      G.madd(G.smooth(lipw, 0.0, 0.5), -0.35, 1.0)), G.inp("Scale")))
    G.put(a.inputs["Subsurface IOR"], 1.4)
    G.put(a.inputs["Subsurface Anisotropy"], G.inp("SSS Anisotropy"))
    G.put(a.inputs["Specular IOR Level"], 0.0)
    G.put(a.inputs["Roughness"], 0.6)
    G.put(a.inputs["Sheen Weight"], G.mul(G.inp("Fuzz"), G.inv(G.clamp01(G.add(lips, nail)))))
    G.put(a.inputs["Sheen Roughness"], 0.5)
    tint = G.node("ShaderNodeGamma")                          # 産毛の照りは肌の色に寄せる(白いと濃い肌が灰をかぶって見えた)
    G.put(tint.inputs["Color"], albedo)
    G.put(tint.inputs["Gamma"], 0.5)
    G.put(a.inputs["Sheen Tint"], tint.outputs["Color"])
    G.put(a.inputs["Normal"], n_diff)

    b = G.node("ShaderNodeBsdfPrincipled")
    b.label = "SkinC 照り"
    G.put(b.inputs["Base Color"], (0.0, 0.0, 0.0, 1.0))
    G.put(b.inputs["IOR"], 1.4)
    G.put(b.inputs["Specular IOR Level"], spec)
    # 濃い肌では、広い照りを肌の色へ寄せる。暗い肌の上の白い広い照りは、前からの弱い光でも灰紫の粉に見えた(照りを
    # 切ると消えた。確かめ役 i06〜r2_4「向かって左側の灰紫のくすみ」)。広い照りには、表皮の浅い所で散って戻る光も
    # 入っていて、その光はメラニンの色が付く。鋭い照り(皮脂の膜)は白いまま
    # 明るい肌の側を、ちょうど白(1, 1, 1)にしない。この色は入力(メラニン)だけから決まる定数で、Blender は
    # Principled BSDF の照りの色が白かどうかでシェーダーの作りを変える。ちょうど白だと、肌の色のつまみが濃い側へ
    # 入ったとき(メラニン 0.62 を超えたとき)に、EEVEE の組み立て直し(約 10 秒。その間は肌が白い)が起きた
    G.put(b.inputs["Specular Tint"], G.mixc(G.mul(darkf, 0.85), (1.0, 0.9995, 0.999, 1.0), (1.0, 0.70, 0.52, 1.0)))
    G.put(b.inputs["Roughness"], rough)
    G.put(b.inputs["Coat Weight"], coat)
    # 接写の細部: 唇の鋭い照りをぼかす(皮脂の粗さのままでは、濡れた帯の照りになる)
    G.put(b.inputs["Coat Roughness"], G.mix(G.mul(lips, lip_core), G.inp("Oil Roughness"), LX["crough"])
          if LX else G.inp("Oil Roughness"))
    G.put(b.inputs["Coat IOR"], 1.45)
    G.put(b.inputs["Normal"], n_spec)
    G.put(b.inputs["Coat Normal"], n_coat)

    # 面を斜めから見る所(輪郭の近く)の照りを減らす(Edge Specular は残す割合)。実際の肌は、毛穴・きめ・産毛が斜めからの
    # 光をさえぎるが、法線だけの凹凸はさえぎらないので、後ろからの光の照りが広い灰色の膜になる(濃い肌の顔の横・顎・首が
    # 「灰色に粉をふいたよう」。確かめ役 i06〜r2_2)。照りの強さ(Specular IOR Level)を下げるだけでは、斜めの面の反射は
    # 残った(斜めでは屈折率によらず反射が 1 に近づく)。相手のいない Mix Shader で、照りの量そのものを減らす
    lw = G.node("ShaderNodeLayerWeight")
    G.put(lw.inputs["Blend"], 0.5)
    G.put(lw.inputs["Normal"], n_macro)
    fade = G.node("ShaderNodeMixShader")
    G.put(fade.inputs[0], G.mul(G.inv(G.inp("Edge Specular")), G.smooth(lw.outputs["Facing"], 0.1, 0.65)))
    g.links.new(b.outputs[0], fade.inputs[1])
    add = G.node("ShaderNodeAddShader")
    g.links.new(a.outputs[0], add.inputs[0])
    g.links.new(fade.outputs[0], add.inputs[1])
    dark = G.node("ShaderNodeBsdfDiffuse")
    G.put(dark.inputs["Color"], (0.03, 0.012, 0.01, 1.0))
    mixs = G.node("ShaderNodeMixShader")
    G.put(mixs.inputs[0], G.mul(geo.outputs["Backfacing"], G.inp("Backface Dark")))
    g.links.new(add.outputs[0], mixs.inputs[1])
    g.links.new(dark.outputs[0], mixs.inputs[2])

    out = G.node("NodeGroupOutput")
    g.links.new(mixs.outputs[0], out.inputs["BSDF"])
    G.put(out.inputs["Height"], height)
    G.put(out.inputs["Albedo"], albedo)
    G.put(out.inputs["Roughness"], rough)
    G.put(out.inputs["Normal"], n_detail)
    if closeup:
        # 高さは形の変位に回す(api.set_closeup)。中の法線の凹凸を残すと、形と二重になる
        for n in g.nodes:
            if n.bl_idname == "ShaderNodeBump":
                n.inputs["Strength"].default_value = 0.0
    G.arrange()

    if old is not None and old != g:                          # 古い版を使っている材質を新しい版へ(値とつなぎは名前で)
        snap = _snapshot_users(old)
        old.user_remap(g)
        bpy.data.node_groups.remove(old)
        g.name = name
        _restore_users(snap, g)
    return g


def ensure_group(closeup=False):
    g = bpy.data.node_groups.get(GROUP_CLOSEUP if closeup else GROUP)
    if g is None or g.get("skin_c_version") != VERSION:
        g = build_group(closeup=closeup)
    return g
