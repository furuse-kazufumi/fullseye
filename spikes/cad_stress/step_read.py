"""Runs in the venv that has cascadio: STEP -> GLB -> vertices and triangles, exactly as they come out (metres)."""
import sys
import time

import cascadio
import numpy as np
import trimesh

for path in sys.argv[2:]:
    for tol in (float(t) for t in sys.argv[1].split(",")):
        glb = path.replace(".step", "_%g.glb" % tol)
        t0 = time.perf_counter()
        code = cascadio.step_to_glb(path, glb, tol_linear=tol, tol_angular=0.5)
        s = trimesh.load(glb, force="mesh", process=False)
        np.savez(glb.replace(".glb", ".npz"), V=np.asarray(s.vertices, float), F=np.asarray(s.faces))
        print(path.split("/")[-1], "tol", tol, "code", code, "size as it comes", s.extents.round(6).tolist(), "triangles", len(s.faces), "%.2f s" % (time.perf_counter() - t0))
