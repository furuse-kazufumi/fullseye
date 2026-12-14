"""Studio settings isolation regression / Studio 設定分離の回帰テスト。"""

from pathlib import Path

import pytest


def test_studio_settings_are_isolated_without_module_order(monkeypatch, tmp_path):
    """A new settings path starts empty even after another path was written. /
    別の ini を先に書いても、新しい試験の設定は空から始まる。
    """
    first = tmp_path / "first" / "studio.ini"
    second = tmp_path / "second" / "studio.ini"

    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(first))
    first.parent.mkdir(parents=True)
    qt = pytest.importorskip("PySide6", reason="PySide6 未導入(gui extra)")
    import studio_settings

    first_settings = studio_settings.open_settings()
    first_settings.setValue("python/last_file", "a.py")
    first_settings.sync()
    assert first_settings.status() == qt.QtCore.QSettings.NoError
    assert "last_file=a.py" in first.read_text(encoding="utf-8")

    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(second))
    second_settings = studio_settings.open_settings()
    assert Path(second_settings.fileName()).resolve() == second.resolve()
    assert not Path(second_settings.fileName()).exists()
