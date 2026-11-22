"""肌の色を、メラニンと血の量から計算する(bpy を使わない。numpy だけ)。

考え方(Donner & Jensen 2006「A Spectral BSSRDF for Shading Human Skin」、Jacques 1998 の式):
  - 肌を 2 層とみる。上が表皮(薄い。メラニンが光を吸う)、下が真皮(厚い。血のヘモグロビンが光を吸う)。
  - 波長ごとに各層の吸収と散乱を求め、Kubelka-Munk の 2 層の式で「返ってくる光の割合」を出す。
  - それを D65 の光と等色関数で積分し、線形の sRGB の色にする。これが Blender の Base Color(肌の中で散った後の色)。
メラニンの量と血の量を横と縦にとった色の表(LUT)を作り、材質の中で引く。色白から色黒まで、赤みのある所から
青白い所まで、同じ表の上を動くので、ありえない色になりにくい。

データの出どころ:
  - ヘモグロビンの吸光係数: Scott Prahl がまとめた表(omlc.org/spectra/hemoglobin、Gratzer と Kollias の測定)。
  - メラニン・素の皮膚の吸収、散乱の式: Jacques(omlc.org/news/jan98/skinoptics.html)、Donner & Jensen 2006。
  - 等色関数: Wyman, Sloan, Shirley 2013 の近似式。D65: CIE の表(10 nm ごと)。
"""
import numpy as np

WL = np.arange(380.0, 740.0, 10.0)                       # 波長 nm(36 点)

# ヘモグロビンのモル吸光係数 [cm^-1/(mol/L)]、380〜730 nm を 10 nm ごと(Prahl の表から)
_HBO2 = np.array([109564, 167748, 266232, 466840, 480360, 246072, 102580, 62816, 44480, 33209, 26629, 23684, 20933,
                  20035, 24202, 39957, 53236, 43016, 32613, 44496, 50104, 14401, 3200, 1506, 942, 610, 442, 368, 320,
                  294, 278, 276, 290, 314, 348, 390], float)
_HB = np.array([145232, 167780, 223296, 303956, 407560, 528600, 413280, 103292, 23389, 16156, 14550, 16684, 20862,
                25774, 31590, 39036, 46592, 53412, 53788, 45072, 37020, 28324, 14677, 9444, 6510, 5149, 4345, 3750,
                3227, 2795, 2408, 2052, 1794, 1540, 1326, 1102], float)
# 全血(ヘモグロビン 150 g/L、分子量 64500)の吸収係数 [mm^-1]
MUA_OXY = 2.303 * _HBO2 * 150.0 / 64500.0 / 10.0
MUA_DEOXY = 2.303 * _HB * 150.0 / 64500.0 / 10.0

# D65 の相対分光分布(380〜730 nm、10 nm ごと)
_D65 = np.array([49.98, 54.65, 82.75, 91.49, 93.43, 86.68, 104.87, 117.01, 117.81, 114.86, 115.92, 108.81, 109.35,
                 107.80, 104.79, 107.69, 104.41, 104.05, 100.00, 96.33, 95.79, 88.69, 90.01, 89.60, 87.70, 83.29,
                 83.70, 80.03, 80.21, 82.28, 78.28, 69.72, 71.61, 74.35, 61.60, 69.89], float)

_XYZ2RGB = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]])

# 表(LUT)の軸。横 u がメラニン、縦 v が血。u, v は 0〜1 で、量は 3 乗で伸ばす(少ない側を細かく刻む)
MELANIN_MAX = 0.70          # 表皮に占めるメラノソームの体積の割合の上限(実際の人は 0.45 ほどまで。余裕を持たせる)
BLOOD_MAX = 0.30            # 真皮に占める血の体積の割合の上限
EPIDERMIS_MM = 0.07         # 表皮の厚さ(顔)
THIN_MM = 0.02              # 唇やまぶたの薄い表皮(血の色が強く出る)
PHEOMELANIN = 0.30          # メラニンのうちフェオメラニン(赤〜黄)の割合
OXYGENATION = 0.90          # 血の酸素飽和度。赤みで増える血は動脈の側なので高めにとる
# 血のある場所。血を真皮の全部に一様に入れると、血を増やしたとき赤(600 nm より長い光は深くまで進む)まで大きく減り、
# 青はほとんど減らず、赤みが藤色・薄紫に寄った(頬の赤みが「薄紫の雲」、唇が桃色。確かめ役 i04〜i06)。
# 実際の赤み(紅斑)は a* が大きく上がり、b* はあまり動かない。そこで、動く血は浅い真皮の板(毛細血管と浅い血管網)
# と表皮のすぐ下(毛細血管の輪)に置き、その下の深い層の血は一定にする
VESSEL_MM = 0.30            # 血の量が動く浅い真皮の板の厚さ
DEEP_BLOOD = 0.02           # 深い層の血の体積の割合(一定)
EPI_BLOOD = 0.6             # 表皮の層に入れる血(真皮の血に対する割合。乳頭の毛細血管の輪)
# 表皮を通る光の道のりの倍率。薄い表皮はほぼまっすぐ通るので、散った光の 2 より小さい。2 のままだと濃い肌の赤が
# 測定(交差偏光の拡散の色で R 0.15〜0.25、G 0.07〜0.12、B 0.04〜0.08)より低く、灰色に寄った
EPI_PATH = 1.2
# カロテン(と黄色い色素)の量。0 では肌が桃色がかった灰色に寄った(b* 6〜12)。1 で実測の b* 15〜19 に入る
# (Xiao ほか 2017 の頬の測定: 白人 L* 63 a* 12 b* 15、中国人 L* 61 a* 11 b* 16、タイ人 L* 59 a* 11 b* 18)
CAROTENE = 0.7              # 血を浅い層に置く作りにしたとき b* が 1.5 上がったので、1.0 から下げた


def _g(x, mu, s1, s2):
    s = np.where(x < mu, s1, s2)
    return np.exp(-0.5 * ((x - mu) / s) ** 2)


def cmf(wl=WL):
    """CIE 1931 の等色関数の近似(Wyman 2013)。(n, 3)。"""
    x = 1.056 * _g(wl, 599.8, 37.9, 31.0) + 0.362 * _g(wl, 442.0, 16.0, 26.7) - 0.065 * _g(wl, 501.1, 20.4, 26.2)
    y = 0.821 * _g(wl, 568.8, 46.9, 40.5) + 0.286 * _g(wl, 530.9, 16.3, 31.1)
    z = 1.217 * _g(wl, 437.0, 11.8, 36.0) + 0.681 * _g(wl, 459.0, 26.0, 13.8)
    return np.stack([x, y, z], -1)


def mua_eumelanin(wl=WL):
    return 6.6e10 * wl ** -3.33           # mm^-1


def mua_pheomelanin(wl=WL):
    return 2.9e14 * wl ** -4.75           # mm^-1


def mua_baseline(wl=WL):
    return 0.0244 + 8.53 * np.exp(-(wl - 154.0) / 66.2)   # 色素のない皮膚 mm^-1


def mus_reduced(wl=WL):
    return 14.74 * wl ** -0.22 + 2.2e11 * wl ** -4.0      # 換算散乱係数 mm^-1


def mua_carotene(wl=WL):
    """カロテンの吸収の形(450〜480 nm の山)。大きさは carotene の係数で決める。"""
    return np.exp(-0.5 * ((wl - 455.0) / 22.0) ** 2) + 0.9 * np.exp(-0.5 * ((wl - 482.0) / 14.0) ** 2)


def _km_layer(mua, mus, d, path=2.0):
    """Kubelka-Munk の 1 層。厚さ d [mm] の反射率 R と透過率 T。path は光の道のりの倍率(散った光は 2)。"""
    k = path * mua
    s = np.maximum(0.75 * mus, 1e-6)
    a = 1.0 + k / s
    b = np.sqrt(np.maximum(a * a - 1.0, 1e-12))
    x = np.minimum(b * s * d, 50.0)
    sh, ch = np.sinh(x), np.cosh(x)
    den = a * sh + b * ch
    return sh / den, b / den


def _km_infinite(mua, mus):
    k = 2.0 * mua
    s = np.maximum(0.75 * mus, 1e-6)
    a = 1.0 + k / s
    return a - np.sqrt(np.maximum(a * a - 1.0, 0.0))


def reflectance(melanin, blood, pheo=PHEOMELANIN, oxy=OXYGENATION, carotene=CAROTENE, epidermis_mm=EPIDERMIS_MM,
                epi_blood=EPI_BLOOD, blood_gain=1.0, vessel_mm=VESSEL_MM, deep_blood=DEEP_BLOOD, wl=WL):
    """肌の分光反射率。melanin と blood は体積の割合(配列でもよい)。返り値の形は (..., 波長)。

    層は上から、表皮(メラニンと、毛細血管の輪の血)、浅い真皮の板(厚さ vessel_mm。blood の血)、深い層(血は
    deep_blood で一定)。vessel_mm が None なら、真皮の全部に blood の血を入れる(前の作り)。"""
    cm = np.asarray(melanin, float)[..., None]
    chb = np.minimum(np.asarray(blood, float)[..., None] * blood_gain, 0.9)
    base = mua_baseline(wl)
    mel = (1.0 - pheo) * mua_eumelanin(wl) + pheo * mua_pheomelanin(wl)
    hb = oxy * MUA_OXY + (1.0 - oxy) * MUA_DEOXY
    car = carotene * 2.0 * mua_carotene(wl)
    mua_e = cm * mel + (1.0 - cm) * base + epi_blood * chb * hb
    mua_d = chb * hb + (1.0 - chb) * base + car
    mus = mus_reduced(wl)
    r_e, t_e = _km_layer(mua_e, mus, epidermis_mm, EPI_PATH)
    if vessel_mm is None:
        r_d = _km_infinite(mua_d, 0.5 * mus)               # 真皮の散乱は表皮の半分(Donner & Jensen)
    else:
        r_deep = _km_infinite(deep_blood * hb + (1.0 - deep_blood) * base + car, 0.5 * mus)
        r_v, t_v = _km_layer(mua_d, 0.5 * mus, vessel_mm)
        r_d = r_v + t_v * t_v * r_deep / (1.0 - r_v * r_deep)
    return r_e + t_e * t_e * r_d / (1.0 - r_e * r_d)


def to_linear_srgb(refl, wl=WL):
    """分光反射率を D65 の下の線形 sRGB に。"""
    c = cmf(wl) * _D65[:, None]
    xyz = refl @ c / c[:, 1].sum()
    return xyz @ _XYZ2RGB.T


def melanin_fraction(u):
    return MELANIN_MAX * np.clip(u, 0.0, 1.0) ** 3


def blood_fraction(v):
    return BLOOD_MAX * np.clip(v, 0.0, 1.0) ** 3


def albedo(u, v, **kw):
    """表の座標 (u, v) の肌の色(線形 sRGB、0〜1 に切る)。"""
    rgb = to_linear_srgb(reflectance(melanin_fraction(u), blood_fraction(v), **kw))
    return np.clip(rgb, 0.0, 1.0)


def build_lut(n=64, **kw):
    """色の表。形は (n, n, 3)、[縦 v(血), 横 u(メラニン)]。薄い表皮の表は epidermis_mm=THIN_MM で作る。"""
    t = (np.arange(n) + 0.5) / n
    u, v = np.meshgrid(t, t)
    return albedo(u, v, **kw).astype(np.float32)


def srgb_encode(lin):
    lin = np.clip(lin, 0.0, 1.0)
    return np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** (1 / 2.4) - 0.055)


def white_point():
    """確かめ用: 完全な白の XYZ の色度 (x, y)。D65 は (0.3127, 0.3290)。"""
    c = cmf() * _D65[:, None]
    xyz = c.sum(0)
    return xyz[0] / xyz.sum(), xyz[1] / xyz.sum()
