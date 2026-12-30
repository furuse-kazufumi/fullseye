"""Press-fit and motor-current checks with known synthetic truth. / 圧入とモータ電流の真値付き検査。"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from time import perf_counter

import numpy as np

import fullseye as fs

BLUE, RED, TEAL, INK, GRID = "#1767aa", "#af2d28", "#087a63", "#142736", "#ccd6dd"


def press_fit():
    """Model shaft engagement and a burr on one part. / 軸の圧入と一個のバリを模擬する。"""
    rng = np.random.default_rng(715)
    x = np.linspace(0, 6, 241)
    nominal = np.interp(x, [0, 1, 1.4, 4.6, 5.2, 6], [0, 0, 290, 490, 605, 605])
    sources = {"stroke": x, **{f"part_{i}": nominal + offset
                               for i, offset in enumerate(rng.normal(0, 4, 64))}}
    defect = np.interp(x, [0, 3, 3.4, 3.8, 6], [0, 0, 160, 0, 0])
    good = fs.ledger.waveform_envelope_check(sources, (x, nominal), axis_key="stroke", max_shift=0.10)
    bad = fs.ledger.waveform_envelope_check(sources, (x, nominal + defect), axis_key="stroke", max_shift=0.10)
    assert good["status"] == "pass"
    assert bad["status"] == "fail" and len(bad["intervals"]) == 1
    event = bad["intervals"][0]
    assert event["start"] < 3.4 < event["end"] and event["side"] == 1
    assert abs(event["peak_excess"] - (np.max(defect) - bad["half_width"])) < 3
    return x, nominal, defect, good, bad


def motor_current():
    """Use an off-bin motor supply with known third/fifth orders. / 非整数周期の電源と既知の高調波。"""
    rate, hz = 800, 61.25
    x = np.arange(259) / rate
    phase = 2 * np.pi * hz * x
    clean = 8 * np.sin(phase)
    current = clean - 1.4 * np.sin(3 * phase) + 0.7 * np.sin(5 * phase)
    measured = fs.ledger.waveform_harmonics(current, rate=rate)
    truth = np.array([8, 0, 1.4, 0, 0.7])
    amplitudes = np.array([row["amplitude"]["value"] for row in measured["harmonics"]])
    thd = np.linalg.norm(truth[1:]) / truth[0]
    np.testing.assert_allclose(amplitudes, truth, atol=1e-6, rtol=0)
    assert abs(measured["fundamental"]["value"] - hz) < 1e-6
    assert abs(measured["thd"] - thd) < 1e-6
    return x, clean, current, measured, truth, thd


def checks():
    """Assert scale, gap and switch truth. / 換算、欠測、パルスの真値を検査する。"""
    sensor = fs.ledger.scale_sensor_signal(([0, 1, 2, 3], [0, 4, 12, 22]), unit="N",
                                          output_low=-800, output_high=800)
    assert sensor["status"] == ["broken_wire", "ok", "ok", "above_range"]
    assert sensor["value"] == [None, -800, 0, 1000]
    signals = fs.ledger.align_signals(([0, 0.1, 0.3], [-2, -1, 1]), ([0.1, 0.3], [3, 5]),
                                     rate_a=10, rate_b=5)
    assert signals["a"] == [-2, -1, None, 1]
    np.testing.assert_allclose(signals["b"][1:], [3, 4, 5], atol=1e-14)
    t = np.arange(241) / 1000
    phase = t % 0.1
    pulse = np.interp(phase, [0, 0.01, 0.02, 0.04, 0.05, 0.1], [-4, -4, 9, 9, -4, -4])
    edges = fs.ledger.waveform_edges((t, pulse))
    assert edges["low"]["value"] == -4 and edges["high"]["value"] == 9
    assert abs(edges["rise_time"]["value"] - 0.008) < 1e-10
    assert abs(edges["duty"]["value"] - 0.3) < 1e-10


def label(key, x, y, text, *, size=28, color=INK, bold=False, anchor="start"):
    from fullseye_diagram_format import Text

    return Text(key, x, y, text, size=size, color=color, bold=bold, anchor=anchor)


def plot(key, box, domains, x_ticks, y_ticks):
    """Use fixed engineering axes with the diagram's polyline primitives. / 固定した工学軸に図形の折線を置く。"""
    from fullseye_diagram_format import Line

    left, top, right, bottom = box
    (x0, x1), (y0, y1) = domains

    def xy(x, y):
        return (left + (x - x0) * (right - left) / (x1 - x0),
                bottom - (y - y0) * (bottom - top) / (y1 - y0))

    items = []
    for i, x in enumerate(x_ticks):
        px, _ = xy(x, y0)
        items += [Line(f"{key}.v{i}", [(px, top), (px, bottom)], stroke=GRID),
                  label(f"{key}.x{i}", px, bottom + 21, f"{x:g}", anchor="middle")]
    for i, y in enumerate(y_ticks):
        _, py = xy(x0, y)
        items += [Line(f"{key}.h{i}", [(left, py), (right, py)], stroke=GRID),
                  label(f"{key}.y{i}", left - 11, py, f"{y:g}", anchor="end")]
    return items, xy


def series(key, xy, x, y, stroke, *, width=4, dash="solid"):
    from fullseye_diagram_format import Line

    return Line(key, [xy(float(a), float(b)) for a, b in zip(x, y, strict=True)],
                stroke=stroke, width=width, dash=dash)


def press_drawing(x, nominal, defect, good, bad):
    from fullseye_diagram_format import Drawing, Line, Shape

    items = [label("title", 12, 38, "圧入荷重 / Press-fit force", size=39, bold=True),
             label("subtitle", 12, 91, "軸と受け穴 / Shaft and bore"),
             label("force", 12, 267, "荷重 / Force (N)", bold=True)]
    # Axial cross-section before contact, in schematic coordinates. / 接触前の軸断面を座標点で描く。
    shaft = [(220, 125), (426, 125), (426, 141), (390, 141), (390, 158), (368, 169),
             (278, 169), (256, 158), (256, 141), (220, 141)]
    left_bore = [(167, 186), (247, 186), (266, 203), (266, 226), (167, 226)]
    right_bore = [(479, 186), (399, 186), (380, 203), (380, 226), (479, 226)]
    assert max(p[1] for p in shaft) < min(p[1] for p in left_bore + right_bore)
    for key, points, fill in (("shaft", shaft, "#bed9ef"), ("bore_l", left_bore, "#d5dedf"),
                              ("bore_r", right_bore, "#d5dedf")):
        items.append(Shape(key, form="polygon", points=points, stroke=INK, fill=fill, width=2))
    items.append(Line("press", [(500, 136), (500, 200)], stroke=INK, width=3))
    items.append(Line("press-tip", [(493, 191), (500, 200), (507, 191)], stroke=INK, width=3))

    axes, xy = plot("force", (82, 306, 688, 626), ((0, 6), (-30, 800)), [0, 1, 2, 3, 4, 5, 6], [0, 200, 400, 600, 800])
    items.extend(axes)
    band = [xy(a, b) for a, b in zip(bad["axis"], bad["upper"], strict=True)]
    band += [xy(a, b) for a, b in zip(bad["axis"][::-1], bad["lower"][::-1], strict=True)]
    items.append(Shape("band", form="polygon", points=band, fill="#abdacb", stroke="none"))
    items += [series("truth", xy, x, nominal, INK, width=2, dash="dash"),
              series("good", xy, good["axis"], good["aligned"], BLUE, width=3, dash="dot"),
              series("bad", xy, x, nominal + defect, RED)]
    event = bad["intervals"][0]
    items += [series("outside", xy, [event["start"], event["end"]], [-20, -20], RED, width=6),
              label("stroke", 385, 687, "ストローク / Stroke (mm)", anchor="middle", bold=True),
              label("band-key", 12, 742, "緑：許容帯 / Green: tolerance band", color=TEAL),
              label("good-key", 12, 779, "青：良品 / Blue: good part", color=BLUE),
              label("bad-key", 12, 816, "赤：バリのある部品 / Red: part with burr", color=RED),
              label("truth-note", 12, 877, f"真値 / Injected peak  +{np.max(defect):.0f} N"),
              label("measured-note", 12, 918, f"帯を超過 / Above band  {event['peak_excess']:.0f} N", color=RED, bold=True),
              label("interval-note", 12, 961, f"区間 / Interval  {event['start']:.2f}–{event['end']:.2f} mm")]
    print(f"press-fit: injected {np.max(defect):.3f} N; excess {event['peak_excess']:.3f} N; "
          f"outside {event['start']:.3f}–{event['end']:.3f} mm; half-width {bad['half_width']:.3f} N; "
          f"section gap {186 - 169:g} drawing units")
    return Drawing(title="Press-fit force", elements=items)


def current_drawing(x, clean, current, result, truth, thd):
    from fullseye_diagram_format import Drawing, Line

    items = [label("title", 12, 38, "モータ電流 / Motor current", size=39, bold=True),
             label("subtitle", 12, 90, "ひずんだ電源 / Distorted supply")]
    # A winding circuit between its terminal leads. / 端子間の巻線回路。
    items += [Line("winding", [(25, 144), (117, 144), (140, 118), (160, 110), (185, 118),
                              (206, 144), (229, 118), (249, 110), (274, 118), (295, 144),
                              (318, 118), (338, 110), (363, 118), (384, 144), (476, 144)],
                   stroke=INK, head="circle", tail="circle", width=3),
              label("amps", 12, 208, "電流 / Current (A)", bold=True)]
    ms = 1000 * x
    assert np.max(np.abs(current)) < 11 and np.all(np.diff(ms) > 0)
    axes, xy = plot("wave", (82, 244, 688, 456), ((0, ms[-1]), (-11, 11)), [0, 75, 150, 225, 300], [-10, 0, 10])
    clean_line = series("clean", xy, ms, clean, BLUE, dash="dash")
    current_line = series("current", xy, ms, current, RED)
    assert len(clean_line.points) == len(current_line.points) == x.size
    items += axes + [clean_line, current_line,
                     label("ms", 385, 506, "時刻 / Time (ms)", anchor="middle", bold=True),
                     label("input", 12, 551, "赤：実波形 / Red: measured waveform", color=RED),
                     label("clean-key", 12, 586, "青：基本波 / Blue: fundamental", color=BLUE),
                     label("harmonic-label", 12, 648, "高調波ピーク / Harmonic peak (A)", bold=True)]
    axes, xy = plot("orders", (82, 694, 688, 867), ((0.4, 5.6), (0, 8)), [1, 2, 3, 4, 5], [0, 4, 8])
    items += axes
    for i, row in enumerate(result["harmonics"], start=1):
        value = row["amplitude"]["value"]
        items.append(series(f"order{i}", xy, [i - 0.08, i - 0.08], [0, value], BLUE, width=16))
        items.append(series(f"true{i}", xy, [i + 0.08, i + 0.08], [0, truth[i - 1]], TEAL, width=16))
    items += [label("order", 385, 925, "次数 / Order", anchor="middle", bold=True),
              label("legend", 12, 967, "青：測定 | 緑：真値 / Fit | truth"),
              label("thd", 12, 1015, f"THD {result['thd']:.1%}   真値 / Truth {thd:.1%}", bold=True)]
    print(f"motor: fitted {result['fundamental']['value']:.8f} Hz; THD {result['thd']:.6%}; "
          f"truth {thd:.6%}; waveform samples shown {len(current_line.points)}/{x.size}")
    return Drawing(title="Motor current", elements=items)


def render(drawing, path):
    """Export through the diagram window's headless renderer. / 図式ウィンドウのヘッドレス描画で保存する。"""
    from PIL import Image

    from fullseye_diagram_format import Text, text_box as label_bounds
    from fullseye_diagram_model import DiagramModel, _font

    def measure(element):
        return _font(element.size * 2).getlength(element.text) / 2

    assert bytes(_font(56).getmask("圧")) != bytes(_font(56).getmask("入")), "Japanese glyphs are required"
    labels = [e for e in drawing.elements if isinstance(e, Text)]
    boxes = [label_bounds(e, measure(e)) for e in labels]
    right = max(x + w for x, _, w, _ in boxes)
    assert right < 710, [(e.id, x + w) for e, (x, _, w, _) in zip(labels, boxes, strict=True) if x + w >= 710]
    regions = [(82, 306, 688, 626)] if drawing.title == "Press-fit force" else [
        (82, 244, 688, 456), (82, 694, 688, 867)]
    for left, top, end, bottom in regions:
        assert all(x + w <= left or x >= end or y + h <= top or y >= bottom for x, y, w, h in boxes)
    model = DiagramModel(drawing, measure=measure)
    model.save(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    model.save(path)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    with Image.open(path) as image:
        print(path.name, image.size, f"minimum font {2 * min(e.size for e in labels)} px",
              f"rightmost label {right:.1f}/710 layout px", digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figure-dir", type=Path, help="Existing output directory for the two PNGs")
    args = parser.parse_args()
    checks()
    press, current = press_fit(), motor_current()
    if args.figure_dir is not None:
        before = perf_counter()
        render(press_drawing(*press), args.figure_dir / "pressfit.png")
        render(current_drawing(*current), args.figure_dir / "current.png")
        print(f"Two diagrams and byte-for-byte repeat exports in {perf_counter() - before:.3f} s")
    print("PASS: press-fit, harmonics, scaling, alignment and pulse timings")


if __name__ == "__main__":
    main()
