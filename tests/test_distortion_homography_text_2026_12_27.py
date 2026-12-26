# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
import warnings
import numpy as np
import transforms
def test_distortion_text_and_silence():
    s=np.array([[0,0],[9,0],[9,9],[0,9.],[4,3]])
    with warnings.catch_warnings():
        warnings.simplefilter("error"); r=transforms.vector_to_proj_hom_mat2d_distortion(s,2*s+1)
    assert np.allclose(r["H"]/r["H"][2,2],[[2,0,1],[0,2,1],[0,0,1]]) and "NOT estimated" in transforms.vector_to_proj_hom_mat2d_distortion.__doc__
