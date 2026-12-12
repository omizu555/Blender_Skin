"""SkinC の画面(3D ビューの横の欄「Skin C」)。"""
import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty

from . import api, fuzz, pack, params, zones

_lock = [False]


def _master_of(s):
    return {k: getattr(s, k) for k in params.MASTER}


def tone_name(tone):
    """肌の色のつまみの値に、いちばん近い目安の名前(params.TONES。とても色白 〜 とても濃い)。"""
    return min(params.TONES, key=lambda t: abs(t[1] - float(tone)))[0]


def _on_change(self, context, key=None):
    """画面のつまみが動いたとき、肌に書く。key は動いたつまみの名前(None なら全部。プリセットを選んだとき)。

    動いたつまみだけを書く。画面のつまみが肌の値と食い違っていても(台本で付けた肌)、ほかのつまみの値まで肌に
    書かない。書いた後は、api.update が画面のつまみを肌の値に合わせる(sync)。"""
    if _lock[0]:
        return
    obj = self.id_data
    if obj is not None and obj.type == "MESH" and api.skin_material(obj) is not None:
        api.update(obj, **(_master_of(self) if key is None else {key: getattr(self, key)}))


def _changer(key):
    def fn(self, context):
        _on_change(self, context, key)
    return fn


def _on_fuzz(self, context):
    """うぶ毛の入り切り。肌が付いていれば、その場で生やすか消す。"""
    if _lock[0]:
        return
    obj = self.id_data
    if obj is None or obj.type != "MESH" or api.skin_material(obj) is None:
        return
    api.set_hair(obj, self.fuzz)


def _on_closeup(self, context):
    """接写の細部の入り切り。肌が付いていれば、その場で入れるか切る。"""
    if _lock[0]:
        return
    obj = self.id_data
    if obj is None or obj.type != "MESH" or api.skin_material(obj) is None:
        return
    api.set_closeup(obj, self.closeup)


def sync(obj):
    """画面のつまみ(obj.skin_c)を、付いている肌の値に合わせる。値を変えたら True。

    台本(api.apply、api.update)で付けた肌や、拡張機能を登録していない Blender で保存したファイルの肌は、画面の
    つまみと値が違う。api.apply と api.update の終わりと、ファイルを開いた後(_on_load)に呼ばれる。"""
    s = getattr(obj, "skin_c", None)
    if s is None or obj.type != "MESH":
        return False
    mat = api.skin_material(obj)
    if mat is None:
        return False
    st = api.get_state(mat)
    m = {**params.MASTER, **st.get("master", {})}
    hair = st.get("hair")
    if hair is None:
        # 前の版で付けた肌には、うぶ毛の印が無い。毛の物体があれば入り。無くて、生える場所の属性がある体は切り
        hair = fuzz.find(obj) is not None or obj.data.attributes.get(fuzz.DENSITY_ATTR) is None
    changed = False
    prev, _lock[0] = _lock[0], True
    try:
        for k in params.MASTER:
            lo, hi = params.MASTER_RANGE.get(k, (0.0, 1.0))
            v = min(hi, max(lo, float(m[k])))
            if abs(getattr(s, k) - v) > 1e-5 * max(1.0, abs(v)):
                setattr(s, k, v)
                changed = True
        if s.fuzz != bool(hair):
            s.fuzz = bool(hair)
            changed = True
        if s.closeup != bool(st.get("closeup")):
            s.closeup = bool(st.get("closeup"))
            changed = True
        if changed and s.preset != "NONE":
            s.preset = "NONE"                               # 画面の外で値が変わった。前に選んだプリセットの名前を残さない
    finally:
        _lock[0] = prev
    return changed


def sync_all():
    """今のファイルの、肌の付いた物体すべての画面のつまみを合わせる。返り値は値を変えた物体の数。"""
    return sum(1 for obj in bpy.data.objects if obj.type == "MESH" and sync(obj))


@persistent
def _on_load(*_args):
    sync_all()


def _sync_later():
    """拡張機能を有効にした後の最初の空き時間に、開いているファイルの肌へ画面のつまみを合わせる
    (登録の最中は、Blender がデータの読み書きを止めていることがある)。"""
    if hasattr(bpy.types.Object, "skin_c"):
        sync_all()
    return None


def _on_preset(self, context):
    if _lock[0] or self.preset == "NONE":
        return
    # プリセットは年齢と肌の色などを決める。人物ごとに決める男性らしさと乱数の種は、プリセットが持たなければ変えない
    # (男性の人物でプリセットを選ぶたびに、女性へ戻っていた)
    vals = {**params.MASTER, "seed": self.seed, "sex": self.sex, **params.PRESETS[self.preset][1]}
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
                         update=_changer(key), **kw)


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
                                   "ほかの体は、頂点の属性 skc_fuzz に生える密度を書く)。輪郭の光り方が自然になる。"
                                   "Cycles(「レンダー」表示と仕上げの絵)にだけ出る")
    closeup: BoolProperty(name="接写の細部", default=False, update=_on_closeup,
                          description="肌に寄った絵のための作り。毛穴・きめ・しわ・唇の筋を、法線だけでなく本物の形の"
                                      "変位で作り、きめと唇の筋の模様も接写に耐える作りに替える。唇の縁を今の形に"
                                      "合わせる。体の細分化を、描く画素に合わせて割る設定にする。Cycles 向けで、"
                                      "描く時間とメモリが増える。顔全体の絵では、切との差はほとんど無い")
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
        sync(obj)                                             # 付け直すとき、画面が肌の値と食い違っていたら、肌の値を取る
        api.apply(obj, slots=[slot], hair=obj.skin_c.fuzz, closeup=obj.skin_c.closeup, **_master_of(obj.skin_c))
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
    bl_description = ("MakeHuman / MPFB の素体の、頬・鼻・額・顎・目のまわり・唇・耳・爪・ひげの頂点グループ(skc_*)を作り直す。"
                      "ほかの形は、同じ名前の頂点グループを作ってウェイトペイントで塗る")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = _target(context)
        return obj is not None and zones.is_hm08(obj)

    def execute(self, context):
        obj = _target(context)
        mat = api.skin_material(obj)
        n = len(zones.ensure(obj, force=True, lip_fit=bool(mat is not None and api.get_state(mat).get("closeup"))))
        if mat is not None:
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
        api.update(_target(context), reset=True)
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
        col.prop(s, "tone", text=f"肌の色({tone_name(s.tone)})")
        col.prop(s, "sex")
        col = lay.column(align=True)
        for k in ("blood", "warmth", "oil"):
            col.prop(s, k)
        col = lay.column(align=True)
        for k in ("freckles", "moles", "sun", "blemish", "smooth"):
            col.prop(s, k)
        lay.prop(s, "seed")
        lay.prop(s, "fuzz")
        lay.prop(s, "closeup")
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
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    if not bpy.app.timers.is_registered(_sync_later):
        bpy.app.timers.register(_sync_later, first_interval=0.0)


def unregister():
    if bpy.app.timers.is_registered(_sync_later):
        bpy.app.timers.unregister(_sync_later)
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    del bpy.types.Object.skin_c
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
