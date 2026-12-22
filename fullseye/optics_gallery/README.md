# 検算済みの光学の処方の見本集 / Verified optical prescriptions

出典つきの古典的な処方を、`raytrace.lens_system` にそのまま渡せる JSON と、用途・出典・公表値・検算の頁にした物。レイアウト図や光線図を作る時の手本と、道具が正しく描けているかの照合に使う。全部の処方について `tests/test_optics_gallery_2026_12_22.py` が、組めること、近軸の EFL(公表があれば BFL も)が公表値と測った許容差の内で合うこと、独立の y-nu 追跡と一致すること、`lens_section_drawing` の図を SVG から読み戻して面の数・全長・像面の位置が処方と合うことを確かめる。

Classic prescriptions with their sources, as JSON that `raytrace.lens_system` takes as is, each with a page on use, source, published values and the check. Use them as templates for layout and ray drawings and as references to check a drawing tool against. For every entry `tests/test_optics_gallery_2026_12_22.py` checks that it builds, that the paraxial EFL (and BFL where published) matches within a measured tolerance, that an independent y-nu trace agrees, and that the drawing read back from SVG has the prescription's surfaces, length and image position.

| 処方 / entry | 種類 / kind | 公表 EFL (mm) | 実測 EFL (mm) | F 値 | 公表値の種類 / published as | JSON |
|---|---|---|---|---|---|---|
| [平凸単レンズ N-BK7、f ≈ 100 mm、F/4(凸面を物体側)](planoconvex_nbk7_f100.md) | singlet_planoconvex | 100.000 | 100.000 | 4 | closed_form | [planoconvex_nbk7_f100.json](planoconvex_nbk7_f100.json) |
| [等凸単レンズ N-BK7、f ≈ 100 mm、F/4](biconvex_nbk7_f100.md) | singlet_biconvex | 100.483 | 100.483 | 4 | closed_form | [biconvex_nbk7_f100.json](biconvex_nbk7_f100.json) |
| [望遠鏡の対物の色消し 2 枚玉(Fraunhofer 型、空気間隔)EFL 48 in、f/8](achromat_telescope_48in_f8.md) | achromatic_doublet_fraunhofer | 1219.200 | 1219.473 | 8 | nominal | [achromat_telescope_48in_f8.json](achromat_telescope_48in_f8.json) |
| [Cooke トリプレット(Geiser の例)f = 50 mm、F/4、半画角 20°](cooke_triplet_geiser_f50_f4.md) | cooke_triplet | 50.000 | 50.001 | 4 | nominal | [cooke_triplet_geiser_f50_f4.json](cooke_triplet_geiser_f50_f4.json) |
| [Tessar 型 EFL 4 in、f/4.5、半画角 20.5°](tessar_4in_f4p5.md) | tessar | 101.600 | 101.544 | 4.5 | nominal | [tessar_4in_f4p5.json](tessar_4in_f4p5.json) |
| [像面補正レンズつき 3 枚玉 EFL 5 in、f/3.5、半画角 9.65°](triplet_field_corrector_5in_f3p5.md) | triplet_with_field_corrector | 127.000 | 127.058 | 3.5 | nominal | [triplet_field_corrector_5in_f3p5.json](triplet_field_corrector_5in_f3p5.json) |
| [ダブルガウス(US 2,784,643 の系統)f = 100.2 mm、f/1.7](double_gauss_us2784643_f100_f1p7.md) | double_gauss | 100.200 | 100.151 | 1.7 | numeric | [double_gauss_us2784643_f100_f1p7.json](double_gauss_us2784643_f100_f1p7.json) |
| [放物面鏡 f = 100 mm、f/2(軸上は無収差)](paraboloid_mirror_f100_f2.md) | paraboloid_mirror | 100.000 | 100.000 | 2 | closed_form | [paraboloid_mirror_f100_f2.json](paraboloid_mirror_f100_f2.json) |
| [Hubble 宇宙望遠鏡(Ritchey-Chretien 型カセグレン)EFL 57.6 m、f/24](hubble_ritchey_chretien_f24.md) | cassegrain_ritchey_chretien | 57600.000 | 57599.852 | 24 | numeric | [hubble_ritchey_chretien_f24.json](hubble_ritchey_chretien_f24.json) |

公表値の種類 / kind: `closed_form` = 教科書の式から計算した値(単レンズ・放物面鏡) / computed from a textbook formula; `nominal` = 表題に書かれた焦点距離(例 "4-in. focal length") / the focal length in the design's title; `numeric` = 桁つきで公表された数 / a number published with its digits.

## 書き方の約束 / Conventions

- 長さは mm。インチの出典は 25.4 倍した(頁に書く)。 Lengths in mm; inch sources are scaled by 25.4.
- `R` は曲率中心が +z 側なら正、平面は `"inf"`。最後の面の `t` は像面までの距離。鏡は `"mirror": true` で、鏡の後の `t` も正の値で書く(進む向きは追跡が反転する)。 `R` > 0 when the centre of curvature is at +z; flat = `"inf"`; the last `t` is the distance to the image; after a mirror `t` stays positive.
- 絞りの `ap`(半径)は公表の F 値か入射瞳径から決めた。他の面の有効径は書いていない(出典の有効径は写していない)。 The stop `ap` is set from the published F-number or pupil; other clear apertures are not given.
- 硝材は名前(Fullseye の硝材表にある物)か、メーカーの Sellmeier 定数(頁に出典)。鉛入りの旧硝材の短い名前(F2・SF2)は硝材表では鉛フリーの N- 品の別名なので、旧硝材は定数で書いた。 Glasses are names from Fullseye's table or the maker's Sellmeier constants; old lead glasses (F2, SF2) are written as constants because their short names alias the lead-free N- glasses in the table.
- `measured_2026_12_22` はこの日に `raytrace.paraxial_trace` で測った値。試験が毎回同じ値か確かめる。 `measured_2026_12_22` holds the values measured on that day; the test re-measures them.

## 載せなかった物 / Not included

- Petzval 型(M. J. Kidger, Fundamental Optical Design, SPIE Press, 2001, p. 191 の処方を硝材を置き換えて載せた COMSOL の模型の文書の数値): 公表 f = 100.0 mm に対して近軸の EFL 100.78 mm(550 nm)、0.8 % 外れる。置き換えた硝材のためと思われるが、数字を合わせにいかず外した。 Petzval lens (the numbers of a COMSOL model after Kidger, with substituted glasses): paraxial EFL 100.78 mm against the published 100.0 mm, off by 0.8 %, so it is left out rather than adjusted.
- 光学設計ソフトの同梱サンプルが元で、教科書・特許・公的な文献に出所をたどれない処方(f = 50 mm、F/5 の Cooke トリプレット。`examples/poc_optics_drawings.py` が使う物)。 Prescriptions that trace back only to a design program's sample files and not to a book, patent or public document.
- 望遠型・レトロフォーカス・両側テレセントリック・ビームエキスパンダ(ケプラー / ガリレオ)・Petzval: 公表の焦点距離(または倍率)を出典で確かめられる処方をまだ見つけていない。 Telephoto, retrofocus, bi-telecentric, Keplerian / Galilean beam expanders: no prescription whose published focal length (or magnification) could be confirmed at its source yet.
