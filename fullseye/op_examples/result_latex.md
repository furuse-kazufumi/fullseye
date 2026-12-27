# result_latex — 結果を LaTeX にする / Turn a result into LaTeX

op: `annotate.result_latex` · 例 2 本 / 2 examples

座標は x = 列、y = 行(下向き)。実物の TeX では未確認。標準の LaTeX と amsmath の書き方だけを使う。
Coordinates are x = column, y = row (downwards). Not yet tried with a real TeX; only standard LaTeX and amsmath are used.

## 当てはめた円の式 / The equation of a fitted circle

やりたいこと: 点に当てはめた円を式にする。
Task: Write a circle fitted to points as an equation.

```python
import numpy as np
import formula
import measure

a = np.linspace(0, 6, 30)
circle = measure.fit_circle(np.stack([5 + 3 * np.sin(a), 7 + 3 * np.cos(a)], axis=1))
text = formula.result_latex(circle)["latex"]
print(text)
assert text == "( x - 7 )^{2} + ( y - 5 )^{2} = 3^{2}"
```

## 特徴量の表 / A table of features

やりたいこと: 領域ごとの面積を tabular にする。列の名前の `_` は逃がされる。
Task: Make a tabular of the area of each region. The `_` in a column name is escaped.

```python
import formula

table = formula.result_latex({"label": [1, 2], "area_px": [812.4, 97.25]}, units={"area_px": "px^2"})
print(table["latex"])
assert "area\\_px" in table["latex"] and table["packages"] == []
```
