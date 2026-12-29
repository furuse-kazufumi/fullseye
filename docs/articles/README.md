# docs/articles — 解説記事 / Long-form articles

Fullseye の設計と使い方を解説する長文記事の原稿置き場。リポジトリの他のドキュメント
(`docs/ops/` の op ノート、各種ガイド)が「引く」ためのものだとすれば、ここは
「読む」ためのもの — 全体像を物語として掴みたい人向けです。
Long-form articles that explain Fullseye's design and usage as a narrative,
complementing the reference docs (`docs/ops/`, guides) meant for lookup.

| ファイル | 内容 | 言語 |
|---|---|---|
| `fullseye_overview_qiita_ja.md` / `fullseye_overview_qiita_en.md` | **総集編**: 設計思想・3層構造・Studio・RAG 運用・正直さの規律・151 の展示 | ja / **en** |
| `fullseye_poc_museum_qiita_ja.md` / `fullseye_poc_museum_qiita_en.md` | **PoC 展示館**: 真値を仕込んだ計測 PoC 53 本を 9 ウィングで展示(生成物。正本は `exhibits/poc_captions.json` + `examples/poc_*.py` の図、`tools/gen_wingpoc_gallery.py` で組む) | ja / **en** |
| `exhibits/` | 紙面の科学館 —— op で遊ぶ展示。`_intro` / `museum` / `science` / `wing*`(1D/2D/3D/astro/conv/ct/evo …) | ja / 一部 **en** |
| `qiita_math_drawing_ja.md` / `qiita_math_drawing_en.md` | **数学描画シリーズ**: 定理を門にして描く PoC を 1 本ずつ追記して育てる(第 1〜5 回 = 一筆書き / 複素平面 / 定理の図 / うなり / 力学系と極小曲面)。ja は限定共有、en は一般公開(LinkedIn の誘導先) | ja / **en** |
| `qiita_autonomous_driving_ja.md` / `qiita_autonomous_driving_en.md` | **自動運転シリーズ**: 定理と第 2 実装で採点する自動運転の op を 1 本ずつ追記して育てる(第 1 回 = 車の最短経路 Dubins / Reeds–Shepp / Hybrid A*)。ja は限定共有、en は一般公開 | ja / **en** |
| `qiita_measuring_the_measurement_ja.md` / `qiita_measuring_the_measurement_en.md` | **測る側を測る**: ゲージ R&R と測定の不確かさ。合成の門 52 件が緑のまま、規格の公表値と厳密解が 5 件の欠陥を出した話。ja は限定共有、en は一般公開 | ja / **en** |
| `qiita_3dgs_sim_native.md` | 物理シミュをそのまま 3D Gaussian Splatting にする(姿勢推定いらず・純 PyTorch) | ja |
| `assets/` | 記事と README で使う図版。**すべて Fullseye 自身の op の実出力**(モックアップなし) | — |

**言語版の置き方**: 対訳は `<name>.en.md` / `<name>.zh.md` を**原文の横に置く**
(`exhibits/` で既にこの形)。翻訳の指針と v1.0.0 までの計画は `docs/I18N.md`。
Translations live next to the source as `<name>.en.md` / `<name>.zh.md`; see `docs/I18N.md`.

図版は `py -3.11 tools/gen_article_assets.py` で誰でも再生成できます(seed 固定・
再現可能)。生成物と生成コードを突き合わせれば、図が実測であることを確認できます。
All figures are regenerable with `py -3.11 tools/gen_article_assets.py`
(fixed seeds) — the images are real operator outputs, verifiable against the code.

<!-- articles:start -->

## この下にあるもの(全 67 本 —— 生成)

`py -3.11 tools/gen_docs_index_ops.py` が `docs/articles/` を歩いて作ります。**ここから辿れない文書を作らない**ための一覧なので、手で足し引きしないでください。

**記事**(30) —— 記事本文。長文の原稿はここが正本で、Qiita などへはここから出す。

| ファイル | 見出し |
|---|---|
| [`LINKEDIN_POST.md`](LINKEDIN_POST.md) | LinkedIn 投稿キット(Fullseye) |
| [`LINKEDIN_POST_flybrain.md`](LINKEDIN_POST_flybrain.md) | LinkedIn 投稿キット(ハエの視覚モデルを体に載せた話) |
| [`LINKEDIN_POST_math_drawing.md`](LINKEDIN_POST_math_drawing.md) | LinkedIn 投稿キット(数学の絵を定理で採点する話) |
| [`LINKEDIN_POST_msa.md`](LINKEDIN_POST_msa.md) | LinkedIn 投稿キット(測る側を測る —— 規格の公表値が 5 件を出した話) |
| [`fullseye_overview_qiita_en.md`](fullseye_overview_qiita_en.md) | Carrying ~1,000 Explainable Classical Vision Algorithms as "Skills" — Building Fullseye, a Self-Made Vision Workshop ... |
| [`fullseye_overview_qiita_ja.md`](fullseye_overview_qiita_ja.md) | 説明できる古典画像処理を「スキル」として1000個持ち歩く ―― Physical AI のための自作ビジョン工房 **Fullseye** をつくっている話 |
| [`fullseye_poc_museum_device_qiita_en.md`](fullseye_poc_museum_device_qiita_en.md) | A Metrology Museum on Paper — The Instrument Wing (sensors and instruments reproduced from physics) |
| [`fullseye_poc_museum_device_qiita_ja.md`](fullseye_poc_museum_device_qiita_ja.md) | 紙面の計測館 —— 装置の棟(センサーと計測器を物理から再現する) |
| [`fullseye_poc_museum_how_qiita_en.md`](fullseye_poc_museum_how_qiita_en.md) | A Metrology Museum on Paper — The How-It-Is-Measured Wing (restoration, space-time, calibration, colour, forensics, 3... |
| [`fullseye_poc_museum_how_qiita_ja.md`](fullseye_poc_museum_how_qiita_ja.md) | 紙面の計測館 —— どう測るかの棟(撮像品質・時系列・幾何校正・色・法科学・3-D 形状) |
| [`fullseye_poc_museum_qiita_en.md`](fullseye_poc_museum_qiita_en.md) | A Metrology Museum on Paper — Planting Your Own Ground Truth to Find Where Image Measurement Breaks |
| [`fullseye_poc_museum_qiita_ja.md`](fullseye_poc_museum_qiita_ja.md) | 紙面の計測館 ―― 真値を自分で仕込んで、画像計測の「壊れる場所」を先に知る |
| [`fullseye_poc_museum_what_qiita_en.md`](fullseye_poc_museum_what_qiita_en.md) | A Metrology Museum on Paper — The What-Is-Measured Wing (industrial, dimensional, biomedical, sky and ground) |
| [`fullseye_poc_museum_what_qiita_ja.md`](fullseye_poc_museum_what_qiita_ja.md) | 紙面の計測館 —— 何を測るかの棟(産業検査・寸法計測・医用生物・天文環境) |
| [`qiita_3dgs_sim_native.md`](qiita_3dgs_sim_native.md) | 物理シミュレーションを、そのまま3D Gaussian Splattingにする ―― 「姿勢推定いらず」の3DGSを純PyTorchでRTX 5090に実装した話 |
| [`qiita_autonomous_driving_en.md`](qiita_autonomous_driving_en.md) | Self-Driving Demos Move, So Nobody Measures Whether They Are Right — A PoC Series Scored by Theorems and Second Imple... |
| [`qiita_autonomous_driving_ja.md`](qiita_autonomous_driving_ja.md) | 自動運転のデモは動くので、誰も正しさを測らない ―― 定理と第 2 実装で採点する PoC シリーズ |
| [`qiita_blas_threads_ja.md`](qiita_blas_threads_ja.md) | 24 コアが 1 コアに負ける ―― 行列分解の速さを、仮説ではなく測定で決めるまで |
| [`qiita_flybrain_closedloop_en.md`](qiita_flybrain_closedloop_en.md) | Putting a Fly Visual Model on a Body and Measuring It |
| [`qiita_flybrain_closedloop_ja.md`](qiita_flybrain_closedloop_ja.md) | ハエの視覚モデルを体に載せて測る |
| [`qiita_gates_en.md`](qiita_gates_en.md) | Every Test Is Green and the Gates Still Lie — What the Gates of an Image-Measurement Library Missed, and How to Build... |
| [`qiita_gates_ja.md`](qiita_gates_ja.md) | テストが全部緑でも、門は嘘をつける ―― 画像計測ライブラリで門が見逃したものと、見逃さない門の作り方 |
| [`qiita_math_drawing_en.md`](qiita_math_drawing_en.md) | Nobody Checks a Mathematical Picture, Because It Already Looks Right — A PoC Series Where the Theorem Is the Test |
| [`qiita_math_drawing_ja.md`](qiita_math_drawing_ja.md) | 数学の絵は、きれいなので誰も確かめない ―― 定理を門にして描く PoC シリーズ |
| [`qiita_measuring_the_measurement_en.md`](qiita_measuring_the_measurement_en.md) | I Got All 52 Tests Green, Then Checked Against the Standard’s Own Answers — 5 Failed |
| [`qiita_measuring_the_measurement_ja.md`](qiita_measuring_the_measurement_ja.md) | 検査 52 件を全部緑にしてから、規格の答えと突き合わせたら 5 件落ちた —— 測る側を測る話 |
| [`qiita_simcal_series_en.md`](qiita_simcal_series_en.md) | A Good Fit Is Not a Right Answer: Calibrating Physics-Model Coefficients to Real Images, Starting from Multivariate A... |
| [`qiita_simcal_series_ja.md`](qiita_simcal_series_ja.md) | 実写に合わせて物理モデルの係数を決める ―― 多変量解析から入る sim-to-real 較正 |
| [`qiita_table_tennis_en.md`](qiita_table_tennis_en.md) | A Table-Tennis Ball Bounces, So a Tracker That Ignores Physics Misses the Landing Point by 20 cm — A PoC Series That ... |
| [`qiita_table_tennis_ja.md`](qiita_table_tennis_ja.md) | 卓球の球は跳ねるので、物理を知らない追跡は着地点を 20 cm 外す ―― 跳ねと摩擦を映像から測る PoC シリーズ |

**展示(exhibits)**(28) —— 記事の「紙面の科学館」章の単一真実源。`<id>.ja.md` / `<id>.en.md` の 2 枚組で、本文は `tools/build_exhibits.py` が組み立てる。`wingpoc.*` だけは `poc_captions.json` + 各 PoC の図から `tools/gen_wingpoc_gallery.py` が生成する(PoC 展示館の記事も同時に出る)。

| ファイル | 見出し |
|---|---|
| [`exhibits/README.md`](exhibits/README.md) | 展示(exhibits)―― 記事の「紙面の科学館」章の単一真実源 |
| [`exhibits/_intro.en.md`](exhibits/_intro.en.md) | Time to relax the shoulders a little. This corner is meant to be wandered **the way you'd wander the exhibit halls of... |
| [`exhibits/_intro.ja.md`](exhibits/_intro.ja.md) | ここで少し肩の力を抜いて、**科学館・博物館の展示室を巡るつもりで**眺められるコーナーを置いておきます。以下はすべて Fullseye の登録 op の**実出力**で、モックアップは1枚もありません。素材の来歴は 2 種類に分かれます： |
| [`exhibits/museum.en.md`](exhibits/museum.en.md) | Now the discipline-by-discipline exhibit rooms. Medicine, archaeology, biology, space, paleontology, geology, meteoro... |
| [`exhibits/museum.ja.md`](exhibits/museum.ja.md) | 続いて分野別の展示室です。医学・考古学・生物学・宇宙・古生物学・地質学・気象学・海洋学・植物学 ―― **どの分野の画像にも、同じ op 体系がそのまま刺さる**ことを見てもらうコーナーです。ここから先のキャプション表記は上と同じルー... |
| [`exhibits/science.en.md`](exhibits/science.en.md) | *↑ **Rainbow ripples of the distance transform** — split a coin photo into black and white, then paint "how many pixe... |
| [`exhibits/science.ja.md`](exhibits/science.ja.md) | *↑ **距離変換の虹の波紋** ―― コイン写真を白黒に分け、「ふちから何ピクセル離れているか」を虹色で塗ると波紋のような等高線が浮かぶ。使用 op: `otsu`, `fill_up`, `distance_transform`。* |
| [`exhibits/wing1d.en.md`](exhibits/wing1d.en.md) | The Signal, Acoustics and 1-D Wing — exhibit captions |
| [`exhibits/wing1d.ja.md`](exhibits/wing1d.ja.md) | 信号・音響・1D ウィング — 展示キャプション原稿 |
| [`exhibits/wing2d.en.md`](exhibits/wing2d.en.md) | A Paper Science Museum — the Classic 2-D Operator Wing (14 exhibits) |
| [`exhibits/wing2d.ja.md`](exhibits/wing2d.ja.md) | 紙面の科学館 —— 2D 古典オペレータ・ウィング（14 の展示） |
| [`exhibits/wing3d.en.md`](exhibits/wing3d.en.md) | A Science Museum on Paper — the 3-D Metrology Wing |
| [`exhibits/wing3d.md`](exhibits/wing3d.md) | 紙面の科学館 ―― 3-D 計測ウィング |
| [`exhibits/wingastro.en.md`](exhibits/wingastro.en.md) | *↑ **Stacking divides the noise by the square root of N** — The star field is synthetic, so **the truth is known and ... |
| [`exhibits/wingastro.ja.md`](exhibits/wingastro.ja.md) | *↑ **重ねると雑音は sqrt(N) で減る** ―― 合成星野なので**真値が分かっており、雑音は残差そのもので測れる**。1 枚の残差 RMS は 16.507 e-(空 200 + 読み出し 8 e- から予測される 16.... |
| [`exhibits/wingconv.en.md`](exhibits/wingconv.en.md) | The Representation-Conversion Wing — exhibit captions |
| [`exhibits/wingconv.ja.md`](exhibits/wingconv.ja.md) | 表現変換ウィング ―― 展示キャプション原稿 |
| [`exhibits/wingct.en.md`](exhibits/wingct.en.md) | *↑ **From projections to voxels, the whole CT road** — phantom, projection, sinogram, reconstruction, window, segment... |
| [`exhibits/wingct.ja.md`](exhibits/wingct.ja.md) | *↑ **投影からボクセルまで、CT の一本道** ―― ファントム → 投影 → サイノグラム → 再構成 → 窓 → 分離 → ボクセル → メッシュ の 8 工程。体積が閉形式で分かる部品(真値 16839 mm³)を 128 ... |
| [`exhibits/wingevo.md`](exhibits/wingevo.md) | 進化とオペレータ品質保証ウィング |
| [`exhibits/wingopt.en.md`](exhibits/wingopt.en.md) | The Optical-Design and Inspection Wing — exhibit captions |
| [`exhibits/wingopt.ja.md`](exhibits/wingopt.ja.md) | 光学設計・検査ウィング —— キャプション原稿 |
| [`exhibits/wingpoc.en.md`](exhibits/wingpoc.en.md) | The Industrial Inspection Wing — A Passing Number and a Failing Number Can Coexist |
| [`exhibits/wingpoc.ja.md`](exhibits/wingpoc.ja.md) | 産業検査ウィング ―― 合格の数字と不合格の数字は両立する |
| [`exhibits/wingstudio.en.md`](exhibits/wingstudio.en.md) | The Studio-Screen / 3-D-Display Wing — exhibit captions (English) |
| [`exhibits/wingstudio.ja.md`](exhibits/wingstudio.ja.md) | Studio 画面 / 3D 表示ウィング —— 展示キャプション原稿(日本語) |
| [`exhibits/wingvox.en.md`](exhibits/wingvox.en.md) | The Voxel-Colouring Wing — exhibit caption drafts |
| [`exhibits/wingvox.ja.md`](exhibits/wingvox.ja.md) | ボクセルの色分けウィング ―― 展示キャプション原稿 |

**図版まわりの資料**(9) —— 図版の出典表記と、記事へ差し込む断片(`_*_snippet.md`)。断片は生成物で、手で編集しない。

| ファイル | 見出し |
|---|---|
| [`assets/ACADEMIC_ATTRIBUTION.md`](assets/ACADEMIC_ATTRIBUTION.md) | Academic gallery — attribution / 出典とライセンス |
| [`assets/_academic_gallery_snippet.md`](assets/_academic_gallery_snippet.md) | 古生物学 |
| [`assets/_backmatter_figs_snippet.md`](assets/_backmatter_figs_snippet.md) | 後半図版の挿入候補(_backmatter_figs) |
| [`assets/_evis_media_snippet.md`](assets/_evis_media_snippet.md) | evis 系動画素材 — fullseye 総合紹介記事用スニペット |
| [`assets/_industrial_snippet.md`](assets/_industrial_snippet.md) | 工業用途 + Physical AI ギャラリー — 記事挿入候補 |
| [`assets/_science_gallery_snippet.md`](assets/_science_gallery_snippet.md) | 科学ギャラリー追加分 — GALLERY.md 追記セクション + 記事挿入候補 |
| [`assets/_studio_shots_snippet.md`](assets/_studio_shots_snippet.md) | Studio スクリーンショット — GALLERY.md / 記事への挿入用スニペット |
| [`assets/_wing3d_manifest.md`](assets/_wing3d_manifest.md) | wing3d 生成物の実測(読み戻して確認した値) |
| [`assets/poc/poc_rough_contact_scratch/README.md`](assets/poc/poc_rough_contact_scratch/README.md) | シール面を横切る傷 / Scratch across a sealing face |

<!-- articles:end -->
