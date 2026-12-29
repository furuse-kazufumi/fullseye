# シール面を横切る傷 / Scratch across a sealing face

![シール面の標本、すき間の計算、解析解 / Sampled face, computed gap and exact profile](01_scratch.png)

Run `examples/poc_rough_contact_scratch.py --figure-dir <output>` with the checkout on `PYTHONPATH`. The example compares a sealing face and a flat counterface at first touch. Its triangular cut has a closed-form depth profile, which also gives the unloaded gap.

| Gate | Measurement | Where to check |
|---|---|---|
| Subject, input, output and truth | The sealing land spans 0.32 × 0.12 mm. The three columns show sampled depth, computed gap and the analytic profile. | Full plate |
| Failing side | The 4 µm cut falls between 10 µm samples. The computed status is **not resolved**. At 0.625 µm pitch the computed throat is 0.04 µm, equal to the analytic depth. | Middle and bottom rows |
| Shape and physics | The 40 µm and 4 µm cuts use the same triangular depth law. The minimum signed gap and applied force are zero in each case. | Run output and profile assertions |
| Numbers and scale | The captions and shared cividis range of 0–0.04 µm use the same run. | Figure and [figure manifest](figures.json) |
| Resolution and samples | One 1920 × 1080 plate. The coarse sampling is 12 × 32 and the finer sampling is 192 × 512. Display scaling uses bilinear interpolation. | Figure and run output |
| Text and styling | Japanese and English captions use at least 24 px type. There are at least 7 px between each caption and its data panel. The plate uses `examplefig.save`. | Figure and render assertion |
| Determinism | Two renders had SHA-256 `9d20a902d5373c790a6e070cf96c1f1f95aa5ac1481ac470f9f080d9d95ab8f3`. | PNG |
