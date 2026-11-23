"""肌の確かめ用の頭(年齢と肌の色の違う 6 人)を作る。1 人 30 秒ほど。作った場面は使い回す。

  python tools/skin_c/bench_build.py [--only s1,s3] [--out tmp/skin_c/bench] [--tool-c E:/temp/BlenderAnime/Real_G]
  python tools/skin_c/bench_build.py --bake-only [--only s1,s3]      光と頭の点を焼き込み直すだけ

頭を作るには、作者の別のプロジェクト Real_G(写実的な頭の模型を作る。E:/temp/BlenderAnime/Real_G。2026-11-23 に
TOOL_C から分けた)が要る。--tool-c か、環境変数 SKIN_C_TOOL_C でその場所を渡す(名前は TOOL_C にあったころのまま)。
描く台本(bench_render.py など)は、作った場面だけで動き、Real_G は要らない。

各人: Real_G の face_c のプリセットを読み、髪を額の出る形にし、必要なら年を取らせ(face_c の age.aged_values)、
Real_G の tools/real_portrait/build_scene.py で目・まつ毛・口の中・髪・服まで組み立てて <out>/<名前>/scene.blend に
保存する。続けて、確かめ用の光と頭の点(目の中間と頭頂)を場面に焼き込む(bench_scene.bake)。
肌は bench_render.py が SkinC に差し替える。
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
TOOL_C = os.environ.get("SKIN_C_TOOL_C", r"E:\temp\BlenderAnime\Real_G")   # 頭を作る道具の根(元は TOOL_C)

# 名前: (プリセット, 形の年齢(None はそのまま), 元の年齢, 髪の形, 髪のメラニン(None はそのまま), 肌のつまみ)
SUBJECTS = {
    "s1": ("jp_woman_28", None, 28, "ponytail", None, {"age": 22, "tone": 0.22, "sex": 0.0, "seed": 1}),
    "s2": ("af_man_27", None, 27, "short", None, {"age": 27, "tone": 0.80, "sex": 1.0, "seed": 2}),
    "s3": ("eu_woman_31", 45, 31, "ponytail", None, {"age": 45, "tone": 0.12, "sex": 0.0, "seed": 3, "sun": 0.4}),
    "s4": ("jp_man_60", None, 60, "short", None, {"age": 60, "tone": 0.36, "sex": 1.0, "seed": 4, "sun": 0.4}),
    "s5": ("eu_woman_31", 65, 31, "ponytail", 0.12, {"age": 75, "tone": 0.14, "sex": 0.0, "seed": 5, "sun": 0.5}),
    "s6": ("af_man_27", 65, 27, "short", 0.2, {"age": 70, "tone": 0.78, "sex": 1.0, "seed": 6, "sun": 0.3}),
}
HAIR_MELANIN = {"s1": 0.96, "s2": 1.0, "s3": 0.6, "s4": 0.25, "s5": 0.12, "s6": 0.2}
LABELS = {
    "s1": "22 歳の女性、明るい肌(東アジア)", "s2": "27 歳の男性、濃い褐色の肌(アフリカ系)",
    "s3": "45 歳の女性、色白の肌(ヨーロッパ系)", "s4": "60 歳の男性、中間の肌(東アジア)",
    "s5": "75 歳の女性、色白の肌(ヨーロッパ系)", "s6": "70 歳の男性、濃い褐色の肌(アフリカ系)",
}


def make_preset(name, out, tool_c):
    src, years, base, style, hair_mel, _m = SUBJECTS[name]
    v = json.loads((tool_c / "presets" / "face" / f"{src}.json").read_text(encoding="utf-8"))
    if years is not None:
        sys.path.insert(0, str(tool_c / "blender" / "addons"))
        from face_c import age
        v = age.aged_values(v, years, base_years=base, macro="set", allow_male=True)
    hair = dict(v.get("hair") or {})
    hair["style"] = style
    hair["hair_forehead"] = min(hair.get("hair_forehead", 0.0), 0.0)     # 額を出す
    if hair_mel is not None:
        hair["melanin"] = hair_mel
    v["hair"] = hair
    v["strands"] = {"brow_hair": True, "lash_hair": True, "brow_lash_melanin": 0.6, "brow_lash_seed": 1,
                    "lash_fit": "lid", "brow_build": "fine", "lash_build": "fine", "lash_melanin": 1.0,
                    "lash_lower_fan": 1.0, "lash_natural": 1.0}
    v["name"] = f"skin_bench_{name}"
    p = out / "presets" / f"{name}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def run(cmd, log):
    """Blender を呼ぶ。まれに落ちる(EXCEPTION_ACCESS_VIOLATION)ので 3 回までやり直す。返り値 (成否, 回数)。"""
    for tries in range(1, 4):
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        log.write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
        if r.returncode == 0:
            return True, tries
    return False, 3


def bake(blend, tool_c, log):
    """場面に光と頭の点を焼き込む(Blender を呼んで、この台本の Blender の中の役を動かす)。"""
    cmd = [BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(Path(__file__).resolve()), "--",
           "--bake-blend", str(blend), "--tool-c", str(tool_c)]
    return run(cmd, log)


def main():
    if "--" in sys.argv:                               # Blender の中: 光と頭の点を焼き込む
        argv = sys.argv[sys.argv.index("--") + 1:]
        ap = argparse.ArgumentParser()
        ap.add_argument("--bake-blend", required=True)
        ap.add_argument("--tool-c", required=True)
        a = ap.parse_args(argv)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import bench_scene
        print("[bake] lights", bench_scene.bake(a.bake_blend, a.tool_c), flush=True)
        return
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default=str(ROOT / "tmp" / "skin_c" / "bench"))
    ap.add_argument("--tool-c", default=TOOL_C, help="頭を作る道具 Real_G の根のフォルダ(face_c と build_scene.py を使う)")
    ap.add_argument("--bake-only", action="store_true", help="頭は作り直さず、光と頭の点を焼き込み直すだけ")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    tool_c = Path(a.tool_c).resolve()
    if not (tool_c / "tools" / "real_portrait" / "build_scene.py").exists():
        raise SystemExit(f"頭を作る道具 Real_G が見つかりません({tool_c})。--tool-c か環境変数 SKIN_C_TOOL_C で場所を渡してください")
    names = [n for n in a.only.split(",") if n] or list(SUBJECTS)
    failed = []
    for name in names:
        d = out / name
        blend = d / "scene.blend"
        if not a.bake_only:
            preset = make_preset(name, out, tool_c)
            d.mkdir(parents=True, exist_ok=True)
            cmd = [BLENDER, "-b", "--factory-startup", "-P", str(tool_c / "tools" / "real_portrait" / "build_scene.py"),
                   "--", "--preset", str(preset), "--hair", "face_c", "--hair-style", SUBJECTS[name][3],
                   "--hair-melanin", str(HAIR_MELANIN[name]), "--out", str(d), "--no-render", "--samples", "64"]
            if blend.exists():
                blend.unlink()
            ok, tries = run(cmd, d / "build_log.txt")
            ok = ok and blend.exists()
            print(f"{name}: 組み立て {'ok' if ok else 'NG'}({tries} 回) {blend}", flush=True)
            if not ok:
                failed.append(name)
                continue
        ok, tries = bake(blend, tool_c, d / "bake_log.txt")
        print(f"{name}: 光と頭の点の焼き込み {'ok' if ok else 'NG'}({tries} 回)", flush=True)
        if not ok:
            failed.append(name)
    (out / "subjects.json").write_text(json.dumps({n: {"master": SUBJECTS[n][5], "label": LABELS[n]} for n in SUBJECTS},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    if failed:
        raise SystemExit(f"失敗: {failed}(<out>/<名前>/build_log.txt、bake_log.txt を見る)")


if __name__ == "__main__":
    main()
