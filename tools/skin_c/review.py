"""新しく立ち上げた Claude(Claude Code の CLI、claude -p)に、肌の確かめ用の絵を見せて採点してもらう。
この会話の文脈や見立ては渡さない(絵と、決まった問いだけ)。

  単独: python tools/skin_c/review.py --tag T single --dir <絵のフォルダ>
  比較: python tools/skin_c/review.py --tag T ab --dir <絵のフォルダ 1> --dir2 <絵のフォルダ 2> [--seed N]
        (どちらを A にするかはくじで決め、key.json に残す。Claude には知らせない)

絵のフォルダには bench_render.py の出力(s1_face.png、s1_cheek.png、...)がある。人物の説明は --subjects の JSON
(既定は tmp/skin_c/bench/subjects.json)から読む。
出力: tmp/skin_c/review/<tag>/ に img/、prompt.txt、answer.md、result.json、key.json。
点数: 人物ごとに 0.6 x 写実さ + 0.2 x 年齢らしさ + 0.2 x 肌の色の自然さ、の平均(10 点満点)。
"""
import argparse
import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "tmp" / "skin_c" / "review"
# Claude Code の CLI。環境変数 CLAUDE_BIN か、PATH の claude を使う
CLAUDE = os.environ.get("CLAUDE_BIN") or shutil.which("claude") or "claude"
VIEW_TEXT = {"face": "顔の正面", "cheek": "頬・鼻の横・口元の寄り(実寸で横 約 10 cm)", "q34": "斜め前から",
             "brow": "額と眉の寄り"}

HEAD = """あなたは、写実的な人物 CG の「肌」の出来を確かめる係です。前提の知識は与えません。画像だけを見て判断してください。
img/ の中の画像を、すべて Read の道具で開いて見てから答えてください(1 枚も飛ばさないこと)。

画像はすべて、Blender で作った CG の人物の頭部を描いた絵です(写真は 1 枚もありません)。
目的は、肌(色、色むら、毛穴・きめ・しわ、照り、透け感)を、実在の人を撮った写真の肌に近づけることです。
髪・眉・まつ毛・目・歯・顔の形・服・背景は評価の対象外です(気づいても点数に入れないでください)。

人物は次のとおりです。画像の名前は「人物_構図」です。
{subjects}
構図: {views}

厳しめに、具体的に答えてください。ほめ言葉や一般論は要りません。場所は「どの画像の、どこ」で示してください。
答えは日本語で書いてください。

採点の物差し(10 段階):
- realism(写実さ): 肌が実在の人の写真の肌に見えるか。
  10 = 写真の肌と区別がつかない、8 = 一見写真だが、よく見ると CG と分かる、6 = よくできた CG、
  4 = ゲームの CG、2 = 人形・蝋・プラスチック。
- age_fit(年齢らしさ): 書かれた年齢の肌に見えるか。10 = ぴったり、5 = 10〜15 歳ずれて見える、1 = まったく違う。
  肌から見える年齢(apparent_age)も数で書く。
- tone_fit(肌の色の自然さ): 書かれた肌の色の人として自然な色か(色み、色むら、赤み、唇の色)。10 = 自然、1 = ありえない色。
"""

SINGLE = HEAD + """
問い:
1. 人物ごとに、realism、age_fit(と apparent_age)、tone_fit を採点し、不自然に見える所を目立つ順に挙げる。
2. 全体として、直すべき所の上位 5 つを、効果の大きい順に。それぞれ、どう直せば写真の肌に近づくかも一言。

最後に、次の形の JSON を ```json の枠で 1 つだけ書いてください:
{{"subjects": {{"s1": {{"realism": 数, "age_fit": 数, "apparent_age": 数, "tone_fit": 数}}, "s2": {{...}}}},
 "top_fixes": ["...", "..."], "defects": [{{"image": "名前", "where": "...", "what": "..."}}]}}
"""

AB = HEAD + """
絵は 2 つの案があります。名前の頭が A_ の画像が案 A、B_ の画像が案 B です。2 つの案は同じ人物を同じ構図で描いてあり、
違うのは肌の作りだけです。

問い:
1. 人物ごとに、肌が写真の肌に近いのはどちらか(A / B / same)。理由を具体的に。
2. 人物ごと・案ごとに、realism、age_fit(と apparent_age)、tone_fit を採点する。
3. それぞれの案の、目立つ不自然な所を挙げる。
4. 全体として、良いほうの案に残る、直すべき所の上位 5 つを、効果の大きい順に。

最後に、次の形の JSON を ```json の枠で 1 つだけ書いてください:
{{"better": {{"s1": "A|B|same", "s2": "..."}}, "overall": "A|B|same",
 "A": {{"s1": {{"realism": 数, "age_fit": 数, "apparent_age": 数, "tone_fit": 数}}, "s2": {{...}}}},
 "B": {{"s1": {{...}}, "s2": {{...}}}},
 "A_defects": ["..."], "B_defects": ["..."], "top_fixes": ["...", "..."]}}
"""


def put(src, dst, max_px):
    im = Image.open(src).convert("RGB")
    s = max_px / max(im.size)
    if s < 1:
        im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    im.save(dst, quality=93)


def find_images(d, subjects, views):
    out = []
    for s in subjects:
        for v in views:
            p = Path(d) / f"{s}_{v}.png"
            if p.exists():
                out.append((f"{s}_{v}", p))
    return out


def score_of(cells):
    """人物ごとの採点の辞書から点数(10 点満点)。"""
    vals = []
    for c in (cells or {}).values():
        try:
            vals.append(0.6 * float(c["realism"]) + 0.2 * float(c["age_fit"]) + 0.2 * float(c["tone_fit"]))
        except (KeyError, TypeError, ValueError):
            pass
    return round(sum(vals) / len(vals), 3) if vals else None


def mean_of(cells, key):
    vals = [float(c[key]) for c in (cells or {}).values() if isinstance(c.get(key), (int, float))]
    return round(sum(vals) / len(vals), 2) if vals else None


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("mode", choices=["single", "ab"])
    ap.add_argument("--dir", required=True)
    ap.add_argument("--dir2", default="")
    ap.add_argument("--subjects", default=str(ROOT / "tmp" / "skin_c" / "bench" / "subjects.json"))
    ap.add_argument("--only", default="", help="人物を絞る(s1,s3 など)")
    ap.add_argument("--views", default="face,cheek")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--flip", type=int, default=-1,
                    help="伏せた比べの並び: 0 なら --dir を A に、1 なら --dir2 を A に(既定は乱数で決める)")
    ap.add_argument("--max-px", type=int, default=1200)
    ap.add_argument("--model", default="")
    ap.add_argument("--note", default="", help="問いに足す一文(何を見てほしいか。見立ては書かない)")
    a = ap.parse_args()
    meta = json.loads(Path(a.subjects).read_text(encoding="utf-8"))
    names = [n for n in a.only.split(",") if n] or list(meta)
    views = [v for v in a.views.split(",") if v]
    out = OUT / a.tag
    img = out / "img"
    img.mkdir(parents=True, exist_ok=True)
    for old in img.glob("*.jpg"):
        old.unlink()
    subj_text = "\n".join(f"- {n}: {meta[n]['label']}" for n in names)
    view_text = "、".join(f"{v} = {VIEW_TEXT.get(v, v)}" for v in views)
    key = {"mode": a.mode, "dir": str(Path(a.dir).resolve())}
    s1 = find_images(a.dir, names, views)
    if not s1:
        print("絵が見つかりません:", a.dir)
        return 1
    if a.mode == "single":
        for k, p in s1:
            put(p, img / f"{k}.jpg", a.max_px)
        prompt = SINGLE.format(subjects=subj_text, views=view_text)
    else:
        s2 = find_images(a.dir2, names, views)
        flip = bool(a.flip) if a.flip in (0, 1) else random.Random(a.seed).random() < 0.5
        A, B = (s2, s1) if flip else (s1, s2)
        for k, p in A:
            put(p, img / f"A_{k}.jpg", a.max_px)
        for k, p in B:
            put(p, img / f"B_{k}.jpg", a.max_px)
        key.update({"A": "dir2" if flip else "dir", "B": "dir" if flip else "dir2", "dir2": str(Path(a.dir2).resolve())})
        prompt = AB.format(subjects=subj_text, views=view_text)
    if a.note:
        prompt += "\n補足: " + a.note + "\n"
    (out / "prompt.txt").write_bytes(prompt.encode("utf-8"))
    (out / "key.json").write_bytes(json.dumps(key, ensure_ascii=False, indent=1).encode("utf-8"))
    cmd = [CLAUDE, "-p", prompt, "--allowedTools", "Read", "--output-format", "json", "--no-session-persistence",
           "--strict-mcp-config"]
    if a.model:
        cmd += ["--model", a.model]
    r = subprocess.run(cmd, cwd=str(out), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=2400)
    (out / "raw_stdout.txt").write_bytes(r.stdout.encode("utf-8"))
    (out / "raw_stderr.txt").write_bytes(r.stderr.encode("utf-8"))
    try:
        res = json.loads(r.stdout)
    except json.JSONDecodeError:
        print("Claude の答えが読めません:", r.stdout[-800:], r.stderr[-800:])
        return 1
    text = res.get("result", "")
    (out / "answer.md").write_bytes(text.encode("utf-8"))
    js = None
    if "```json" in text:
        try:
            js = json.loads(text.split("```json", 1)[1].split("```", 1)[0])
        except json.JSONDecodeError:
            js = None
    summ = {"tag": a.tag, "mode": a.mode, "key": key, "cost_usd": res.get("total_cost_usd"),
            "duration_s": round((res.get("duration_ms") or 0) / 1000, 1), "num_turns": res.get("num_turns"),
            "is_error": res.get("is_error"), "model": list((res.get("modelUsage") or {}).keys()), "answer_json": js}
    if js and a.mode == "single":
        c = js.get("subjects")
        summ.update({"score": score_of(c), "realism": mean_of(c, "realism"), "age_fit": mean_of(c, "age_fit"),
                     "tone_fit": mean_of(c, "tone_fit")})
    if js and a.mode == "ab":
        for side in ("A", "B"):
            c = js.get(side)
            which = key[side]
            summ[which] = {"side": side, "score": score_of(c), "realism": mean_of(c, "realism"),
                           "age_fit": mean_of(c, "age_fit"), "tone_fit": mean_of(c, "tone_fit")}
        better = js.get("better") or {}
        summ["better_count"] = {key.get(side, side): sum(1 for v in better.values() if v == side) for side in ("A", "B")}
        summ["better_count"]["same"] = sum(1 for v in better.values() if v not in ("A", "B"))
        summ["overall"] = key.get(js.get("overall"), js.get("overall"))
    (out / "result.json").write_bytes(json.dumps(summ, ensure_ascii=False, indent=1).encode("utf-8"))
    print(json.dumps({k: summ[k] for k in summ if k not in ("key", "answer_json")}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
