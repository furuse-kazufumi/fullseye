# 断面から肉厚と展開長を測る / Measure wall thickness and developed length

## 日本語

閉じた断面には [section_wall_thickness](ops/solidconv/section/section_wall_thickness.md) を使います。
材料内に円を描き、中心から二つの接点への開きが `opposite_deg` 以上なら、その円の直径を候補にします。
T 字の内側にある二つの凹角で接する円も、同じ開きの条件で判定します。直角の角や T 字の継ぎ目では、
最大径が平行な壁の間隔より大きくなることがあります。

[bent_sheet](ops/solidconv/section/bent_sheet.md) は、脚に接する円弧が実測できる曲げ板に使います。
鋭い角には曲げ代を決める円弧がないため展開しません。L・U・Z 形の鋭角板では、直線部を直接測って図面や
CAD の展開形状を使います。角の二点しかない端面は展開長の誤差が大きくなりやすいため、両端面とも角の間を
測ってください。曲げ部で板厚が変わる場合は、曲げ部で測った厚さと成形モデルを使います。

## English

Use [section_wall_thickness](ops/solidconv/section/section_wall_thickness.md) on a closed section.
Draw a disk inside the material and draw rays from its centre to its contacts. Its diameter qualifies
if any pair of rays opens by at least `opposite_deg`. The same rule applies to a disk touching two
inside corners of a T. At an elbow or a T junction, the largest qualifying disk can be wider than
the gap between parallel walls.

Use [bent_sheet](ops/solidconv/section/bent_sheet.md) when the samples resolve round arcs tangent
to the legs. Sharp corners have no measured arc for the bend allowance, so the operator declines to
unfold sharp L, U and Z plates. Measure the straight legs directly and use the drawing or CAD flat
pattern. Sample across both end faces between their corners for a tighter developed-length interval.
If the wall thins at a bend, use the thickness measured there and a forming model.
