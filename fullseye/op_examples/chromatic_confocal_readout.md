# chromatic_confocal_readout — ピークの波長を高さ(と膜の厚さ)に読む / Map peak wavelengths to heights (and layer thickness)

op: `chromconf.chromatic_confocal_readout` · 例 2 本 / 2 examples

`chromatic_confocal_peaks` のピークの表と `chromatic_confocal_probe` の較正表を受け、`heights_um` を返す。透明な板の表と裏の 2 つのピークがあり、`layer_material` を渡すと屈折率と NA の補正を入れた `thickness_um` も返す。順のモデルは `chromatic_confocal_spectrum`。
Takes the peak table of `chromatic_confocal_peaks` and the `chromatic_confocal_probe` calibration and returns `heights_um`. With two peaks (front and back of a transparent plate) and `layer_material` it also returns `thickness_um` with the index and NA correction. The forward model is `chromatic_confocal_spectrum`.

## 鏡の高さを合成して読み戻す / Synthesise a mirror height and read it back

やりたいこと: 高さ 80・500・1000 µm に置いた鏡の戻りのスペクトルを合成し(雑音なし)、ピーク → 高さで 0.1 µm 以内に戻ることを確かめる。
Task: Synthesise the noiseless return spectrum of a mirror at 80, 500 and 1000 um, then peaks → height comes back within 0.1 um.

```python
import chromconf

probe = chromconf.chromatic_confocal_probe()
for z_true in (80.0, 500.0, 1000.0):
    spectrum = chromconf.chromatic_confocal_spectrum(probe, surface_um=z_true)
    peaks = chromconf.chromatic_confocal_peaks(spectrum, max_peaks=1)
    h = chromconf.chromatic_confocal_readout(peaks, probe)["heights_um"][0]
    print(z_true, round(h, 3), round(peaks[0]["wavelength_nm"], 2))
    assert abs(h - z_true) < 0.1                       # 真値 = 合成に入れた高さ / the synthesised height
```

## ガラス板の厚さ(屈折率と NA の補正) / Thickness of a glass plate (index and NA correction)

やりたいこと: 空気の中の厚さ 500 µm のクラウンガラスの板(表が 300 µm の所)の 2 つのピークから厚さを読む。補正を入れた `thickness_um` は 500 µm に 0.3 µm 以内、位相屈折率で補正する。別に、屈折率 1.5、NA 0.3 の板の近軸光線と縁光線の深さを Snell の式で求め、その中点の深さを使う 2 ピークで補正式を検算する。
Task: Read the thickness of a 500 um crown-glass plate in air (front face at 300 um) from its two peaks: the corrected `thickness_um` is within 0.3 um of 500, the correction uses the phase index. Separately use Snell's law for a plate of index 1.5 at NA 0.3 and provide two peaks spaced by the mean of the paraxial and marginal depths.

```python
import math
import numpy as np
import chromconf

probe = chromconf.chromatic_confocal_probe()
glass = chromconf.GLASS_CROWN
spectrum = chromconf.chromatic_confocal_spectrum(probe, 300.0, stack=((glass, 500.0),), substrate=1.0)
peaks = chromconf.chromatic_confocal_peaks(spectrum)
assert len(peaks) == 2
r = chromconf.chromatic_confocal_readout(peaks, probe, glass)
assert abs(r["thickness_um"] - 500.0) < 0.3

# z = 4(λ − 450) の既知較正 / Prescribed linear calibration z = 4(λ − 450).
wl_nm = np.linspace(450.0, 700.0, 26)
z_um = 4 * (wl_nm - 450.0)
na, n, thickness = 0.3, 1.5, 500.0
reference_probe = {"wavelength_nm": wl_nm, "calibration_um": z_um, "paraxial_um": z_um,
                   "lsa_um": np.zeros_like(wl_nm), "na": np.full_like(wl_nm, na)}
alpha, beta = math.asin(na), math.asin(na / n)
apparent = 0.5 * thickness * (1 / n + math.tan(beta) / math.tan(alpha))
peaks_nm = [525.0, 525.0 + apparent / 4]
read = chromconf.chromatic_confocal_readout(peaks_nm, reference_probe, n)
assert len(read["heights_um"]) == 2
assert np.allclose(read["heights_um"], [300.0, 300.0 + apparent], rtol=0, atol=1e-9)
assert abs(read["thickness_paraxial_um"] - n * apparent) < 1e-9
assert abs(read["thickness_um"] - thickness) < 1e-9
print(round(read["thickness_um"], 3), round(read["thickness_paraxial_um"], 3))
```

## 関連 / Related

- [chromatic_confocal_probe](chromatic_confocal_probe.md)
- [confocal_axial_response](confocal_axial_response.md)
- [thin_film_reflectance](thin_film_reflectance.md)
