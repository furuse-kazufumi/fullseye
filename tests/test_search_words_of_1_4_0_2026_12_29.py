"""1.4.0 の機能が普通の言葉で見つかる。 / The features of 1.4.0 are found with everyday words."""
import pytest

import fullseye
from fullseye import taskwords

ASKED = {
    "edges_color_sub_pix_dizenzo": ["色は違うが明るさが同じ境目を正確になぞる",
                                   "赤と緑の塗り分けの境界をサブピクセルで測る",
                                   "trace the edge between two equally bright colors"],
    "edges_sub_pix_step": ["ノイズの多い画像でエッジの位置を測り、標準誤差も知りたい",
                          "段差の位置を不確かさつきで求める",
                          "fit positions of noisy grayscale edges with uncertainty"],
    "measure_curved_width": ["曲がった接着剤の幅を測る",
                            "くねったケーブルの太さを場所ごとに調べたい",
                            "measure width along a curved bead centreline"],
    "apply_metrology_model_select": ["測定線の上で最初の縁だけを選んで測る",
                                    "計測モデルでマスクした所の点を無視する",
                                    "pick the first edge on metrology probes with a mask",
                                    "円の計測で反射の縁を避けて測りたい", "測る円の一部だけを使って半径を求める", "明から暗に変わる縁だけで円を測りたい",
                                    "計測で捨てた点の理由も知りたい、測定点ごとに", "measure a circle but ignore part of its edge",
                                    "fit a circle using only dark to light edges", "report which measured points were rejected"],
    "love_kernel": ["弾性の面を1点を押した時にどれだけ沈むか",
                   "弾性接触の影響係数を計算する",
                   "elastic compliance kernel for a loaded surface cell",
                   "表面を押した時のへこみを計算したい", "四角い範囲に圧力をかけた時の表面の変位", "半空間の弾性変形", "影響係数",
                   "elastic half-space displacement", "how deep does a surface dent under load", "Love's integral"],
    "rough_contact": ["粗い面どうしを押し付けた時の接触面積と圧力",
                     "ざらざらした面が触れた時のすき間を計算する",
                     "contact pressure and gap between two rough surfaces"],
    "find_deformable_shape_model": ["少し曲がった部品を輪郭で探す",
                                   "たわんだ製品の位置を見つけたい",
                                   "locate a slightly bent part by its outline"],
    "rectify_deformable_shape_match": ["曲がった部品の絵をまっすぐに戻して良品と比べる",
                                      "たわんだ部品を元の形に直して検査する",
                                      "straighten a bent matched part for inspection"],
    "roundness_profile": ["穴の真円度を測る",
                         "軸がどれくらい丸いか、山の数も調べたい",
                         "measure roundness and number of lobes on a circle outline"],
    "gravity_torque": ["ロボットの腕を支えるのに関節にかかる重力のトルク",
                      "重い荷物を持った時の各関節の負荷",
                      "joint torque due to gravity on a heavy robot arm"],
    "potential_energy": ["ロボットの姿勢の位置エネルギーを求める",
                        "腕の重力によるエネルギーを計算したい",
                        "gravitational energy of a robot arm posture"],
    "effort_cost": ["ロボットの姿勢を関節の力と動く量で採点する",
                   "2つの姿勢の負担を比べて順位を付ける",
                   "rank robot postures by joint torque and travel cost"],
    "least_effort_pose": ["モータの負担が一番少ないロボットの姿勢を選ぶ",
                         "同じ位置に届く一番楽な腕の姿勢",
                         "choose a robot pose requiring least effort from gravity"],
    "explain_result": ["なぜ測れなかったのか理由を知りたい",
                      "結果が決まらない原因と直し方",
                      "why is an inspection result undecided"],
}
PAIRS = [(name, q) for name, asked in ASKED.items() for q in asked]


@pytest.mark.parametrize("name, q", PAIRS)
def test_the_request_reaches_the_feature(name, q):
    names = [op["name"] for op in fullseye.search_ops(q, k=12, lang="ja" if q[0] > "z" else "en")["ops"]]
    assert name in names, names


@pytest.mark.parametrize("name, q", PAIRS)
def test_the_words_name_the_feature_first(name, q):
    assert taskwords.ops_for(q)[0] == name


@pytest.mark.parametrize("q", ["画像をぼかす", "detect edges", "エッジを検出する", "丸い物を探す", "measure the width of a line", "線の幅を測る",
                               "count touching coins", "色で領域を分ける", "robot camera calibration", "傷を見つける", "円を当てはめる",
                               "unwrap the label of a can", "展開したラベルを見る", "find circles", "remove noise", "表面のへこみの傷を検査する", "球を押し付けた時の変形",
                               "find dents on a car body", "fit a circle to points with outliers", "穴の直径だけを測る", "円の数だけを数える", "半径を測る",
                               "bend a plate under load", "表面の凹凸を測る", "deform a mesh"])
def test_other_requests_do_not_name_a_feature_of_1_4_0(q):
    assert not set(ASKED) & set(taskwords.ops_for(q))
