"""The picture: calculation / photo measurement / difference; upper row with the right support, lower row with half of the left end held."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt                            # noqa: E402
import numpy as np                                         # noqa: E402
from cs_common import OUT                                  # noqa: E402
from photo_compare import EDGE, PX, A, R, H, W, hooke, mises   # noqa: E402

plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
plt.rcParams["font.size"] = 13
fig, ax = plt.subplots(2, 3, figsize=(16.5, 9.6), constrained_layout=True)
inner = np.zeros((H, W), bool)
inner[EDGE:-EDGE, EDGE:-EDGE] = True
ext = (-W / 2 / PX, W / 2 / PX, -H / 2 / PX, H / 2 / PX)
for row, (name, title) in enumerate((("right", "固定の条件が正しい計算"), ("held50", "わざと間違えた計算(左の端を半分だけ固定)"))):
    d = np.load(OUT / ("maps_%s.npz" % name))
    sm, sl, ok = mises(hooke(d["em"].astype(float))), mises(hooke(d["el"].astype(float))), d["ok"]
    show = (np.where(R >= A, d["vm"], np.nan), np.where(ok, sm, np.nan), np.where(ok, sm - sl, np.nan))
    names = ("CAD の形からの計算 [MPa]\n" + title, "写真 2 枚からの測定 [MPa]", "違い(測定 - 計算)[MPa]\n計算も同じ写真の測定に通してから引く")
    for k in range(3):
        a = ax[row, k]
        h = a.imshow(show[k], origin="lower", extent=ext, **(dict(cmap="viridis", vmin=0, vmax=300) if k < 2 else dict(cmap="RdBu_r", vmin=-50, vmax=50)))
        a.set_title(names[k], fontsize=13)
        a.set_facecolor("0.85")
        a.set_xlabel("mm")
        if k == 2:
            q = (sm - sl)[ok]
            a.text(0.02, 0.03, "ばらつき %.0f MPa(二乗平均)" % np.sqrt((q ** 2).mean()), transform=a.transAxes, fontsize=12, bbox=dict(fc="white", ec="none", alpha=0.85))
        fig.colorbar(h, ax=a, shrink=0.8)
fig.suptitle("穴のあるアルミの板(幅 40 mm、穴 10 mm)を左右に 100 MPa で引く。灰色 = 測らない所(穴と、縁から 1.6 mm・画面の端 2 mm)。写真は合成", fontsize=14)
fig.savefig(OUT.parent / "STEP1.png", dpi=95)
