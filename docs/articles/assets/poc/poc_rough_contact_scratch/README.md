# 平らな面を横切る傷 / Scratch across a flat face

![測った面の標本、すき間の計算、解析解 / Sampled face, computed gap and exact profile](01_scratch.png)

Run `examples/poc_rough_contact_scratch.py --figure-dir <output>` with the checkout on `PYTHONPATH`. The example compares a scratched flat face and a flat counterface at first touch. Its triangular cut has a closed-form depth profile, which also gives the unloaded gap.

| Gate | Measurement | Where to check |
|---|---|---|
| Subject, input, output and truth | The measured face spans 0.32 × 0.12 mm. The three columns show sampled depth, computed gap and the analytic profile. | Full plate |
| Failing side | The 4 µm cut falls between 10 µm samples. The computed gap is zero everywhere and **the cut is lost**. At 0.625 µm pitch the deepest gap is 0.04 µm, equal to the analytic depth. | Middle and bottom rows |
| Shape and physics | The 40 µm and 4 µm cuts use the same triangular depth law. The minimum signed gap and applied force are zero in each case. | Run output and profile assertions |
| Numbers and scale | The captions and shared cividis range of 0–0.04 µm use the same run. | Figure and [figure manifest](figures.json) |
| Resolution and samples | One 1920 × 1080 plate. The coarse sampling is 12 × 32 and the finer sampling is 192 × 512. Display scaling uses bilinear interpolation. | Figure and run output |
| Text and styling | Japanese and English captions use at least 24 px type. There are at least 7 px between each caption and its data panel. The plate uses `examplefig.save`. | Figure and render assertion |
| Determinism | Two renders had SHA-256 `3ed5544230b7e0be6b50bf18b06e2ff0de76d6ba90f0131221e3f3e3fe221d9c`. | PNG |
