# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""wheel を組むときにだけ、op ヘルプの HTML(15,000 枚超)を 1 つの固め書きの書庫 studio_assets/op_help_html.tar.xz にする。

★2026-10-01: zip は 1 ファイルずつ圧縮するので、似たページの共通部分が消えず HTML だけで 39 MB あった(wheel 70 MB の門を越えた)。
固め書きにすると約 2.5 MB。HTML 自体は package-data から外してあり(pyproject.toml)、書庫は build_lib にだけ作る ——
リポジトリに 2.5 MB のバイナリを毎回 commit しない(履歴が太らない)。読む側は helpstore.html_root() が checkout と wheel を吸収する。
設定の本体は pyproject.toml。このファイルは build_py の差し替えだけを持つ。
"""
import os
import shutil
import sys

from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext as _build_ext
from setuptools.command.build_py import build_py as _build_py
from setuptools.command.sdist import sdist as _sdist

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

_REL_ARCHIVE = os.path.join("studio_assets", "op_help_html.tar.xz")
_SDK_PAYLOAD = (
    ("fullseye.h", os.path.join("fullseye", "sdk", "include", "fullseye", "fullseye.h")),
    ("fullseye.hpp", os.path.join("fullseye", "sdk", "include", "fullseye", "fullseye.hpp")),
    ("fullseye_opencv.hpp", os.path.join("fullseye", "sdk", "include", "fullseye", "fullseye_opencv.hpp")),
    ("fullseye_abi.h", os.path.join("fullseye", "sdk", "include", "fullseye", "fullseye_abi.h")),
    (os.path.join("native", "fullseye_c_api.cpp"),
     os.path.join("fullseye", "sdk", "src", "fullseye_c_api.cpp")),
)
_REL_ABI_HEADER = os.path.join("fullseye", "include", "fullseye_abi.h")
_CHANGE_LEDGER = os.path.join("docs", "changes_2_0.json")


def _has_html(d):
    return os.path.isdir(d) and any(f.endswith(".html") for f in os.listdir(d))


class build_py(_build_py):
    """wheel に書庫を入れる。HTML があれば詰め、無ければ sdist に同梱された書庫を使う。

    ★2026-10-03: v0.3.0 の公開が止まった。``python -m build`` は **sdist を作ってから、その sdist を
    展開した木で wheel を作る**。HTML は package-data から外してあるので sdist に入らず、
    展開した木で pack_archive が「HTML が無い」で落ちた。CI の wheel 検査は ``--wheel``(checkout から
    直接)だったので、この道を一度も通っていなかった。sdist の側で書庫を同梱し、ここはそれを使う。
    """

    def run(self):
        super().run()
        import helpstore
        dst = os.path.join(self.build_lib, _REL_ARCHIVE)
        if _has_html(helpstore.HELP_DIR):
            n, size = helpstore.pack_archive(helpstore.HELP_DIR, dst)
            print("helpstore: packed %d help pages into %s (%.2f MB)" % (n, dst, size / 1e6))
        elif os.path.isfile(helpstore.ARCHIVE):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(helpstore.ARCHIVE, dst)
            print("helpstore: copied the sdist's archive into %s" % dst)
        else:
            raise SystemExit("helpstore: no op_help HTML and no %s —— 書庫の無い wheel は作らない" % _REL_ARCHIVE)
        # The native SDK is source-only package data. Pip installation copies
        # these files but never invokes a compiler; a consumer's CMake build
        # compiles the bridge for its own ABI. / SDK はソース同梱だけで、pip
        # 導入時にコンパイルしない。利用者の CMake が自分の ABI 向けに組む。
        root = os.path.dirname(os.path.abspath(__file__))
        # 正本を wheel に同梱する。Ship the authoritative migration ledger in the wheel.
        ledger = os.path.join(self.build_lib, "fullseye", "data", "changes_2_0.json")
        os.makedirs(os.path.dirname(ledger), exist_ok=True)
        self.copy_file(os.path.join(root, _CHANGE_LEDGER), ledger)
        for source_rel, target_rel in _SDK_PAYLOAD:
            source = os.path.join(root, source_rel)
            target = os.path.join(self.build_lib, target_rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            self.copy_file(source, target)
        # C/C++ consumers of ``pip install fullseye`` need the public ABI header too.
        # Keep the repository-root header authoritative; this is a build-time copy so
        # the source tree never has two editable copies that can drift.
        header = os.path.join(os.path.dirname(__file__), "fullseye_abi.h")
        if not os.path.isfile(header):
            raise SystemExit("C/C++ SDK header is missing: %s" % header)
        header_dst = os.path.join(self.build_lib, _REL_ABI_HEADER)
        os.makedirs(os.path.dirname(header_dst), exist_ok=True)
        shutil.copyfile(header, header_dst)


class sdist(_sdist):
    """sdist に書庫を同梱する(HTML 15,000 枚は入れない。wheel はこれから組まれる)。"""

    def make_release_tree(self, base_dir, files):
        super().make_release_tree(base_dir, files)
        import helpstore
        dst = os.path.join(base_dir, _REL_ARCHIVE)
        n, size = helpstore.pack_archive(helpstore.HELP_DIR, dst)
        print("helpstore: packed %d help pages into the sdist (%.2f MB)" % (n, size / 1e6))
        # setuptools 84.2.1 on Windows can leave this root-level header out of
        # the release tree even though MANIFEST.in and SOURCES.txt contain it.
        # Copy the authoritative source explicitly, then fail closed if either
        # side is missing. / Windows の setuptools 84.2.1 では MANIFEST.in と
        # SOURCES.txt に載る root header が release tree から抜けることがある。
        # 正本を明示的に写し、入力か出力が欠けたら fail-closed にする。
        source_header = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fullseye_abi.h")
        if not os.path.isfile(source_header):
            raise SystemExit("C/C++ SDK header is missing: %s" % source_header)
        header = os.path.join(base_dir, "fullseye_abi.h")
        if not os.path.isfile(header):
            shutil.copyfile(source_header, header)
        if not os.path.isfile(header):
            raise SystemExit("C/C++ SDK header is missing from sdist inputs: %s" % header)
        header_dst = os.path.join(base_dir, _REL_ABI_HEADER)
        os.makedirs(os.path.dirname(header_dst), exist_ok=True)
        shutil.copyfile(header, header_dst)


class build_ext(_build_ext):
    """加算の順序を保つ。 / Keep the NumPy arithmetic order in the optional raster."""

    def build_extensions(self):
        for ext in self.extensions:
            if self.compiler.compiler_type == "msvc":
                ext.extra_compile_args = ["/O2", "/fp:precise"]
            else:
                # 演算順序を保つ SIMD。 / Enable SIMD while preserving arithmetic order.
                ext.extra_compile_args = ["-O3", "-ffp-contract=off", "-fno-math-errno",
                                          "-fno-trapping-math", "-fno-signed-zeros"]
        super().build_extensions()


extensions = []
if os.environ.get("FULLSEYE_BUILD_LIGHT_RASTER") == "1":
    extensions.append(Extension("_lightplan_raster", ["native/lightplan_raster.c"]))

setup(cmdclass={"build_py": build_py, "sdist": sdist, "build_ext": build_ext}, ext_modules=extensions)
