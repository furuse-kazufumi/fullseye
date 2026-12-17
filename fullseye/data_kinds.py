"""データ種の正本と別名を引く。Canonical kind names and spelling aliases."""

from dataclasses import dataclass, replace
from types import MappingProxyType


@dataclass(frozen=True)
class DataKind:
    """規約の行。One row of the kind vocabulary."""

    name: str
    description: str
    aliases: tuple[str, ...] = ()
    deprecated_aliases: tuple[str, ...] = ()
    clip_between_stages: bool = True
    clip_between_stages_2_0: bool = False
    provisional: bool = False
    subtype_of: str | None = None


_ROWS = (
    DataKind("any", "任意の種を受ける宣言 / Unrestricted kind declaration"),
    DataKind("poly", "入力種を保つ宣言 / Input-kind preserving declaration"),
    DataKind("dynamic", "出力種を実行時に決める宣言 / Runtime output kind"),
    DataKind("number", "整数または実数のスカラー / Real or integer scalar",
             deprecated_aliases=("feature", "measurement", "scalar", "angle", "features")),
    DataKind("cnumber", "複素スカラー / Complex scalar", deprecated_aliases=("cscalar",)),
    DataKind("indices", "順序番号の int64 配列 / One-dimensional int64 indices"),
    DataKind("countrate", "区間ごとの率 [Hz] / Per-bin rate in Hz"),
    DataKind("colorimage", "符号化を指定しない 3 チャネル [0,1] / Unspecified encoding, three channels in [0,1]",
             deprecated_aliases=("color", "rgb")),
    DataKind("rgbimage", "線形光 RGB / Linear-light RGB"),
    DataKind("srgbimage", "sRGB の画像 / sRGB image"),
    DataKind("xyz", "CIE XYZ の画像 / CIE XYZ image"),
    DataKind("depthcode", "CARLA の uint8 深度符号 / CARLA packed uint8 depth", provisional=True),
    DataKind("colorvolume", "色画像の体積 / Volume of color images", deprecated_aliases=("rgbvolume",)),
    DataKind("volume", "濃淡体積 [0,1] / Gray volume in [0,1]", deprecated_aliases=("voxel",)),
    DataKind("fvolume", "実数の体積 / Unbounded real volume"),
    DataKind("sdf", "内側が負の 3-D 距離場 / Interior-negative signed distance field", subtype_of="fvolume"),
    DataKind("labelimage", "背景 0 の int32 ラベル画像 / Int32 label image with background zero",
             deprecated_aliases=("labels2d", "labels"), subtype_of="i32image"),
    DataKind("labelvolume", "背景 0 の int32 ラベル体積 / Int32 label volume with background zero",
             deprecated_aliases=("labels",)),
    DataKind("labels1d", "未割当が -1 の ID 列 / Element IDs with -1 for unassigned",
             deprecated_aliases=("labels",)),
    DataKind("volregion", "3-D の実数ラン領域 / Three-dimensional real-run region",
             deprecated_aliases=("rle_region",)),
    DataKind("volregion_set", "体積領域の組 / Collection of volume regions"),
    DataKind("depth", "単位付きの距離・高さ画像 / Distance or height map with units in metadata"),
    DataKind("normals", "単位法線 / Unit normals"),
    DataKind("points", "空間の点座標 / Three-dimensional point coordinates",
             deprecated_aliases=("pointcloud",), clip_between_stages=False),
    DataKind("image_set", "同形の濃淡画像の順序列 / Ordered same-shape gray images",
             deprecated_aliases=("video", "seq<image>", "images")),
    DataKind("colorimage_set", "同形の色画像の順序列 / Ordered same-shape color images",
             deprecated_aliases=("rgbvideo",)),
    DataKind("beatcube", "受信器・chirp・標本軸の複素信号 / Complex receiver–chirp–sample cube"),
    DataKind("seq", "数の並び / Numeric sequence"),
    DataKind("sequence", "数の並びの宣言 / Numeric sequence declaration"),
    DataKind("image", "濃淡画像 [0,1] / Gray image in [0,1]",
             deprecated_aliases=("image2d",), clip_between_stages_2_0=True),
    DataKind("fimage", "実数画素の画像 / Unbounded real image", aliases=("real",)),
    DataKind("cimage", "複素画素の画像 / Complex image", aliases=("complex",), clip_between_stages=False),
    DataKind("u8image", "符号なし 8 bit 画像 / Unsigned 8-bit image", aliases=("byte",)),
    DataKind("i8image", "符号あり 8 bit 画像 / Signed 8-bit image", aliases=("int1",)),
    DataKind("i16image", "符号あり 16 bit 画像 / Signed 16-bit image", aliases=("int2",)),
    DataKind("u16image", "符号なし 16 bit 画像 / Unsigned 16-bit image", aliases=("uint2",)),
    DataKind("i32image", "符号あり 32 bit 画像 / Signed 32-bit image", aliases=("int4",)),
    DataKind("dirimage", "量子化した方向の画像 / Quantized directions", aliases=("direction",)),
    DataKind("cyclicimage", "周期量の画像 / Cyclic pixel values", aliases=("cyclic",)),
    DataKind("rgbu8image", "符号なし 8 bit の RGB 画像 / Unsigned 8-bit RGB image"),
    DataKind("region", "二次元の領域 / Two-dimensional region", deprecated_aliases=("mask",)),
    DataKind("region_set", "二次元領域の組 / Collection of planar regions"),
    DataKind("objs", "図像オブジェクトの列 / Iconic object tuple"),
    DataKind("signal", "一次元信号 / One-dimensional signal", clip_between_stages=False),
    DataKind("matrix", "数値行列 / Numeric matrix", clip_between_stages=False),
    DataKind("lightfield", "光線場 / Light field", clip_between_stages=False),
    DataKind("counts", "光子数の列 / Photon counts", clip_between_stages=False),
    DataKind("histcube", "到達時間のヒストグラム画像 / Arrival-time histogram cube", clip_between_stages=False),
    DataKind("keypoints", "画像の特徴点座標 / Image keypoint coordinates", clip_between_stages=False),
    DataKind("qimage", "四元数画素の画像 / Quaternion image"),
    DataKind("contour", "サブピクセルの輪郭 / Subpixel contour"),
    DataKind("match", "照合の結果 / Matching result"),
    DataKind("lab", "CIELAB の画像 / CIELAB image"),
    # 宣言で使う既存の綴り。Other spellings used in shipped declarations.
    DataKind("attnmap", "注意マップ / Attention map"),
    DataKind("axes", "軸の記述 / Axis description"),
    DataKind("bspline_curve", "B スプライン曲線 / B-spline curve"),
    DataKind("bspline_surface", "B スプライン曲面 / B-spline surface"),
    DataKind("calresult", "校正結果 / Calibration result"),
    DataKind("conn_graph", "連結グラフ / Connectivity graph"),
    DataKind("coordgrid", "座標格子 / Coordinate grid"),
    DataKind("cpoints", "対応点 / Corresponding points"),
    DataKind("ctgeometry", "CT 撮影幾何 / CT acquisition geometry"),
    DataKind("curvature", "曲率 / Curvature"),
    DataKind("deformation", "変形場 / Deformation field"),
    DataKind("descriptor", "特徴記述子 / Feature descriptor"),
    DataKind("design", "実験計画 / Experimental design"),
    DataKind("efdmodel", "楕円フーリエ記述子のモデル / Elliptic Fourier descriptor model"),
    DataKind("entries", "項目の列 / Entry collection"),
    DataKind("file", "ファイルの参照 / File reference"),
    DataKind("fingerprint", "特徴の指紋 / Fingerprint"),
    DataKind("flow_dense", "密な流れ / Dense flow"),
    DataKind("flow_scattered", "散在点の流れ / Scattered flow samples"),
    DataKind("flow2d", "画像上の変位場 / Planar displacement field"),
    DataKind("frame", "フレームデータ / Frame data"),
    DataKind("gaussians", "ガウススプラット / Gaussian splats"),
    DataKind("gradient", "勾配 / Gradient"),
    DataKind("graph", "グラフ / Graph"),
    DataKind("hessian", "ヘッセ行列の値 / Hessian values"),
    DataKind("jones", "ジョーンズ偏光状態 / Jones polarization state"),
    DataKind("lut", "参照表 / Lookup table"),
    DataKind("measurehandle", "計測のハンドル / Measurement handle"),
    DataKind("mesh", "頂点と面のメッシュ / Vertex-face mesh"),
    DataKind("metrics", "計測値の組 / Metric collection"),
    DataKind("metrologymodel", "幾何計測モデル / Metrology model"),
    DataKind("normalmap", "面の法線の画像 / Surface normal map"),
    DataKind("pairs", "対応値の組 / Paired values"),
    DataKind("phash", "知覚ハッシュ / Perceptual hash"),
    DataKind("pointmap", "画素ごとの空間座標 / Per-pixel spatial coordinates"),
    DataKind("polsweep", "偏光の掃引値 / Polarization sweep"),
    DataKind("poly_surface", "多項式曲面 / Polynomial surface"),
    DataKind("pose", "姿勢 / Pose"),
    DataKind("position", "位置 / Position"),
    DataKind("positions", "位置の列 / Positions"),
    DataKind("primitive", "幾何プリミティブ / Geometric primitive"),
    DataKind("projstack", "投影画像の束 / Projection stack"),
    DataKind("rgba", "アルファ付き色画像 / Color image with alpha"),
    DataKind("rgba_premul", "乗算済みアルファの色画像 / Premultiplied-alpha color image"),
    DataKind("roots", "方程式の根 / Equation roots"),
    DataKind("rot_scale", "回転と尺度 / Rotation and scale"),
    DataKind("score", "評価値 / Score"),
    DataKind("shapemodel", "形状モデル / Shape model"),
    DataKind("shapeset", "形状の集合 / Shape collection"),
    DataKind("shift", "移動量 / Displacement"),
    DataKind("simmodel", "シミュレーションモデル / Simulation model"),
    DataKind("sinogram", "サイノグラム / Sinogram"),
    DataKind("sinostack", "サイノグラムの束 / Sinogram stack"),
    DataKind("sprites", "スプライトの集合 / Sprite collection"),
    DataKind("stokes", "ストークス偏光状態 / Stokes polarization state"),
    DataKind("sweep", "掃引系列 / Sweep series"),
    DataKind("synapse_table", "シナプス表 / Synapse table"),
    DataKind("table", "表形式のデータ / Tabular data"),
    DataKind("text", "文字列 / Text"),
    DataKind("tokens", "トークン列 / Token sequence"),
    DataKind("transport_plan", "輸送計画 / Transport plan"),
    DataKind("vector", "ベクトル / Vector"),
    DataKind("volseq", "体積の列 / Volume sequence"),
    DataKind("zscan", "深さ方向の走査 / Axial scan"),
)

DATA_KINDS = MappingProxyType({row.name: row for row in _ROWS})
ALIASES = MappingProxyType({name: row.name for row in _ROWS for name in row.aliases})
DEPRECATED_ALIASES = MappingProxyType({
    name: tuple(row.name for row in _ROWS if name in row.deprecated_aliases)
    for name in sorted({alias for row in _ROWS for alias in row.deprecated_aliases})
})
_LABELS_BY_NDIM = {1: "labels1d", 2: "labelimage", 3: "labelvolume"}


def resolve_kind(name: str, *, ndim: int | None = None) -> DataKind:
    """正本・別名を引く。Resolve a canonical name or spelling alias.

    旧 labels には実際の次元を要求する。Legacy labels requires the actual dimensionality.
    1.x の clip は渡された綴り、2.0 の clip は正本名に従う。
    Legacy clipping follows the spelling supplied; 2.0 clipping follows the canonical name.
    """
    if name in DATA_KINDS:
        return DATA_KINDS[name]
    if name == "labels":
        if type(ndim) is not int or ndim not in _LABELS_BY_NDIM:
            raise ValueError("legacy 'labels' requires ndim 1, 2, or 3")
        return DATA_KINDS[_LABELS_BY_NDIM[ndim]]
    alias = ALIASES.get(name)
    if alias is None and name in DEPRECATED_ALIASES:
        alias = DEPRECATED_ALIASES[name][0]
    if alias is not None:
        row = DATA_KINDS[alias]
        if not row.clip_between_stages:
            return replace(row, clip_between_stages=True)
        return row
    raise ValueError(f"unknown data kind: {name!r}")


def input_kind_names(name: str, *, ndim: int | None = None) -> tuple[str, ...]:
    """入力宣言の候補を返す。Return the canonical kinds for an input spelling."""
    if name == "voxel":
        return ("volume", "fvolume")
    return (resolve_kind(name, ndim=ndim).name,)
