import numpy as np
import pytest

import fullseye as fs


def test_even_ncc_position_and_help():
    picture = np.random.default_rng(19).random((32, 40))
    match = fs.ncc_locate_ex(picture[10:16, 15:24], picture)
    assert (match["row"], match["col"]) == (13, 19)
    assert "half a pixel" in fs.ncc_locate_ex.__doc__


def test_ssd_reports_clipped_pixels_and_preserves_value():
    from deformreg import residual_ssd

    a = np.ones((4, 5))
    with pytest.warns(RuntimeWarning, match=r"residual_ssd.*20 pixel.*\[0, 1\].*mse"):
        assert residual_ssd(a, 2 * a) == 0.0


def test_integrating_plane_reports_dropped_mean_and_preserves_value():
    from photometric import integrate_gradients

    p = np.full((24, 32), 0.1)
    q = np.zeros_like(p)
    with pytest.warns(RuntimeWarning, match=r"integrate_gradients.*mean gradient.*add"):
        z = integrate_gradients(p, q)
    np.testing.assert_allclose(z, 0, atol=1e-14)


def test_pad_op_run_message_can_be_followed():
    from pegtactile import pegtactile_prefetch

    with pytest.raises(AttributeError, match=r"value, record = fullseye\.op_run\('pad_params'\)"):
        _ = fs.pad_params
    pair = fs.op_run("pad_params")
    with pytest.raises(ValueError, match=r"Pass only its first element"):
        pegtactile_prefetch([], pair)
    value, _record = pair
    ctx, _record = fs.op_run("pad_context", value)
    assert pegtactile_prefetch([], value, ctx=ctx) == 0


def test_lens_result_names_the_nested_system():
    from lensopt import bend_singlet, merit_function

    result = bend_singlet(50.0, 3.0, 1.5)
    with pytest.raises(ValueError, match=r"result\['system'\]"):
        merit_function(result)
    assert "merit" in merit_function(result["system"])


def test_four_float64_epsilons_are_roundoff():
    import warnings

    from deformreg import residual_ssd

    a = np.ones((4, 5))
    eps = np.finfo(np.float64).eps
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always")
        assert residual_ssd(a, a + 4 * eps) == 0.0
        assert residual_ssd(a, a) == 0.0
    assert not notices
    with pytest.warns(RuntimeWarning, match="20 pixel"):
        assert residual_ssd(a, a + 5 * eps) == 0.0


def test_small_mean_gradient_and_restored_signed_plane():
    import warnings

    from photometric import integrate_gradients

    y, x = np.ogrid[:32, :64]
    p = 0.1 * np.sqrt(2.0) * np.cos(2.0 * np.pi * x / x.size) + 0 * y
    q = np.zeros_like(p)
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always")
        base = integrate_gradients(p, q)
        small = integrate_gradients(p + 0.009, q)
    assert not notices
    np.testing.assert_allclose(small, base, atol=1e-14)
    with pytest.warns(RuntimeWarning, match="10%"):
        z = integrate_gradients(p + 0.011, q - 0.02)
    restored = z + (p + 0.011).mean() * (x - x.mean()) + (q - 0.02).mean() * (y - y.mean())
    np.testing.assert_allclose(np.diff(restored - base, axis=1), 0.011, atol=1e-14)
    np.testing.assert_allclose(np.diff(restored - base, axis=0), -0.02, atol=1e-14)


def test_mujoco_names_missing_joint_and_pour_keywords():
    pytest.importorskip("mujoco")

    with pytest.raises(ValueError, match=r"lacks joint 'puck_x'.*puck_challenge_mjcf"):
        fs.puck_mujoco_run("<mujoco/>", {}, (0, 0), (0, 0), fps=100, duration=0.1)
    with pytest.raises(TypeError, match=r"scoop_mujoco_pour.*duration.*wall.*timestep.*theta_end_deg"):
        fs.scoop_mujoco_pour(duration=1.0)
