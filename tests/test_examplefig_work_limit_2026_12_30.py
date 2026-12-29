# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The examples limit their work, not their seconds / 例の所要の門は、秒でなく計算の重さで見る(2026-12-30).

A limit of 60 s failed at 62.2 s on a shared runner for an example that takes 26 s on a desk. The limit is now a multiple of a
reference calculation measured in the same run.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

import numpy as np
import pytest

import examplefig as figs

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.mark.parametrize("slower", [0.4, 1.0, 2.4, 6.0])
def test_a_slow_machine_passes_and_twice_the_work_does_not(slower):
    limit, reference = figs.WorkLimit(typical=300), 0.1 * slower
    work = 300 * reference
    assert limit.judge(work, reference)[0]
    assert limit.judge(1.2 * work, reference)[0]                 # the two are not measured at the same moment
    assert not limit.judge(2.0 * work, reference)[0]


def _work(rounds):
    x = np.random.default_rng(1).random((400, 400))
    for _ in range(rounds):
        x = np.sort(np.abs(np.fft.ifft2(np.fft.fft2(x))), axis=1)


def test_with_real_clocks_twice_the_work_is_red():
    def units(rounds):
        limit = figs.WorkLimit(typical=1)
        limit.start()
        for _ in range(4):                                       # in turns, so that a busy moment meets both
            _work(rounds)
            limit._measure()
        cpu = time.thread_time() - limit.begun - limit.spent
        return cpu / (sum(limit.references) / len(limit.references))
    once, twice = units(40), units(80)
    limit = figs.WorkLimit(typical=once)
    assert limit.judge(once, 1.0)[0] and not limit.judge(twice, 1.0)[0], (once, twice)


def test_the_time_of_the_reference_is_not_counted():
    limit = figs.WorkLimit(typical=1)
    limit.start()
    for _ in range(5):
        limit._measure()
    cpu = time.thread_time() - limit.begun - limit.spent
    assert cpu < 0.5 * sum(limit.references)


@pytest.mark.parametrize("like", ["images", "small", "spectra", "random"])
def test_each_reference_is_long_enough_for_the_clock(like):
    limit = figs.WorkLimit(typical=1, like=like)
    assert np.mean([limit.reference() for _ in range(5)]) > 0.015  # the clock of Windows moves in steps of 1/64 s


def test_threads_that_only_wait_are_not_counted():
    """OpenBLAS keeps its threads spinning after a matrix product; on Linux that made the reference three times as long."""
    stop = threading.Event()

    def spin():
        while not stop.is_set():
            sum(range(1000))
    limit = figs.WorkLimit(typical=1)
    limit.start()
    others = [threading.Thread(target=spin) for _ in range(2)]
    for one in others:
        one.start()
    begun = time.process_time()
    try:
        time.sleep(0.6)
        everything = time.process_time() - begun
        cpu = time.thread_time() - limit.begun
    finally:
        stop.set()
        for one in others:
            one.join()
    assert everything > 0.3 and cpu < 0.2 * everything


def test_nothing_is_measured_before_the_start():
    limit = figs.WorkLimit(typical=1)
    limit.tick()
    assert limit.references == []


def test_the_examples_that_came_near_their_seconds_use_it():
    names = ("equipment_selection_map", "phase_measuring_deflectometry", "laser_line_speckle_floor", "pocket_interreflection",
             "pod_lighting", "sam_hybrid_bonding_voids", "shape_from_polarization", "virtual_sem_kv_cd_bse")
    for name in names:
        text = (EXAMPLES / ("poc_%s.py" % name)).read_text(encoding="utf-8")
        assert text.count("WORK.start()") == 1 and text.count("WORK.result(") == 1 and "WORK.tick()" in text, name
