# formula_values — 式に測った値を入れる / Put measured values into a formula

op: `annotate.formula_values` · 例 2 本 / 2 examples

記号ごとに、値・誤差・単位を渡す。答えは丸める前の値から出し、`±` は誤差を渡した時だけ付く。
Give value, error and unit for each symbol. The answer comes from the values before rounding, and `±` appears only when an error was given.

## 円形度と誤差 / Circularity with its error

やりたいこと: 面積と周囲長から円形度を出し、式・値を入れた式・答えを LaTeX で受け取る。
Task: Compute the circularity from area and perimeter and get the formula, the formula with its values and the answer as LaTeX.

```python
import math
import formula

r = formula.formula_values(r"C = \frac{4\pi A}{P^2}",
                           {"A": {"value": 812.4, "error": 1.5, "unit": "px^2"}, "P": {"value": 103.7, "error": 0.3, "unit": "px"}})
print(r["substituted"])
print(r["answer"])
assert abs(r["value"] - 4 * math.pi * 812.4 / 103.7 ** 2) < 1e-12
assert r["text"] == "0.949 ± 0.006"
```

## 角度は度で渡す / Angles in degrees

やりたいこと: 長さ 10 mm の斜面が 30° の時の高さを出す。`deg` は π/180 として計算に入る。
Task: Get the height of a 10 mm slope at 30°. `deg` enters the computation as π/180.

```python
import formula

r = formula.formula_values(r"h = l \sin\theta", {"l": {"value": 10, "unit": "mm"}, r"\theta": {"value": 30, "unit": "deg"}}, unit="mm")
print(r["text"])
assert abs(r["value"] - 5.0) < 1e-12
```
