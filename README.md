# Blender_Skin（肌の拡張機能 Skin C）

**Skin C** は、年齢（0〜100 歳）と肌の色（色白〜色黒）のつまみから、写実的な人の肌の材質を作る Blender 5.2 の拡張機能である。
肌の絵（写真から作った色や凹凸の絵）は使わない。
色はメラニンと血の量から計算し、毛穴・きめ・しわ・しみ・照り・うぶ毛も計算で作る。
仕上げの絵は Cycles で描く。
普段の表示（EEVEE）でも、肌の色・凹凸・照りは出る。

## 入れ方

1. Blender の「Edit > Preferences > File Paths」の「Script Directories」に、`E:\temp\BlenderAnime\Blender_Skin\blender` を足す。
2. Blender を再起動し、「Edit > Preferences > Add-ons」で「Skin C」を有効にする。

依頼者の Blender は、どちらも済んでいる。

## すぐ試す

`output/skin_c/skin_c_demo_s1.blend` 〜 `s6.blend` を Blender で開き、N キーの横の欄の「Skin C」タブで、「年齢」や「肌の色」を動かす。
仕上げの見え方は、3D ビューの表示を「レンダー」にして見る。
お試し用の場面は `python tools/skin_c/demo.py` で作り直せる。

## 台本から使う

```python
import sys
sys.path.insert(0, r"E:\temp\BlenderAnime\Blender_Skin\blender\addons")
from skin_c import api

mat = api.apply(obj, age=45, tone=0.4, sex=1.0)     # 肌を付ける
api.update(obj, age=70)                             # つまみを変える
api.remove(obj)                                     # 元の材質に戻す
```

画面と台本は同じ入口を使い、台本で付けた値は画面のつまみにも映る。
詳しくは `docs/manual/skin_c.md` にある。

## フォルダ

| 場所 | 中身 |
|---|---|
| `blender/addons/skin_c/` | 拡張機能。入口 `api.py`、つまみの規則 `params.py`、材質の節点 `nodes.py`、顔の場所の重み `zones.py`、うぶ毛 `fuzz.py`、属性のまとめ `pack.py`、肌の色の計算 `biophys.py`、画面 `ui.py` |
| `tools/skin_c/` | 確かめの道具。採点 `verify.py`・`review.py`、確かめの絵 `bench_render.py`・`bench_scene.py`、確かめ用の頭 `bench_build.py`、一覧 `gallery.py`、お試し用の場面 `demo.py`、並べた絵 `sheet.py`、シェーダーの確かめ `shader_probe.py` |
| `tests/` | テスト。Blender の外 `test_skin_c.py`、Blender の中 `bl/run_skin_tests.py` |
| `docs/` | 使い方 `manual/skin_c.md`、設計 `spec/2026-11-22-skin-c-design.md`、調べ `research/2026-11-22-skin-shader-survey.md` |
| `tmp/skin_c/`（git の外） | 確かめ用の頭 `bench`、確かめの絵 `runs`、確かめ役の答え `review`、改善の記録 `loop-261122/results.tsv` |
| `output/skin_c/`（git の外） | お試し用の場面と、見せる絵（最初と最後の版を並べた `before_after_*.jpg`、年齢 × 肌の色の一覧 `gallery_*.jpg`） |

## テスト

```
"C:\Program Files\Blender Foundation\Blender 5.2\5.2\python\bin\python.exe" -m unittest tests.test_skin_c
"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" -b --factory-startup --python-exit-code 1 -P tests/bl/run_skin_tests.py
python tools/skin_c/shader_probe.py
```

3 つ目は、つまみを動かしても EEVEE がシェーダーを組み立て直さない（3D ビューの肌が白くならない）ことを確かめる。

## 肌の良しあしの確かめ

```
python tools/skin_c/verify.py --tag <名前> --repeat 2 --ab tmp/skin_c/runs/<前の名前>
```

確かめ用の頭 6 人（22 歳の明るい肌、27 歳の濃い肌、45 歳の色白、60 歳の中間、75 歳の色白、70 歳の濃い肌）を描き、新しく立ち上げた Claude に、前の版とどちらが新しいかを伏せて見比べてもらう。
最初の版は 3.9 点、今の版は 6.7 点（10 点満点）である（`docs/spec/2026-11-22-skin-c-design.md` の「結果」）。

## 生い立ち

2026-11-22〜23 に、`E:\temp\BlenderAnime\TOOL_C`（キャラクターデザインツール）の中で作り、2026-11-23 にこのフォルダへ切り出した。
git の記録は、Skin C のファイルの分だけを引き継いでいる（最初の版から 47 個）。
確かめ用の頭を作り直すとき（`tools/skin_c/bench_build.py`）だけ、TOOL_C の顔の道具を使う。
