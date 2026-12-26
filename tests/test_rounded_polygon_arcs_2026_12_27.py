# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Truth: a corner arc touches both sides at distance r/tan(angle/2) and keeps distance r from its centre."""
import numpy as np, pytest
import contours_xld as C
def test_arc_on_random_triangles():
    g=np.random.default_rng(0)
    for _ in range(50):
        p=g.uniform(0,200,(3,2)); e=np.hypot(*(p-np.roll(p,-1,0)).T); area=.5*abs(np.cross(*np.pad(p[1:]-p[0],((0,0),(0,1))))[2]); inr=2*area/e.sum()
        if inr<3: continue
        c=C.gen_contour_polygon_rounded_xld(p,.9*inr,9)["cs"][0]; inc=(np.roll(e,-1)[:,None]*p).sum(0)/e.sum()
        for i in range(3):
            cen=p[i]+(inc-p[i])*.9; assert np.abs(np.hypot(*(c[9*i:9*i+9]-cen).T)-.9*inr).max()<1e-9
def test_radius_zero_keeps_every_input_point():
    p=np.array([[0,0],[0,9],[0,9],[9,9],[0,0]],float); assert np.array_equal(C.gen_contour_polygon_rounded_xld(p,0.0,1)["cs"][0][:-1],p)
def test_arc_that_does_not_fit_is_refused():
    with pytest.raises(ValueError): C.gen_contour_polygon_rounded_xld([[0,0],[0,3],[3,3],[3,0]])
