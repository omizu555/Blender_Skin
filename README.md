# Skin C（Blender の写実的な肌の材質）

![年齢、肌の色、性別の違う 6 人の頭。どれも同じ材質で、つまみの値だけが違う](docs/images/hero.jpg)

**Skin C** は、年齢と肌の色のつまみから、写実的な人の肌の材質を作る Blender の拡張機能である。
年齢（0〜100 歳）と肌の色（とても色白からとても濃い肌まで）を動かすと、毛穴、きめ、しわ、しみ、血色、皮脂の照り、うぶ毛がまとめて変わる。
肌の絵（写真から作った色や凹凸のテクスチャ）は使わず、すべて計算で作るので、UV に依らず、どのメッシュにも付けられる。

English summary: [English](#english)

## できること

- 年齢と肌の色の 2 本のつまみで、子どもから高齢まで、色白から色黒までの肌を作る。ほかに、男性らしさ、血色、黄み、皮脂、そばかす、ほくろ、日焼けとしみ、肌あれ、なめらかさ、乱数の種のつまみがある。
- 肌の色は、メラニンと血（ヘモグロビン）の量から、表皮と真皮の 2 層の模型で計算する。赤みは血が増えた色に、しみはメラニンが増えた色になるので、ありえない色になりにくい。
- 毛穴、きめ、小じわ、年齢のしわ、ほくろ、年齢のしみ、そばかす、男性のひげの剃り跡、うぶ毛（毛のカーブ）を作る。
- MakeHuman と MPFB の素体には、顔の場所（頬、鼻、額、唇、耳など）の重みと、しわの向きを自動で付ける。ほかのメッシュでは、頂点グループを塗れば効く。
- 仕上げの絵は Cycles で描く。普段の表示（EEVEE のマテリアルプレビュー）でも、肌の色、凹凸、照りが出る。
- 画面のつまみと Python の台本は、同じ入口を使う。台本で付けた値は、画面のつまみにも映る。

## 見本

### 年齢と肌の色

![女性の頭。縦が年齢（8、25、45、65、85 歳）、横が肌の色（0、0.25、0.5、0.75、1）](docs/images/gallery_female.jpg)

同じ頭に、年齢と肌の色のつまみだけを変えた肌を付けて並べた。
頭の形は変えていない（年齢による形の変化は、この拡張機能の受け持ちではない）。

![男性の頭。縦が年齢（20、40、60、80 歳）、横が肌の色（0.1、0.5、0.9）](docs/images/gallery_male.jpg)

男性では、10 代の後半からひげの剃り跡が出て、50 歳ごろから白い毛が混じる。

### 頬の寄り

![6 人の頬の寄り。22 歳の明るい肌、27 歳の濃い褐色、45 歳の色白、60 歳の中間、75 歳の色白、70 歳の濃い褐色](docs/images/closeups.jpg)

頬の幅 10 cm ほどの寄りで描くと、毛穴、きめ、しわ、しみ、ほくろ、ひげの剃り跡が見える。

### Blender の画面

![3D ビューで Cycles の表示にした頭と、横の欄の Skin C のつまみ](docs/images/ui_panel.jpg)

3D ビューの横の欄（N キー）の「Skin C」タブで、つまみを動かす。
この画面は、3D ビューの表示を「レンダー」（Cycles）にしたものである。

## 動く環境

- Blender 5.2（5.2.2 で確かめた）。
- 仕上げの絵は Cycles で描く（GPU を勧める）。EEVEE でも表示できるが、肌の中で散る光は簡易になり、うぶ毛は出ない。
- 人物は実寸（身長 1.5〜1.8 m ほど）にする。毛穴やきめの大きさを mm で決めているからである。
- 顔の場所の重みとしわの向きを自動で作れるのは、MakeHuman と MPFB の素体（hm08）だけである。

## 入れ方

### zip にして入れる

1. このリポジトリを手元に置く（「Code」の「Download ZIP」を選んで展開するか、`git clone` する）。
2. 中の `blender/addons/skin_c` フォルダを、フォルダごと zip に圧縮する（zip を開くと `skin_c` フォルダがある形）。
3. Blender の「Edit > Preferences > Add-ons」を開き、右上の「⌄」のメニューから「Install from Disk...」を選んで、その zip を選ぶ。
4. 一覧の「Skin C」にチェックを入れる。

### フォルダを登録して使う

更新を `git pull` で取り込みたいときは、この方法が向く。

1. `git clone https://github.com/omizu555/Blender_Skin.git`
2. Blender の「Edit > Preferences > File Paths」の「Script Directories」で「+」を押し、`Blender_Skin/blender` フォルダを選ぶ。
3. Blender を再起動し、「Edit > Preferences > Add-ons」で「Skin C」にチェックを入れる。

## 使い方

1. 肌を付けたいメッシュ（顔や体）を選ぶ。
2. 3D ビューで N キーを押し、横の欄の「Skin C」タブを開く。
3. 「プリセット」から近いものを選ぶか、「年齢」「肌の色」「男性らしさ」を決める。
4. 「肌を付ける」を押す。選んだメッシュの材質が、Skin C の肌に差し替わる。
5. つまみを動かすと、肌がその場で変わる。3D ビューの表示を「マテリアルプレビュー」か「レンダー」にして見る。

| つまみ | 意味 |
|---|---|
| 年齢 | 0〜100 歳。毛穴、きめ、しわ、しみ、血色、唇の色、皮脂が変わる |
| 肌の色 | 0 がとても色白、1 がとても濃い肌（メラニンの量）。0.3 が日本人に多い明るい中間、0.75 が濃い褐色 |
| 男性らしさ | 0 が女性、1 が男性。毛穴と皮脂が増え、ひげの剃り跡が出る |
| 血色 | 0 が青白い、1 が赤ら顔 |
| 黄み | 正で黄み（オリーブ）、負で桃色寄り |
| 皮脂 | 0 が乾いた肌、1 が脂っぽい肌 |
| そばかす | そばかすの量（色白ほど出る） |
| ほくろ | ほくろの量 |
| 日焼け・しみ | 日焼けと光老化（しみ、色むら） |
| 肌あれ | 赤い点、まだら |
| なめらかさ | 化粧や加工でならした肌（毛穴、むら、小じわを弱める） |
| 乱数の種 | 模様の位置をずらす。人物ごとに変えると、同じ模様にならない |
| うぶ毛 | 顔の細く短い毛を生やす（Cycles にだけ出る） |
| 接写の細部 | 肌や唇に寄った絵のために、凹凸を本物の形にする（既定は切。Cycles 向け） |

「細かい設定」を開くと、材質の入力（約 60 個）を個別に直せる。
個別に直した値は、年齢や肌の色を動かしても保たれる。
詳しい使い方は [docs/manual/skin_c.md](docs/manual/skin_c.md) にある。

## 台本から使う

```python
import sys
sys.path.insert(0, r"<このリポジトリの場所>/blender/addons")   # zip で入れたときは要らない
from skin_c import api

mat = api.apply(obj, age=45, tone=0.4, sex=1.0)     # 肌を付ける
api.apply(obj, preset="old_dark")                   # プリセットから付ける
api.update(obj, age=70, freckles=0.5)               # つまみを変える
api.set_inputs(obj, {"Pores": 1.5})                 # 材質の入力を直に変える
api.set_hair(obj, False)                            # うぶ毛だけを消す
api.set_closeup(obj, True)                          # 接写の細部を入れる(凹凸を本物の形に)
api.remove(obj)                                     # 元の材質に戻す
```

つまみの名前は `age`、`tone`、`sex`、`blood`、`warmth`、`oil`、`freckles`、`moles`、`sun`、`blemish`、`smooth`、`seed` である。

## ほかのメッシュに付けるとき

Skin C はどのメッシュにも付くが、顔の場所による違い（頬の赤み、鼻と額の照り、唇の色、ひげの場所、年齢のしわの向き）は、頂点の重みで決まる。
MakeHuman と MPFB の素体では、これらを自動で作る。
ほかのメッシュでは、次の名前の頂点グループを作ってウェイトペイントで塗る。
塗った重みは、塗ったそばから肌に出る。

`skc_cheek`、`skc_nose`、`skc_forehead`、`skc_chin`、`skc_eye`、`skc_under_eye`、`skc_lips`、`skc_lip_upper`、`skc_ear`、`skc_nail`、`skc_beard`

うぶ毛は、頂点の属性 `skc_fuzz`（生える密度、0〜1）がある所に生える。

## 仕組み

- **色の表**：メラニン（横）と血（縦）の量から、2 層の皮膚の模型で反射の色を計算し、64 × 64 の表にして材質の中で引く。
- **模様**：毛穴、きめ、しわ、しみは、変形する前の位置（mm）の上に作る。骨や表情で体が動いても、模様は肌に付いていく。
- **照り**：肌の中で散る光（Random Walk Skin）の層に、照りだけの層（角質の広い照りと、皮脂の鋭い照り）を足す。
- **場所の重み**：頂点グループを、ジオメトリノードのモディファイア「SkinC Pack」が 3 つずつまとめて材質へ渡す。EEVEE の材質が読める頂点の属性は 14 個までなので、まとめないと肌が紫色になる。
- **うぶ毛**：毛のカーブの物体として生やす。体の面に付いて動く。

詳しくは [設計の記録](docs/spec/2026-11-22-skin-c-design.md) にある。

## 今の限界

- 既定では、凹凸は法線だけで作っていて、形は押し出していない。深いしわや毛穴の陰と遮りが出ないので、寄りの絵では CG だとわかる。寄る絵では「接写の細部」を入れると、凹凸が本物の形になる（Cycles だけ。描く時間が増える）。
- 目尻のしわは細い線の放射に、額のしわは同じ深さの平行な溝に見えやすい。
- うぶ毛は明るく長く見えやすい。色白の男性では、鼻の下が灰色の帯に見える。
- 顔の場所の重みとしわの向きを自動で作れるのは、MakeHuman と MPFB の素体だけである。
- 手のひら、足の裏、ひじ、ひざなどの、体の場所による色の差は無い。

## 作られ方

この拡張機能は、Claude Code と一緒に作った。
肌の良しあしは、作業の会話とは別に新しく立ち上げた Claude に、どちらが新しい版かを伏せて 2 組の絵を見せ、選んでもらって決めた。
これを 25 回くり返し、10 点満点の採点は、最初の版の 3.9 から最後の版の 6.7 になった。
各回の変更と、比べた結果は、git の記録の説明の文に残っている。

## 開発

| 場所 | 中身 |
|---|---|
| `blender/addons/skin_c/` | 拡張機能。入口 `api.py`、つまみの規則 `params.py`、材質の節点 `nodes.py`、顔の場所の重み `zones.py`、うぶ毛 `fuzz.py`、属性のまとめ `pack.py`、肌の色の計算 `biophys.py`、画面 `ui.py` |
| `tools/skin_c/` | 確かめの道具。採点 `verify.py` と `review.py`、確かめの絵 `bench_render.py` と `bench_scene.py`、年齢と肌の色の一覧 `gallery.py`、お試し用の場面 `demo.py`、シェーダーの確かめ `shader_probe.py` |
| `tests/` | テスト。Blender の外 `test_skin_c.py`、Blender の中 `bl/run_skin_tests.py` |
| `docs/` | 使い方、設計の記録、作る前の調べ |

テストは、リポジトリの根で次のように動かす（`blender` は Blender 5.2 の実行ファイル）。

```
<Blender 5.2 の場所>/5.2/python/bin/python -m unittest tests.test_skin_c
blender -b --factory-startup --python-exit-code 1 -P tests/bl/run_skin_tests.py
python tools/skin_c/shader_probe.py
```

3 つ目は、つまみを動かしても EEVEE がシェーダーを組み立て直さない（3D ビューの肌が白くならない）ことを確かめる。

肌の良しあしの確かめ（`tools/skin_c/verify.py`）は、確かめ用の頭の場面と、Claude Code の CLI（`claude`）を使う。
確かめ用の頭の場面は、このリポジトリに入っていない。
作者の別の道具（MakeHuman の素体から、目や口の中まで頭を組み立てる道具）で作っているからである。
この場面が無いと、Blender の中のテストのうち、MakeHuman の素体の場所の重みを確かめる 1 件は飛ばされる。

## ライセンス

GPL-3.0-or-later（[LICENSE](LICENSE)）。

## 参考

- C. Donner, H. W. Jensen, "A Spectral BSSRDF for Shading Human Skin", Eurographics Symposium on Rendering, 2006.
- S. L. Jacques, "Skin Optics", Oregon Medical Laser Center News, 1998.
- S. Prahl, "Optical Absorption of Hemoglobin", Oregon Medical Laser Center.
- C. Wyman, P.-P. Sloan, P. Shirley, "Simple Analytic Approximations to the CIE XYZ Color Matching Functions", Journal of Computer Graphics Techniques, 2013.
- 見本の頭は、MakeHuman の素体（CC0）から作った。

## English

Skin C is a Blender 5.2 add-on that generates a realistic human skin material from two main sliders, **age** (0 to 100) and **skin tone** (very fair to very dark).
Pores, skin texture, fine lines, wrinkles, age spots, moles, flushing, oiliness, a beard shadow for men, and peach fuzz all change together.
It uses no image textures, so it works on any mesh regardless of UVs.

- Skin color is computed from melanin and blood (hemoglobin) concentrations with a two-layer skin model and looked up from a 64 x 64 table.
- Procedural detail is built on the rest-pose position in millimeters, so it stays attached to the skin when the body is posed.
- Face regions (cheeks, nose, forehead, lips, ears, ...) and wrinkle directions are generated automatically for the MakeHuman / MPFB base mesh. On other meshes, paint the vertex groups listed above.
- Final renders use Cycles. EEVEE (Material Preview) also shows the skin; peach fuzz is Cycles only.
- The UI panel and the Python API (`skin_c.api.apply(obj, age=45, tone=0.4)`) share the same entry point.

Install: zip the `blender/addons/skin_c` folder and use *Edit > Preferences > Add-ons > (menu) > Install from Disk...*, or add this repository's `blender` folder to *File Paths > Script Directories*.
Then open the *Skin C* tab in the 3D Viewport sidebar (N), select a mesh, and press the apply button.
The UI is in Japanese.

License: GPL-3.0-or-later.
