ねじの輪郭

ねじの輪郭からピッチ・フランク角・有効径 ―― 傾きは左右のフランクに逆符号で出る

説明: ISO 68-1 の基本三角形を閉形式で描いた M6 相当の投影像(1 px = 25 µm)。二値化した列幅の FFT はピッチを真値の半分 20 px と答える(上下輪郭が P/2 ずれた三角波の和は定数)。軸を 3 度傾けると左右フランク角は 33.18 / 26.74 度に割れ、半和 29.81 度が真のフランク角、半差 3.19 度が傾きの推定になる。片側フランクで測るピッチは 1 次で狂う(+3.28 / -2.79 %)が頂点間隔は 2 次(-0.12 %)。傾きを戻せば P -0.009 %、d2 +0.033 %。

動かし方(リポジトリを取得し、`pip install -e .` を済ませてから): python examples/poc_screw_thread_metrology.py
例のスクリプト: https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_screw_thread_metrology.py
スクリプトの本文: https://raw.githubusercontent.com/furuse-kazufumi/fullseye/master/examples/poc_screw_thread_metrology.py

---
これは Fullseye の ViEW2026 の展示「ねじの輪郭」の説明です(Fullseye の展示の台帳から生成。展示のページ: https://furuse.work/view2026/more.html#a-poc-screw-thread-metrology)。
Fullseye は画像検査・三次元計測・物理シミュレーションの基盤(オープンソース、Apache-2.0)。公式サイト https://furuse.work/ · GitHub furuse-kazufumi/fullseye · PyPI fullseye
