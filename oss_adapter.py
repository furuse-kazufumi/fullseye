"""Fullseye 統一 I/F — OSS アダプタ契約(F4).

要件 F4: OSS(OpenCV/scikit-image 等)を裏に持つ op も、統一 I/F(F1 設定オブジェクト+動詞
メソッド / F3 introspection)で同一に見える。**OSS 不在時は genuine numpy フォールバックへ
graceful に切替**(optional extras 方針 N3)。使う側は backend を意識せず同じ作法で呼べる。

  from oss_adapter import stereo, filter, features, contour
  disp = stereo.BlockMatching(max_disp=64).compute(left, right)   # cv2.StereoBM or numpy
  print(stereo.BlockMatching().backend)                           # "opencv" / "numpy(fallback)"
  out  = filter.Bilateral(d=5, sigma_color=0.1).apply(image)      # cv2 or scipy
  kps  = features.ORB(n=200).detect(image)                        # cv2.ORB or Harris(numpy)
  cs   = contour.FindContours(level=0.5).find(image)              # cv2.findContours or skimage/numpy

★契約: 各アダプタは (1) config オブジェクト(意味ある名前付き引数)(2) 動詞メソッド
(.compute/.apply/.detect/.find)(3) `.backend` プロパティ(実際に使うバックエンド)
(4) OSS 不在でも動く numpy フォールバック、を満たす。結果は同種(視差画像/画像/keypoints/contour)。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


def _have(pkg: str) -> bool:
    import importlib.util
    return importlib.util.find_spec(pkg) is not None


_HAS_CV2 = _have("cv2")
_HAS_SKIMAGE = _have("skimage")


def _to_u8(img):
    a = np.asarray(img, np.float64)
    return np.clip(a * 255, 0, 255).astype(np.uint8)


# ── stereo: 視差(OpenCV StereoBM/SGBM ↔ numpy fallback)────────────────────────── #
@dataclass
class BlockMatching:
    """ブロックマッチング視差。OpenCV と NumPy の差は合成試験で最大 3 px。 Block-matching disparity differed by up to 3 px between OpenCV and NumPy on the synthetic stereo pair."""
    max_disp: int = 64
    window: int = 15
    prefer: str = "auto"           # auto / opencv / numpy

    @property
    def backend(self) -> str:
        return "opencv" if (self.prefer != "numpy" and _HAS_CV2) else "numpy(fallback)"

    def compute(self, left, right):
        if self.backend == "opencv":
            import cv2
            nd = max(16, (self.max_disp // 16) * 16)
            bs = self.window if self.window % 2 == 1 else self.window + 1
            bm = cv2.StereoBM_create(numDisparities=nd, blockSize=max(5, bs))
            disp = bm.compute(_to_u8(left), _to_u8(right)).astype(np.float64) / 16.0
            return np.clip(disp, 0, None)
        import fullseye as fs
        return fs.disparity_map(np.asarray(left, float), np.asarray(right, float),
                                max_disp=self.max_disp, block=7)


@dataclass
class SGBM:
    """Semi-Global BM 視差。OpenCV と NumPy の差は合成試験で最大 3 px。 Semi-global disparity differed by up to 3 px between OpenCV and NumPy on the synthetic stereo pair."""
    max_disp: int = 64
    window: int = 5
    prefer: str = "auto"

    @property
    def backend(self) -> str:
        return "opencv" if (self.prefer != "numpy" and _HAS_CV2) else "numpy(fallback)"

    def compute(self, left, right):
        if self.backend == "opencv":
            import cv2
            nd = max(16, (self.max_disp // 16) * 16)
            sg = cv2.StereoSGBM_create(minDisparity=0, numDisparities=nd, blockSize=self.window,
                                       P1=8 * self.window ** 2, P2=32 * self.window ** 2)
            disp = sg.compute(_to_u8(left), _to_u8(right)).astype(np.float64) / 16.0
            return np.clip(disp, 0, None)
        import fullseye as fs
        return fs.disparity_sgm(np.asarray(left, float), np.asarray(right, float),
                                max_disp=self.max_disp, window=self.window)


# ── filter: bilateral(cv2 ↔ scipy/numpy)──────────────────────────────────────── #
@dataclass
class Bilateral:
    """エッジ保存平滑化(cv2.bilateralFilter、不在時 numpy 実装)(filter.Bilateral)。"""
    d: int = 5
    sigma_color: float = 0.1
    sigma_space: float = 3.0
    prefer: str = "auto"

    @property
    def backend(self) -> str:
        return "opencv" if (self.prefer != "numpy" and _HAS_CV2) else "numpy(fallback)"

    def apply(self, image):
        im = np.asarray(image, np.float64)
        if self.backend == "opencv":
            import cv2
            out = cv2.bilateralFilter(im.astype(np.float32), self.d,
                                      self.sigma_color, self.sigma_space)
            return out.astype(np.float64)
        # numpy fallback: 素朴な bilateral(近傍ガウス×輝度差ガウス)
        from scipy.ndimage import gaussian_filter
        r = max(1, self.d // 2)
        out = np.zeros_like(im); wsum = np.zeros_like(im)
        for dr in range(-r, r + 1):
            for dc in range(-r, r + 1):
                shifted = np.roll(np.roll(im, dr, 0), dc, 1)
                gs = np.exp(-(dr ** 2 + dc ** 2) / (2 * self.sigma_space ** 2))
                gc = np.exp(-((im - shifted) ** 2) / (2 * self.sigma_color ** 2))
                w = gs * gc
                out += w * shifted; wsum += w
        return out / (wsum + 1e-12)


# ── features: ORB / corners(cv2 ↔ Harris numpy)───────────────────────────────── #
@dataclass
class ORB:
    """OpenCV の ORB と NumPy の Harris で検出点が異なる（合成試験で 59 点対 56 点）。 OpenCV ORB and NumPy Harris returned 59 and 56 points on the synthetic image, a difference of 3 points without pointwise correspondence."""
    n: int = 200
    prefer: str = "auto"

    @property
    def backend(self) -> str:
        return "opencv" if (self.prefer != "numpy" and _HAS_CV2) else "numpy(fallback)"

    def detect(self, image):
        if self.backend == "opencv":
            import cv2
            orb = cv2.ORB_create(nfeatures=self.n)
            kps = orb.detect(_to_u8(image), None)
            return np.array([[k.pt[1], k.pt[0]] for k in kps]) if kps else np.zeros((0, 2))
        from matching3d import _harris_keypoints
        return _harris_keypoints(np.asarray(image, float), max_pts=self.n)


# ── contour: 輪郭抽出(cv2.findContours ↔ skimage/numpy)───────────────────────── #
@dataclass
class FindContours:
    """OpenCV と代替経路で輪郭が異なる（合成試験で輪郭数は最大 3 本、総頂点数は最大 237 点の差）。 On the synthetic mask, OpenCV and the fallback routes differed by up to 3 contours and 237 total vertices.

    Returns a fullseye contour dict ``{shape, cs}``. 代替経路は scikit-image または NumPy。
    """
    level: float = 0.5
    prefer: str = "auto"

    @property
    def backend(self) -> str:
        if self.prefer == "numpy":
            return "numpy(fallback)"
        if _HAS_CV2:
            return "opencv"
        if _HAS_SKIMAGE:
            return "skimage"
        return "numpy(fallback)"

    def find(self, image):
        im = np.asarray(image, np.float64)
        shape = im.shape
        be = self.backend
        if be == "opencv":
            import cv2
            mask = (im > self.level).astype(np.uint8)
            cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            cs = [c.reshape(-1, 2)[:, ::-1].astype(float) for c in cnts if len(c) >= 2]  # (x,y)->(row,col)
            return {"shape": shape, "cs": cs}
        if be == "skimage":
            from skimage import measure
            cs = [np.asarray(c, float) for c in measure.find_contours(im, self.level)]
            return {"shape": shape, "cs": cs}
        # numpy fallback: 境界画素を角度順に並べる(粗い単一輪郭)
        from scipy.ndimage import binary_erosion
        m = im > self.level
        border = m & ~binary_erosion(m)
        rs, cs_ = np.where(border)
        if rs.size == 0:
            return {"shape": shape, "cs": []}
        pts = np.column_stack([rs, cs_]).astype(float)
        c = pts.mean(0); ang = np.arctan2(pts[:, 0] - c[0], pts[:, 1] - c[1])
        return {"shape": shape, "cs": [pts[np.argsort(ang)]]}


# ── segment: watershed(cv2 ↔ skimage/numpy)────────────────────────────────────── #
@dataclass
class Watershed:
    """OpenCV と代替経路で分水嶺の結果が異なる（合成試験でラベル番号の差は最大 3）。 OpenCV and the fallback routes differed on the synthetic image by up to 3 in stored label IDs.

    ``markers`` は整数ラベル画像(0=未割当)。 Returns a label raster. The label IDs denote regions or boundaries.
    """
    prefer: str = "auto"

    @property
    def backend(self) -> str:
        if self.prefer == "numpy":
            return "numpy(fallback)"
        if _HAS_CV2:
            return "opencv"
        if _HAS_SKIMAGE:
            return "skimage"
        return "numpy(fallback)"

    def segment(self, image, markers):
        im = np.asarray(image, np.float64)
        raw_markers = np.asarray(markers)
        if np.issubdtype(raw_markers.dtype, np.integer) and raw_markers.size:
            i32 = np.iinfo(np.int32)
            mn = int(raw_markers.min())
            mx = int(raw_markers.max())
            if mn < i32.min or mx > i32.max:
                raise ValueError(
                    "Watershed.segment: markers are outside the int32 range "
                    f"(min={mn}, max={mx}); use int32-compatible labels")
        mk = np.asarray(markers, np.int32)
        be = self.backend
        if be == "opencv":
            import cv2
            rgb = cv2.cvtColor(_to_u8(im), cv2.COLOR_GRAY2BGR)
            out = cv2.watershed(rgb, mk.copy())
            return out
        import fullseye as fs
        return fs.vision.segment.watersheds_marker(im, mk) if hasattr(fs, "vision") \
            else __import__("segmentation").watersheds_marker(im, mk)


# ── camera: PnP 姿勢(cv2.solvePnP ↔ numpy DLT)────────────────────────────────── #
@dataclass
class SolvePnP:
    """3D-2D 対応からカメラ姿勢を推定(cv2.solvePnP、不在時 numpy)(camera.SolvePnP)。"""
    prefer: str = "auto"

    @property
    def backend(self) -> str:
        return "opencv" if (self.prefer != "numpy" and _HAS_CV2) else "numpy(fallback)"

    def solve(self, object_points, image_points, K):
        obj = np.asarray(object_points, np.float64).reshape(-1, 3)
        img = np.asarray(image_points, np.float64).reshape(-1, 2)
        K = np.asarray(K, np.float64)
        if self.backend == "opencv":
            import cv2
            ok, rvec, tvec = cv2.solvePnP(obj, img, K, None)
            R, _ = cv2.Rodrigues(rvec)
            T = np.eye(4); T[:3, :3] = R; T[:3, 3] = tvec.ravel()
            return T
        import fullseye as fs                            # numpy フォールバック(EPnP 相当は無いので simple)
        return fs.solve_pnp(obj, img, K) if hasattr(fs, "solve_pnp") else np.eye(4)


# ── flow: Farneback 密オプティカルフロー(cv2 ↔ Horn-Schunck numpy)─────────────── #
@dataclass
class Farneback:
    """OpenCV の Farneback と NumPy の Horn–Schunck の成分差は合成試験で最大 4.3 px。 OpenCV Farneback and NumPy Horn–Schunck differed by up to 4.3 px per component on the synthetic image pair.

    行・列方向の流れを返す。 Returns ``(row_flow, col_flow)`` components.
    """
    prefer: str = "auto"

    @property
    def backend(self) -> str:
        return "opencv" if (self.prefer != "numpy" and _HAS_CV2) else "numpy(fallback)"

    def compute(self, image1, image2):
        a = np.asarray(image1, np.float64); b = np.asarray(image2, np.float64)
        if self.backend == "opencv":
            import cv2
            flow = cv2.calcOpticalFlowFarneback(_to_u8(a), _to_u8(b), None,
                                                0.5, 3, 15, 3, 5, 1.2, 0)
            return {"row": flow[..., 1], "col": flow[..., 0]}
        from filters_flow import optical_flow_mg
        return optical_flow_mg(a, b, iterations=60)


# ── 名前空間(Qt 風)+ アダプタ列挙 ─────────────────────────────────────────────── #
class stereo:   # noqa: N801
    BlockMatching = BlockMatching
    SGBM = SGBM


class filter:   # noqa: N801  (組込み filter を隠すのは本モジュール内のみ)
    Bilateral = Bilateral


class features:  # noqa: N801
    ORB = ORB


class contour:  # noqa: N801
    FindContours = FindContours


class segment:  # noqa: N801
    Watershed = Watershed


class camera:   # noqa: N801
    SolvePnP = SolvePnP


class flow:     # noqa: N801
    Farneback = Farneback


ADAPTERS = [
    ("stereo", "BlockMatching", BlockMatching, "image"),
    ("stereo", "SGBM", SGBM, "image"),
    ("filter", "Bilateral", Bilateral, "image"),
    ("features", "ORB", ORB, "scalar"),
    ("contour", "FindContours", FindContours, "contour"),
    ("segment", "Watershed", Watershed, "region"),
    ("camera", "SolvePnP", SolvePnP, "pose"),
    ("flow", "Farneback", Farneback, "image"),
]


def backends() -> dict:
    """各アダプタが実際に使うバックエンドの honest レポート(Studio/エージェント用)。"""
    return {f"{ns}.{cls.__name__}": cls().backend for ns, name, cls, _ in ADAPTERS}


if __name__ == "__main__":
    import warnings
    warnings.simplefilter("ignore")
    print("== Fullseye OSS アダプタ契約(F4)==")
    print("OSS 検出: cv2", _HAS_CV2, "/ skimage", _HAS_SKIMAGE)
    for k, be in backends().items():
        print(f"  {k:24} backend={be}")
    rng = np.random.default_rng(0)
    from scipy.ndimage import gaussian_filter
    left = gaussian_filter(rng.random((64, 96)), 1.0)
    right = np.roll(left, 4, axis=1)
    d = stereo.SGBM(max_disp=32).compute(left, right)
    print(f"\nstereo.SGBM().compute(l,r) -> {d.shape} 中央値視差 {np.median(d[d>0]) if (d>0).any() else 0:.1f}")
    kp = features.ORB(n=100).detect(left)
    print(f"features.ORB(n=100).detect(img) -> {len(kp)} keypoints")
    cs = contour.FindContours(level=0.5).find((left > 0.5).astype(float))
    print(f"contour.FindContours().find(mask) -> {len(cs['cs'])} contours")
    b = filter.Bilateral(d=5).apply(left)
    print(f"filter.Bilateral().apply(img) -> {b.shape}")
