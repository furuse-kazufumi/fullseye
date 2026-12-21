# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0.
"""面の形状データの X3P(ISO 25178-72)と SDF(ISO 25178-71)の読み書き(2026-12-21)。

書いた X3P は**この層の読み手を通さず** zipfile と ElementTree で開き、公開の資料にある形(根の要素と名前空間、
Record1 の軸、Record3 の行列の大きさと MD5、bindata/data.bin がリトルエンディアンの float64 で x が最も速く回る、
md5checksum.hex が「ハッシュ *main.xml」)と突き合わせる。SDF は NIST の解説の形の見出しを手で書いて読ませる。
壊した入力(data.bin の 1 バイト、main.xml の 1 文字、値の数)が断られることも見る。
"""
import datetime
import hashlib
import io
import os
import sys
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fileio  # noqa: E402
import opsfileio  # noqa: E402

NS = "{http://www.opengps.eu/2008/ISO5436_2}"


def _field():
    z = np.arange(12, dtype=float).reshape(3, 4) * 0.25 - 1.0      # 3 行(y)× 4 列(x)、単位 µm
    z[1, 2] = np.nan
    return z


def test_x3p_container_matches_the_public_layout_without_the_reader():
    z = _field()
    blob = fileio.surface_write_x3p(z, meta={"dx": 0.5, "dy": 2.0, "unit": "um", "y_offset": 10.0})
    zf = zipfile.ZipFile(io.BytesIO(blob))
    assert sorted(zf.namelist()) == ["bindata/data.bin", "main.xml", "md5checksum.hex"]
    main = zf.read("main.xml")
    assert zf.read("md5checksum.hex").decode("ascii") == hashlib.md5(main).hexdigest() + " *main.xml\n"
    root = ET.fromstring(main)
    assert root.tag == NS + "ISO5436_2"
    r1 = root.find("Record1")
    assert r1.findtext("Revision") == "ISO5436 - 2000" and r1.findtext("FeatureType") == "SUR"
    cx, cy, cz = (r1.find("Axes/" + a) for a in ("CX", "CY", "CZ"))
    assert (cx.findtext("AxisType"), cy.findtext("AxisType"), cz.findtext("AxisType")) == ("I", "I", "A")
    assert cz.findtext("DataType") == "D"
    assert float(cx.findtext("Increment")) == pytest.approx(0.5e-6, rel=1e-15)     # メートル
    assert float(cy.findtext("Increment")) == pytest.approx(2.0e-6, rel=1e-15)
    assert float(cy.findtext("Offset")) == pytest.approx(10.0e-6, rel=1e-15)
    md = root.find("Record3/MatrixDimension")
    assert (md.findtext("SizeX"), md.findtext("SizeY"), md.findtext("SizeZ")) == ("4", "3", "1")
    data = zf.read("bindata/data.bin")
    assert root.findtext("Record3/DataLink/PointDataLink") == "bindata/data.bin"
    assert root.findtext("Record3/DataLink/MD5ChecksumPointData") == hashlib.md5(data).hexdigest()
    assert root.findtext("Record4/ChecksumFile") == "md5checksum.hex"
    assert root.find("Record2") is None
    # x が最も速く回る(1 行目の 4 点が先頭)、リトルエンディアンの float64、メートル、無効点は NaN
    got = np.frombuffer(data, dtype="<f8")
    want = (z * 1e-6).ravel()
    assert got.size == 12 and np.array_equal(np.isnan(got), np.isnan(want))
    assert np.array_equal(got[~np.isnan(got)], want[~np.isnan(want)])


def test_x3p_round_trip_and_record2():
    z = _field()
    r2 = {"date": "2026-12-21T10:00:00+09:00", "manufacturer": "Acme", "model": "WLI-1", "serial": "0001",
          "version": "1.0", "calibration_date": datetime.datetime(2026, 12, 1, 9, 0), "probing": "NonContacting",
          "probing_id": "10x", "creator": "lab", "comment": "a < b & c"}
    blob = fileio.surface_write_x3p(z, meta={"dx": 1.0, "unit": "mm", "record2": r2})
    back, meta = fileio.surface_read_x3p(blob)
    assert np.array_equal(np.isnan(back), np.isnan(z))
    assert np.allclose(back[~np.isnan(back)], z[~np.isnan(z)] * 1e-3, rtol=0, atol=1e-18)
    assert meta["dx"] == meta["dy"] == pytest.approx(1e-3) and meta["unit"] == "m"
    assert meta["record2"]["manufacturer"] == "Acme" and meta["record2"]["probing"] == "NonContacting"
    assert meta["record2"]["comment"] == "a < b & c"
    assert meta["record2"]["calibration_date"] == "2026-12-01T09:00:00"
    root = ET.fromstring(zipfile.ZipFile(io.BytesIO(blob)).read("main.xml"))
    assert [c.tag for c in root] == ["Record1", "Record2", "Record3", "Record4"]


def test_x3p_is_deterministic():
    z = _field()
    meta = {"dx": 0.5, "unit": "um"}
    assert fileio.surface_write_x3p(z, meta=meta) == fileio.surface_write_x3p(z, meta=meta)


def _rezip(blob, name, edit):
    src = zipfile.ZipFile(io.BytesIO(blob))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as dst:
        for n in src.namelist():
            raw = src.read(n)
            dst.writestr(n, edit(raw) if n == name else raw)
    return out.getvalue()


def test_x3p_reader_refuses_a_changed_point_or_header():
    blob = fileio.surface_write_x3p(np.zeros((2, 2)), meta={"dx": 1.0, "unit": "um"})
    bad_data = _rezip(blob, "bindata/data.bin", lambda b: b[:-1] + bytes([b[-1] ^ 1]))
    with pytest.raises(ValueError, match="MD5ChecksumPointData"):
        fileio.surface_read_x3p(bad_data)
    bad_main = _rezip(blob, "main.xml", lambda b: b.replace(b"<SizeZ>1</SizeZ>", b"<SizeZ>1</SizeZ> "))
    with pytest.raises(ValueError, match="md5checksum.hex"):
        fileio.surface_read_x3p(bad_main)
    with pytest.raises(ValueError):
        fileio.surface_read_x3p(b"not a zip")


def test_x3p_reader_takes_integer_z_with_the_cz_increment():
    # 整数の z(DataType L)は CZ の Increment を掛けて Offset を足す(読み手の分岐を手で作った容器で)
    vals = np.array([[1, -2], [3, 4]], dtype="<i4")
    data = vals.tobytes()
    main = ("<?xml version='1.0'?><p:ISO5436_2 xmlns:p='http://www.opengps.eu/2008/ISO5436_2'><Record1>"
            "<Revision>ISO5436 - 2000</Revision><FeatureType>SUR</FeatureType><Axes>"
            "<CX><AxisType>I</AxisType><DataType>D</DataType><Increment>1e-6</Increment><Offset>0</Offset></CX>"
            "<CY><AxisType>I</AxisType><DataType>D</DataType><Increment>2e-6</Increment><Offset>0</Offset></CY>"
            "<CZ><AxisType>A</AxisType><DataType>L</DataType><Increment>1e-9</Increment><Offset>5e-9</Offset></CZ>"
            "</Axes></Record1><Record3><MatrixDimension><SizeX>2</SizeX><SizeY>2</SizeY><SizeZ>1</SizeZ>"
            "</MatrixDimension><DataLink><PointDataLink>bindata/data.bin</PointDataLink>"
            "<MD5ChecksumPointData>%s</MD5ChecksumPointData></DataLink></Record3><Record4>"
            "<ChecksumFile>md5checksum.hex</ChecksumFile></Record4></p:ISO5436_2>" % hashlib.md5(data).hexdigest()
            ).encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr("main.xml", main)
        zf.writestr("bindata/data.bin", data)
        zf.writestr("md5checksum.hex", hashlib.md5(main).hexdigest() + " *main.xml\n")
    z, meta = fileio.surface_read_x3p(out.getvalue())
    assert np.allclose(z, vals * 1e-9 + 5e-9, rtol=0, atol=1e-21)
    assert meta["dy"] == pytest.approx(2e-6)


def test_sdf_reads_a_hand_written_file_in_the_public_layout():
    # NIST の解説の形: 見出し「キー = 値」、* で挟んだ値、高さ = 値 × Zscale(DataType 5 = 符号つき 16 bit)
    text = "\n".join(["aBCR-1.0", "ManufacID = Sine", "CreateDate = 031019971457", "ModDate = 031019971457",
                      "NumPoints = 3", "NumProfiles = 2", "Xscale = 0.5e-6", "Yscale = 0", "Zscale = 1.0e-10",
                      "Zresolution = 0", "Compression = 0", "DataType = 5", "CheckType = 0", "*",
                      "0", "79", "157", "-323", "-244", "-166", "*", ""])
    z, meta = fileio.surface_read_sdf(text)
    assert np.allclose(z, np.array([[0, 79, 157], [-323, -244, -166]]) * 1e-10, rtol=0, atol=1e-22)
    assert meta["dx"] == pytest.approx(0.5e-6) and meta["dy"] == pytest.approx(0.5e-6)   # Yscale 0 は dx
    assert meta["manufacturer"] == "Sine"


def test_sdf_writer_header_and_round_trip():
    z = np.nan_to_num(_field())
    text = fileio.surface_write_sdf(z, meta={"dx": 0.5, "dy": 1.5, "unit": "um", "manufacturer": "lab",
                                             "date": datetime.datetime(2026, 12, 21, 22, 5)})
    lines = text.splitlines()
    assert lines[:14] == ["aBCR-1.0", "ManufacID = lab", "CreateDate = 211220262205", "ModDate = 211220262205",
                          "NumPoints = 4", "NumProfiles = 3", "Xscale = 5e-07", "Yscale = 1.5e-06", "Zscale = 1.0",
                          "Zresolution = -1", "Compression = 0", "DataType = 7", "CheckType = 0", "*"]
    assert lines[-1] == "*" and len(lines) == 14 + 12 + 1
    assert [float(v) for v in lines[14:18]] == list(z[0] * 1e-6)         # 1 つ目の断面(行 0)が先
    back, meta = fileio.surface_read_sdf(text)
    assert np.array_equal(back, z * 1e-6) and meta["dy"] == pytest.approx(1.5e-6)


@pytest.mark.parametrize("call", [
    lambda: fileio.surface_write_x3p(np.zeros((2, 2)), meta={"dx": 1.0}),                    # 単位が無い
    lambda: fileio.surface_write_x3p(np.zeros((2, 2)), meta={"dx": 1.0, "unit": "inch"}),
    lambda: fileio.surface_write_x3p(np.zeros((2, 2)), meta={"dx": 0.0, "unit": "um"}),
    lambda: fileio.surface_write_x3p(np.zeros(4), meta={"dx": 1.0, "unit": "um"}),
    lambda: fileio.surface_write_x3p(np.array([[np.inf, 0.0]]), meta={"dx": 1.0, "unit": "um"}),
    lambda: fileio.surface_write_x3p(np.zeros((2, 2)), meta={"dx": 1.0, "unit": "um", "pitch": 1}),
    lambda: fileio.surface_write_x3p(np.zeros((2, 2)), meta={"dx": 1.0, "unit": "um", "record2": {"date": "x"}}),
    lambda: fileio.surface_write_sdf(_field(), meta={"dx": 1.0, "unit": "um"}),                 # NaN は SDF に書けない
    lambda: fileio.surface_write_sdf(np.zeros((2, 2)), meta={"dx": 1.0, "unit": "um", "manufacturer": "a b"}),
    lambda: fileio.surface_read_sdf("bBCR-1.0\n*\n*\n"),
    lambda: fileio.surface_read_sdf("aBCR-1.0\nNumPoints = 2\nNumProfiles = 1\nXscale = 1\nZscale = 1\n*\n1\n*\n"),
])
def test_bad_inputs_are_refused(call):
    with pytest.raises(ValueError):
        call()


def test_registered_in_the_file_ledger():
    assert set(opsfileio.list_ops("surface")) == {"surface_write_x3p", "surface_read_x3p",
                                                  "surface_write_sdf", "surface_read_sdf"}
    assert not opsfileio.missing()
