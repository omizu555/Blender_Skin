"""skin_c(肌の材質の拡張機能)の Blender の中のテスト(2026-11-22)。

実行: "C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe" -b --factory-startup --python-exit-code 1 -P tests/bl/run_skin_tests.py

確かめること: 拡張機能の登録と解除、どのメッシュにも肌が付くこと、節点グループの入力が params.INPUTS とそろうこと、
変形の前の位置と場所の重みの属性、上の段のつまみで値が動くこと、手で直した入力が保たれること、元の材質に戻せること、
色の表の絵が保存して開き直しても残ること、Cycles で描けること(肌の色が色白と色黒で分かれる)。
"""
import sys
import tempfile
import unittest
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "blender" / "addons"))

import skin_c  # noqa: E402
from skin_c import api, fuzz, nodes, pack, params, zones  # noqa: E402


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_sphere(name="Ball", radius=0.1):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, segments=48, ring_count=24)
    ob = bpy.context.object
    ob.name = name
    bpy.ops.object.shade_smooth()
    return ob


def render_mean(ob, size=48, engine="CYCLES"):
    """ob を正面から描いた絵の、中央の画素の平均の色(線形)。"""
    sc = bpy.context.scene
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.location = (0.0, -1.0, 0.0)
    cam.rotation_euler = (np.pi / 2, 0.0, 0.0)
    cam.data.lens = 200.0
    light = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    light.data.energy = 3.0
    light.rotation_euler = (np.pi / 2.6, 0.0, 0.3)
    sc.collection.objects.link(light)
    sc.render.engine = engine
    if engine != "CYCLES":
        sc.eevee.taa_render_samples = 8
    sc.cycles.device = "CPU"
    sc.cycles.samples = 16
    sc.cycles.use_denoising = False
    sc.render.resolution_x = sc.render.resolution_y = size
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "Raw"
    sc.render.image_settings.file_format = "OPEN_EXR"
    path = str(Path(tempfile.gettempdir()) / "skin_c_test.exr")
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(path)
    px = np.zeros(size * size * 4, np.float32)
    im.pixels.foreach_get(px)
    px = px.reshape(size, size, 4)
    c = size // 2
    out = px[c - 6:c + 6, c - 6:c + 6, :3].mean((0, 1))
    bpy.data.images.remove(im)
    bpy.data.objects.remove(cam)
    bpy.data.objects.remove(light)
    return out


def render_albedo(ob, size=384, rgb=False):
    """ob を正面から、光なしで肌の色(節点グループの出力 Albedo)だけを描いた絵(線形。size × size)。rgb が偽なら
    明るさ(3 色の平均)、真なら 3 色。球(半径 0.1 m)なら、絵の幅は肌の面の 18 cm ほどになる(担当 G4 の作り)。"""
    sc = bpy.context.scene
    mat = api.skin_material(ob)
    nt = mat.node_tree
    gn = api.group_node(mat)
    out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(gn.outputs["Albedo"], em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.location = (0.0, -1.0, 0.0)
    cam.rotation_euler = (np.pi / 2, 0.0, 0.0)
    cam.data.lens = 200.0
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 4
    sc.cycles.use_denoising = False
    sc.render.resolution_x = sc.render.resolution_y = size
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "Raw"
    sc.render.image_settings.file_format = "OPEN_EXR"
    path = str(Path(tempfile.gettempdir()) / "skin_c_test_albedo.exr")
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(path)
    px = np.zeros(size * size * 4, np.float32)
    im.pixels.foreach_get(px)
    bpy.data.images.remove(im)
    bpy.data.objects.remove(cam)
    nt.links.new(gn.outputs["BSDF"], out.inputs["Surface"])
    nt.nodes.remove(em)
    px = px.reshape(size, size, 4)[:, :, :3]
    return px if rgb else px.mean(2)


class TestRegister(unittest.TestCase):
    def test_register_unregister(self):
        reset()
        skin_c.register()
        try:
            self.assertTrue(hasattr(bpy.types.Object, "skin_c"))
            ob = make_sphere()
            bpy.ops.skin_c.apply()
            self.assertIsNotNone(api.skin_material(ob))
            ob.skin_c.age = 70.0                                # 画面のつまみで材質の値が動く
            gn = api.group_node(api.skin_material(ob))
            self.assertGreater(gn.inputs["Wrinkles"].default_value, 0.3)
            ob.skin_c.sex = 1.0
            ob.skin_c.freckles = 0.8
            ob.skin_c.preset = "young_dark"
            self.assertGreater(gn.inputs["Melanin"].default_value, 0.75)
            self.assertAlmostEqual(ob.skin_c.sex, 1.0, places=4)            # プリセットを選んでも、男性のまま
            self.assertGreater(gn.inputs["Beard"].default_value, 0.5)
            self.assertAlmostEqual(ob.skin_c.freckles, params.MASTER["freckles"], places=4)   # ほかのつまみは既定へ
            ob.skin_c.fuzz = False                              # うぶ毛の入り切り(球には生えないが、落ちない)
            ob.skin_c.fuzz = True
            self.assertIsNotNone(api.skin_material(ob))
            bpy.ops.skin_c.remove()
            self.assertIsNone(api.skin_material(ob))
        finally:
            skin_c.unregister()
        self.assertFalse(hasattr(bpy.types.Object, "skin_c"))

    def test_tone_name(self):
        """画面の「肌の色」のつまみに出す目安の名前(いちばん近い段)。"""
        from skin_c import ui
        self.assertEqual(ui.tone_name(0.0), "とても色白")
        self.assertEqual(ui.tone_name(0.14), "色白")
        self.assertEqual(ui.tone_name(0.33), "明るい中間")
        self.assertEqual(ui.tone_name(0.8), "濃い褐色")
        self.assertEqual(ui.tone_name(1.0), "とても濃い")

    def test_panel_draw_runs(self):
        """画面の描画(SKINC_PT_main.draw)が、物体なし・肌なし・肌あり・細かい設定を開いた状態で、落ちずに終わる。
        Blender の画面が無くても確かめられるように、layout の代わりに、呼ばれた中身を書き留めるだけの物を渡す。"""
        from types import SimpleNamespace

        from skin_c import ui

        class Lay:
            def __init__(self, log):
                self.log = log

            def _sub(self, *a, **k):
                return Lay(self.log)

            column = row = box = split = _sub

            def label(self, text="", **k):
                self.log.append(("label", text))

            def prop(self, data, name, text=None, **k):
                getattr(data, name)                             # 欄が実際にある
                self.log.append(("prop", name, text))

            def operator(self, idname, text=None, **k):
                self.log.append(("op", idname, text))
                return SimpleNamespace()

        def draw(obj):
            log = []
            ui.SKINC_PT_main.draw(SimpleNamespace(layout=Lay(log)), SimpleNamespace(object=obj))
            return log

        reset()
        skin_c.register()
        try:
            self.assertEqual(draw(None), [("label", "メッシュを選んでください")])
            ob = make_sphere()
            self.assertIn(("op", "skin_c.apply", "肌を付ける"), draw(ob))
            api.apply(ob, age=40, tone=0.33)
            log = draw(ob)
            self.assertIn(("prop", "tone", "肌の色(明るい中間)"), log)
            self.assertIn(("op", "skin_c.apply", "肌を付け直す"), log)
            self.assertIn(("label", "場所の重みがありません"), log)       # 球には場所の重みが無い
            self.assertNotIn(("op", "skin_c.reset_detail", None), log)   # 細かい設定は閉じている
            ob.skin_c.show_detail = True
            log = draw(ob)
            shown = [e[2] for e in log if e[0] == "prop" and e[1] == "default_value"]
            want = [i[6] for i in params.INPUTS if i[5] not in ("Zones", "Setup")]
            self.assertIn("頬・鼻・耳の赤み", shown)
            self.assertGreater(len(shown), 30)
            self.assertLessEqual(set(shown), set(want))
        finally:
            skin_c.unregister()

    def test_panel_follows_script(self):
        """台本(api.apply、api.update)で付けた肌の値が、画面のつまみ(obj.skin_c)に映る。映らないと、画面でつまみを
        1 つ動かしたとたんに、ほかのつまみの値(画面の既定)まで肌に書かれて、年齢や肌の色が既定へ戻る。"""
        reset()
        skin_c.register()
        try:
            ob = make_sphere()
            api.apply(ob, age=75, tone=0.8, sex=1.0, hair=False)
            s = ob.skin_c
            self.assertAlmostEqual(s.age, 75.0, places=4)
            self.assertAlmostEqual(s.tone, 0.8, places=4)
            self.assertAlmostEqual(s.sex, 1.0, places=4)
            self.assertFalse(s.fuzz)                            # うぶ毛なしで付けたことも映る
            gn = api.group_node(api.skin_material(ob))
            mel = gn.inputs["Melanin"].default_value
            s.oil = 0.6                                         # 画面でつまみを 1 つ動かす
            st = api.get_state(api.skin_material(ob))["master"]
            self.assertAlmostEqual(st["age"], 75.0, places=4)   # ほかのつまみは変わらない
            self.assertAlmostEqual(st["tone"], 0.8, places=4)
            self.assertAlmostEqual(st["oil"], 0.6, places=4)
            self.assertAlmostEqual(gn.inputs["Melanin"].default_value, mel, places=5)
            api.update(ob, age=40)
            self.assertAlmostEqual(s.age, 40.0, places=4)
            s.preset = "young_dark"                             # 画面でプリセットを選ぶと、名前が残る
            self.assertEqual(s.preset, "young_dark")
            api.update(ob, age=40, tone=0.8)                    # 台本で値を変えると、プリセットの表示は外れる
            self.assertEqual(s.preset, "NONE")
            bpy.ops.skin_c.apply()                              # 「肌を付け直す」でも、台本の値のまま
            st = api.get_state(api.skin_material(ob))["master"]
            self.assertAlmostEqual(st["age"], 40.0, places=4)
            self.assertAlmostEqual(st["tone"], 0.8, places=4)
        finally:
            skin_c.unregister()

    def test_panel_out_of_sync_changes_one_knob(self):
        """画面のつまみが肌の値と食い違っていても(拡張機能を登録する前に台本で付けた肌)、画面でつまみを動かすと、
        動かしたつまみだけが変わり、画面のほかのつまみは肌の値になる。"""
        reset()
        ob = make_sphere()
        api.apply(ob, age=62, tone=0.55, hair=False)            # 登録の前なので、画面のつまみ(obj.skin_c)は無い
        skin_c.register()
        try:
            s = ob.skin_c
            self.assertAlmostEqual(s.age, params.MASTER["age"], places=4)     # 画面は既定のまま(食い違い)
            s.blood = 0.7
            st = api.get_state(api.skin_material(ob))["master"]
            self.assertAlmostEqual(st["age"], 62.0, places=4)
            self.assertAlmostEqual(st["tone"], 0.55, places=4)
            self.assertAlmostEqual(st["blood"], 0.7, places=4)
            self.assertAlmostEqual(s.age, 62.0, places=4)
            self.assertAlmostEqual(s.tone, 0.55, places=4)
        finally:
            skin_c.unregister()

    def test_panel_follows_saved_file(self):
        """拡張機能を登録していない Blender で肌を付けて保存したファイルを開くと、画面のつまみが肌の値になる
        (台本で作った場面を、人が開いて画面で直すときの道)。"""
        reset()
        ob = make_sphere()
        api.apply(ob, age=62, tone=0.55, sex=1.0, hair=False)
        path = str(Path(tempfile.gettempdir()) / "skin_c_panel_test.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)
        reset()
        skin_c.register()
        try:
            bpy.ops.wm.open_mainfile(filepath=path)
            s = bpy.data.objects["Ball"].skin_c
            self.assertAlmostEqual(s.age, 62.0, places=4)
            self.assertAlmostEqual(s.tone, 0.55, places=4)
            self.assertAlmostEqual(s.sex, 1.0, places=4)
            self.assertFalse(s.fuzz)
        finally:
            skin_c.unregister()


class TestApply(unittest.TestCase):
    def setUp(self):
        reset()
        self.ob = make_sphere()

    def test_group_interface_matches_params(self):
        api.apply(self.ob, age=30, tone=0.3)
        g = bpy.data.node_groups[nodes.GROUP]
        ins = [s.name for s in g.interface.items_tree if s.item_type == "SOCKET" and s.in_out == "INPUT"]
        self.assertEqual(ins, params.INPUT_NAMES)
        outs = [s.name for s in g.interface.items_tree if s.item_type == "SOCKET" and s.in_out == "OUTPUT"]
        self.assertEqual(outs, ["BSDF", "Height", "Albedo", "Roughness", "Normal"])
        self.assertEqual(g.get("skin_c_version"), nodes.VERSION)

    def test_no_value_dependent_shader(self):
        """節点グループに、数とベクトルの Mix 節点を使わない。Blender は、割合が定数(つながっていない入力や、定数だけ
        から計算した値)でちょうど 0 か 1 の Mix を省いて、別のシェーダーを作る。肌の色を 0.22 → 0.9、年齢を 22 → 8 と
        動かしたときに、EEVEE の組み立て直し(1 回 約 10 秒。その間は肌が白い)が起きた。色の Mix は省かれない。"""
        g = nodes.ensure_group()
        bad = [n.name for n in g.nodes if n.bl_idname == "ShaderNodeMix" and n.data_type != "RGBA"]
        self.assertEqual(bad, [])

    def test_attributes_and_links(self):
        mat = api.apply(self.ob, age=30, tone=0.3)
        me = self.ob.data
        rest = me.attributes.get(params.REST_ATTR)
        self.assertIsNotNone(rest)
        co = np.zeros(len(me.vertices) * 3, np.float32)
        rest.data.foreach_get("vector", co)
        self.assertAlmostEqual(float(np.abs(co).max()), 0.1, delta=0.002)       # 半径 0.1 の球
        gn = api.group_node(mat)
        self.assertTrue(gn.inputs["Position"].is_linked)
        for z in params.ZONES:
            self.assertTrue(gn.inputs[z].is_linked, z)
        self.assertAlmostEqual(gn.inputs["Scale"].default_value, 1.0, places=5)

    def test_master_changes_values(self):
        mat = api.apply(self.ob, age=20, tone=0.1)
        gn = api.group_node(mat)
        young = {k: gn.inputs[k].default_value for k in ("Melanin", "Wrinkles", "Age Spots", "Lip Color")}
        api.update(self.ob, age=75, tone=0.8)
        self.assertGreater(gn.inputs["Melanin"].default_value, young["Melanin"] + 0.3)
        self.assertGreater(gn.inputs["Wrinkles"].default_value, young["Wrinkles"])
        self.assertGreater(gn.inputs["Age Spots"].default_value, young["Age Spots"])
        self.assertLess(gn.inputs["Lip Color"].default_value, young["Lip Color"])
        self.assertEqual(api.get_state(mat)["master"]["age"], 75)

    def test_hand_edit_is_kept(self):
        mat = api.apply(self.ob, age=30, tone=0.3)
        gn = api.group_node(mat)
        gn.inputs["Pores"].default_value = 2.5                  # 画面で直に変えた値
        api.update(self.ob, age=60)
        self.assertAlmostEqual(gn.inputs["Pores"].default_value, 2.5, places=5)
        self.assertIn("Pores", api.get_state(mat)["overrides"])
        api.update(self.ob, reset=True)
        self.assertNotAlmostEqual(gn.inputs["Pores"].default_value, 2.5, places=3)

    def test_apply_twice_and_remove(self):
        old = bpy.data.materials.new("Old")
        self.ob.data.materials.append(old)
        m1 = api.apply(self.ob, age=30, tone=0.3)
        m2 = api.apply(self.ob, age=50, tone=0.5)
        self.assertEqual(m1, m2)
        self.assertEqual(self.ob.data.materials[0], m1)
        self.assertEqual(len([m for m in self.ob.modifiers if m.type == "NODES"]), 1)     # 2 回付けても 1 個
        api.remove(self.ob)
        self.assertEqual(self.ob.data.materials[0], old)
        self.assertIsNone(pack.find(self.ob))
        self.assertEqual(len(self.ob.modifiers), 0)

    def test_pack_carries_painted_weights(self):
        """塗った頂点グループとしわの属性は、モディファイアが 3 つずつ詰めた属性 skc_pk0 ... になって材質へ届く。
        塗り直すと、何もしなくても詰めた属性が変わる。細分化があれば、その前に入る。"""
        me = self.ob.data
        sub_mod = self.ob.modifiers.new("Subdivision", "SUBSURF")
        api.apply(self.ob, age=30, tone=0.3)
        self.assertEqual([m.type for m in self.ob.modifiers], ["NODES", "SUBSURF"])
        sub_mod.show_viewport = False                           # 頂点の数をそのままにして値を見る
        packs = params.packs()
        self.assertEqual([p[0] for p in packs], [f"skc_pk{i}" for i in range(len(packs))])
        self.assertEqual(sum(len(p[1]) for p in packs), len(params.ZONES) + len(params.ATTR_INPUTS))
        cheek = self.ob.vertex_groups.new(name="skc_cheek")
        cheek.add([0, 1, 2], 0.7, "REPLACE")
        self.ob.vertex_groups.new(name="skc_forehead").add([2, 3], 0.25, "REPLACE")
        a = me.attributes.new("skc_wr_w", "FLOAT", "POINT")
        a.data.foreach_set("value", np.linspace(0.0, 2.0, len(me.vertices)).astype(np.float32))

        def packed(name):
            ev = self.ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
            at = ev.data.attributes.get(name)
            self.assertIsNotNone(at, name)
            self.assertEqual((at.domain, at.data_type), ("POINT", "FLOAT_VECTOR"))
            v = np.zeros(len(ev.data.vertices) * 3, np.float32)
            at.data.foreach_get("vector", v)
            return v.reshape(-1, 3)

        where = {src: (name, j) for name, sources, _ in packs for j, src in enumerate(sources)}
        name, j = where["skc_cheek"]
        np.testing.assert_allclose(packed(name)[:4, j], [0.7, 0.7, 0.7, 0.0], atol=1e-6)
        name, j = where["skc_forehead"]
        np.testing.assert_allclose(packed(name)[:5, j], [0.0, 0.0, 0.25, 0.25, 0.0], atol=1e-6)
        name, j = where["skc_wr_w"]
        np.testing.assert_allclose(packed(name)[:, j], np.linspace(0.0, 2.0, len(me.vertices)), atol=1e-5)
        name, j = where["skc_nose"]                             # 無い名前は 0
        self.assertEqual(float(np.abs(packed(name)[:, j]).max()), 0.0)
        cheek.add([5], 0.4, "REPLACE")                          # 塗り直し
        self.ob.data.update()
        name, j = where["skc_cheek"]
        self.assertAlmostEqual(float(packed(name)[5, j]), 0.4, places=6)

    def test_material_reads_few_attributes(self):
        """材質が読む頂点の属性は、EEVEE の上限(14 個)よりずっと少ない。前の版の材質は、付け直すとつなぎ直される。"""
        mat = api.apply(self.ob, age=30, tone=0.3)
        nt = mat.node_tree
        gn = api.group_node(mat)
        attrs = [n for n in nt.nodes if n.bl_idname == "ShaderNodeAttribute"]
        self.assertLessEqual(len(attrs), 8)
        self.assertFalse(api.wire(mat))                         # 同じつなぎ方なら何もしない
        for n in list(nt.nodes):                                # 前の版のつなぎ方(場所ごとに節点 1 個)を作る
            if n.name.startswith("skc_pk"):
                nt.nodes.remove(n)
        old = nt.nodes.new("ShaderNodeAttribute")
        old.name = old.attribute_name = "skc_cheek"
        nt.links.new(old.outputs["Factor"], gn.inputs["Zone Cheek"])
        mine = nt.nodes.new("ShaderNodeValue")                  # 人がつないだ節点は、そのまま
        nt.links.new(mine.outputs[0], gn.inputs["Zone Nose"])
        del mat[api.WIRE]
        api.apply(self.ob, age=30, tone=0.3)
        self.assertIsNone(nt.nodes.get("skc_cheek"))
        self.assertEqual(gn.inputs["Zone Cheek"].links[0].from_node.name, params.packs()[0][0] + "_xyz")
        self.assertEqual(gn.inputs["Zone Nose"].links[0].from_node, mine)
        self.assertEqual(len([n for n in nt.nodes if n.bl_idname == "ShaderNodeAttribute"]), len(attrs))

    def test_fuzz_grows_on_density_attribute(self):
        """うぶ毛: 生える場所の属性 skc_fuzz がある体にだけ、密度のある面の上に生える。体の形が変わっても面に
        付いていく。hair=False と肌を外したときは消える。"""
        api.apply(self.ob, age=30, tone=0.3)
        self.assertIsNone(fuzz.find(self.ob))                    # 属性が無い体には生えない
        me = self.ob.data
        co = np.zeros(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        top = (co.reshape(-1, 3)[:, 2] > 0.02).astype(np.float32)          # 上の半分だけに生やす
        me.attributes.new(zones.FUZZ_ATTR, "FLOAT", "POINT").data.foreach_set("value", top)
        api.apply(self.ob, age=30, tone=0.3)
        ob = fuzz.find(self.ob)
        self.assertIsNotNone(ob)
        self.assertEqual(ob.parent, self.ob)
        cu = ob.data
        n = len(cu.curves)
        sp = params.fuzz_spec({"age": 30, "tone": 0.3}, params.derive(age=30, tone=0.3))
        # 半径 0.1 m の球の、高さ 0.02 m より上の面積は 2 π r (r − 0.02) = 503 cm2。境の 1 段の面は除く
        self.assertAlmostEqual(n / (sp["density"] * 503.0), 0.95, delta=0.1)
        self.assertEqual(len(cu.points), n * fuzz.POINTS)
        self.assertEqual(cu.surface, self.ob)
        self.assertIsNotNone(cu.attributes.get(fuzz.UV_ATTR))
        self.assertIsNotNone(me.attributes.get(fuzz.REST))
        self.assertEqual(cu.materials[0].node_tree.nodes[0].bl_idname, "ShaderNodeBsdfHairPrincipled")

        def points(o):
            dg = bpy.context.evaluated_depsgraph_get()
            dg.update()
            d = o.evaluated_get(dg).data
            p = np.zeros(len(d.points) * 3, np.float32)
            d.position_data.foreach_get("vector", p)
            return p.reshape(-1, fuzz.POINTS, 3)

        pos = points(ob)
        self.assertEqual(len(pos), n)
        r_root = np.linalg.norm(pos[:, 0], axis=1)                # 毛根は面の上(面は平らなので、球より少し内)
        self.assertTrue(np.all((r_root > 0.0985) & (r_root < 0.1001)), (r_root.min(), r_root.max()))
        self.assertGreater(float(pos[:, 0, 2].min()), 0.015)      # 密度のない下の半分には生えない
        length = np.linalg.norm(np.diff(pos, axis=1), axis=2).sum(1)
        self.assertAlmostEqual(float(np.median(length)) / sp["length"], 1.2, delta=0.3)
        r_tip = np.linalg.norm(pos[:, -1], axis=1)
        self.assertGreater(float(np.median(r_tip - r_root)), 0.1e-3)      # 毛先は面から起きている
        self.assertLess(float((r_tip - r_root).max()), 2.5e-3)
        # 体の形が変わる(形のキーで 1.2 倍)と、毛根も面に付いていく
        self.ob.shape_key_add(name="Basis")
        kb = self.ob.shape_key_add(name="Big")
        kb.data.foreach_set("co", co * 1.2)
        kb.value = 1.0
        r2 = np.linalg.norm(points(ob)[:, 0], axis=1)
        self.assertTrue(np.all((r2 > 0.1182) & (r2 < 0.1202)), (r2.min(), r2.max()))
        kb.value = 0.0
        # 肌の色を変えると、毛の色も変わる(本数は変わらない)
        mel = cu.materials[0].node_tree.nodes[0].inputs["Melanin"].default_value
        api.update(self.ob, tone=0.9)
        self.assertGreater(fuzz.find(self.ob).data.materials[0].node_tree.nodes[0].inputs["Melanin"].default_value,
                           mel + 0.2)
        self.assertEqual(len(fuzz.find(self.ob).data.curves), n)
        api.apply(self.ob, age=30, tone=0.3, hair=False)
        self.assertIsNone(fuzz.find(self.ob))
        api.apply(self.ob, age=30, tone=0.3)
        self.assertIsNotNone(fuzz.find(self.ob))
        api.remove(self.ob)
        self.assertIsNone(fuzz.find(self.ob))
        self.assertEqual([c.name for c in bpy.data.hair_curves if c.name.startswith(fuzz.NAME)], [])

    def test_fuzz_shows_only_in_cycles(self):
        """うぶ毛は 1 画素よりずっと細い。普段の表示は毛を 1 画素の幅の線で描くので、見せると顔が毛で覆われる
        (ソリッド表示では灰色の毛だらけ、EEVEE では顎にひげの影、引いた絵では顔だけ暗い)。Cycles にだけ出す。"""
        me = self.ob.data
        a = me.attributes.new(fuzz.DENSITY_ATTR, "FLOAT", "POINT")
        a.data.foreach_set("value", np.ones(len(me.vertices), np.float32))
        api.apply(self.ob, age=30, tone=0.2)
        hair = fuzz.find(self.ob)
        self.assertIsNotNone(hair)
        self.assertEqual(hair.data.materials[0].diffuse_color[3], 0.0)    # ソリッド表示(材質の色)では透明
        self.assertEqual(hair.color[3], 0.0)                             # ソリッド表示(物体の色)でも透明
        self.assertTrue(hair.hide_select)                                # 3D ビューで、うっかり選ばない
        engines = ("BLENDER_EEVEE", "BLENDER_WORKBENCH")
        shown = {e: render_mean(self.ob, engine=e) for e in engines}
        api.set_hair(self.ob, False)
        for e in engines:
            bare = render_mean(self.ob, engine=e)
            self.assertLess(float(np.abs(shown[e] - bare).max() / bare.max()), 0.005, e)    # 毛なしと同じ絵

    def test_closeup_toggle(self):
        """接写の細部(api.set_closeup、api.apply(closeup=True))。入: 別の節点グループ、変位の節点、画素に合わせた
        細分化。切: 元の作りに戻る。手で直した入力と、上の段のつまみは保つ。"""
        mat = api.apply(self.ob, age=30, tone=0.3, hair=False)
        gn = api.group_node(mat)
        self.assertEqual(gn.node_tree.name, nodes.GROUP)
        self.assertEqual(mat.displacement_method, "BUMP")
        self.assertIsNone(mat.node_tree.nodes.get(api.DISP))
        self.assertFalse(api.get_state(mat).get("closeup"))
        gn.inputs["Pores"].default_value = 2.2                    # 人が画面で直した入力
        melanin = gn.inputs["Melanin"].default_value

        api.set_closeup(self.ob, True)
        gn = api.group_node(mat)
        self.assertEqual(gn.node_tree.name, nodes.GROUP_CLOSEUP)
        self.assertEqual(gn.node_tree.get("skin_c_version"), nodes.VERSION)
        self.assertTrue(gn.inputs["Position"].is_linked)
        self.assertAlmostEqual(gn.inputs["Pores"].default_value, 2.2, places=5)
        self.assertAlmostEqual(gn.inputs["Melanin"].default_value, melanin, places=5)
        d = mat.node_tree.nodes.get(api.DISP)
        self.assertIsNotNone(d)
        self.assertTrue(d.inputs["Height"].is_linked)
        out = next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
        self.assertTrue(out.inputs["Displacement"].is_linked)
        self.assertAlmostEqual(d.inputs["Scale"].default_value, 0.001 * nodes.CLOSEUP_GAIN, places=7)
        self.assertEqual(mat.displacement_method, "DISPLACEMENT")
        self.assertTrue(api.get_state(mat)["closeup"])
        sub = self.ob.modifiers[-1]                               # 細分化の無い体には、形を丸めない細分化を足す
        self.assertEqual((sub.type, sub.name, sub.subdivision_type), ("SUBSURF", api.SUBDIV, "SIMPLE"))
        self.assertTrue(sub.use_adaptive_subdivision)
        # 入の節点グループは、中の法線の凹凸を止める(形と二重にしない)。切の節点グループは、そのまま
        bumps = lambda name: [n.inputs["Strength"].default_value for n in bpy.data.node_groups[name].nodes
                              if n.bl_idname == "ShaderNodeBump"]
        self.assertTrue(bumps(nodes.GROUP_CLOSEUP) and all(v == 0.0 for v in bumps(nodes.GROUP_CLOSEUP)))
        self.assertTrue(all(v == 1.0 for v in bumps(nodes.GROUP)))

        api.update(self.ob, age=50)                               # つまみを動かしても、付け直しても、入のまま
        api.apply(self.ob, age=30, tone=0.3, hair=False)
        self.assertEqual(api.group_node(mat).node_tree.name, nodes.GROUP_CLOSEUP)
        self.assertTrue(api.get_state(mat)["closeup"])
        self.assertEqual(len([m for m in self.ob.modifiers if m.type == "SUBSURF"]), 1)
        self.assertAlmostEqual(api.group_node(mat).inputs["Pores"].default_value, 2.2, places=5)
        self.assertGreater(float(render_mean(self.ob).max()), 0.01)          # Cycles で描ける

        api.set_closeup(self.ob, False)
        self.assertEqual(api.group_node(mat).node_tree.name, nodes.GROUP)
        self.assertIsNone(mat.node_tree.nodes.get(api.DISP))
        self.assertEqual(mat.displacement_method, "BUMP")
        self.assertFalse(api.get_state(mat).get("closeup"))
        self.assertEqual([m for m in self.ob.modifiers if m.type == "SUBSURF"], [])
        self.assertNotIn(api.CLOSE, self.ob)
        self.assertAlmostEqual(api.group_node(mat).inputs["Pores"].default_value, 2.2, places=5)

    def test_closeup_keeps_users_subdivision(self):
        """体に細分化があれば、それを使う。入で最後へ移し、切と肌を外したときに、元の並びと設定へ戻す。"""
        sub = self.ob.modifiers.new("Subdivision", "SUBSURF")
        sub.levels = 1
        self.ob.modifiers.new("Tri", "TRIANGULATE")
        api.apply(self.ob, age=30, tone=0.3, hair=False, closeup=True)
        self.assertEqual(self.ob.modifiers[-1].name, "Subdivision")
        self.assertTrue(sub.use_adaptive_subdivision)
        self.assertIsNone(self.ob.modifiers.get(api.SUBDIV))
        order = lambda: [m.name for m in self.ob.modifiers if m.name in ("Subdivision", "Tri")]
        api.set_closeup(self.ob, False)
        self.assertEqual(order(), ["Subdivision", "Tri"])
        self.assertFalse(self.ob.modifiers["Subdivision"].use_adaptive_subdivision)
        api.set_closeup(self.ob, True)
        self.assertEqual(order(), ["Tri", "Subdivision"])
        api.remove(self.ob)
        self.assertEqual(order(), ["Subdivision", "Tri"])
        self.assertFalse(self.ob.modifiers["Subdivision"].use_adaptive_subdivision)
        self.assertNotIn(api.CLOSE, self.ob)

    def test_preset_and_overrides(self):
        mat = api.apply(self.ob, preset="old_dark", overrides={"Freckles": 0.9})
        gn = api.group_node(mat)
        self.assertAlmostEqual(gn.inputs["Freckles"].default_value, 0.9, places=5)
        self.assertGreater(gn.inputs["Melanin"].default_value, 0.8)

    def test_rebuild_keeps_values_and_links_by_name(self):
        """入力を一覧の途中に足した版へ上げても、グループ節点の値とつなぎは名前で引き継がれる(Blender は識別子で
        引き継ぐので、そのままだと 1 つずつずれる)。"""
        mat = api.apply(self.ob, age=30, tone=0.3)
        gn = api.group_node(mat)
        gn.inputs["Pores"].default_value = 2.5
        keep = list(params.INPUTS)
        try:
            i = params.INPUT_NAMES.index("Blood")               # 色の区分の途中に 1 つ足す
            params.INPUTS.insert(i, ("Probe", "F", 0.33, 0.0, 1.0, "Color", "試し", ""))
            g = nodes.build_group()
        finally:
            params.INPUTS[:] = keep
        self.assertEqual(gn.node_tree, g)
        self.assertAlmostEqual(gn.inputs["Probe"].default_value, 0.33, places=5)      # 新しい入力は既定の値
        self.assertAlmostEqual(gn.inputs["Pores"].default_value, 2.5, places=5)
        self.assertAlmostEqual(gn.inputs["Melanin"].default_value, params.derive(age=30, tone=0.3)["Melanin"], places=5)
        for name, _sources, inputs in params.packs():           # 場所の重みは、詰めた属性の同じ成分につながったまま
            for j, inp in enumerate(inputs):
                links = gn.inputs[inp].links
                self.assertEqual(len(links), 1, inp)
                self.assertEqual(links[0].from_node.name, name + "_xyz")
                self.assertEqual(list(links[0].from_node.outputs).index(links[0].from_socket), j)
                self.assertEqual(links[0].from_node.inputs[0].links[0].from_node.attribute_name, name)
        self.assertEqual(gn.inputs["Position"].links[0].from_node.attribute_name, params.REST_ATTR)
        self.assertTrue(gn.outputs["BSDF"].is_linked)

    def test_zone_nodes_read_vertex_groups(self):
        mat = api.apply(self.ob, age=30, tone=0.3)
        names = {n.attribute_name for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeAttribute"}
        self.assertEqual(names, {p[0] for p in params.packs()} | {params.REST_ATTR})
        self.assertEqual(zones.ensure(self.ob), {})             # 球には自動で作らない
        self.ob.vertex_groups.new(name="skc_cheek").add([0, 1, 2], 0.7, "REPLACE")
        self.assertEqual(zones.ensure(self.ob), {"skc_cheek": -1})

    def test_hm08_lip_fit(self):
        """接写の細部は、唇の縁を今の形に合わせる(縁が内へ寄るだけで、外へは出ない)。切れば、元の重みに戻る。"""
        blend = ROOT / "tmp" / "skin_c" / "bench" / "s3" / "scene.blend"
        if not blend.exists():
            self.skipTest("確かめ用の頭(tmp/skin_c/bench)が無い")
        bpy.ops.wm.open_mainfile(filepath=str(blend))
        body = bpy.data.objects["FaceCHuman"]

        def weights():
            gi = body.vertex_groups["skc_lips"].index
            w = np.zeros(len(body.data.vertices), np.float32)
            for v in body.data.vertices:
                for g in v.groups:
                    if g.group == gi:
                        w[v.index] = g.weight
            return w

        api.apply(body, age=45, tone=0.12, hair=False)
        w0 = weights()
        api.set_closeup(body, True)
        w1 = weights()
        self.assertTrue(np.all(w0[w1 > 0.05] > 0.05))            # 唇の範囲は、頂点グループの縁の外へ広がらない
        self.assertLessEqual(int((w1 >= 0.499).sum()), int((w0 >= 0.499).sum()))   # 縁は内へ寄るか、そのまま
        self.assertGreater(int((w1 > 0.5).sum()), 150)           # 唇は残る
        self.assertGreater(float(w1.max()), 0.9)
        self.assertEqual(body.modifiers[-1].type, "SUBSURF")
        api.set_closeup(body, False)
        self.assertLess(float(np.abs(weights() - w0).max()), 1e-5)

    def test_hm08_zones(self):
        blend = ROOT / "tmp" / "skin_c" / "bench" / "s3" / "scene.blend"
        if not blend.exists():
            self.skipTest("確かめ用の頭(tmp/skin_c/bench)が無い")
        bpy.ops.wm.open_mainfile(filepath=str(blend))
        body = bpy.data.objects["FaceCHuman"]
        self.assertTrue(zones.is_hm08(body))
        api.apply(body, age=45, tone=0.12)
        got = zones.ensure(body, force=True)
        self.assertEqual(set(got), set(params.ZONE_ATTR.values()))
        for name, n in got.items():
            self.assertGreater(n, 20, name)
        self.assertEqual(got["skc_lips"], 418)                  # MPFB の lips グループの頂点の数
        self.assertEqual(got["skc_cheek"] % 2, 0)               # 左右対称
        me = body.data
        gi = body.vertex_groups["skc_lips"].index               # 唇の重み: 縁(肌との境)で 0.5、奥で 1
        lw = np.zeros(len(me.vertices), np.float32)
        for v in me.vertices:
            for g in v.groups:
                if g.group == gi:
                    lw[v.index] = g.weight
        on = lw > 0.05
        self.assertAlmostEqual(float(lw[on].min()), 0.5, delta=0.02)
        self.assertGreater(float(lw[on].max()), 0.98)
        self.assertGreater(int(((lw > 0.55) & (lw < 0.95)).sum()), 80)     # 奥行きの段がある
        self.assertGreater(int((np.abs(lw - 0.5) < 0.02).sum()), 30)       # 肌との境の輪
        # うぶ毛: 顔の前と横に生える。唇・耳・助けの形(眼球、歯など。頂点グループ body の外)には生えない
        fa = me.attributes[zones.FUZZ_ATTR]
        fd = np.zeros(len(me.vertices), np.float32)
        fa.data.foreach_get("value", fd)
        self.assertGreater(int((fd > 0.5).sum()), 300)
        self.assertEqual(float(fd[lw > 0.6].max()), 0.0)
        bg = zones._group(body, ("body",))
        self.assertEqual(float(fd[bg < 0.5].max()), 0.0)
        eg = zones._group(body, ("ears",))
        self.assertEqual(float(fd[eg > 0.5].max()), 0.0)
        fz = fuzz.find(body)
        self.assertIsNotNone(fz)
        self.assertTrue(15000 < len(fz.data.curves) < 70000, len(fz.data.curves))
        # ひげの場所: 鼻の下と顎で濃く、顎の横で半分ほど、頬の上のほうはごく薄い。唇・耳・額・目のまわり・助けの形には
        # 無い。左右対称
        gb = body.vertex_groups["skc_beard"].index
        bw = np.zeros(len(me.vertices), np.float32)
        for v in me.vertices:
            for g in v.groups:
                if g.group == gb:
                    bw[v.index] = g.weight
        cb = zones._basis(body).copy()
        cb[:, 2] -= float(cb[:, 2].min()) + 0.02414
        np.testing.assert_allclose(bw, zones.beard_density(cb, lw, eg, bg), atol=0.003)       # 8 ビットに丸めた値
        skin = bg > 0.5
        chin = skin & (np.abs(cb[:, 0]) < 0.012) & (cb[:, 2] > 1.440) & (cb[:, 2] < 1.462) & (cb[:, 1] < -0.12)
        must = skin & (np.abs(cb[:, 0]) < 0.015) & (cb[:, 2] > 1.4965) & (cb[:, 2] < 1.5025) & (cb[:, 1] < -0.14) & ~on
        cheek = skin & (np.abs(cb[:, 0]) > 0.04) & (cb[:, 2] > 1.47) & (cb[:, 2] < 1.485) & (cb[:, 1] < -0.09)
        upper = skin & (np.abs(cb[:, 0]) > 0.045) & (cb[:, 2] > 1.50) & (cb[:, 2] < 1.515) & (cb[:, 1] < -0.06)
        for name, sel in (("chin", chin), ("must", must), ("cheek", cheek), ("upper", upper)):
            self.assertGreater(int(sel.sum()), 5, name)
        self.assertGreater(float(bw[chin].min()), 0.85)
        self.assertGreater(float(bw[must].mean()), 0.85)
        self.assertTrue(0.3 < float(bw[cheek].mean()) < 0.75, float(bw[cheek].mean()))
        self.assertLess(float(bw[upper].mean()), 0.2)             # 頬骨の下まで同じ密度にしない
        self.assertEqual(float(bw[lw > 0.6].max()), 0.0)
        self.assertEqual(float(bw[eg > 0.5].max()), 0.0)
        self.assertEqual(float(bw[bg < 0.5].max()), 0.0)
        self.assertEqual(float(bw[cb[:, 2] > 1.53].max()), 0.0)             # 頬骨より上には無い
        self.assertEqual(float(bw[cb[:, 2] < 1.36].max()), 0.0)             # 胸より下には無い
        self.assertEqual(int((bw[cb[:, 0] > 1e-4] > 0.05).sum()), int((bw[cb[:, 0] < -1e-4] > 0.05).sum()))
        gu = body.vertex_groups["skc_lip_upper"].index         # 上唇: 唇の頂点のおよそ半分。唇の外には無い
        up = np.zeros(len(me.vertices), np.float32)
        for v in me.vertices:
            for g in v.groups:
                if g.group == gu:
                    up[v.index] = g.weight
        self.assertEqual(int(((up > 0.05) & ~on).sum()), 0)
        frac = float((up[on] > 0.5).mean())
        self.assertTrue(0.35 < frac < 0.65, frac)
        zb = zones._basis(body)[:, 2]
        self.assertGreater(float(zb[on & (up > 0.9)].mean()), float(zb[on & (up < 0.1)].mean()) + 0.003)
        n = len(me.vertices)
        vals = {}
        for name in zones.WRINKLE_ATTRS:                        # しわの向きの属性
            a = me.attributes.get(name)
            self.assertIsNotNone(a, name)
            v = np.zeros(n, np.float32)
            a.data.foreach_get("value", v)
            vals[name] = v
        w = vals["skc_wr_w"]
        self.assertGreater(int((w > 0.3).sum()), 300)           # 顔と首にしわの場所がある
        self.assertLess(int((w > 0.01).sum()), 4000)            # 体には無い
        self.assertTrue(0.0 <= float(vals["skc_wr_on"].min()) and float(vals["skc_wr_on"].max()) <= 0.9)
        # 受け持つ場所の違う頂点が 1 つの面にあるとき(面の中で位相が飛ぶ)、その面の頂点の重みは 0
        co = zones._basis(body).copy()
        co[:, 2] -= float(co[:, 2].min()) + 0.02414
        faces = zones._faces(me)
        u, w2, _on, _k, owner = zones.wrinkle_fields(co, faces=faces, with_owner=True)
        np.testing.assert_allclose(w2, w, atol=1e-6)            # 属性に書かれた値と同じ
        f = np.where(faces < 0, faces[:, :1], faces)
        mixed = (owner[f] != owner[f][:, :1]).any(1)
        self.assertGreater(int(mixed.sum()), 100)
        self.assertEqual(float(w2[f[mixed]].max()), 0.0)
        # しわのある面の中では、位相はなだらか(3.5 本より飛ばない)。目尻(扇の中心のそばで向きが急に回る)と、
        # 助けの形の大きな面(描くときは隠れる)は除く
        size = np.linalg.norm(co[f].max(1) - co[f].min(1), axis=1)
        same = ~mixed & (w2[f].max(1) > 0.02) & (owner[f[:, 0]] != 2) & (size < 0.02)
        self.assertGreater(int(same.sum()), 200)
        self.assertLess(float((u[f[same]].max(1) - u[f[same]].min(1)).max()), 3.5)
        # 左右で別のしわ: 目尻は、体の左(+x)だけ位相に 17 が足される(1 本ごとの乱数が左右で別になる)
        crow = (owner == 2) & (w2 > 0.3)
        left, right = crow & (co[:, 0] > 0), crow & (co[:, 0] < 0)
        self.assertGreater(int(left.sum()), 5)
        self.assertEqual(int(left.sum()), int(right.sum()))
        self.assertGreater(float(u[left].min()), 10.0)
        self.assertLess(float(u[right].max()), 7.0)

    def test_wrinkle_owner_spreads_over_faces(self):
        """しわの場所の受け持ち: 重みのある頂点と同じ面の、重みのない頂点は、その場所の位相をもらう(面の中で位相が
        飛ばない)。辺だけで切る前の作りは、四角い面の対角の頂点に重みが残った。"""
        # 首の高さの 3 x 3 の升目(頂点 16 個)。下の 2 段は首のしわの場所、いちばん上の段は受け持ちの外
        zs = (1.420, 1.436, 1.4515, 1.468)
        co = np.array([[(ix - 1.5) * 0.004, -0.05, zz] for zz in zs for ix in range(4)], np.float32)
        faces = np.array([[r * 4 + c, r * 4 + c + 1, (r + 1) * 4 + c + 1, (r + 1) * 4 + c]
                          for r in range(3) for c in range(3)], np.int32)
        u, w, _on, _k, owner = zones.wrinkle_fields(co, faces=faces, with_owner=True)
        self.assertTrue(np.all(owner[:8] == owner[0]) and owner[0] >= 0)          # 下の 2 段は首
        self.assertGreater(float(w[:4].min()), 0.3)
        self.assertTrue(np.all(owner[8:12] == owner[0]))                        # 3 段目は首の受け持ちに入った
        np.testing.assert_allclose(u[8:12], co[8:12, 2] / 0.016, rtol=1e-5)     # 位相は首の式(高さ / 16 mm)
        mixed = (owner[faces] != owner[faces][:, :1]).any(1)
        self.assertEqual(float(w[faces[mixed]].max()) if mixed.any() else 0.0, 0.0)

    def test_lip_depth_on_a_grid(self):
        """唇の奥行き: 縁(肌との境)の頂点は 0.5、中へ入るほど 1 に近づく。唇の外は 0 のまま。"""
        nx, nz, step = 11, 7, 0.002
        co = np.array([[(ix - 5) * step, 0.0, iz * step] for iz in range(nz) for ix in range(nx)], np.float32)
        lips = np.array([1.0 if 1 <= ix <= 9 and 1 <= iz <= 5 else 0.0 for iz in range(nz) for ix in range(nx)],
                        np.float32)
        edges = [(iz * nx + ix, iz * nx + ix + 1) for iz in range(nz) for ix in range(nx - 1)]
        edges += [(iz * nx + ix, (iz + 1) * nx + ix) for iz in range(nz - 1) for ix in range(nx)]
        w = zones.lip_depth(co, lips, np.array(edges)).reshape(nz, nx)
        self.assertTrue(np.all(w[0] == 0.0) and np.all(w[:, 0] == 0.0))            # 唇の外
        self.assertAlmostEqual(float(w[1, 5]), 0.5, places=5)                      # 縁
        self.assertGreater(float(w[2, 5]), float(w[1, 5]) + 0.05)
        self.assertGreater(float(w[3, 5]), float(w[2, 5]) + 0.05)                  # 中ほど奥
        self.assertAlmostEqual(float(w[3, 4]), float(w[3, 6]), places=5)           # 左右対称
        np.testing.assert_array_equal(zones.lip_depth(co, np.zeros_like(lips), np.array(edges)), np.zeros_like(lips))

    def test_lut_survives_save_and_load(self):
        api.apply(self.ob, age=30, tone=0.3)
        path = str(Path(tempfile.gettempdir()) / "skin_c_test.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)
        bpy.ops.wm.open_mainfile(filepath=path)
        for name in (nodes.LUT, nodes.LUT_THIN):
            im = bpy.data.images[name]
            px = np.zeros(im.size[0] * im.size[1] * 4, np.float32)
            im.pixels.foreach_get(px)
            rgb = px.reshape(-1, 4)[:, :3]
            self.assertGreater(float(rgb.min()), 0.01, name)   # 黒に戻っていない
            self.assertLess(float(rgb.max()), 0.95, name)


class TestRender(unittest.TestCase):
    def test_light_and_dark_skin_render(self):
        cols = {}
        for tone in (0.1, 0.85):
            reset()
            ob = make_sphere()
            api.apply(ob, age=30, tone=tone)
            cols[tone] = render_mean(ob)
        light, dark = cols[0.1], cols[0.85]
        self.assertTrue(np.all(light > 0.05), light)             # 黒ではない(色の表が読めている)
        self.assertGreater(light[1], 2.0 * dark[1])               # 色白は色黒よりずっと明るい
        self.assertGreater(light[0], light[1])                    # 赤 > 緑 > 青(肌の色)
        self.assertGreater(light[1], light[2])
        self.assertGreater(dark[0], dark[2])

    def test_moles_and_age_spots_reach_surface(self):
        """ほくろと年齢のしみが、肌の面に見える数で出る。どちらも 3 次元の升目の点のまわりの丸で、面がその近くを
        通った升目にしか出ない。前のほくろ(38 mm の升目、半径 0.5〜1.6 mm)は、顔の正面に 0.1 個しか出ず、つまみを
        上げても何も変わらなかった(担当 G4 の見積もりとテスト)。球の面の 18 cm 四方(約 300 cm2)で数える。球には
        場所の重みが無いので、しみは顔の外(首など)と同じ、顔の半分の密度で出る。"""
        reset()
        ob = make_sphere()
        api.apply(ob, age=30, tone=0.5)

        def dark_pixels(values, ratio):
            """つまみを values にした絵で、つまみが 0 の絵より ratio 倍より暗くなった画素の割合。"""
            api.set_inputs(ob, {k: 0.0 for k in values})
            base = render_albedo(ob)
            api.set_inputs(ob, values)
            img = render_albedo(ob)
            api.set_inputs(ob, {k: 0.0 for k in values})
            on = base > 0.02                                        # 球の外(背景)を除く
            return float((img[on] < ratio * base[on]).mean())

        # ほくろ: Moles 0.2 で 300 cm2 に数個(1 個は 1 mm2 ほど)、1.0 でその数倍。つまみを上げると増える
        few = dark_pixels({"Moles": 0.2}, 0.75)
        many = dark_pixels({"Moles": 1.0}, 0.75)
        self.assertGreater(few, 2e-5)                               # 1 個より多い(1 画素 = 0.2 mm2 = 面の 0.7e-5)
        self.assertLess(few, 6e-4)                                  # 顔じゅうにまいた黒ごまにはならない
        self.assertGreater(many, 2.0 * few)
        # 年齢のしみ: 高齢(Age Spots 0.8)で面の 0.4〜10% を覆う。若い肌(0.1)ではほとんど出ない
        old = dark_pixels({"Age Spots": 0.8}, 0.95)
        young = dark_pixels({"Age Spots": 0.1}, 0.95)
        self.assertGreater(old, 0.004)
        self.assertLess(old, 0.10)
        self.assertLess(young, 0.25 * old)

    def test_child_flush_is_smooth(self):
        """頬の赤みの形: 入力 Flush Break が 0(子ども)なら、境目のぼけたなめらかな赤みで、細かい斑にならない。
        1(大人)なら、不ぞろいな形に崩れる。球の全面を頬にして、肌の色の赤 ÷ 緑の、細かいむら(4 mm より細かい成分)を
        比べる。子どもの頬の赤みを大人と同じに崩すと、発疹・湿疹に見えた。"""
        reset()
        ob = make_sphere()
        ob.vertex_groups.new(name="skc_cheek").add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")
        api.apply(ob, age=8, tone=0.0, hair=False)
        gn = api.group_node(api.skin_material(ob))
        self.assertEqual(gn.inputs["Flush Break"].default_value, 0.0)
        self.assertEqual(params.derive(age=30, tone=0.0)["Flush Break"], 1.0)

        def fine_variation(value):
            api.set_inputs(ob, {"Flush Break": value, "Redness Spots": 0.0, "Moles": 0.0})
            px = render_albedo(ob, size=256, rgb=True)
            c = 128
            crop = px[c - 70:c + 70, c - 70:c + 70]                 # 球の真ん中の 10 cm 四方(1 画素 0.7 mm)
            ratio = crop[:, :, 0] / np.maximum(crop[:, :, 1], 1e-6)
            k = 3                                                   # 7 画素(5 mm)四方のぼかしとの差
            pad = np.pad(ratio, k, mode="edge")
            blur = sum(pad[k + dy:k + dy + ratio.shape[0], k + dx:k + dx + ratio.shape[1]]
                       for dy in range(-k, k + 1) for dx in range(-k, k + 1)) / (2 * k + 1) ** 2
            return float(np.std(ratio - blur)), float(np.std(blur)), float(ratio.mean())

        child_fine, _child_wide, child_mean = fine_variation(0.0)
        adult_fine, adult_wide, adult_mean = fine_variation(1.0)
        self.assertGreater(child_mean, 1.3)                         # 赤い(赤 ÷ 緑。色白の肌の地は 1.3 ほど)
        self.assertLess(child_fine, 0.75 * adult_fine)              # 子どもは細かい斑が少ない
        self.assertGreater(adult_wide, 0.02)                        # 大人は形が崩れる(数 cm の濃淡)
        self.assertAlmostEqual(child_mean / adult_mean, 1.0, delta=0.12)      # 赤みの量は同じくらい

    def test_beard_darkens_and_cools_the_skin(self):
        """ひげの剃り跡: ひげの場所の重み(頂点グループ skc_beard)がある所は、男性の肌で暗く、青みに寄る。女性の肌は
        変わらない。白い毛ばかり(Beard Gray = 1)なら、青みは 3 割だけ残る。"""
        cols = {}
        for key, kw in (("woman", {"sex": 0.0}), ("man", {"sex": 1.0}),
                        ("gray", {"sex": 1.0, "overrides": {"Beard Gray": 1.0}})):
            reset()
            ob = make_sphere()
            ob.vertex_groups.new(name="skc_beard").add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")
            api.apply(ob, age=30, tone=0.2, **kw)
            cols[key] = render_mean(ob)
        woman, man, gray = cols["woman"], cols["man"], cols["gray"]
        self.assertLess(man[0], 0.93 * woman[0])                  # 暗い
        self.assertGreater(man[2] / man[0], 1.04 * woman[2] / woman[0])       # 赤より青が残る(青み)
        self.assertGreater(gray[0], 0.90 * woman[0])              # 白い毛は、焦茶の点が出ず、青みは 3 割だけ
        self.assertGreater(gray[0], 1.06 * man[0])

    def test_eevee_renders_skin(self):
        """EEVEE(普段の表示と Material Preview)でも肌の色で描ける。材質が読む頂点の属性が 14 個を超えると、
        EEVEE は材質を作れず、面が紫色(赤と青が強く、緑がない)になる。うぶ毛の材質には EEVEE 用の出口がある。"""
        reset()
        ob = make_sphere()
        me = ob.data
        a = me.attributes.new(fuzz.DENSITY_ATTR, "FLOAT", "POINT")
        a.data.foreach_set("value", np.ones(len(me.vertices), np.float32))
        api.apply(ob, age=30, tone=0.2)
        hair = fuzz.find(ob)
        self.assertIsNotNone(hair)
        outs = {n.target for n in hair.data.materials[0].node_tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial"}
        self.assertEqual(outs, {"CYCLES", "EEVEE"})
        c = render_mean(ob, engine="BLENDER_EEVEE")
        self.assertTrue(np.all(c > 0.03), c)
        self.assertGreater(c[0], c[1])                            # 赤 > 緑 > 青(肌の色。紫色なら緑 < 青)
        self.assertGreater(c[1], c[2])
        light = fuzz.fiber_color(0.22)
        dark = fuzz.fiber_color(0.65)
        self.assertGreater(light[0], light[1])
        self.assertGreater(light[1], light[2])
        self.assertGreater(light[1], 1.5 * dark[1])               # 色の薄い毛は明るい


def main():
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    sys.exit(0 if result.wasSuccessful() else 1)


main()
