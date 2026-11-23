"""SkinC の画面(3D ビューの横の欄「Skin C」)。"""
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty

from . import api, fuzz, pack, params, zones

_lock = [False]


def _master_of(s):
    return {k: getattr(s, k) for k in params.MASTER}


def _on_change(self, context):
    if _lock[0]:
        return
    obj = self.id_data
    if obj is not None and obj.type == "MESH" and api.skin_material(obj) is not None:
        api.update(obj, **_master_of(self))


def _on_fuzz(self, context):
    """うぶ毛の入り切り。肌が付いていれば、その場で生やすか消す。"""
    if _lock[0]:
        return
    obj = self.id_data
    if obj is None or obj.type != "MESH" or api.skin_material(obj) is None:
        return
    if self.fuzz:
        api.apply(obj, hair=True, **_master_of(self))
    else:
        fuzz.remove(obj)


def _on_preset(self, context):
    if _lock[0] or self.preset == "NONE":
        return
    vals = {**params.MASTER, **params.PRESETS[self.preset][1]}
    vals["seed"] = self.seed
    _lock[0] = True
    try:
        for k, v in vals.items():
            setattr(self, k, v)
    finally:
        _lock[0] = False
    _on_change(self, context)


def _fprop(key, **kw):
    lo, hi = params.MASTER_RANGE.get(key, (0.0, 1.0))
    sub = "FACTOR" if (lo, hi) == (0.0, 1.0) else "NONE"
    return FloatProperty(name=params.MASTER_LABELS[key], default=params.MASTER[key], min=lo, max=hi, subtype=sub,
                         update=_on_change, **kw)


class SkinCSettings(bpy.types.PropertyGroup):
    preset: EnumProperty(name="プリセット", update=_on_preset,
                         items=[("NONE", "(選ばない)", "")] + [(k, v[0], "") for k, v in params.PRESETS.items()])
    age: _fprop("age", description="0〜100 歳。毛穴、きめ、しわ、しみ、血色、皮脂が変わる")
    tone: _fprop("tone", description="0 が色白、1 が色黒(メラニンの量)")
    sex: _fprop("sex", description="0 が女性、1 が男性(毛穴と皮脂が増え、ひげの剃り跡が出る)")
    blood: _fprop("blood", description="0 が青白い、1 が赤ら顔")
    warmth: _fprop("warmth", description="正で黄み、負で桃色寄り")
    oil: _fprop("oil", description="0 が乾いた肌、1 が脂っぽい肌")
    freckles: _fprop("freckles", description="そばかすの量(色白ほど出る)")
    moles: _fprop("moles", description="ほくろの量")
    sun: _fprop("sun", description="日焼けと光老化(しみ、色むら)")
    blemish: _fprop("blemish", description="赤い点、肌あれ")
    smooth: _fprop("smooth", description="化粧や加工でならした肌(毛穴、むら、小じわを弱める)")
    seed: _fprop("seed", description="模様の位置をずらす")
    fuzz: BoolProperty(name="うぶ毛", default=True, update=_on_fuzz,
                       description="顔の細く短い毛を、毛のカーブの物体として生やす(MakeHuman / MPFB の素体は自動。"
                                   "ほかの体は、頂点の属性 skc_fuzz に生える密度を書く)。輪郭の光り方が自然になる")
    show_detail: BoolProperty(name="細かい設定", default=False)


def _target(context):
    obj = context.object
    return obj if obj is not None and obj.type == "MESH" else None


class SKINC_OT_apply(bpy.types.Operator):
    bl_idname = "skin_c.apply"
    bl_label = "肌を付ける"
    bl_description = "選んだメッシュの 1 番目の材質を、年齢と肌の色から作った肌に差し替える"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _target(context) is not None

    def execute(self, context):
        obj = _target(context)
        slot = obj.active_material_index if obj.data.materials else 0
        api.apply(obj, slots=[slot], hair=obj.skin_c.fuzz, **_master_of(obj.skin_c))
        n = len(zones.ensure(obj))
        self.report({"INFO"}, f"肌を付けました(場所の重み {n} 個{'' if n else '。この形は自動で作れません'})")
        return {"FINISHED"}


class SKINC_OT_remove(bpy.types.Operator):
    bl_idname = "skin_c.remove"
    bl_label = "元の材質に戻す"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = _target(context)
        return obj is not None and api.skin_material(obj) is not None

    def execute(self, context):
        api.remove(_target(context))
        return {"FINISHED"}


class SKINC_OT_zones(bpy.types.Operator):
    bl_idname = "skin_c.zones"
    bl_label = "場所の重みを作り直す"
    bl_description = ("MakeHuman / MPFB の素体の、頬・鼻・額・顎・目のまわり・唇・耳・爪の頂点グループ(skc_*)を作り直す。"
                      "ほかの形は、同じ名前の頂点グループを作ってウェイトペイントで塗る")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = _target(context)
        return obj is not None and zones.is_hm08(obj)

    def execute(self, context):
        obj = _target(context)
        n = len(zones.ensure(obj, force=True))
        if api.skin_material(obj) is not None:
            pack.ensure(obj)                                  # 属性を詰めるモディファイアが消されていたら、足し直す
        self.report({"INFO"}, f"場所の重み {n} 個")
        return {"FINISHED"}


class SKINC_OT_reset_detail(bpy.types.Operator):
    bl_idname = "skin_c.reset_detail"
    bl_label = "細かい設定を年齢と肌の色の値に戻す"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = _target(context)
        return obj is not None and api.skin_material(obj) is not None

    def execute(self, context):
        obj = _target(context)
        api.update(obj, reset=True, **_master_of(obj.skin_c))
        return {"FINISHED"}


class SKINC_PT_main(bpy.types.Panel):
    bl_label = "Skin C"
    bl_idname = "SKINC_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Skin C"

    def draw(self, context):
        lay = self.layout
        obj = _target(context)
        if obj is None:
            lay.label(text="メッシュを選んでください", icon="INFO")
            return
        s = obj.skin_c
        mat = api.skin_material(obj)
        lay.prop(s, "preset")
        col = lay.column(align=True)
        col.prop(s, "age")
        col.prop(s, "tone")
        col.prop(s, "sex")
        col = lay.column(align=True)
        for k in ("blood", "warmth", "oil"):
            col.prop(s, k)
        col = lay.column(align=True)
        for k in ("freckles", "moles", "sun", "blemish", "smooth"):
            col.prop(s, k)
        lay.prop(s, "seed")
        lay.prop(s, "fuzz")
        row = lay.row()
        row.scale_y = 1.4
        row.operator("skin_c.apply", text="肌を付け直す" if mat else "肌を付ける", icon="MATERIAL")
        if mat is None:
            return
        row = lay.row(align=True)
        row.operator("skin_c.zones", icon="GROUP_VERTEX")
        row.operator("skin_c.remove", text="", icon="X")
        if not zones.is_hm08(obj) and not any(obj.vertex_groups.get(n) for n in zones.ATTRS):
            col = lay.column(align=True)
            col.label(text="場所の重みがありません", icon="INFO")
            col.label(text="頂点グループ skc_cheek などを塗ると、")
            col.label(text="頬の赤みや額の照りの差が出ます")
        lay.prop(s, "show_detail", icon="TRIA_DOWN" if s.show_detail else "TRIA_RIGHT", emboss=False)
        if not s.show_detail:
            return
        gn = api.group_node(mat)
        if gn is None:
            return
        lay.operator("skin_c.reset_detail", icon="LOOP_BACK")
        for key, ja in params.PANELS:
            if key in ("Zones", "Setup"):
                continue
            box = lay.box()
            box.label(text=ja)
            col = box.column(align=True)
            for name, kind, _d, _lo, _hi, panel, label, _desc in params.INPUTS:
                if panel != key:
                    continue
                sock = gn.inputs.get(name)
                if sock is not None and not sock.is_linked:
                    col.prop(sock, "default_value", text=label)


CLASSES = (SkinCSettings, SKINC_OT_apply, SKINC_OT_remove, SKINC_OT_zones, SKINC_OT_reset_detail, SKINC_PT_main)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Object.skin_c = PointerProperty(type=SkinCSettings)


def unregister():
    del bpy.types.Object.skin_c
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
