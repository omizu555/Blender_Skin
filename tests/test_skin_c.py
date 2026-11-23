"""skin_c の色の計算と規則のテスト(Blender の外。Blender 同梱の python で動かす。numpy が要る)。"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender" / "addons" / "skin_c"))

import numpy as np  # noqa: E402

import biophys  # noqa: E402
import params  # noqa: E402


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

    def test_dark_skin_trends(self):
        light, dark = params.derive(age=60, tone=0.1, freckles=0.8), params.derive(age=60, tone=0.85, freckles=0.8)
        self.assertGreater(dark["Melanin"], light["Melanin"] + 0.3)
        self.assertLess(dark["Wrinkles"], light["Wrinkles"])          # 濃い肌はしわが遅い
        self.assertLess(dark["Freckles"], light["Freckles"])
        self.assertGreater(dark["Lip Melanin"], light["Lip Melanin"])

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
        """うぶ毛: 太さ 0.02 mm、長さ 1 mm ほど。濃い肌は少なく短く、毛の色が濃い。高齢は長い。"""
        def spec(**m):
            return params.fuzz_spec(m, params.derive(**m))
        light, dark, old = spec(age=25, tone=0.15), spec(age=25, tone=0.8), spec(age=75, tone=0.15)
        self.assertLess(dark["density"], 0.7 * light["density"])
        self.assertLess(dark["length"], light["length"])
        self.assertGreater(dark["melanin"], light["melanin"] + 0.2)
        self.assertGreater(old["length"], 1.1 * light["length"])
        for s in (light, dark, old):
            self.assertTrue(5e-6 < s["radius"] < 15e-6, s)
            self.assertTrue(0.5e-3 < s["length"] < 1.5e-3, s)
            self.assertTrue(20.0 < s["density"] < 80.0, s)
        self.assertNotEqual(spec(age=25, seed=3.0)["seed"], light["seed"])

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
        """色の層: 20 代は頬・鼻の赤みと吹き出物の跡が出る。しみは 60 代から多い(45 歳は、材質の数の倍率 1.47 を
        掛けて前の版と同じ数)。"""
        young, adult = params.derive(age=22, tone=0.22), params.derive(age=38, tone=0.22)
        self.assertGreater(young["Flush"], 0.54)
        self.assertGreater(young["Flush"], adult["Flush"] + 0.08)
        self.assertGreater(young["Redness Spots"], adult["Redness Spots"] + 0.1)
        self.assertLess(young["Redness Spots"], 0.3)
        m45 = params.derive(age=45, tone=0.12, sun=0.4)
        self.assertAlmostEqual(m45["Age Spots"] * 1.1 / 0.75, 0.26 * 0.81, delta=0.01)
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
