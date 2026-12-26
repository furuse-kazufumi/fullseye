# annotate_formula — 画像の上に数式を置く / Put a formula on a picture

op: `annotate.annotate_formula` · 例 1 本 / 1 example

引数は `annotate_table` と同じ並び。はみ出す時と読めない明るさの時は例外。
The arguments are in the order of `annotate_table`. A formula that does not fit, or would be unreadable, is refused.

## 値を入れた式を板の上に / A formula with its values on a plate

やりたいこと: 計算した 3 段の式を、画像の左上に置く。
Task: Put the three steps of a computation at the top left of a picture.

```python
import numpy as np
import formula

img = np.full((200, 320), 0.5)
steps = formula.formula_values("D = 2r", {"r": {"value": 1.5, "unit": "mm"}}, unit="mm")["latex"]
place = formula.annotate_formula_layout(steps, (10, 10), font_size=24)["rect"]
out = formula.annotate_formula(img, steps, (10, 10), font_size=24)
x, y, w, h = place
assert out.shape == img.shape and np.array_equal(out[y + h:], img[y + h:]) and out[y:y + h, x:x + w].max() > 0.9
```
