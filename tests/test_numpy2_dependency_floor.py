# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0.
"""NumPy 2 and MediaPipe packaging gates / NumPy 2 と MediaPipe の依存関係の門。"""
from __future__ import annotations

import tomllib
from pathlib import Path

from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


ROOT = Path(__file__).resolve().parents[1]


def _toml(path: Path) -> dict:
    with path.open("rb") as stream:
        return tomllib.load(stream)


def _named(requirements: list[str], name: str) -> list[Requirement]:
    return [requirement for text in requirements
            if (requirement := Requirement(text)).name == name]


def test_runtime_and_both_build_systems_require_numpy_2():
    """All dependency entry points share the NumPy 2 floor / 全入口で下限をそろえる。"""
    root = _toml(ROOT / "pyproject.toml")
    native = _toml(ROOT / "rust" / "fullseye_native" / "pyproject.toml")
    for requirements in (
        root["project"]["dependencies"],
        root["build-system"]["requires"],
        native["build-system"]["requires"],
    ):
        numpy = _named(requirements, "numpy")
        assert len(numpy) == 1
        assert str(numpy[0].specifier) == ">=2.0"


def test_setup_fallback_requirements_match_pyproject_for_every_extra():
    """Checkout fallbacks equal their declared requirements / 全 extra の下限と marker をそろえる。"""
    from fullseye import setup_cmd

    project = _toml(ROOT / "pyproject.toml")["project"]
    extras = project["optional-dependencies"]
    core = [Requirement(text) for text in project["dependencies"]]
    assert set(setup_cmd._FALLBACK_REQ) <= set(extras)
    for extra, fallback_texts in setup_cmd._FALLBACK_REQ.items():
        fallback_requirements = [Requirement(text) for text in fallback_texts]
        fallback = {canonicalize_name(req.name): req for req in fallback_requirements}
        assert len(fallback) == len(fallback_requirements), extra
        declared_texts = extras[extra]
        declared = [Requirement(text) for text in declared_texts] if declared_texts else core
        matching = {canonicalize_name(req.name): req for req in declared
                    if canonicalize_name(req.name) in fallback}
        assert matching == fallback, extra
        if declared_texts:
            assert len(declared) == len(fallback), extra


def test_mediapipe_marker_resolves_for_four_platform_environments():
    """The aggregate extras omit only Intel macOS / 集合 extra は Intel Mac だけを外す。"""
    from fullseye import setup_cmd

    fallback = Requirement(setup_cmd._FALLBACK_REQ["handpose"][0])
    assert fallback.name == "mediapipe"
    assert str(fallback.specifier) == ">=0.10.30"

    extras = _toml(ROOT / "pyproject.toml")["project"]["optional-dependencies"]
    handpose = _named(extras["handpose"], "mediapipe")
    assert len(handpose) == 1
    assert str(handpose[0].specifier) == ">=0.10.30"
    assert handpose[0].marker is None

    cases = {
        "intel-mac": ({"platform_system": "Darwin", "platform_machine": "x86_64"}, False),
        "apple-silicon": ({"platform_system": "Darwin", "platform_machine": "arm64"}, True),
        "linux": ({"platform_system": "Linux", "platform_machine": "x86_64"}, True),
        "windows": ({"platform_system": "Windows", "platform_machine": "AMD64"}, True),
    }
    for extra in ("all", "all-cpu"):
        requirements = _named(extras[extra], "mediapipe")
        assert len(requirements) == 1
        requirement = requirements[0]
        assert str(requirement.specifier) == ">=0.10.30"
        assert requirement.marker is not None
        for name, (overrides, expected) in cases.items():
            environment = default_environment()
            environment.update(overrides)
            assert requirement.marker.evaluate(environment) is expected, (extra, name)
