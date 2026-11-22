"""肌の確かめ用の頭(年齢と肌の色の違う 6 人)を作る。1 人 30 秒ほど。作った場面は使い回す。

  python tools/skin_c/bench_build.py [--only s1,s3] [--out tmp/skin_c/bench]

各人: face_c のプリセットを読み、髪を額の出る形にし、必要なら年を取らせ(face_c の age.aged_values)、
tools/real_portrait/build_scene.py で目・まつ毛・口の中・髪・服まで組み立てて <out>/<名前>/scene.blend に保存する。
肌は bench_render.py が SkinC に差し替える。
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "blender" / "addons"))
BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"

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


def make_preset(name, out):
    src, years, base, style, hair_mel, _m = SUBJECTS[name]
    v = json.loads((ROOT / "presets" / "face" / f"{src}.json").read_text(encoding="utf-8"))
    if years is not None:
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default=str(ROOT / "tmp" / "skin_c" / "bench"))
    a = ap.parse_args()
    out = Path(a.out).resolve()
    names = [n for n in a.only.split(",") if n] or list(SUBJECTS)
    for name in names:
        preset = make_preset(name, out)
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        cmd = [BLENDER, "-b", "--factory-startup", "-P", str(ROOT / "tools" / "real_portrait" / "build_scene.py"), "--",
               "--preset", str(preset), "--hair", "face_c", "--hair-style", SUBJECTS[name][3],
               "--hair-melanin", str(HAIR_MELANIN[name]), "--out", str(d), "--no-render", "--samples", "64"]
        blend = d / "scene.blend"
        if blend.exists():
            blend.unlink()
        ok, tries = False, 0
        while not ok and tries < 3:                    # Blender がまれに落ちる(EXCEPTION_ACCESS_VIOLATION)のでやり直す
            tries += 1
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            (d / "build_log.txt").write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
            ok = blend.exists() and r.returncode == 0
        print(f"{name}: {'ok' if ok else 'NG'} ({tries} try) {blend}", flush=True)
    (out / "subjects.json").write_text(json.dumps({n: {"master": SUBJECTS[n][5], "label": LABELS[n]} for n in SUBJECTS},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
