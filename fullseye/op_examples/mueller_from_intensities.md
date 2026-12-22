# mueller_from_intensities — 強度の測定から Mueller 行列を求める / Recover a Mueller matrix from measured intensities

op: `optics.mueller_from_intensities` · 例 2 本 / 2 examples

偏光発生器(PSG)と偏光解析器(PSA)の既知の組 N 通りで測った強度 `I_i = (A_i M G_i)[0, 0]` から、16 個の要素を最小二乗で解く。`intensities` を `(N, H, W)` にすると画素ごとに解く。設計が 16 要素を全部見られない(階数 < 16)ときは、もっともらしい擬似逆の答えを返さずに `ValueError` で断る。
Solve the 16 entries of M by least squares from intensities `I_i = (A_i M G_i)[0, 0]` measured through N known generator (PSG) / analyser (PSA) pairs. `(N, H, W)` intensities solve per pixel. A design that cannot see all 16 entries (rank < 16) is refused with `ValueError` instead of a plausible pseudo-inverse answer.

## 1/4 波長板を回す偏光計で未知の試料を測る / Measure an unknown sample with a rotating-retarder polarimeter

やりたいこと: 位相子(30°、位相差 70°)と偏光板(10°)を重ねた試料を、偏光板 6 角 × (λ/4 板あり/なし) の 12 状態ずつ、計 144 通りで「測り」、元の行列が戻ることを確かめる。
Task: "Measure" a sample (retarder at 30° with 70° retardance, then a polariser at 10°) with 12 generator and 12 analyser states (6 polariser angles, with and without a λ/4 plate) — 144 intensities — and check the matrix comes back.

```python
import numpy as np
import optics as O

ME = O.mueller_element
m_true = ME("polarizer", 10.0) @ ME("retarder", 30.0, 70.0)          # 試料 / the sample
gens, anas = [], []
for a in (0.0, 30.0, 60.0, 90.0, 120.0, 150.0):
    gens += [ME("polarizer", a), ME("quarter_wave", a + 20.0) @ ME("polarizer", a)]
    anas += [ME("polarizer", a), ME("polarizer", a) @ ME("quarter_wave", a + 20.0)]
psg = np.array([g for g in gens for _ in anas])
psa = np.array([a for _ in gens for a in anas])
# 測定の代わり: 自然光を PSG → 試料 → PSA に通した強度 / stand-in for the measurement
inten = np.array([O.mueller_apply(a @ m_true @ g, [1.0, 0.0, 0.0, 0.0])[0] for g, a in zip(psg, psa)])
m = O.mueller_from_intensities(inten, psg, psa)
print(len(inten), "measurements, max error", np.abs(m - m_true).max())
# 真値: 測る前に組んだ試料の行列(mueller_element の積)/ Ground truth: the matrix the sample was built from
assert len(inten) == 144
assert np.abs(m - m_true).max() < 1e-10
```

## 偏光板だけの設計は S3 が見えないので断る / A polarisers-only design cannot see S3 and is refused

やりたいこと: λ/4 板を使わず偏光板だけで測ると円偏光の行と列(S3)が決まらない(階数 9)。答えを作らずに断ることを確かめる。
Task: Without a λ/4 plate the circular row and column (S3) are unobservable (rank 9); check that the op refuses instead of inventing them.

```python
import numpy as np
import optics as O

ME = O.mueller_element
m_true = ME("quarter_wave", 30.0)
pols = [ME("polarizer", a) for a in (0.0, 30.0, 60.0, 90.0, 120.0, 150.0)]
psg = np.array([g for g in pols for _ in pols])
psa = np.array([a for _ in pols for a in pols])
inten = np.array([O.mueller_apply(a @ m_true @ g, [1.0, 0.0, 0.0, 0.0])[0] for g, a in zip(psg, psa)])
try:
    O.mueller_from_intensities(inten, psg, psa)
    msg = ""
except ValueError as e:
    msg = str(e)
print(msg)
# 真値: 直線偏光だけの発生器・解析器の観測行列の階数は 3×3 = 9 / Ground truth: linear-only states span a 3×3 = 9 rank
assert len(inten) == 36 and "rank 9" in msg
```

## 関連 / Related

- [mueller_element](mueller_element.md)
- [mueller_apply](mueller_apply.md)
