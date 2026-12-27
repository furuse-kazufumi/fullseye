"""Truth: a drawn 350-pixel scratch."""
import numpy as np
import vialops


def test_the_limit_is_in_the_help():
    film = np.full((3, 400, 120), 0.5)
    film[:, 20:370, 60] = 0.7
    film[1, 5, 5] = 0.51
    found = vialops.track_moving_particles(film)
    assert "scratch" not in list(found["object_class"])                    # as documented
    assert "300" in vialops.track_moving_particles.__doc__
