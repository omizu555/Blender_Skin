# Blender_Skin（肌の拡張機能 Skin C）

このフォルダでは、Blender 5.2 の肌の拡張機能 Skin C を作る。
年齢と肌の色のつまみから、写実的な人の肌の材質を作る。
2026-11-23 に `E:\temp\BlenderAnime\TOOL_C`（キャラクターデザインツール）から切り出した。
概要と置き場所は `README.md`、使い方は `docs/manual/skin_c.md`、設計と落とし穴は `docs/spec/2026-11-22-skin-c-design.md` にある。

## ユーザー

- 日本語で話す。返答も日本語にする。
- 手段は任せてくれる。サブエージェントを並列に使うことも歓迎している。
- 長い作業の途中では、短い進捗を日本語でこまめに伝える。
- 目標は、市販の肌の拡張機能 GlobalSkin と同じ水準の写実さ。若い肌から高齢の肌まで、色白から色黒まで。
- 「あなたも私も使いやすく」: 依頼者は画面から、Claude は台本（`skin_c.api`）から、同じ入口で使えるようにする。

## 環境

- Windows 11、GPU は RTX 5070 Ti（VRAM 16 GB）。
- Blender 5.2.2: `"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" -b --factory-startup -P <script> -- <args>`
- Blender の外のテストは、Blender 同梱の Python（`5.2\python\bin\python.exe`）で動かす。道具の親の側（`verify.py` など）は PATH の `python`（PIL がある）。
- 依頼者の Blender は、Script Directories に `E:\temp\BlenderAnime\Blender_Skin\blender` を登録し、Skin C を有効にしてある。顔の拡張機能 face_c は、`E:\temp\BlenderAnime\Cleate_Human\blender` から読む（2026-11-25 に TOOL_C から替えた）。

## テスト（変更のたびに通す）

- Blender の外: `"C:\Program Files\Blender Foundation\Blender 5.2\5.2\python\bin\python.exe" -m unittest tests.test_skin_c`
- Blender の中: `"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" -b --factory-startup --python-exit-code 1 -P tests/bl/run_skin_tests.py`（8〜14 分。飛ばされたテストが無いことを見る）
- 材質の節点を足したり組み替えたりしたら: `python tools/skin_c/shader_probe.py`

## 肌の良しあしの確かめ方

- 依頼者の希望で、肌の良しあしは新しく立ち上げた Claude（`claude -p`。`tools/skin_c/review.py`）に見てもらう。サブエージェントや自分の目では決めない。
- `python tools/skin_c/verify.py --tag <名前> --repeat 2 --ab tmp/skin_c/runs/<前の名前>`（6 人を描いて採点まで 10〜25 分）。
- 採否は、同じ回の中の「今」と「前」の伏せた比べで決める。別の回の点を横に並べない（同じ絵でも回ごとに ±0.3〜0.5 揺れる）。
- 確かめ役は、並べた 2 組のうち B の側を平均 +0.14 点高く付ける。`--repeat 2`（並びを入れ替えた 2 回の平均）で打ち消す。
- 改善の記録は `tmp/skin_c/loop-261122/results.tsv`、確かめ役の答えは `tmp/skin_c/review/<名前>/answer.md`。

## 守ること

- このリポジトリは GitHub で公開している（`https://github.com/omizu555/Blender_Skin`、GPL-3.0-or-later）。git に入れるものは、公開されるものとして扱う。
- 確かめ役へ送ってよいのは、確かめ用の CG の頭の絵だけ。実在の人の写真や、それから作った絵は送らず、このフォルダにも持ち込まない。
- 参考の製品 GlobalSkin のファイルは取りに行かない。宣伝の絵（`tmp/ref_skin/dl`）は社内で見るだけにし、確かめ役にも外にも出さない。
- 落としたファイルは信用しない（中の台本を動かさない。読む Python は `-I` で動かす）。
- ウェブ検索は、一般的な技法の言葉でだけ行う。
- 確かめ用の頭を作り直すとき（`tools/skin_c/bench_build.py`）だけ、作者の別のプロジェクト Real_G（`E:\temp\BlenderAnime\Real_G`。写実的な頭の模型を作る。2026-11-23 に TOOL_C から分けた）の face_c と `build_scene.py` を使う。描く台本は Real_G に依らない。

## 落とし穴（詳しくは設計の文書）

- EEVEE は、1 つの材質が読める頂点の属性が 14 個まで。場所の重みや属性は `params.INPUTS`（型 Z）か `params.ATTR_INPUTS` に足し、`pack.py` に 3 つずつまとめさせる。材質に Attribute 節点を直に足さない。
- 数とベクトルの Mix 節点を使わない（`nodes.py` の `mix`、`mixv` を使う）。照りの色をちょうど白にしない。値で節点が省かれ、つまみを動かすたびに EEVEE が組み立て直す（約 10 秒、肌が白い）。
- うぶ毛は Cycles にだけ出す（普段の表示では毛が 1 画素の線になり、顔を覆う）。
- 台本でファイルを書き換えるときは、改行を LF のままにする（`tmp/skin_c/ed.py` の `sub`）。
- 確かめの描画が走っている間は、`blender/addons/skin_c/` を書き換えない（人物ごとに新しい Blender が今のファイルを読む）。
- 肌の中の散乱は、法線だけの細い溝の陰を消す。しわは「形の陰」で見せる。
- 若い肌の既定はなめらか寄りにする（毛穴・凹凸・色むらの「肌感」が強いと、ザラザラに見えて不評だった）。
