"""SkinC のつまみの一覧と、年齢・肌の色から細かい値を決める規則(bpy を使わない)。

つまみは 2 段ある。
  上の段(人が触る): 年齢、肌の色(色白 0 〜 色黒 1)、性別、血色、つや、そばかす、ほくろ、肌あれ など少数。
  下の段(材質の節点グループ SkinC の入力): INPUTS の一覧。上の段から derive() で決まる。画面で個別にも直せる。
"""

# ---- 節点グループの入力 ------------------------------------------------------
# (名前, 型, 既定, 最小, 最大, 区分, 日本語の名前, 説明)   型: F 数、C 色、V ベクトル、Z 場所の重み(値を見せない)、
#   P 位置(頂点の属性をつなぐ。値を見せない)、A 数の属性(頂点の属性をつなぐ。値を見せない)
PANELS = [
    ("Color", "色"),
    ("Spots", "しみ・そばかす"),
    ("Relief", "凹凸"),
    ("Specular", "つや"),
    ("Subsurface", "透け"),
    ("Zones", "場所の重み"),
    ("Setup", "設定"),
]

INPUTS = [
    ("Melanin", "F", 0.50, 0.0, 1.0, "Color", "メラニン", "肌の色の濃さ(色の表の横)。色白 0.36 〜 色黒 0.95"),
    ("Blood", "F", 0.42, 0.0, 1.0, "Color", "血色", "血の量(色の表の縦)。青白い 0.3 〜 赤い 0.6"),
    ("Warmth", "F", 0.0, -1.0, 1.0, "Color", "黄み", "正で黄み(オリーブ)、負で桃色寄り"),
    ("Saturation", "F", 1.0, 0.0, 2.0, "Color", "彩度", "肌の色の彩度の倍率"),
    ("Tone Variation", "F", 0.3, 0.0, 1.0, "Color", "色むら(大)", "数 cm の大きさのメラニンのむら"),
    ("Mottle", "F", 0.3, 0.0, 1.0, "Color", "血色のむら", "数 mm 〜 1 cm の赤みのまだら"),
    ("Flush", "F", 0.4, 0.0, 1.0, "Color", "頬・鼻・耳の赤み", "場所の重み(頬、鼻、耳、顎)の赤み"),
    ("Lip Color", "F", 0.7, 0.0, 1.0, "Color", "唇の赤み", "唇の血色の強さ(年齢と性別で落ちる)"),
    ("Lip Melanin", "F", 0.7, 0.0, 1.2, "Color", "唇のメラニン",
     "唇に残すメラニンの割合。小さいと赤い唇、1 に近いと肌の色に近い茶の唇(男性、高齢)、1 を超えると縁が肌より濃い(濃い肌)"),
    ("Eye Area Dark", "F", 0.3, 0.0, 1.0, "Color", "目のまわりの濃さ", "まぶたと目のまわりの色の濃さ"),
    ("Under Eye", "F", 0.2, 0.0, 1.0, "Color", "目の下の青み", "目の下のくまの強さ"),
    ("Albedo Override", "C", (0.5, 0.35, 0.3, 1.0), None, None, "Color", "肌の絵", "自分の肌の色の絵をつなぐ(使うときは下の割合を上げる)"),
    ("Albedo Mix", "F", 0.0, 0.0, 1.0, "Color", "肌の絵の割合", "0 で計算した色、1 でつないだ絵の色"),

    ("Freckles", "F", 0.0, 0.0, 1.0, "Spots", "そばかす", "そばかすの量"),
    ("Freckle Size", "F", 1.0, 0.4, 3.0, "Spots", "そばかすの大きさ", "倍率"),
    ("Age Spots", "F", 0.0, 0.0, 1.0, "Spots", "しみ", "年齢のしみ(数 mm 〜 1 cm の茶色い斑)"),
    ("Moles", "F", 0.2, 0.0, 1.0, "Spots", "ほくろ", "ほくろの量"),
    ("Redness Spots", "F", 0.1, 0.0, 1.0, "Spots", "赤い点", "小さな赤み(吹き出物の跡、毛細血管)"),
    ("Veins", "F", 0.0, 0.0, 1.0, "Spots", "血管", "青い血管の透け"),
    ("Capillaries", "F", 0.0, 0.0, 1.0, "Spots", "毛細血管", "頬と小鼻の細い赤い血管(高齢の色白の肌)"),

    ("Pores", "F", 1.0, 0.0, 3.0, "Relief", "毛穴", "毛穴の深さの倍率"),
    ("Pore Size", "F", 1.0, 0.5, 2.5, "Relief", "毛穴の大きさ", "毛穴の間隔と径の倍率"),
    ("Micro Relief", "F", 1.0, 0.0, 3.0, "Relief", "きめ", "皮溝の網目の深さの倍率"),
    ("Fine Wrinkles", "F", 0.0, 0.0, 1.0, "Relief", "小じわ", "細かいしわ(年齢)"),
    ("Wrinkles", "F", 0.0, 0.0, 1.0, "Relief", "しわ", "額、目尻、口のまわりの深いしわ(年齢)"),
    ("Lip Lines", "F", 1.0, 0.0, 3.0, "Relief", "唇の縦じわ", "唇の縦の筋の深さ"),
    ("Bump Strength", "F", 1.0, 0.0, 3.0, "Relief", "凹凸の強さ", "全体の倍率"),
    ("Diffuse Detail", "F", 0.5, 0.0, 1.0, "Relief", "拡散に出す凹凸", "細かい凹凸を肌の色の陰に出す割合(小さいほどなめらか。つやには全部出る)"),

    ("Roughness", "F", 0.50, 0.15, 0.9, "Specular", "粗さ", "広い照りの粗さ"),
    ("Specular", "F", 0.5, 0.0, 1.0, "Specular", "照りの強さ", "0.5 が屈折率 1.4 の素の反射"),
    ("Edge Specular", "F", 1.0, 0.0, 1.0, "Specular", "斜めの面の照り",
     "斜めから見た面(輪郭の近く)に残す照りの割合。濃い肌は小さく(後ろからの光の白い膜で灰色にくすむのを防ぐ)"),
    ("Oil", "F", 0.35, 0.0, 1.0, "Specular", "皮脂", "鋭い照り(皮脂の膜)の強さ。額・鼻・顎で強まる"),
    ("Oil Roughness", "F", 0.28, 0.08, 0.6, "Specular", "皮脂の粗さ", "鋭い照りの粗さ"),
    ("Rough Variation", "F", 0.5, 0.0, 1.0, "Specular", "照りのむら", "粗さと皮脂のむら"),
    ("Fuzz", "F", 0.2, 0.0, 1.0, "Specular", "産毛の照り", "輪郭のやわらかい照り"),

    ("SSS Scale", "F", 4.0, 0.0, 20.0, "Subsurface", "散乱の距離(mm)", "赤い光が肌の中を進む距離(肌の測定値は 4 mm 前後)"),
    ("SSS Radius", "V", (1.0, 0.37, 0.19), None, None, "Subsurface", "散乱の比(赤・緑・青)", "色ごとの距離の比"),
    ("SSS Anisotropy", "F", 0.8, 0.0, 0.95, "Subsurface", "散乱の向き", "0 で四方、大きいほど前へ"),
    ("Backface Dark", "F", 1.0, 0.0, 1.0, "Subsurface", "裏面を暗く", "面の裏(口の中から見える皮膚の裏)を暗くする"),

    ("Zone Cheek", "Z", 0.0, 0.0, 1.0, "Zones", "頬", ""),
    ("Zone Nose", "Z", 0.0, 0.0, 1.0, "Zones", "鼻", ""),
    ("Zone Forehead", "Z", 0.0, 0.0, 1.0, "Zones", "額", ""),
    ("Zone Chin", "Z", 0.0, 0.0, 1.0, "Zones", "顎", ""),
    ("Zone Eye", "Z", 0.0, 0.0, 1.0, "Zones", "目のまわり", ""),
    ("Zone Under Eye", "Z", 0.0, 0.0, 1.0, "Zones", "目の下", ""),
    ("Zone Lips", "Z", 0.0, 0.0, 1.0, "Zones", "唇", ""),
    ("Zone Lip Upper", "Z", 0.0, 0.0, 1.0, "Zones", "上唇", ""),
    ("Zone Ear", "Z", 0.0, 0.0, 1.0, "Zones", "耳", ""),
    ("Zone Nail", "Z", 0.0, 0.0, 1.0, "Zones", "爪", ""),
    ("Wrinkle Phase", "A", 0.0, None, None, "Zones", "しわの位相",
     "しわを横切る向きに、しわ 1 本ごとに 1 増える値(頂点の属性 skc_wr_u)。しわはこの値の等高線に沿って走る"),
    ("Wrinkle Weight", "A", 0.0, None, None, "Zones", "しわの重み", "しわの深さの倍率(頂点の属性 skc_wr_w)"),
    ("Wrinkle Onset", "A", 0.0, None, None, "Zones", "しわの出はじめ",
     "入力 Wrinkles がこの値を超えると出はじめる(頂点の属性 skc_wr_on。目尻 0、額 0.1、口のまわり 0.5 など)"),
    ("Wrinkle Warp", "A", 0.0, None, None, "Zones", "しわの乱れ",
     "波打ち・1 本ごとの深さの差・途切れの強さ(頂点の属性 skc_wr_k。並んだしわは 1、ほうれい線など 1 本の溝は 0.3)"),

    ("Scale", "F", 1.0, 0.0001, 1000.0, "Setup", "1 単位の長さ(m)", "物体の座標 1 が何メートルか"),
    ("Seed", "F", 0.0, 0.0, 1000.0, "Setup", "乱数の種", "模様の位置をずらす"),
    ("Position", "P", (0.0, 0.0, 0.0), None, None, "Setup", "元の形の上の位置",
     "変形の前の位置(頂点の属性 skc_rest)をつなぐ。模様はこの位置で作るので、動かしても流れない"),
]

INPUT_NAMES = [i[0] for i in INPUTS]
DEFAULTS = {i[0]: i[2] for i in INPUTS}
ZONES = [i[0] for i in INPUTS if i[1] == "Z"]
ATTR_INPUTS = {"Wrinkle Phase": "skc_wr_u", "Wrinkle Weight": "skc_wr_w", "Wrinkle Onset": "skc_wr_on",
               "Wrinkle Warp": "skc_wr_k"}
REST_ATTR = "skc_rest"                                  # 変形の前の位置(物体の座標)の頂点の属性
ZONE_ATTR = {z: "skc_" + z[5:].lower().replace(" ", "_") for z in ZONES}   # "Zone Under Eye" -> "skc_under_eye"
PACK_PREFIX = "skc_pk"                                  # 材質が読む、3 つずつ詰めた属性の名前の頭(skc_pk0 ...)


def packs():
    """材質が読む属性の詰め方: [(詰めた属性の名前, [元の頂点グループ・属性の名前], [節点グループの入力の名前]), ...]。

    場所の重み(頂点グループ)としわの属性を、3 つずつ 1 個のベクトルの属性に詰める(pack.py)。EEVEE は 1 つの材質が
    読める頂点の属性が 14 個までで、1 つずつ読むと材質が作れなかった。場所や属性を足すと、この一覧が自動で伸びる。"""
    src = [(ZONE_ATTR[z], z) for z in ZONES] + [(a, i) for i, a in ATTR_INPUTS.items()]
    return [(f"{PACK_PREFIX}{k // 3}", [s for s, _ in src[k:k + 3]], [i for _, i in src[k:k + 3]])
            for k in range(0, len(src), 3)]

# ---- 上の段(人が触るつまみ) --------------------------------------------------
MASTER = {
    "age": 25.0,          # 歳
    "tone": 0.30,         # 肌の色 0(色白)〜 1(色黒)
    "sex": 0.0,           # 0 女性、1 男性(毛穴・皮脂・赤みが変わる)
    "blood": 0.5,         # 血色 0(青白い)〜 1(赤ら顔)
    "warmth": 0.0,        # 黄み −1 〜 1
    "oil": 0.5,           # 皮脂 0(乾いた肌)〜 1(脂っぽい)
    "freckles": 0.0,      # そばかす 0 〜 1
    "moles": 0.2,         # ほくろ 0 〜 1
    "sun": 0.3,           # 日焼け・光老化 0 〜 1(しみ、色むら)
    "blemish": 0.1,       # 肌あれ(赤い点)0 〜 1
    "smooth": 0.0,        # なめらかさ 0(素の肌)〜 1(化粧や加工でならした肌)
    "seed": 0.0,
}
MASTER_LABELS = {
    "age": "年齢", "tone": "肌の色", "sex": "男性らしさ", "blood": "血色", "warmth": "黄み", "oil": "皮脂",
    "freckles": "そばかす", "moles": "ほくろ", "sun": "日焼け・しみ", "blemish": "肌あれ", "smooth": "なめらかさ",
    "seed": "乱数の種",
}
MASTER_RANGE = {"age": (0.0, 100.0), "warmth": (-1.0, 1.0), "seed": (0.0, 1000.0)}   # ほかは 0〜1

# 肌の色の目安(頬の明るさ L* の測定値に合わせた 6 段)。tone → 色の表の横 u は melanin_u
TONES = [("とても色白", 0.0, 72), ("色白", 0.15, 67), ("明るい中間", 0.30, 63), ("褐色", 0.50, 55),
         ("濃い褐色", 0.75, 43), ("とても濃い", 1.0, 33)]


def _lerp(a, b, t):
    return a + (b - a) * t


def _ramp(x, x0, x1):
    """x0 で 0、x1 で 1 の直線(外は 0 と 1)。"""
    if x1 == x0:
        return 1.0 if x >= x1 else 0.0
    return min(1.0, max(0.0, (x - x0) / (x1 - x0)))


def _curve(x, pts):
    """折れ線。pts は (x, y) の昇順。"""
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return _lerp(y0, y1, (x - x0) / (x1 - x0))
    return pts[-1][1]


def melanin_u(tone):
    """肌の色 0〜1 を色の表の横 u に。0 で L* 72(メラニン 3%)、0.3 で L* 63(11%)、0.75 で L* 43(36%)、1 で 60%。"""
    return 0.36 + 0.59 * min(1.0, max(0.0, tone))


def fuzz_spec(master, vals):
    """上の段のつまみ master と下の段の値 vals(derive の返り値)から、うぶ毛(fuzz.py)の作りを決める。

    density: 1 cm2 あたりの本数(生える密度が 1 の所)、length: 長さの中央(m)、radius: 根元の半径(m)、
    melanin: 毛の色(Principled Hair BSDF のメラニン)、seed: 乱数の種。
    実際のうぶ毛は、太さ 0.02 mm ほど、長さ 1 mm ほど。濃い肌は毛も濃く、後ろからの光で白く光ると灰色の粉に見える
    ので、少なく短くする。色の薄い毛(メラニン 0.1)は、後ろからの光を通して白く光り、顔の輪郭に霜が降りたように見えた"""
    m = {**MASTER, **(master or {})}
    age, sex = float(m["age"]), float(m["sex"])
    u = float(vals.get("Melanin", 0.5))
    dark = min(1.0, max(0.0, (u - 0.62) / 0.23))
    child = 1.0 - _ramp(age, 8.0, 18.0)
    old = _ramp(age, 45.0, 80.0)
    return {
        "density": 60.0 * (1.0 - 0.45 * dark) * (1.0 - 0.3 * float(m["smooth"])),
        "length": 0.9e-3 * (1.0 - 0.15 * child + 0.2 * old - 0.1 * sex) * (1.0 - 0.2 * dark),
        "radius": 9.0e-6 * (1.0 + 0.15 * sex + 0.1 * old),
        "melanin": _curve(u, [(0.36, 0.22), (0.6, 0.32), (0.85, 0.55), (0.95, 0.65)]),
        "seed": int(float(m["seed"])) + 7,
    }


def derive(master=None, **kw):
    """上の段のつまみから、節点グループの入力の値(辞書)を決める。

    年齢の規則(文献の傾向を数にしたもの。調べは docs/research/2026-11-22-skin-shader-survey.md):
      - 子ども: 毛穴も皮溝も浅く、皮脂が少なく、頬が赤い。肌が薄く光がよく透ける。
      - 10 代後半〜20 代: 基準。皮脂が多い。
      - 30〜40 代: 毛穴が開き、小じわが出はじめ、色むらが増える。
      - 50〜60 代: しわ、しみ、くすみ(血色が落ち黄みが増す)、目のまわりが濃くなる、乾く。
      - 70 代〜: 深いしわ、ちりめんのきめ、しみが多い、肌が薄く血管が透ける、唇が薄い色に。
    肌の色の規則:
      - 濃い肌はしわが遅い(約 5 年)。そばかすは出にくい。色むら(濃い所と薄い所)は出やすい。
      - 濃い肌は赤みが色に出にくい(色の表が自動でそうなる)。唇のメラニンが多い。照りが目立つ。
    """
    m = {**MASTER, **(master or {}), **kw}
    age, tone, sex = float(m["age"]), float(m["tone"]), float(m["sex"])
    smooth = float(m["smooth"])
    dark = _ramp(tone, 0.35, 0.8)                       # 濃い肌の度合い
    light = 1.0 - _ramp(tone, 0.1, 0.5)                 # 色白の度合い
    # しわの年齢(濃い肌は遅い)。8 年遅らせると、70 歳の濃い肌の男性が 62 歳に見えた(確かめ役 r2_4、r2_5)
    wage = age - 5.0 * dark
    old = _ramp(age, 45.0, 80.0)
    child = 1.0 - _ramp(age, 8.0, 18.0)
    teen = max(0.0, 1.0 - abs(age - 17.0) / 6.0)

    out = dict(DEFAULTS)
    out["Melanin"] = melanin_u(tone) + 0.02 * old * (1.0 - dark)           # 年とともに少し濃く(光老化)
    blood = _curve(age, [(0, 0.47), (10, 0.46), (20, 0.43), (40, 0.42), (60, 0.40), (80, 0.38), (100, 0.37)])
    out["Blood"] = blood + 0.10 * (float(m["blood"]) - 0.5) + 0.01 * sex
    out["Warmth"] = float(m["warmth"]) + 0.25 * old + 0.15 * _ramp(tone, 0.2, 0.45) * (1.0 - dark) + 0.4 * dark
    out["Saturation"] = 1.0 + 0.2 * dark                    # 濃い肌は灰色にくすんで見えやすい
    out["Tone Variation"] = (0.2 + 0.3 * _ramp(age, 25, 75) + 0.3 * float(m["sun"]) + 0.15 * dark) * (1.0 - 0.6 * smooth)
    out["Mottle"] = (0.36 + 0.18 * _ramp(age, 30, 75) + 0.15 * child + 0.3 * float(m["blemish"])) * (1.0 - 0.6 * smooth)
    out["Flush"] = (_curve(age, [(0, 0.75), (10, 0.7), (20, 0.45), (40, 0.4), (60, 0.45), (80, 0.5)])
                    + 0.3 * (float(m["blood"]) - 0.5) + 0.1 * sex * _ramp(age, 40, 60))
    # 唇: 赤みは年齢とともに落ち、男性は少し低い。メラニンの割合は、若い女性の色白の唇で小さく(赤い唇)、男性と高齢で
    # 肌に近づき(茶寄りのくすんだ唇)、濃い肌では肌より少し多い(縁が濃い茶で、奥だけ赤い)
    out["Lip Color"] = (_curve(age, [(0, 0.8), (20, 0.75), (40, 0.68), (60, 0.55), (80, 0.42), (100, 0.38)])
                        - 0.10 * sex * _ramp(age, 10, 20))
    out["Lip Melanin"] = _lerp(0.70 + (0.10 * sex + 0.25 * _ramp(age, 40, 80)) * _ramp(age, 10, 20), 1.05, dark)
    out["Eye Area Dark"] = 0.15 + 0.35 * _ramp(age, 30, 75) + 0.1 * dark
    out["Under Eye"] = (0.20 + 0.35 * _ramp(age, 28, 70)) * (1.0 - 0.5 * smooth) * (1.0 - 0.6 * dark)

    # 色白の肌は、そばかすのつまみが 0 でも、年とともに小さな茶色の点がまばらに出る(日焼けの跡)
    out["Freckles"] = (float(m["freckles"]) * (1.0 - 0.7 * dark)
                       + light * (0.06 + 0.15 * float(m["sun"])) * _ramp(age, 15, 40))
    out["Freckle Size"] = 1.0 + 0.3 * _ramp(age, 30, 60)
    out["Age Spots"] = min(1.0, _curve(age, [(30, 0.0), (45, 0.26), (60, 0.45), (75, 0.88), (85, 1.0)])
                           * (0.45 + 0.9 * float(m["sun"])) * (1.0 - 0.45 * dark))
    out["Moles"] = float(m["moles"]) * (0.4 + 0.6 * _ramp(age, 5, 25))
    out["Redness Spots"] = min(1.0, float(m["blemish"]) + 0.35 * teen + 0.15 * old * light)
    out["Veins"] = min(1.0, (0.05 + 0.5 * _ramp(age, 55, 90)) * (0.4 + 0.6 * light))
    out["Capillaries"] = 0.9 * _ramp(age, 40, 75) * light * (1.0 - 0.5 * smooth)

    out["Pores"] = (_curve(age, [(0, 0.15), (10, 0.3), (18, 0.8), (30, 1.0), (45, 1.25), (70, 1.35)])
                    * (1.0 + 0.3 * sex) * (1.0 - 0.7 * smooth))
    out["Pore Size"] = _curve(age, [(0, 0.7), (18, 0.9), (30, 1.0), (50, 1.2), (80, 1.35)]) * (1.0 + 0.12 * sex)
    out["Micro Relief"] = _curve(wage, [(0, 0.5), (20, 0.9), (40, 1.1), (60, 1.5), (80, 2.0)]) * (1.0 - 0.6 * smooth)
    # しわ・小じわ・しみは 40 代で目に見えて出る。前の曲線(45 歳でしわ 0.35、小じわ 0.3、しみ 0.1)は、45 歳の色白の
    # 女性が 34〜38 歳に見えた(確かめ役 i06、i07、r2_1。目尻のしわ以外に年齢の印がない)。しわの深さは Wrinkles の
    # 2 乗に近いので、40〜50 代を持ち上げる。60 歳は前と同じ(60 歳の男性は 62〜65 歳に見えていた)
    out["Fine Wrinkles"] = _curve(wage, [(26, 0.0), (45, 0.42), (60, 0.63), (75, 1.0)]) * (1.0 - 0.5 * smooth)
    out["Wrinkles"] = _curve(wage, [(25, 0.0), (35, 0.18), (45, 0.50), (55, 0.61), (65, 0.75), (75, 0.92), (85, 1.0)])
    out["Lip Lines"] = _curve(age, [(0, 0.5), (20, 0.9), (50, 1.3), (80, 2.0)])
    out["Diffuse Detail"] = 0.5 + 0.2 * old

    oil = float(m["oil"])
    oil_age = _curve(age, [(0, 0.35), (10, 0.45), (17, 1.15), (30, 1.0), (50, 0.8), (70, 0.55), (90, 0.45)])
    # 色白の肌は、同じ皮脂でも照りが肌の明るさに埋もれる(色白の 22 歳と 45 歳が「全面がつや消しで、皮脂の照りが
    # ない」と言われた。確かめ役 r2_5)。色白でも皮脂を多めに出す
    out["Oil"] = min(1.0, 0.65 * oil * oil_age * (1.0 + 0.2 * sex) * (1.0 + 0.4 * dark + 0.6 * light))
    out["Oil Roughness"] = 0.25 + 0.06 * old
    out["Roughness"] = 0.50 + 0.07 * old + 0.03 * child - 0.05 * (oil - 0.5) - 0.02 * smooth - 0.07 * dark
    out["Specular"] = 0.42 - 0.06 * dark                    # 濃い肌は広い照りが色を灰色に薄めるので少し下げる
    out["Edge Specular"] = 0.75 - 0.55 * dark              # 斜めの面に残す照り。濃い肌は灰色の膜に見えるので小さく
    out["Rough Variation"] = 0.45 + 0.3 * old
    out["Fuzz"] = (0.18 + 0.12 * child - 0.05 * sex) * (1.0 - 0.6 * dark)

    # 子どもと高齢の薄い肌は少し透ける。濃い肌は、表皮のメラニンが出入りの光を吸うので、透けが見えにくい(耳や影の境が
    # 橙に光った)
    out["SSS Scale"] = 4.0 * (1.0 + 0.25 * child + 0.1 * old) * (1.0 - 0.4 * dark)
    out["Seed"] = float(m["seed"])
    for name, kind, _d, lo, hi, *_rest in INPUTS:            # 範囲に収める
        if kind == "F":
            out[name] = min(hi, max(lo, float(out[name])))
    return out


# ---- プリセット(上の段の値の組) ----------------------------------------------
PRESETS = {
    "child_light": ("子ども・色白", {"age": 8, "tone": 0.12, "blood": 0.6, "oil": 0.3}),
    "young_light": ("20 代・色白", {"age": 22, "tone": 0.14, "blood": 0.5}),
    "young_medium": ("20 代・中間", {"age": 24, "tone": 0.34, "blood": 0.5}),
    "young_dark": ("20 代・濃い褐色", {"age": 25, "tone": 0.78, "blood": 0.5}),
    "middle_light": ("40 代・色白", {"age": 45, "tone": 0.16, "sun": 0.4}),
    "middle_medium": ("40 代・中間", {"age": 45, "tone": 0.38, "sun": 0.4}),
    "middle_dark": ("40 代・褐色", {"age": 45, "tone": 0.62, "sun": 0.3}),
    "old_light": ("70 代・色白", {"age": 72, "tone": 0.15, "sun": 0.5}),
    "old_medium": ("70 代・中間", {"age": 72, "tone": 0.38, "sun": 0.5}),
    "old_dark": ("70 代・濃い褐色", {"age": 72, "tone": 0.80, "sun": 0.3}),
    "freckled": ("そばかすの色白", {"age": 20, "tone": 0.06, "freckles": 0.8, "blood": 0.55}),
    "made_up": ("化粧でならした肌", {"age": 26, "tone": 0.22, "smooth": 0.8, "oil": 0.35}),
}
