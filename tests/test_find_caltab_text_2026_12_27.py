# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""find_caltab: a matter of definition, text only. Truth: discs drawn by counting 16x16 sub-pixels. Checks that the
text states the rule and that the error it quotes is real."""
import numpy as np
import caltab


def errors(r, k=40):
    g = np.random.default_rng(1)
    t = (np.arange(32 * 16) + .5) / 16 - .5
    out = []
    for _ in range(k):
        c = 15 + g.uniform(0, 1, 2)
        im = ((t[:, None] - c[0]) ** 2 + (t - c[1]) ** 2 < r * r).reshape(32, 16, 32, 16).mean((1, 3))
        y, x = np.mgrid[:32, :32]
        grey = np.array([(im * y).sum(), (im * x).sum()]) / im.sum()
        out.append([np.abs(caltab.find_caltab(im)[0] - c).max(), np.abs(grey - c).max()])
    return np.max(out, 0)


def test_text_states_the_rule():
    assert "grey values are not used" in caltab.find_caltab.__doc__


def test_the_numbers_in_the_text():
    for r in (2, 3, 5):
        binary, grey = errors(r)
        assert 0.12 < binary < 0.32 and grey < 0.02
