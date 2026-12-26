# -*- coding: utf-8 -*-
"""strokefont — characters as lines for a pen, an engraver or a plotter, not as outlines.

:func:`text_strokes` lays out a text and returns its strokes: polylines that are drawn with the pen down. ASCII comes from
the single-line "Roman simplex" letters of the Hershey fonts, which are in this file. Any other character needs a font
file of the user (``font_path``): the glyph is drawn in black and thinned to its centre line. Thinning gives neither the
order nor the direction of strokes a person writes in, and corners and crossings are slightly displaced.

**Source and terms of the letters in this file.** The Hershey Fonts were originally created by Dr. A. V. Hershey while
working at the U. S. National Bureau of Standards. The format of the font data in this distribution was originally
created by James Hurt, Cognition, Inc., 900 Technology Park Drive, Billerica, MA 01821 (mit-eddie!ci-dandelion!hurt).
The data may be used by anyone for any purpose, commercial or otherwise, if these acknowledgements go with it, and may be
converted into any other format except the one distributed by the U.S. NTIS. Taken from ``futural.jhf`` of
https://github.com/kamalmostafa/hershey-fonts (only the glyph data; the software there has another licence).

The names in this module are provisional.
"""
from __future__ import annotations

import math
import os
import unicodedata

import numpy as np

__all__ = ["text_strokes"]
PROVISIONAL = tuple(__all__)

#: The 95 printable ASCII characters from the space on, one line each: left and right edge, then the points, as letters
#: counted from ``R``; ``" R"`` lifts the pen (the format of James Hurt).
_SIMPLEX = r'''
JZ
MWRFRT RRYQZR[SZRY
JZNFNM RVFVM
H]SBLb RYBRb RLOZO RKUYU
H\PBP_ RTBT_ RYIWGTFPFMGKIKKLMMNOOUQWRXSYUYXWZT[P[MZKX
F^[FI[ RNFPHPJOLMMKMIKIIJGLFNFPGSHVHYG[F RWTUUTWTYV[X[ZZ[X[VYTWT
E_\O\N[MZMYNXPVUTXRZP[L[JZIYHWHUISJRQNRMSKSIRGPFNGMIMKNNPQUXWZY[[[\Z\Y
MWRHQGRFSGSIRKQL
KYVBTDRGPKOPOTPYR]T`Vb
KYNBPDRGTKUPUTTYR]P`Nb
JZRLRX RMOWU RWOMU
E_RIR[ RIR[R
NVSWRXQWRVSWSYQ[
E_IR[R
NVRVQWRXSWRV
G][BIb
H\QFNGLJKOKRLWNZQ[S[VZXWYRYOXJVGSFQF
H\NJPISFS[
H\LKLJMHNGPFTFVGWHXJXLWNUQK[Y[
H\MFXFRNUNWOXPYSYUXXVZS[P[MZLYKW
H\UFKTZT RUFU[
H\WFMFLOMNPMSMVNXPYSYUXXVZS[P[MZLYKW
H\XIWGTFRFOGMJLOLTMXOZR[S[VZXXYUYTXQVOSNRNOOMQLT
H\YFO[ RKFYF
H\PFMGLILKMMONSOVPXRYTYWXYWZT[P[MZLYKWKTLRNPQOUNWMXKXIWGTFPF
H\XMWPURRSQSNRLPKMKLLINGQFRFUGWIXMXRWWUZR[P[MZLX
NVROQPRQSPRO RRVQWRXSWRV
NVROQPRQSPRO RSWRXQWRVSWSYQ[
F^ZIJRZ[
E_IO[O RIU[U
F^JIZRJ[
I[LKLJMHNGPFTFVGWHXJXLWNVORQRT RRYQZR[SZRY
E`WNVLTKQKOLNMMPMSNUPVSVUUVS RQKOMNPNSOUPV RWKVSVUXVZV\T]Q]O\L[JYHWGTFQFNGLHJJILHOHRIUJWLYNZQ[T[WZYYZX RXKWSWUXV
I[RFJ[ RRFZ[ RMTWT
G\KFK[ RKFTFWGXHYJYLXNWOTP RKPTPWQXRYTYWXYWZT[K[
H]ZKYIWGUFQFOGMILKKNKSLVMXOZQ[U[WZYXZV
G\KFK[ RKFRFUGWIXKYNYSXVWXUZR[K[
H[LFL[ RLFYF RLPTP RL[Y[
HZLFL[ RLFYF RLPTP
H]ZKYIWGUFQFOGMILKKNKSLVMXOZQ[U[WZYXZVZS RUSZS
G]KFK[ RYFY[ RKPYP
NVRFR[
JZVFVVUYTZR[P[NZMYLVLT
G\KFK[ RYFKT RPOY[
HYLFL[ RL[X[
F^JFJ[ RJFR[ RZFR[ RZFZ[
G]KFK[ RKFY[ RYFY[
G]PFNGLIKKJNJSKVLXNZP[T[VZXXYVZSZNYKXIVGTFPF
G\KFK[ RKFTFWGXHYJYMXOWPTQKQ
G]PFNGLIKKJNJSKVLXNZP[T[VZXXYVZSZNYKXIVGTFPF RSWY]
G\KFK[ RKFTFWGXHYJYLXNWOTPKP RRPY[
H\YIWGTFPFMGKIKKLMMNOOUQWRXSYUYXWZT[P[MZKX
JZRFR[ RKFYF
G]KFKULXNZQ[S[VZXXYUYF
I[JFR[ RZFR[
F^HFM[ RRFM[ RRFW[ R\FW[
H\KFY[ RYFK[
I[JFRPR[ RZFRP
H\YFK[ RKFYF RK[Y[
KYOBOb RPBPb ROBVB RObVb
KYKFY^
KYTBTb RUBUb RNBUB RNbUb
JZRDJR RRDZR
I[Ib[b
NVSKQMQORPSORNQO
I\XMX[ RXPVNTMQMONMPLSLUMXOZQ[T[VZXX
H[LFL[ RLPNNPMSMUNWPXSXUWXUZS[P[NZLX
I[XPVNTMQMONMPLSLUMXOZQ[T[VZXX
I\XFX[ RXPVNTMQMONMPLSLUMXOZQ[T[VZXX
I[LSXSXQWOVNTMQMONMPLSLUMXOZQ[T[VZXX
MYWFUFSGRJR[ ROMVM
I\XMX]W`VaTbQbOa RXPVNTMQMONMPLSLUMXOZQ[T[VZXX
I\MFM[ RMQPNRMUMWNXQX[
NVQFRGSFREQF RRMR[
MWRFSGTFSERF RSMS^RaPbNb
IZMFM[ RWMMW RQSX[
NVRFR[
CaGMG[ RGQJNLMOMQNRQR[ RRQUNWMZM\N]Q][
I\MMM[ RMQPNRMUMWNXQX[
I\QMONMPLSLUMXOZQ[T[VZXXYUYSXPVNTMQM
H[LMLb RLPNNPMSMUNWPXSXUWXUZS[P[NZLX
I\XMXb RXPVNTMQMONMPLSLUMXOZQ[T[VZXX
KXOMO[ ROSPPRNTMWM
J[XPWNTMQMNNMPNRPSUTWUXWXXWZT[Q[NZMX
MYRFRWSZU[W[ ROMVM
I\MMMWNZP[S[UZXW RXMX[
JZLMR[ RXMR[
G]JMN[ RRMN[ RRMV[ RZMV[
J[MMX[ RXMM[
JZLMR[ RXMR[P_NaLbKb
J[XMM[ RMMXM RM[X[
KYTBRCQDPFPHQJRKSMSOQQ RRCQEQGRISJTLTNSPORSTTVTXSZR[Q]Q_Ra RQSSUSWRYQZP\P^Q`RaTb
NVRBRb
KYPBRCSDTFTHSJRKQMQOSQ RRCSESGRIQJPLPNQPURQTPVPXQZR[S]S_Ra RSSQUQWRYSZT\T^S`RaPb
F^IUISJPLONOPPTSVTXTZS[Q RISJQLPNPPQTTVUXUZT[Q[O
'''.strip("\n").split("\n")
_CAP = 21.0                                            # height of a capital in font units (y from -12 to 9)
_BASE = 9.0


def _simplex(ch: str) -> tuple[list[np.ndarray], float]:
    """Strokes (x right, y up from the base line, capital height 1) and the advance of one ASCII character."""
    code = _SIMPLEX[ord(ch) - 32]
    left, right = ord(code[0]) - 82, ord(code[1]) - 82
    out: list = [[]]
    for k in range(2, len(code), 2):
        if code[k:k + 2] == " R":
            out.append([])
        else:
            out[-1].append(((ord(code[k]) - 82 - left) / _CAP, (_BASE - (ord(code[k + 1]) - 82)) / _CAP))
    return [np.array(s) for s in out if s], (right - left) / _CAP


def _thinned(ch: str, font_path, size: int = 512) -> tuple[list[np.ndarray], float]:
    """Centre lines of a glyph of a font file; same units as :func:`_simplex` (one em = 1.2 capitals)."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        from skimage.morphology import skeletonize
    except ImportError as e:
        raise ImportError("text_strokes: thinning a font file needs Pillow and scikit-image") from e
    from scipy import ndimage
    font = ImageFont.truetype(os.fspath(font_path), size)
    ascent = font.getmetrics()[0]
    box = [font.getbbox(c) for c in (ch, "\U0010fffe")]  # a glyph may stand out of its line and of its advance
    left, top = (16 - min(math.floor(b[k]) for b in box) for k in (0, 1))
    im = Image.new("L", tuple(16 + o + max(math.ceil(b[k]) for b in box) for o, k in ((left, 2), (top, 3))))
    ImageDraw.Draw(im).text((left, top), ch, font=font, fill=255)
    mask = np.asarray(im) > 127
    if not mask.any():
        raise ValueError("text_strokes: the font has nothing to draw for %r" % ch)
    probe = Image.new("L", im.size)
    ImageDraw.Draw(probe).text((left, top), "\U0010fffe", font=font, fill=255)
    if np.array_equal(np.asarray(probe) > 127, mask):
        raise ValueError("text_strokes: the font has no glyph for %r (it draws its placeholder)" % ch)
    thin = skeletonize(mask)
    half = float(np.median(ndimage.distance_transform_edt(mask)[thin]))
    lines = _trace(thin, spur=3.0 * half + 2)
    lab, n = ndimage.label(mask, np.ones((3, 3), int))
    drawn = {int(lab[tuple(np.round(q).astype(int))]) for p in lines for q in p}
    lines += [_dot(np.argwhere(lab == k)) for k in range(1, n + 1) if k not in drawn]
    scale = 1.2 / size
    out = [np.column_stack([(p[:, 1] - left) * scale, (top + ascent - p[:, 0]) * scale]) for p in lines]
    return out, font.getlength(ch) * scale


def _dot(pixels: np.ndarray) -> np.ndarray:
    """A short line for a part that thins to a point: along its longer side, at least a fifth of its width."""
    m = pixels.mean(axis=0)
    size = np.ptp(pixels, axis=0) + 1.0
    if size[0] > size[1]:
        d = np.array([1.0, 0.0])
    else:
        d = np.array([0.0, 1.0])
    half = 0.5 * max(float(size.max() - size.min()), 0.2 * float(size.min()), 1.0)
    return np.array([m - half * d, m + half * d])


def _trace(sk: np.ndarray, spur: float) -> list[np.ndarray]:
    """Polylines (row, col) of a thin mask: joined straight through crossings, short side twigs left out."""
    from scipy import ndimage
    eight = np.ones((3, 3), int)
    deg = ndimage.convolve(sk.astype(int), eight, mode="constant") - 1
    node = sk & (deg > 2)
    lab, n = ndimage.label(node, eight)
    centre = np.array(ndimage.center_of_mass(node, lab, range(1, n + 1))).reshape(-1, 2)
    arcs, na = ndimage.label(sk & ~node, eight)
    pieces = []                                        # [points, node at the start or 0, node at the end or 0]
    for a in range(1, na + 1):
        pts = {tuple(p) for p in np.argwhere(arcs == a)}

        def around(p):
            return [(p[0] + i, p[1] + j) for i, j in ((0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))]
        ends = [p for p in sorted(pts) if sum(q in pts for q in around(p)) <= 1]
        cur = ends[0] if ends else min(pts)
        walk = [cur]
        left = pts - {cur}
        while True:
            nxt = next((q for q in around(cur) if q in left), None)
            if nxt is None:
                break
            walk.append(nxt)
            left.discard(nxt)
            cur = nxt

        def at(p, other=0):
            hit = [int(lab[q]) for q in around(p) if 0 <= q[0] < sk.shape[0] and 0 <= q[1] < sk.shape[1] and lab[q]]
            return next((h for h in hit if h != other), hit[0] if hit else 0)
        s = at(walk[0])
        e = at(walk[-1], s if len(walk) == 1 else 0)
        P = np.array(walk, float)
        if not s and not e and len(walk) > 2 and max(abs(P[0] - P[-1])) <= 1:
            P = np.vstack([P, P[:1]])                  # a closed ring
        pieces.append([P, s, e])
    pieces = [p for p in pieces if not (len(p[0]) < spur and bool(p[1]) != bool(p[2]))]
    for p in pieces:
        p[0] = np.vstack(([centre[p[1] - 1]] if p[1] else []) and [centre[p[1] - 1][None], p[0]] or [p[0]])
        if p[2]:
            p[0] = np.vstack([p[0], centre[p[2] - 1][None]])
    reach = int(max(4, spur))

    def away(p, end):                                  # direction in which the piece leaves its end
        q = p[0] if end == 0 else p[0][::-1]
        v = q[min(len(q) - 1, reach)] - q[0]
        return v / max(np.linalg.norm(v), 1e-9)
    for k in range(1, n + 1):                          # at every crossing join the pair that is straightest
        while True:
            here = [(i, e) for i, p in enumerate(pieces) for e in (0, 1) if p[1 + e] == k]
            best = min(((float(away(pieces[i], a) @ away(pieces[j], b)), i, a, j, b) for x, (i, a) in enumerate(here)
                        for j, b in here[x + 1:] if i != j), default=None)
            if best is None or (best[0] > -0.8 and len(here) != 2):
                break
            _, i, a, j, b = best
            A, B = pieces[i], pieces[j]
            P = A[0] if a == 1 else A[0][::-1]
            Q = B[0] if b == 0 else B[0][::-1]
            pieces[i] = [np.vstack([P, Q[1:]]), A[2 - a] if a else A[2], B[1 + (1 - b)]]
            if a:
                pieces[i][1] = A[1]
            del pieces[j]
    out = []
    for P, *_ in pieces:
        if len(P) < 2:
            continue
        ring = bool(np.allclose(P[0], P[-1]))
        if len(P) > 8:                                 # take the staircase of the pixels out, ends fixed
            S = ndimage.gaussian_filter1d(P, 2.0, axis=0, mode="wrap" if ring else "nearest")
            S[0], S[-1] = (S[0], S[0]) if ring else (P[0], P[-1])
            P = S
        out.append(_simplify(P, 0.6))
    return sorted(out, key=lambda p: (round(float(p[:, 0].min()) / 40), float(p[:, 1].min())))


def _simplify(P: np.ndarray, tol: float) -> np.ndarray:
    """Douglas-Peucker: drop points that are nearer than ``tol`` to the line."""
    keep = np.zeros(len(P), bool)
    keep[[0, -1]] = True
    todo = [(0, len(P) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        d = P[b] - P[a]
        q = P[a + 1:b] - P[a]
        L = float(np.linalg.norm(d))
        h = np.abs(q[:, 0] * d[1] - q[:, 1] * d[0]) / L if L > 1e-9 else np.linalg.norm(q, axis=1)
        k = int(np.argmax(h))
        if h[k] > tol:
            keep[a + 1 + k] = True
            todo += [(a, a + 1 + k), (a + 1 + k, b)]
    return P[keep]


def _is_mark(ch: str) -> bool:
    """A character that belongs to the one before it: combining marks, and the later parts of a Hangul syllable."""
    return unicodedata.category(ch)[0] == "M" or "\u1160" <= ch <= "\u11ff"


def _joined(text: str) -> str:
    """Letters and the marks written after them put together. Characters without marks stay exactly as they are: NFC of the
    whole text would replace 460 CJK compatibility ideographs, old forms used in names, by the modern ones."""
    out, i = [], 0
    while i < len(text):
        k = i + 1
        while k < len(text) and _is_mark(text[k]):
            k += 1
        whole = text[i:k]
        # a base that NFC itself would replace keeps its form, and its mark is refused later
        out.append(unicodedata.normalize("NFC", whole) if k - i > 1 and unicodedata.normalize("NFC", text[i]) == text[i] else whole)
        i = k
    return "".join(out)


def text_strokes(text: str, height_m: float, *, font_path=None, spacing: float = 1.0) -> dict:
    """A line of text as strokes for a pen: polylines in metres, x to the right, y up from the base line.

    ``height_m`` is the height of a capital. ASCII uses the built-in single-line letters (Hershey Roman simplex, free to
    pass on; see the text of the module). Every other character is thinned from the font file ``font_path``, which needs
    Pillow and scikit-image; without one it is refused. The terms of that font are for the caller to check.
    A dot becomes a short line. A letter and a mark written apart, as in file names of macOS, become one character; a mark
    that stays apart is refused, since it cannot be placed. All other characters are drawn in the form given, also the old
    forms of names (CJK compatibility ideographs); if the font lacks one, that is said and nothing is put in its place. ``spacing`` stretches the
    advance. Returned: ``strokes`` (list of (K, 2)), ``text`` (as laid out), ``char_index`` (which character of it each belongs to), ``width_m``,
    ``height_m`` and ``source`` per character (``hershey``, ``font`` or ``space``).
    """
    if not isinstance(text, str) or not text:
        raise ValueError("text must be a string that is not empty")
    for name, v in (("height_m", height_m), ("spacing", spacing)):
        if isinstance(v, bool) or not isinstance(v, (int, float, np.number)) or not math.isfinite(v) or v <= 0:
            raise ValueError("%s must be a positive number, got %r" % (name, v))
    text = _joined(text)
    for ch in text:
        if _is_mark(ch) or unicodedata.category(ch) == "Cf":
            raise ValueError("text_strokes: the mark U+%04X does not join the character before it; it cannot be placed"
                             % ord(ch))
    x, strokes, index, source = 0.0, [], [], []
    for i, ch in enumerate(text):
        if ch in "\r\n\t":
            raise ValueError("text must be one line without tabs")
        if " " <= ch <= "~":
            lines, advance = _simplex(ch)
            source.append("hershey" if lines else "space")
        elif ch.isspace():
            lines, advance = [], 1.2
            source.append("space")
        elif font_path is None:
            raise ValueError("text_strokes: no built-in line letter for %r; give font_path, a font file that has it" % ch)
        else:
            lines, advance = _thinned(ch, font_path)
            source.append("font")
        for s in lines:
            strokes.append((s + [x, 0.0]) * height_m)
            index.append(i)
        x += advance * spacing
    return {"strokes": strokes, "text": text, "char_index": np.array(index, int), "width_m": x * height_m, "height_m": float(height_m),
            "source": tuple(source)}
