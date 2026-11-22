"""肌の確かめを一度に回す: 6 人の頭に今の SkinC の肌を付けて描き、新しく立ち上げた Claude に採点してもらい、点数を出す。

  python tools/skin_c/verify.py --tag i03 [--ab i02] [--only s1,s3] [--samples 128] [--no-review] [--no-render]

  --ab <前の tag>   前の絵と今の絵を、どちらが今かを伏せて見比べてもらう(伏せた比べ)。無ければ今の絵だけを採点。
                    tag の代わりに、前の絵のフォルダの道筋も書ける(別の作業場の絵と比べるとき)。
  --bench <dir>     確かめ用の頭のフォルダ(既定は tmp/skin_c/bench。別の作業場から使うときは元の作業場の道筋)
出力: tmp/skin_c/runs/<tag>/(絵と render_log.txt)、tmp/skin_c/review/<tag>/(採点)。最後の行に点数(10 点満点)。
"""
import argparse
import json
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
    cmd = [sys.executable, str(ROOT / "tools" / "skin_c" / "review.py"), "--tag", a.tag,
           "--subjects", str(bench / "subjects.json")]
    if a.ab:
        prev = Path(a.ab) if Path(a.ab).is_dir() else RUNS / a.ab
        cmd += ["ab", "--dir", str(RUNS / a.tag), "--dir2", str(prev)]
        if a.seed is not None:
            cmd += ["--seed", str(a.seed)]
    else:
        cmd += ["single", "--dir", str(RUNS / a.tag)]
    cmd += ["--views", a.views]
    if a.only:
        cmd += ["--only", a.only]
    if a.model:
        cmd += ["--model", a.model]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout[-3000:])
    if r.returncode != 0:
        print(r.stderr[-1500:])
        return 1
    res = json.loads((REVIEW / a.tag / "result.json").read_text(encoding="utf-8"))
    if a.ab:
        now, prev = res.get("dir") or {}, res.get("dir2") or {}
        print(f"[verify] 今 {now.get('score')}(写実さ {now.get('realism')}) 前 {prev.get('score')}(写実さ {prev.get('realism')})"
              f" 良いほうの数 {res.get('better_count')}")
        print(now.get("score"))
    else:
        print(res.get("score"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
