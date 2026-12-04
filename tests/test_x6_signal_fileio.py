"""Regression tests for the 2026-12-04 signal/file-I/O bug-hunt fixes."""

import pytest

import events


def test_event_apis_reject_empty_images_before_reduction():
    for fn in (events.event_rate, events.event_image):
        with pytest.raises(ValueError, match="positive height and width"):
            fn([], [])
