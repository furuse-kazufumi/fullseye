Screw threads

Pitch, Flank Angle and Pitch Diameter From a Thread Silhouette — Tilt Shows Up With Opposite Signs on the Two Flanks

Description: An M6-like silhouette drawn from the ISO 68-1 basic triangle in closed form (1 px = 25 µm). An FFT of the binarised column widths reports half the true pitch, 20 px, because the two profiles are offset by P/2 and their sum is constant. Tilting the axis by 3 degrees splits the flank angles into 33.18 / 26.74 degrees: their half-sum 29.81 is the true flank angle and their half-difference 3.19 estimates the tilt. Pitch measured on one flank drifts at first order (+3.28 / -2.79 %) while the crest spacing drifts at second order (-0.12 %); undoing the tilt leaves P -0.009 % and d2 +0.033 %.

How to run (after cloning the repository and `pip install -e .`): python examples/poc_screw_thread_metrology.py
Example script: https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_screw_thread_metrology.py
Raw script: https://raw.githubusercontent.com/furuse-kazufumi/fullseye/master/examples/poc_screw_thread_metrology.py

---
This is the description of the exhibit "Screw threads" that Fullseye shows at ViEW2026 (generated from the project's exhibit ledger; exhibit page: https://furuse.work/view2026/en/more.html#a-poc-screw-thread-metrology).
Fullseye is an open-source (Apache-2.0) foundation for image inspection, 3-D measurement and physical simulation. Site https://furuse.work/ · GitHub furuse-kazufumi/fullseye · PyPI fullseye
