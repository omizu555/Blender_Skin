"""肌の確かめを一度に回す: 6 人の頭に今の SkinC の肌を付けて描き、新しく立ち上げた Claude に採点してもらい、点数を出す。

  python tools/skin_c/verify.py --tag i03 [--ab i02] [--only s1,s3] [--samples 128] [--no-review] [--no-render]

  --ab <前の tag>   前の絵と今の絵を、どちらが今かを伏せて見比べてもらう(伏せた比べ)。無ければ今の絵だけを採点。
                    tag の代わりに、前の絵のフォルダの道筋も書ける(別の作業場の絵と比べるとき)。
  --repeat N        伏せた比べを N 回、別々の確かめ役に同時に頼み、点を平均する(確かめ役の点は 1 回ごとに ±0.2 ほど
                    揺れる)。A と B の並びは 1 回ごとに入れ替える。答えは review/<tag>、review/<tag>_r2 ... に入る。
  --bench <dir>     確かめ用の頭のフォルダ(既定は tmp/skin_c/bench。別の作業場から使うときは元の作業場の道筋)
出力: tmp/skin_c/runs/<tag>/(絵と render_log.txt)、tmp/skin_c/review/<tag>/(採点)。最後の行に点数(10 点満点)。
"""
import argparse
import json
import random
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
BENCH = ROOT / "tmp" / "skin_c" / "bench"
RUNS = ROOT / "tmp" / "skin_c" / "runs"
REVIEW = ROOT / "tmp" / "skin_c" / "review"


def render(tag, names, meta, samples, views, extra, bench):
    out = RUNS / tag
    out.mkdir(parents=True, exist_ok=True)
    log = out / "render_log.txt"
    ok = True
    for n in names:
        t0 = time.time()
        cmd = [BLENDER, "-b", "--factory-startup", "-P", str(ROOT / "tools" / "skin_c" / "bench_render.py"), "--",
               "--blend", str(bench / n / "scene.blend"), "--out", str(out), "--name", n,
               "--master", json.dumps(meta[n]["master"]), "--views", views, "--samples", str(samples),
               "--ev", str(meta[n].get("ev", 0.0))] + extra
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        with log.open("a", encoding="utf-8") as f:
            f.write(f"==== {n}\n{r.stdout}\n{r.stderr}\n")
        done = all((out / f"{n}_{v}.png").exists() for v in views.split(","))
        ok = ok and done and r.returncode == 0
        print(f"[verify] {n}: {'ok' if done else '失敗'}({time.time() - t0:.0f} 秒)", flush=True)
    return ok


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--ab", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--samples", type=int, default=128)
    ap.add_argument("--views", default="face,cheek")
    ap.add_argument("--no-review", action="store_true")
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--model", default="")
    ap.add_argument("--extra", default="", help="bench_render.py に足す引数(空白区切り)")
    ap.add_argument("--bench", default=str(BENCH))
    ap.add_argument("--repeat", type=int, default=1)
    a = ap.parse_args()
    bench = Path(a.bench).resolve()
    meta = json.loads((bench / "subjects.json").read_text(encoding="utf-8"))
    names = [n for n in a.only.split(",") if n] or list(meta)
    if not a.no_render:
        if not render(a.tag, names, meta, a.samples, a.views, a.extra.split(), bench):
            print("[verify] 描画に失敗した人物があります")
            return 1
    if a.no_review:
        return 0
    repeat = max(1, a.repeat) if a.ab else 1
    tags = [a.tag] + [f"{a.tag}_r{i}" for i in range(2, repeat + 1)]
    first_flip = random.Random(a.seed).random() < 0.5
    procs = []
    for i, tag in enumerate(tags):
        cmd = [sys.executable, str(ROOT / "tools" / "skin_c" / "review.py"), "--tag", tag,
               "--subjects", str(bench / "subjects.json")]
        if a.ab:
            prev = Path(a.ab) if Path(a.ab).is_dir() else RUNS / a.ab
            cmd += ["ab", "--dir", str(RUNS / a.tag), "--dir2", str(prev), "--flip", str(int(first_flip ^ (i % 2 == 1)))]
        else:
            cmd += ["single", "--dir", str(RUNS / a.tag)]
        cmd += ["--views", a.views]
        if a.only:
            cmd += ["--only", a.only]
        if a.model:
            cmd += ["--model", a.model]
        procs.append(subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                      encoding="utf-8", errors="replace"))
    results = []
    for tag, p in zip(tags, procs):
        so, se = p.communicate()
        print(so[-3000:])
        if p.returncode != 0:
            print(se[-1500:])
            print(f"[verify] 確かめ役の答えが得られませんでした({tag})")
            continue
        results.append(json.loads((REVIEW / tag / "result.json").read_text(encoding="utf-8")))
    if not results:
        return 1
    if not a.ab:
        print(results[0].get("score"))
        return 0

    def mean(side, key):
        vals = [r[side][key] for r in results if isinstance((r.get(side) or {}).get(key), (int, float))]
        return round(sum(vals) / len(vals), 3) if vals else None

    count = {}
    for r in results:
        for k, v in (r.get("better_count") or {}).items():
            count[k] = count.get(k, 0) + v
    if len(results) > 1:
        each = "、".join(f"{(r.get('dir') or {}).get('score')} 対 {(r.get('dir2') or {}).get('score')}" for r in results)
        print(f"[verify] 1 回ごとの 今 対 前: {each}")
    print(f"[verify] 今 {mean('dir', 'score')}(写実さ {mean('dir', 'realism')}) 前 {mean('dir2', 'score')}"
          f"(写実さ {mean('dir2', 'realism')}) 良いほうの数 {count}")
    print(mean("dir", "score"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
