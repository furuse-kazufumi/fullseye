"""op 例の独立レビューで使った変異 / Mutations from the independent review of the op examples."""
import pytest


# 独立レビューの変異。位置の指定は行番号の代わりにコード行を使う。
# Mutations from the independent review, anchored to source lines.
PROBES = [
    pytest.param(
        "abcd_matrix", 2, 'M = optics.abcd_matrix([("free", f), ("lens", f), ("free", f)])',
        'M = optics.abcd_matrix([("free", 2 * f), ("lens", f), ("free", f)])',
        "AssertionError", id="fourier-gap",
    ),
    pytest.param(
        "abcd_matrix", 2, 'M = optics.abcd_matrix([("free", f), ("lens", f), ("free", f)])',
        'M = optics.abcd_matrix([("free", f), ("lens", f), ("free", f)])\n'
        'M[0, 1] += 0.0005',
        "AssertionError", id="fourier-B",
    ),
    pytest.param(
        "abcd_matrix", 3, 'relay = optics.abcd_matrix(first + second)',
        'relay = optics.abcd_matrix((first + second)[::-1])',
        "AssertionError", id="relay-order",
    ),
    pytest.param(
        "gaussian_beam", 1, 'b = optics.gaussian_beam(waist_um=w0_um, wavelength_um=lam_um, distance_mm=z_mm)',
        'b = optics.gaussian_beam(waist_um=w0_um / 2, wavelength_um=lam_um, distance_mm=z_mm)',
        "AssertionError", id="gaussian-waist",
    ),
    pytest.param(
        "gaussian_beam", 2, 'import optics',
        'import optics\n'
        'beam = optics.gaussian_beam\n'
        'optics.gaussian_beam = lambda w, lam, z: beam(w, 2.0 * lam, z)',
        "AssertionError", id="gaussian-wavelength",
    ),
    pytest.param(
        "gaussian_beam", 3, 'glass = optics.gaussian_beam(w0_um, lam_um, 0.0, n_medium=n)',
        'glass = optics.gaussian_beam(w0_um, lam_um, 0.0, n_medium=n)\n'
        'for b in (air, glass):\n'
        '    b["rayleigh_mm"] *= 0.5',
        "AssertionError", id="gaussian-rayleigh",
    ),
    pytest.param(
        "fabry_perot_response", 1, 'fp = cavityoptics.fabry_perot_response(L_m, 1550.0, itm_transmittance=T, etm_transmittance=T)',
        'fp = cavityoptics.fabry_perot_response(L_m / 2, 1550.0, itm_transmittance=T, etm_transmittance=T)',
        "AssertionError", id="etalon-length",
    ),
    pytest.param(
        "fabry_perot_response", 2, 'fp = cavityoptics.fabry_perot_response(L_m, 1064.0, itm_transmittance=T, etm_transmittance=T)',
        'fp = cavityoptics.fabry_perot_response(L_m / 2, 1064.0, itm_transmittance=T, etm_transmittance=T)',
        "AssertionError", id="linewidth-length",
    ),
    pytest.param(
        "fabry_perot_response", 3, 'fp = cavityoptics.fabry_perot_response()',
        'fp = cavityoptics.fabry_perot_response(length_m=3900.0)',
        "AssertionError", id="aligo-length",
    ),
    pytest.param(
        "fabry_perot_response", 3, 'fp = cavityoptics.fabry_perot_response()',
        'fp = cavityoptics.fabry_perot_response(etm_transmittance=5e-5)',
        "AssertionError", id="aligo-end-mirror",
    ),
    pytest.param(
        "laser_line_center_gauss", 1, 'r = lightsection.laser_line_center_gauss(image, half_window=2)',
        'r = lightsection.laser_line_center_gauss(image, half_window=2)\n'
        'r["sigma_px"] *= 1.000005',
        "AssertionError", id="gauss-sigma-offset",
    ),
    pytest.param(
        "laser_line_center_gauss", 1, 'r = lightsection.laser_line_center_gauss(image, half_window=2)',
        'r = lightsection.laser_line_center_gauss(image, half_window=2)\n'
        'r["sigma_px"] = r["sigma_px"][:0]',
        "AssertionError", id="gauss-sigma-empty",
    ),
    pytest.param(
        "laser_line_center_steger", 1, 'predicted = true_rows - delta ** 3 / (S2 - delta ** 2)       # 閉形式 / closed form',
        'predicted = true_rows + delta ** 3 / (S2 - delta ** 2)',
        "AssertionError", id="steger-Newton-sign",
    ),
    pytest.param(
        "laser_line_center_steger", 2, 'r = lightsection.laser_line_center_steger(image, sigma=2.0)',
        'r = lightsection.laser_line_center_steger(image, sigma=2.0)\n'
        'r["ny"][:] = 1.0',
        "AssertionError", id="steger-normal",
    ),
    pytest.param(
        "light_section_profile", 1, 'P = lightsection.light_section_profile(centers, rig)',
        'P = lightsection.light_section_profile(centers, rig)\n'
        'P[:, 0] *= -1',
        "AssertionError", id="profile-X-sign",
    ),
    pytest.param(
        "light_section_profile", 2, 'image = lightsection.light_section_render(rig, np.column_stack([x, h]), sampling="pixel")',
        'image = lightsection.light_section_render(rig, np.column_stack([x, h]), sampling="point")',
        "AssertionError", id="profile-point-samples",
    ),
    pytest.param(
        "light_section_profile", 2, 'image = lightsection.light_section_render(rig, np.column_stack([x, h]), sampling="pixel")',
        'image = lightsection.light_section_render(rig, np.column_stack([x, h]), sampling="pixel", line_sigma_px=0.5)',
        "AssertionError", id="profile-narrow-line",
    ),
    pytest.param(
        "light_section_render", 1, 'image = lightsection.light_section_render(rig, np.column_stack([x, np.zeros_like(x)]), line_sigma_px=1.5)',
        'image = lightsection.light_section_render(rig, np.column_stack([x, np.zeros_like(x)]), line_sigma_px=1.5)\n'
        'image[:] = 1.0',
        "AssertionError", id="render-uniform",
    ),
    pytest.param(
        "light_section_rig", 1, 'rig = lightsection.light_section_rig(theta_deg=30.0, standoff_mm=200.0, focal_px=2000.0, image_shape=(480, 640))',
        'rig = lightsection.light_section_rig(theta_deg=30.0, standoff_mm=200.0, focal_px=2000.0, image_shape=(480, 640))\n'
        'rig["R"][0, :] *= -1',
        "AssertionError", id="rig-reflection",
    ),
    pytest.param(
        "speckle_field", 1, 'I = coherent.speckle_field(shape=(512, 512), cutoff=0.125, seed=1)',
        'I = coherent.speckle_field(shape=(512, 512), cutoff=0.125, seed=1)\n'
        'I *= 2.0',
        "AssertionError", id="speckle-intensity-scale",
    ),
    pytest.param(
        "speckle_field", 1, 'I = coherent.speckle_field(shape=(512, 512), cutoff=0.125, seed=1)',
        'I = coherent.speckle_field(shape=(512, 512), cutoff=0.125, n_patterns=2, seed=1)',
        "AssertionError", id="speckle-pattern-count",
    ),
    pytest.param(
        "speckle_reduction", 2, 'cutoff = 0.25',
        'cutoff = 0.125',
        "AssertionError", id="speckle-cutoff",
    ),
    pytest.param(
        "speckle_statistics", 1, 'I = coherent.speckle_field(shape=(512, 512), cutoff=cutoff, seed=5)',
        'I = coherent.speckle_field(shape=(512, 512), cutoff=2 * cutoff, seed=5)',
        "AssertionError", id="speckle-grain-scale",
    ),
    pytest.param(
        "triangulation_speckle_limit", 1, 'r = coherent.triangulation_speckle_limit(wavelength_um=lam, sin_u_obs=su, sin_theta=st, contrast=1.0)',
        'r = coherent.triangulation_speckle_limit(wavelength_um=lam / 2, sin_u_obs=su, sin_theta=st, contrast=1.0)',
        "AssertionError", id="triangulation-wavelength",
    ),
    pytest.param(
        "triangulation_speckle_limit", 2, 'blue = coherent.triangulation_speckle_limit(0.405, 0.05, 0.5, contrast=C4)',
        'blue = coherent.triangulation_speckle_limit(0.405, 0.05, 0.5, contrast=C4)\n'
        'for color in (red, blue):\n'
        '    color["delta_z_um"] *= 2.0',
        "AssertionError", id="triangulation-height-scale",
    ),
    pytest.param(
        "grating_wavelengths", 1, 'lam = matappear.grating_wavelengths(pitch_um=1.6, sin_in=0.0, sin_out=np.array([0.3, 0.5]), orders=(1, 2))',
        'lam = matappear.grating_wavelengths(pitch_um=1.6, sin_in=0.0, sin_out=np.array([0.3, 0.5]), orders=(1, 2))\n'
        'lam += 0.002',
        "AssertionError", id="cd-wavelength-offset",
    ),
    pytest.param(
        "thin_film_reflectance", 1, 'R = matappear.thin_film_reflectance([450.0, 550.0, 650.0], thickness_nm=0.0, n_film=1.38, n_sub=1.5)',
        'R = matappear.thin_film_reflectance([450.0, 550.0, 650.0], thickness_nm=0.0, n_film=1.38, n_sub=1.5)\n'
        'R = R[:0]',
        "AssertionError", id="bare-film-empty",
    ),
    pytest.param(
        "thin_film_reflectance", 1, 'R = matappear.thin_film_reflectance([450.0, 550.0, 650.0], thickness_nm=0.0, n_film=1.38, n_sub=1.5)',
        'R = matappear.thin_film_reflectance([450.0, 550.0, 650.0], thickness_nm=0.0, n_film=1.38, n_sub=1.5)\n'
        'R *= 1.000005',
        "AssertionError", id="bare-film-scale",
    ),
    pytest.param(
        "thin_film_reflectance", 2, 'R = matappear.thin_film_reflectance([450.0, 550.0, 650.0], thickness_nm=550.0 / (4 * n_film), n_film=n_film, n_sub=1.5)',
        'R = matappear.thin_film_reflectance([450.0, 550.0, 650.0], thickness_nm=3 * 550.0 / (4 * n_film), n_film=n_film, n_sub=1.5)',
        "AssertionError", id="ar-thickness",
    ),
    pytest.param(
        "thin_film_reflectance", 2, 'R = matappear.thin_film_reflectance([450.0, 550.0, 650.0], thickness_nm=550.0 / (4 * n_film), n_film=n_film, n_sub=1.5)',
        'R = matappear.thin_film_reflectance([450.0, 550.0, 650.0], thickness_nm=550.0 / (4 * n_film), n_film=n_film, n_sub=1.5)\n'
        'R[1] = -1.0',
        "AssertionError", id="ar-negative",
    ),
    pytest.param(
        "thin_film_reflectance", 3, 'R = matappear.thin_film_reflectance(lam, thickness_nm=d, n_film=n, n_sub=1.0)',
        'R = matappear.thin_film_reflectance(lam, thickness_nm=d, n_film=n, n_sub=1.0)\n'
        'R *= 1.000005',
        "AssertionError", id="soap-film-scale",
    ),
    pytest.param(
        "wave_grating_orders", 1, 't = mathops.wave_grating_orders(pitch_um=1.6, wavelength_nm=550.0, sin_in=0.0, orders=(-3, -2, -1, 1, 2, 3))',
        't = mathops.wave_grating_orders(pitch_um=1.6, wavelength_nm=550.0, sin_in=0.0, orders=(-3, -2, -1, 1, 2, 3))\n'
        't["angle_deg"] = t["angle_deg"][:0]',
        "AssertionError", id="grating-angles-empty",
    ),
    pytest.param(
        "wave_grating_orders", 3, 't = mathops.wave_grating_orders(pitch_um=d, wavelength_nm=lam, sin_in=s_in, orders=(1, 2))',
        't = mathops.wave_grating_orders(pitch_um=d, wavelength_nm=lam, sin_in=s_in, orders=(1, 2))\n'
        't["sin_out"] = t["sin_out"][:0]',
        "AssertionError", id="grating-sines-empty",
    ),
    pytest.param(
        "wave_grating_orders", 3, 'import mathops',
        'import mathops\n'
        'forward = mathops.wave_grating_orders\n'
        'inverse = matappear.grating_wavelengths\n'
        'mathops.wave_grating_orders = lambda **kw: forward(**dict(kw, pitch_um=1.1 * kw["pitch_um"]))\n'
        'matappear.grating_wavelengths = lambda pitch, *args, **kw: inverse(1.1 * pitch, *args, **kw)',
        "AssertionError", id="grating-shared-pitch",
    ),
    pytest.param(
        "czerny_turner_design", 1, '                                     incidence_deg=9.0, collimator_f_mm=52.083, detector_length_mm=28.672)',
        '                                     incidence_deg=19.0, collimator_f_mm=52.083, detector_length_mm=28.672)',
        "AssertionError", id="czerny-camera-incidence",
    ),
    pytest.param(
        "czerny_turner_design", 2, 'D = gratingspec.czerny_turner_design()',
        'D = gratingspec.czerny_turner_design(incidence_deg=19.0)',
        "AssertionError", id="czerny-centre-incidence",
    ),
    pytest.param(
        "grating_dispersion", 1, 'g = gratingspec.grating_dispersion(G, lam, alpha, m, focal_length_mm=f, illuminated_width_mm=25.0)',
        'g = gratingspec.grating_dispersion(G, lam, alpha, m, focal_length_mm=f, illuminated_width_mm=25.0)\n'
        'g["angular_dispersion_deg_per_nm"] = g["angular_dispersion_rad_per_nm"]',
        "AssertionError", id="dispersion-degrees",
    ),
    pytest.param(
        "spectrometer_bandpass", 1, 'B = gratingspec.spectrometer_bandpass(D, slit_width_um=25.0, pixel_um=14.0, input_na=0.1)',
        'B = gratingspec.spectrometer_bandpass(D, slit_width_um=25.0, pixel_um=14.0, input_na=0.1)\n'
        'B.update(slit_limited_nm=np.array([]), fwhm_nm=np.array([]))',
        "AssertionError", id="bandpass-slit-empty",
    ),
    pytest.param(
        "spectrometer_bandpass", 1, 'B = gratingspec.spectrometer_bandpass(D, slit_width_um=25.0, pixel_um=14.0, input_na=0.1)',
        'B = gratingspec.spectrometer_bandpass(D, slit_width_um=25.0, pixel_um=14.0, input_na=0.1)\n'
        'B["fwhm_nm"] = B["slit_limited_nm"].copy()',
        "AssertionError", id="bandpass-no-convolution",
    ),
    pytest.param(
        "spectrometer_bandpass", 2, 'B = gratingspec.spectrometer_bandpass(D, slit_width_um=0.0, pixel_um=0.0, input_na=0.1)',
        'B = gratingspec.spectrometer_bandpass(D, slit_width_um=0.0, pixel_um=0.0, input_na=0.1)\n'
        'B.update(wavelengths_nm=np.array([]), rayleigh_limit_nm=np.array([]))',
        "AssertionError", id="bandpass-rayleigh-empty",
    ),
    pytest.param(
        "spectrometer_bandpass", 2, 'B = gratingspec.spectrometer_bandpass(D, slit_width_um=0.0, pixel_um=0.0, input_na=0.1)',
        'B = gratingspec.spectrometer_bandpass(D, slit_width_um=0.0, pixel_um=0.0, input_na=0.1)\n'
        'B["fwhm_nm"] = B["rayleigh_limit_nm"].copy()',
        "AssertionError", id="bandpass-fwhm-is-rayleigh",
    ),
    pytest.param(
        "chromatic_confocal_probe", 1, 'import chromconf',
        'import chromconf\n'
        'import raytrace as RT\n'
        'original = RT.paraxial_trace\n'
        'def shift_bfl(*args, **kwargs):\n'
        '    result = original(*args, **kwargs)\n'
        '    return dict(result, bfl=result["bfl"] + 0.1)\n'
        'RT.paraxial_trace = shift_bfl',
        "AssertionError", id="confocal-shared-bfl",
    ),
    pytest.param(
        "chromatic_confocal_probe", 1, 'probe = chromconf.chromatic_confocal_probe(wl_min_nm=450.0, wl_max_nm=700.0, n_points=26)',
        'probe = chromconf.chromatic_confocal_probe(wl_min_nm=450.0, wl_max_nm=700.0, n_points=26)\n'
        'for key in ("wavelength_nm", "paraxial_um"):\n'
        '    probe[key] = probe[key][:1]',
        "AssertionError", id="confocal-single-bfl",
    ),
    pytest.param(
        "chromatic_confocal_probe", 2, 'probe = chromconf.chromatic_confocal_probe()',
        'probe = chromconf.chromatic_confocal_probe()\n'
        'for key in ("wavelength_nm", "na", "calibration_um", "fwhm_closed_um"):\n'
        '    probe[key] = probe[key][:1]\n'
        'probe["range_um"] = 0.0',
        "AssertionError", id="confocal-single-calibration",
    ),
    pytest.param(
        "chromatic_confocal_readout", 2, 'probe = chromconf.chromatic_confocal_probe()',
        'probe = chromconf.chromatic_confocal_probe()\n'
        'plate_g = chromconf._plate_g\n'
        'chromconf._plate_g = lambda n, na: 2.0 * plate_g(n, na)',
        "AssertionError", id="confocal-shared-plate-factor",
    ),
    pytest.param(
        "confocal_axial_response", 1, 'r = chromconf.confocal_axial_response(-20.0, 20.0, 801, lam_um * 1e3, na)',
        'r = chromconf.confocal_axial_response(-20.0, 20.0, 801, lam_um * 1e3, na)\n'
        'r[:] = (0.0, 1.0)',
        "AssertionError", id="axial-collapsed-grid",
    ),
    pytest.param(
        "oct_ascan", 2, 'import octscan',
        'import octscan\n'
        'octscan._sd_grid = lambda *args: (750.0, 930.0)',
        "AssertionError", id="oct-shared-band",
    ),
    pytest.param(
        "oct_design", 1, 'd = octscan.oct_design(center_nm=840.0, bandwidth_nm=50.0, n_pixels=2048, grid="k", n_group=1.4)',
        'd = octscan.oct_design(center_nm=840.0, bandwidth_nm=50.0, n_pixels=2048, grid="k", n_group=1.4)\n'
        'd.update(window_broadening=1.01, axial_resolution_windowed_um=1.01 * d["axial_resolution_um"])',
        "AssertionError", id="oct-hann-scale",
    ),
    pytest.param(
        "oct_design", 2, 'd = octscan.oct_design(840.0, 50.0, 2048, grid="k", beam_waist_um=6.0, n_group=1.5)',
        'd = octscan.oct_design(840.0, 40.0, 2048, grid="k", beam_waist_um=6.0, n_group=1.5)',
        "AssertionError", id="oct-design-band",
    ),
    pytest.param(
        "oct_layer_thickness", 1, 'import octscan',
        'import octscan\n'
        'index_fn = octscan._index_fn\n'
        'def constant_index(material, k0, op):\n'
        '    f, name = index_fn(material, k0, op)\n'
        '    if material in ("PMMA", "POLYCARBONATE"):\n'
        '        n0 = f(np.array([k0]))[0]\n'
        '        return (lambda k: np.full_like(k, n0, dtype=float)), name\n'
        '    return f, name\n'
        'octscan._index_fn = constant_index',
        "AssertionError", id="oct-phase-for-group",
    ),
    pytest.param(
        "oct_layer_thickness", 2, 'thin_scan = ascan(4.0)',
        'thin_scan = ascan(-4.0)',
        "ValueError: oct_interferogram: layers[0].thickness_um must be finite and > 0", id="oct-negative-layer",
    ),
    pytest.param(
        "abcd_trace", 1, 'M = optics.abcd_matrix([("lens", f), ("free", f)])',
        'M = optics.abcd_matrix([("lens", f), ("free", 1.1 * f)])',
        "AssertionError", id="trace-focus-plane",
    ),
    pytest.param(
        "laser_line_center_centroid", 1, 'image = np.exp(-0.5 * ((y - true_rows) / 3.0) ** 2)',
        'image = np.exp(-0.5 * ((y - true_rows - 0.1) / 3.0) ** 2)',
        "AssertionError", id="centroid-shift",
    ),
]
