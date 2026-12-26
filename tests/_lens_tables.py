"""Published lens tables for the demo and the tests, and one test lens of the largest size. Rows: R, t, n (or a glass name). mm.

The free diameters of the two patents are not in the text that was read: those given here are made up so that light is cut off as in a real mount.
"""
import math

INF = math.inf


def rows(table, **last):
    out = [{"R": r, "t": t, "n": n, "ap": ap} for r, t, n, ap in table]
    out[-1].update(last)
    return out


#: US 4 234 242 A, example 2 (https://patents.google.com/patent/US4234242A/en): f = 100, 1:1.8, 2w = 46 deg, back focus 75.0, total length 130.3
GAUSS_1 = {"name": "US 4234242 A, example 2", "surfaces": rows([
    (90.983, 6.78, "1.713 53.9", 30.0), (1224.651, 0.19, 1.0, 30.0), (38.186, 8.72, "1.713 53.9", 25.5), (64.196, 3.10, 1.0, 24.0),
    (176.021, 1.94, "1.64831 33.8", 23.0), (32.091, 8.82, 1.0, 21.5), (INF, 8.82, 1.0, 20.5), (-35.039, 1.94, "1.64831 33.8", 21.0), (-130.233, 9.69, "1.713 53.9", 23.0),
    (-39.922, 0.19, 1.0, 24.0), (141.924, 5.04, "1.713 53.9", 25.0), (-235.310, None, 1.0, 25.0)]),
    "stop": 6, "fields": [0.0, 14.0, 23.0], "wavelengths": [0.4861, 0.5876, 0.6563], "primary": 1}

_N = [1.7725, 1.0, 1.65844, 1.0, 1.68893, 1.0, 1.68893, 1.8061, 1.0, 1.6935, 1.0]
#: US 4 466 711 A, example 2 (https://patents.google.com/patent/US4466711): f = 100, with a table of the paraxial marginal ray
GAUSS_2 = {"name": "US 4466711 A, example 2", "surfaces": rows(list(zip(
    [51.92, 177.89, 44.22, 69.50, 116.33, 29.23, -29.73, -1732.35, -42.09, 328.72, -84.54],
    [8.27, 0.29, 7.61, 2.88, 1.93, 22.96, 1.48, 10.16, 0.29, 7.65, None], _N, [27.8, None, None, None, None, None, None, None, None, None, None]))),
    "stop": 0, "fields": [0.0], "wavelengths": [0.5876]}
GAUSS_2_HEIGHTS = (1.00, 0.93, 0.92, 0.81, 0.76, 0.74, 0.64, 0.65, 0.72, 0.71, 0.70)

#: Thorlabs AC254-100-A (https://www.thorlabs.com/unmounted-achromatic-doublets-ar-coated-400---700-nm): f = 100.1, back focus 97.1, diameter 25.4.
#: The maker names SF5; the table of glasses of the package has its successor N-SF5.
DOUBLET = {"name": "Thorlabs AC254-100-A", "surfaces": rows([(62.8, 4.0, "N-BK7", 12.7), (-45.7, 2.5, "N-SF5", 12.7), (-128.2, None, 1.0, 12.7)]),
           "stop": 0, "fields": [0.0, 1.0, 2.0], "wavelengths": [0.4861, 0.5876, 0.6563], "primary": 1}

#: A flat front and a strong rear surface: beyond R / n = 5.56 mm from the axis light is totally reflected there. The mount cuts the oblique fields.
REFLECTING = {"name": "plano-convex, n = 1.8, R = -10", "surfaces": rows([(INF, 3.0, 1.0, 7.4), (INF, 5.0, 1.8, 7.6), (-10.0, None, 1.0, 8.4)]),
              "stop": 0, "fields": [0.0, 8.0], "wavelengths": [0.5876]}


def largest():
    """40 surfaces, 5 fields, 3 wavelengths; the window draws 21 rays of each."""
    out = []
    for _ in range(10):
        out += rows([(128.0, 4.0, "1.62 60", None), (-160.0, 2.0, 1.0, None), (-150.0, 2.0, "1.6 40", None), (150.0, 4.0, 1.0, None)])
    out[20]["ap"], out[-1]["t"] = 6.0, None
    return {"name": "40 surfaces", "surfaces": out, "stop": 20, "fields": [0.0, 3.0, 6.0, 9.0, 12.0], "wavelengths": [0.4861, 0.5876, 0.6563], "primary": 1}
