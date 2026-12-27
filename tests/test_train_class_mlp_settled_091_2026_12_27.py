"""R087, 11 findings, item 07: train_class_mlp says whether its training loss had settled.

300 plain gradient steps (the default) often stop while the network is still learning. The weights stay exactly as
before; the model now carries ``loss``, ``loss_drop_last_tenth`` and ``settled``, and an unsettled run warns.
"""
import warnings

import numpy as np
import pytest

import final_genuine2 as G


def _data(seed=0, n=1000, k=10, d=32, clouds=3):
    rng = np.random.default_rng(seed)
    c = rng.normal(0.0, 1.0, (k, clouds, d))
    y = rng.integers(0, k, n)
    return c[y, rng.integers(0, clouds, n)] + rng.normal(0.0, 1.0, (n, d)), y


def test_the_default_300_steps_warn_that_the_loss_still_falls():
    X, y = _data()
    with pytest.warns(RuntimeWarning, match="has not finished learning"):
        m = G.train_class_mlp(X, y)
    assert m["settled"] is False and m["loss_drop_last_tenth"] >= 0.005 and m["loss"] > 0


def test_enough_steps_settle_without_a_warning():
    X, y = _data(n=4000)                  # with few rows the net keeps fitting the noise, and the loss keeps falling
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        m = G.train_class_mlp(X, y, epochs=10000)
    assert m["settled"] is True and m["loss_drop_last_tenth"] < 0.005


def test_classes_that_can_be_told_apart_do_not_warn_for_ever():
    # the loss goes to 0 like 1 / steps here: it still falls by 10 % of itself in every last tenth, but nothing is left to learn
    rng = np.random.default_rng(0)
    y = np.repeat([0, 1, 2], 50)
    X = 4.0 * np.eye(3)[y] + rng.normal(0.0, 0.5, (150, 3))
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        for epochs in (300, 1000):
            assert G.train_class_mlp(X, y, epochs=epochs)["settled"] is True


def test_the_weights_are_the_same_as_before():
    X, y = _data(1, n=300)
    mu, sd = G._standardise_fit(X)
    m = G._train_mlp((X - mu) / sd, y, 8, 50)
    rng = np.random.default_rng(0)                    # the loop as it was before the loss was recorded
    Z = (X - mu) / sd
    classes = np.unique(y)
    Y = np.eye(len(classes))[np.searchsorted(classes, y)]
    W1 = rng.normal(0, 0.5, (32, 8)); b1 = np.zeros(8); W2 = rng.normal(0, 0.5, (8, 10)); b2 = np.zeros(10)
    for _ in range(50):
        h = np.tanh(Z @ W1 + b1); o = h @ W2 + b2
        p = np.exp(o - o.max(1, keepdims=True)); p /= p.sum(1, keepdims=True)
        dO = (p - Y) / len(Z); dW2 = h.T @ dO; db2 = dO.sum(0); dh = (dO @ W2.T) * (1 - h ** 2); dW1 = Z.T @ dh; db1 = dh.sum(0)
        W1 -= 0.5 * dW1; b1 -= 0.5 * db1; W2 -= 0.5 * dW2; b2 -= 0.5 * db2
    assert np.array_equal(m["W1"], W1) and np.array_equal(m["W2"], W2)
    assert np.array_equal(m["b1"], b1) and np.array_equal(m["b2"], b2)
