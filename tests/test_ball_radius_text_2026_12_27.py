# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
import balltrack


def test_the_text_says_what_the_radius_is():
    assert "sqrt(A/π)" in balltrack.ball_detect.__doc__ and "equivalent radius" in balltrack.ball_detect.__doc__
