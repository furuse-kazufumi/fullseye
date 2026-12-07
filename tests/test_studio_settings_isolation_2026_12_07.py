"""試験ごとに Studio の設定(ini)が新しいこと(便 FL1、2026-12-07)。

master の定期 CI(shard 3/6)で、前の試験が保存した Python のファイル(未確認のプログラム)を次の試験の
``build_window`` が復元し、選択範囲の実行が信頼の確認で断られて落ちた。設定の ini がセッションで 1 つだった
ためで、tests/conftest.py の ``_fresh_studio_settings_per_test`` が 1 試験 1 ファイルにする。
同じモジュールの試験は書いた順に走るので、1 本目が書いた物を 2 本目が見ないことを決定的に確かめられる。
"""
from __future__ import annotations

import os
from pathlib import Path

_SEEN: list[str] = []


def test_first_test_writes_its_studio_settings():
    ini = Path(os.environ["FULLSEYE_STUDIO_SETTINGS"])
    ini.parent.mkdir(parents=True, exist_ok=True)
    ini.write_text("[python]\nlast_file=a.py\n", encoding="utf-8")
    _SEEN.append(str(ini))


def test_next_test_does_not_inherit_the_previous_settings():
    ini = Path(os.environ["FULLSEYE_STUDIO_SETTINGS"])
    assert _SEEN, "1 本目の試験が走っていない(並びが変わった)"
    assert str(ini) != _SEEN[0]
    assert not ini.exists()
