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

やりたいこと: 空気の中の厚さ 500 µm のクラウンガラスの板(表が 300 µm の所)の 2 つのピークから厚さを読む。補正を入れた `thickness_um` は 500 µm に 0.3 µm 以内、近軸だけの値はそれより大きく外れる。
Task: Read the thickness of a 500 um crown-glass plate in air (front face at 300 um) from its two peaks: the corrected `thickness_um` is within 0.3 um of 500, the paraxial-only value is further off.

```python
import chromconf

probe = chromconf.chromatic_confocal_probe()
glass = chromconf.GLASS_CROWN
spectrum = chromconf.chromatic_confocal_spectrum(probe, 300.0, stack=((glass, 500.0),), substrate=1.0)
r = chromconf.chromatic_confocal_readout(chromconf.chromatic_confocal_peaks(spectrum), probe, glass)
print(round(r["thickness_um"], 3), round(r["thickness_paraxial_um"], 3))
assert abs(r["thickness_um"] - 500.0) < 0.3
assert abs(r["thickness_paraxial_um"] - 500.0) > 3 * abs(r["thickness_um"] - 500.0)
```

## 関連 / Related

- [chromatic_confocal_probe](chromatic_confocal_probe.md)
- [confocal_axial_response](confocal_axial_response.md)
- [thin_film_reflectance](thin_film_reflectance.md)
