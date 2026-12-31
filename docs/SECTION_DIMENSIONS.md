# 断面から肉厚と展開長を測る / Measure wall thickness and developed length

## 日本語

閉じた断面には [section_wall_thickness](ops/solidconv/section/section_wall_thickness.md) を使います。
材料内に円を描き、中心から接点へ線を引きます。接点が三つ以上でも、どれか二つの開きが `opposite_deg`（既定は 120 度）以上なら、
その円の直径を候補にします。
T 字の内側にある二つの凹角で接する円も、同じ開きの条件で判定します。直角に曲がる角や T 字の継ぎ目では、
最大径が平行な壁の間隔より大きくなることがあります。
角の立った形にごく小さな雑音（0.002 mm 以下）があると、最小の厚さの幅が 0 まで広がる事があります。
最大の厚さはほぼ変わりません。

[bent_sheet](ops/solidconv/section/bent_sheet.md) は、脚に接する円弧が実測できる曲げ板に使います。
鋭い角には曲げ代を決める円弧がないため展開しません。L・U・Z 形の鋭角板では、直線部を直接測って図面や
CAD の展開形状を使います。角の二点しかない端面は展開長の誤差が大きくなりやすいため、両端面とも角の間を
測ってください。曲げ部で板が薄くなる場合は、曲げ部で測った厚さと成形モデルを使います。
雑音が 0.01 mm 以上では、展開長を断る割合が増えます。

## English

Use [section_wall_thickness](ops/solidconv/section/section_wall_thickness.md) on a closed section.
Draw a disk inside the material and draw rays from its centre to its contacts. Its diameter qualifies
if any pair of rays opens by at least `opposite_deg` (120 degrees by default). The same rule applies to a disk touching two
inside corners of a T. At a right-angled corner or a T junction, the largest qualifying disk can be wider than
the gap between parallel walls.
On a shape with sharp corners, very small noise (0.002 mm or less) can widen the interval of the
smallest thickness down to 0. The largest thickness hardly changes.

Use [bent_sheet](ops/solidconv/section/bent_sheet.md) when the samples resolve round arcs tangent
to the legs. Sharp corners have no measured arc for the bend allowance, so the operator declines to
unfold sharp L, U and Z plates. Measure the straight legs directly and use the drawing or CAD flat
pattern. Sample across both end faces between their corners for a tighter developed-length interval.
If the wall thins at a bend, use the thickness measured there and a forming model.
With noise of 0.01 mm or more, the developed length is declined more often.
