"""skin_c の色の計算と規則のテスト(Blender の外。Blender 同梱の python で動かす。numpy が要る)。"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender" / "addons" / "skin_c"))

import numpy as np  # noqa: E402

import biophys  # noqa: E402
import params  # noqa: E402


def load_fuzz():
    """fuzz.py を Blender の外で読む(bpy は空の代わりを入れ、相対の import は params を直に渡す)。strands と flow は
    numpy だけで動く。"""
    import types
    sys.modules.setdefault("bpy", types.ModuleType("bpy"))
    src = (ROOT / "blender" / "addons" / "skin_c" / "fuzz.py").read_text(encoding="utf-8")
    mod = types.ModuleType("skin_c_fuzz")
    mod.params = params
    exec(compile(src.replace("from . import params", ""), "fuzz.py", "exec"), mod.__dict__)
    return mod


def lab(rgb):
    xyz = np.asarray(rgb) @ np.linalg.inv(biophys._XYZ2RGB).T
    wn = np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz / wn > 0.008856, np.cbrt(xyz / wn), 7.787 * xyz / wn + 16 / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])


class TestBiophys(unittest.TestCase):
    def test_white_point_is_d65(self):
        x, y = biophys.white_point()
        self.assertAlmostEqual(x, 0.3127, delta=0.002)
        self.assertAlmostEqual(y, 0.3290, delta=0.002)

    def test_white_reflector_is_white(self):
        rgb = biophys.to_linear_srgb(np.ones(len(biophys.WL)))
        np.testing.assert_allclose(rgb, 1.0, atol=0.01)

    def test_more_melanin_is_darker(self):
        us = np.linspace(0.3, 0.95, 8)
        y = [lab(biophys.albedo(u, 0.42))[0] for u in us]
        self.assertTrue(all(a > b for a, b in zip(y, y[1:])), y)

    def test_more_blood_is_redder(self):
        a = [lab(biophys.albedo(0.45, v))[1] for v in (0.3, 0.45, 0.6, 0.75)]
        self.assertTrue(all(p < q for p, q in zip(a, a[1:])), a)

    def test_tones_match_measured_skin(self):
        """頬の測定値(Xiao ほか 2017 など)の幅に入る: 明るい肌 L* 60〜72、a* 8〜15、b* 12〜21。"""
        for tone in (0.0, 0.15, 0.3):
            L, a, b = lab(biophys.albedo(params.melanin_u(tone), 0.42))
            self.assertTrue(58 <= L <= 74, (tone, L))
            self.assertTrue(8 <= a <= 15, (tone, a))
            self.assertTrue(12 <= b <= 21, (tone, b))
        L, a, b = lab(biophys.albedo(params.melanin_u(0.75), 0.42))
        self.assertTrue(36 <= L <= 48, L)
        self.assertTrue(a > 6 and b > 9, (a, b))

    def test_flush_is_red_not_mauve(self):
        """血を増やすと赤くなり(a* が上がる)、黄みはあまり落ちない。血を真皮の全部に一様に入れる前の作りは、
        b* が a* の 2 倍落ちて藤色に寄った(頬の赤みが薄紫、唇が桃色に見えた)。"""
        u = params.melanin_u(0.15)
        d = lab(biophys.albedo(u, 0.60)) - lab(biophys.albedo(u, 0.42))
        self.assertLess(d[0], -2.0)
        self.assertGreater(d[1], 4.0)
        self.assertGreater(d[2], -4.0)
        old = {"vessel_mm": None, "epi_blood": 0.0, "oxy": 0.75}
        d0 = lab(biophys.albedo(u, 0.60, **old)) - lab(biophys.albedo(u, 0.42, **old))
        self.assertLess(d0[2], -5.0)
        self.assertLess(d0[1], 3.5)

    def test_lips_are_red(self):
        """薄い表皮で血が多い所(唇)は、赤(色相 15〜40 度)で彩度が高い。"""
        L, a, b = lab(biophys.albedo(0.3, 0.85, epidermis_mm=biophys.THIN_MM, carotene=0.2, blood_gain=1.6))
        hue = float(np.degrees(np.arctan2(b, a)))
        self.assertTrue(15.0 < hue < 40.0, hue)
        self.assertGreater(a, 25.0)
        self.assertTrue(40.0 < L < 65.0, L)

    def test_thin_skin_is_redder(self):
        thick = lab(biophys.albedo(0.4, 0.85))
        thin = lab(biophys.albedo(0.4, 0.85, epidermis_mm=biophys.THIN_MM))
        self.assertGreater(thin[1], thick[1] + 3)

    def test_lut_shape_and_range(self):
        lut = biophys.build_lut(16)
        self.assertEqual(lut.shape, (16, 16, 3))
        self.assertTrue(0.0 < lut.min() and lut.max() < 1.0)


class TestParams(unittest.TestCase):
    def test_derive_keys_and_ranges(self):
        spec = {i[0]: i for i in params.INPUTS}
        for age in (0, 8, 17, 25, 45, 60, 75, 100):
            for tone in (0.0, 0.3, 0.6, 1.0):
                for sex in (0.0, 1.0):
                    out = params.derive(age=age, tone=tone, sex=sex, sun=1.0, blemish=1.0, freckles=1.0, oil=1.0)
                    for k, v in out.items():
                        self.assertIn(k, spec)
                        _n, kind, _d, lo, hi = spec[k][:5]
                        if kind == "F":
                            self.assertTrue(lo - 1e-6 <= v <= hi + 1e-6, (age, tone, sex, k, v))

    def test_age_trends(self):
        y, o = params.derive(age=22, tone=0.2), params.derive(age=75, tone=0.2)
        for k in ("Fine Wrinkles", "Wrinkles", "Age Spots", "Micro Relief", "Pore Size", "Roughness", "Veins"):
            self.assertGreater(o[k], y[k], k)
        for k in ("Lip Color", "Oil", "Blood"):
            self.assertLess(o[k], y[k], k)

    def test_child_is_smooth(self):
        c, a = params.derive(age=7, tone=0.2), params.derive(age=30, tone=0.2)
        self.assertLess(c["Pores"], 0.4 * a["Pores"])
        self.assertEqual(c["Wrinkles"], 0.0)
        self.assertGreater(c["Flush"], a["Flush"])
        # 子ども(13 歳まで)の頬の赤みは、境目のぼけたなめらかな赤み(崩さない)。大人と同じに崩すと、発疹・湿疹に見えた。
        # 血色のむらも大人より少ない。14 歳から少しずつ崩れ、21 歳で大人と同じ
        for age in (0, 4, 8, 13):
            self.assertEqual(params.derive(age=age, tone=0.0)["Flush Break"], 0.0, age)
        self.assertEqual(a["Flush Break"], 1.0)
        self.assertEqual(params.derive(age=21, tone=0.0)["Flush Break"], 1.0)
        mid = [params.derive(age=g, tone=0.0)["Flush Break"] for g in (14, 16, 18, 20)]
        self.assertTrue(all(0.0 < p < q < 1.0 for p, q in zip(mid, mid[1:])), mid)
        self.assertLess(mid[0], 0.2)
        self.assertLess(c["Mottle"], a["Mottle"] - 0.05)
        self.assertLess(params.derive(age=8, tone=0.0)["Mottle"], 0.3)
        self.assertEqual(c["Beard"], 0.0)
        self.assertLess(c["Redness Spots"], 0.15)

    def test_dark_skin_trends(self):
        light, dark = params.derive(age=60, tone=0.1, freckles=0.8), params.derive(age=60, tone=0.85, freckles=0.8)
        self.assertGreater(dark["Melanin"], light["Melanin"] + 0.3)
        self.assertLess(dark["Wrinkles"], light["Wrinkles"])          # 濃い肌はしわが遅い
        self.assertLess(dark["Freckles"], light["Freckles"])
        self.assertGreater(dark["Lip Melanin"], light["Lip Melanin"])
        self.assertEqual(light["Saturation"], 1.0)
        self.assertTrue(1.08 < dark["Saturation"] < 1.16, dark["Saturation"])     # 1.2 では橙に寄った

    def test_lips_and_edge_specular_rules(self):
        yf, ym = params.derive(age=25, tone=0.2, sex=0.0), params.derive(age=25, tone=0.2, sex=1.0)
        of, dark = params.derive(age=75, tone=0.2, sex=0.0), params.derive(age=25, tone=0.85)
        self.assertLess(ym["Lip Color"], yf["Lip Color"])                 # 男性の唇は赤みが少ない
        self.assertGreater(ym["Lip Melanin"], yf["Lip Melanin"])          # 男性の唇は茶寄り
        self.assertGreater(of["Lip Melanin"], yf["Lip Melanin"] + 0.15)   # 高齢の唇は肌の色に近づく
        self.assertLess(yf["Lip Melanin"], 0.8)                           # 若い女性の唇は赤い
        self.assertGreater(dark["Lip Melanin"], 1.0)                      # 濃い肌の唇は縁が肌より濃い
        light = params.derive(age=30, tone=0.1)
        self.assertGreater(light["Edge Specular"], 0.6)
        self.assertLess(dark["Edge Specular"], 0.3)                       # 濃い肌は斜めの面の照りを大きく減らす

    def test_middle_age_shows_wrinkles(self):
        """40 代で、しわ・小じわ・しみが目に見えて出る(前の規則では 45 歳が 30 代に見えた)。60 歳は前と同じ。"""
        m = params.derive(age=45, tone=0.12, sun=0.4)
        self.assertGreater(m["Wrinkles"], 0.4)
        self.assertGreater(m["Fine Wrinkles"], 0.35)
        self.assertGreater(m["Age Spots"], 0.12)
        self.assertEqual(params.derive(age=22, tone=0.2)["Wrinkles"], 0.0)
        self.assertAlmostEqual(params.derive(age=60, tone=0.2)["Wrinkles"], 0.66, delta=0.03)
        self.assertGreater(params.derive(age=30, tone=0.2)["SSS Scale"], 3.5)     # 散乱の距離は肌の測定値の並(約 4 mm)

    def test_fine_color_rules(self):
        """色白の肌は年とともに小さな茶色の点と毛細血管が出る。濃い肌には出ない。濃い肌は透けが短い。"""
        young, mid, old = (params.derive(age=a, tone=0.12, sun=0.4) for a in (20, 45, 75))
        dark = params.derive(age=75, tone=0.85, sun=0.4)
        self.assertLess(young["Freckles"], 0.05)
        self.assertGreater(mid["Freckles"], 0.08)
        self.assertEqual(dark["Freckles"], 0.0)
        self.assertEqual(young["Capillaries"], 0.0)
        self.assertGreater(old["Capillaries"], 0.6)
        self.assertEqual(dark["Capillaries"], 0.0)
        self.assertLess(dark["SSS Scale"], 0.7 * old["SSS Scale"])

    def test_fuzz_rules(self):
        """うぶ毛: 太さ 0.015 mm、長さ 1 mm ほど、1 cm2 に 90 本。濃い肌は少なく短く、毛の色がずっと濃い。高齢は長い。"""
        def spec(**m):
            return params.fuzz_spec(m, params.derive(**m))
        light, dark, old = spec(age=25, tone=0.15), spec(age=25, tone=0.8), spec(age=75, tone=0.15)
        self.assertLess(dark["density"], 0.7 * light["density"])
        self.assertLess(dark["length"], light["length"])
        self.assertGreater(dark["melanin"], light["melanin"] + 0.35)     # 暗い肌の上の明るい毛は、ほこりに見える
        self.assertLess(dark["melanin"], 0.82)                           # これより濃いと、ほぼ見えない
        self.assertGreater(old["length"], 1.1 * light["length"])
        for s in (light, dark, old):
            self.assertTrue(5e-6 < s["radius"] < 15e-6, s)
            self.assertTrue(0.5e-3 < s["length"] < 1.5e-3, s)
            self.assertTrue(30.0 < s["density"] < 110.0, s)
        self.assertNotEqual(spec(age=25, seed=3.0)["seed"], light["seed"])

    def test_fuzz_flow_and_direction(self):
        """うぶ毛の向き: 真ん中は真下、左右は外へ、顔の横は後ろへ、額は外へ。毛は流れに沿い、先が細い。
        1 本ごとに 28 度ばらつかせた短い毛は、糸くず・ひっかき傷に見えた。"""
        fuzz = load_fuzz()
        P = np.array([[0.0, -0.1, 1.5], [0.03, -0.09, 1.5], [-0.03, -0.09, 1.5], [0.065, -0.03, 1.5], [0.0, -0.1, 1.62]])
        f = fuzz.flow(P, 0.0, 0.07, 1.34, 1.66)
        f /= np.linalg.norm(f, axis=1, keepdims=True)
        self.assertAlmostEqual(float(f[0, 0]), 0.0, places=6)
        self.assertLess(float(f[0, 2]), -0.95)
        self.assertGreater(float(f[1, 0]), 0.25)
        self.assertAlmostEqual(float(f[1, 0]), -float(f[2, 0]), places=6)
        self.assertGreater(float(f[3, 1]), float(f[1, 1]) + 0.2)
        self.assertGreater(float(f[4, 2]), float(f[0, 2]))
        # 前を向いた 2 cm 四方の平らな面(4 x 4 の升目)
        g = np.linspace(0.0, 0.02, 5)
        co = np.array([[x, 0.0, 1.5 + z] for z in g for x in g])
        quads = [(r * 5 + c, r * 5 + c + 1, (r + 1) * 5 + c + 1, (r + 1) * 5 + c) for r in range(4) for c in range(4)]
        tri = np.array([t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))])
        sp = params.fuzz_spec({"age": 30, "tone": 0.3}, params.derive(age=30, tone=0.3))
        pts, rad, pick, bary = fuzz.strands(co, tri, np.ones(len(co)), sp)
        self.assertEqual(pts.shape[1:], (fuzz.POINTS, 3))
        self.assertAlmostEqual(len(pts) / (sp["density"] * 4.0), 1.0, delta=0.02)      # 4 cm2
        d = pts[:, -1] - pts[:, 0]
        want = fuzz.flow(pts[:, 0].astype(np.float64), 0.01, 0.01, 1.5, 1.52)      # 毛根の所の流れ(面の中の成分)
        ang = np.degrees(np.arctan2(d[:, 0], -d[:, 2]) - np.arctan2(want[:, 0], -want[:, 2]))
        ang = (ang + 180.0) % 360.0 - 180.0
        self.assertLess(float(np.abs(np.mean(ang))), 8.0)           # 流れに沿う
        self.assertTrue(8.0 < float(np.std(ang)) < 30.0, float(np.std(ang)))      # うねり、1 本ごとのずれ(12 度)、毛の曲がり
        self.assertTrue(np.all(rad[:, 0] > rad[:, -1]))             # 先が細い
        lift = pts[:, -1, 1] - pts[:, 0, 1]                         # 面(法線は −y)からの毛先の高さ
        self.assertLess(float(np.median(lift)), -0.05e-3)           # 毛先は面から起きている
        self.assertGreater(float(np.median(lift)), -0.6e-3)         # 寝ている(長さの半分より低い)

    def test_zone_attr_names(self):
        self.assertEqual(params.ZONE_ATTR["Zone Under Eye"], "skc_under_eye")
        self.assertEqual(params.ZONE_ATTR["Zone Lip Upper"], "skc_lip_upper")
        self.assertEqual(params.ZONE_ATTR["Zone Beard"], "skc_beard")
        self.assertEqual(len(params.ZONES), 11)

    def test_beard_rules(self):
        """ひげの剃り跡: 男性の 10 代後半から出る。女性と子どもには出ない。白い毛は年齢で増え、濃い肌は 5 年遅い。"""
        man, woman, boy = params.derive(age=30, sex=1.0), params.derive(age=30, sex=0.0), params.derive(age=10, sex=1.0)
        self.assertGreater(man["Beard"], 0.8)
        self.assertEqual(woman["Beard"], 0.0)
        self.assertEqual(boy["Beard"], 0.0)
        self.assertLess(params.derive(age=30, sex=1.0, smooth=1.0)["Beard"], 0.5 * man["Beard"])
        self.assertEqual(man["Beard Gray"], 0.0)
        gray = [params.derive(age=a, sex=1.0, tone=0.2)["Beard Gray"] for a in (40, 50, 60, 75, 90)]
        self.assertTrue(all(a < b for a, b in zip(gray, gray[1:])), gray)
        self.assertTrue(0.3 < gray[2] < 0.5 and 0.65 < gray[3] < 0.8, gray)
        self.assertLess(params.derive(age=70, sex=1.0, tone=0.8)["Beard Gray"],
                        params.derive(age=70, sex=1.0, tone=0.2)["Beard Gray"])

    def test_color_layer_rules(self):
        """色の層: 20 代は頬・鼻の赤みと吹き出物の跡が出る。しみは 60 代から多い(45 歳は少しだけ)。"""
        young, adult = params.derive(age=22, tone=0.22), params.derive(age=38, tone=0.22)
        self.assertGreater(young["Under Eye"], 0.25)              # 目の下の青みは、若い肌にも薄く出る
        self.assertGreater(params.derive(age=70, tone=0.22)["Under Eye"], young["Under Eye"] + 0.25)
        self.assertLess(params.derive(age=22, tone=0.8)["Under Eye"], 0.5 * young["Under Eye"])
        self.assertGreater(young["Flush"], 0.54)
        self.assertGreater(young["Flush"], adult["Flush"] + 0.05)
        self.assertGreater(params.derive(age=45, tone=0.12)["Flush"], 0.47)       # 40 代は、血色が弱すぎると蝋に見える
        self.assertGreater(young["Redness Spots"], adult["Redness Spots"] + 0.1)
        self.assertLess(young["Redness Spots"], 0.3)
        m45 = params.derive(age=45, tone=0.12, sun=0.4)
        self.assertTrue(0.12 < m45["Age Spots"] < 0.2, m45["Age Spots"])
        self.assertGreater(params.derive(age=60, tone=0.36, sun=0.4)["Age Spots"], 0.45)
        self.assertGreater(params.derive(age=75, tone=0.14, sun=0.5)["Age Spots"], 0.9)
        self.assertGreater(params.derive(age=70, tone=0.78, sun=0.3)["Age Spots"], 0.3)

    def test_packs_cover_all_attributes(self):
        """材質が読む属性の詰め方: 場所の重みとしわの属性を、もれなく、3 つずつ。EEVEE の上限(14 個)に収まる。"""
        packs = params.packs()
        sources = [s for _n, src, _i in packs for s in src]
        inputs = [i for _n, _s, inp in packs for i in inp]
        self.assertEqual(sources, list(params.ZONE_ATTR.values()) + list(params.ATTR_INPUTS.values()))
        self.assertEqual(inputs, params.ZONES + list(params.ATTR_INPUTS))
        self.assertTrue(all(1 <= len(s) <= 3 for _n, s, _i in packs))
        self.assertEqual(len({n for n, _s, _i in packs}), len(packs))
        self.assertLessEqual(len(packs) + 1, 8)                           # + 元の形の位置

    def test_presets_use_known_keys(self):
        for name, (_label, vals) in params.PRESETS.items():
            for k in vals:
                self.assertIn(k, params.MASTER, (name, k))


if __name__ == "__main__":
    unittest.main()
