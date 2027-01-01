"""既存の演算子見本から決定的な入力を作る。Build deterministic cases from repository operator samples."""

from dataclasses import dataclass
from functools import partial
import importlib
import inspect
import os
from pathlib import Path
import random
import sys
from unittest.mock import patch
import zlib

import numpy as np

from tools.conv_fixture_audit import ALGO_GRAPHS, _OPERANDS, parameters


@dataclass
class Target:
    fn: object
    mode: str
    name: str
    kinds: tuple = ()
    out: str = ""
    carrier: str = ""

    @property
    def returns_nothing(self):
        if self.out in {"none", "void"}:
            return True
        try:
            note = inspect.signature(self.fn).return_annotation
        except (TypeError, ValueError):
            return False
        return note is None or note is type(None) or note == "None"


def _declared_kinds(op, *, nary=False):
    """旧タグの sort 名も読む。Read declarations from releases using the earlier sort names."""
    if hasattr(op, "out_kind"):
        return (tuple(op.in_kinds) if nary else (op.in_kind,)), op.out_kind
    return (tuple(op.in_sorts) if nary else (op.in_sort,)), op.out_sort


def inventory():
    """出荷表・公開入口・別実装を列挙する。Enumerate shipped IDs, public entries and alternate implementations."""
    import algo
    import api
    import filters_arith
    import fslib
    import fullseye as fs
    import imgops_nary
    import opassist
    import ops
    import realrun as rr
    import scale
    import unified

    from conv_gate import _realrun_rows

    registry = {op.name: op for op in ops.REGISTRY}
    nary = {op.name: op for op in imgops_nary.build_nary()}
    targets = {}
    for name, op in registry.items():
        kinds, out = _declared_kinds(op)
        targets[f"registry:{name}"] = Target(op.fn, "registry", name, kinds, out)
    for name, op in nary.items():
        kinds, out = _declared_kinds(op, nary=True)
        targets[f"nary:{name}"] = Target(op.fn, "nary", name, kinds, out)
    for module, table in opassist._LEDGERS:
        for name, meta in getattr(importlib.import_module(module), table).items():
            targets[f"ledger:{module}:{name}"] = Target(meta["func"], "ledger", name, tuple(meta["in"]), meta["out"])
    for op in algo.ALGO_REGISTRY:
        targets[f"algo:{op.name}"] = Target(partial(algo.run_algo, op.name), "algo", op.name)
    for name, backends in fslib._REGISTRY.items():
        targets[f"fslib:{name}"] = Target(getattr(fslib, name), "fslib", name)
        for backend, fn in backends.items():
            targets[f"fslib:{name}:{backend}"] = Target(fn, "fslib", name)
    for row in _realrun_rows():
        parts = row.op_id.split(":")
        owner, name = parts[1] if len(parts) == 3 else "", parts[-1]
        carrier = owner if inspect.isclass(getattr(rr, owner, None)) else ""
        targets[row.op_id] = Target(row.function, "realrun", name, carrier=carrier)

    for mod in (fs, api, filters_arith, scale):
        names = set(getattr(mod, "__all__", ())) | {name for name, obj in vars(mod).items()
                                                   if mod is fs or getattr(obj, "__module__", None) == mod.__name__}
        for name in sorted(names):
            if not name.isidentifier() or name.startswith("_"):
                continue
            fn = getattr(mod, name, None)
            if not (inspect.isroutine(fn) or inspect.isclass(fn)):
                continue
            label = f"public:{mod.__name__}:{name}"
            targets[label] = Target(fn, "public", name)
            if inspect.isclass(fn) and fn.__module__.split(".")[0] in {"engine", "graphengine", "problems", "fslib"}:
                for method in sorted(vars(fn)):
                    if not method.startswith("_") and callable(entry := getattr(fn, method)):
                        targets[f"{label}:{method}"] = Target(entry, "public", method, carrier=fn.__name__)

    for space, entries in unified._ensure()._ns.items():
        for name, op in entries.items():
            targets[f"public:unified:{space}:{name}"] = Target(op.func, "public", name)
    # dir() は統合した op を新しい名前だけで見せる。旧名も呼べるので、両方の契約と答えを比べる。
    # dir() shows a merged op under its new name only; the old names still work and stay under test.
    for name in sorted({*dir(fs.op), *(op.name for op in ops.REGISTRY)}):
        op = api.find_op(name)
        if op is not None:
            if name in nary:
                kinds, _ = _declared_kinds(nary[name], nary=True)
                out = op.out_kind if hasattr(op, "out_kind") else op.out_sort
            else:
                kinds, out = _declared_kinds(op)
            targets[f"public:op:{name}"] = Target(getattr(fs.op, name), "op", name, kinds, out)
    ledger_by_fn = {row.fn: row for row in targets.values() if row.mode == "ledger"}
    for name in sorted(dir(fs.ledger)):
        fn = getattr(fs.ledger, name)
        raw = getattr(fn, "raw", None)
        if target := ledger_by_fn.get(raw):
            targets[f"public:ledger:{name}"] = Target(fn, "ledger", target.name, target.kinds, target.out)
    return targets


def groups(targets):
    """両側の同一関数だけを共有するための対応表。Map IDs to their callable for alias reuse."""
    names = {}
    result = {}
    for op_id, target in targets.items():
        fn = target.fn
        identity = (getattr(fn, "__func__", fn), getattr(fn, "__self__", None) if inspect.ismethod(fn) else None)
        try:
            result[op_id] = names.setdefault(identity, op_id)
        except TypeError:
            result[op_id] = op_id
    return result


def seed(key):
    n = zlib.crc32(key.encode("utf-8")) & 0x7fff_ffff
    random.seed(n)
    np.random.seed(n)
    if "cv2" in sys.modules:
        sys.modules["cv2"].setRNGSeed(n)
    if "torch" in sys.modules and hasattr(sys.modules["torch"], "manual_seed"):
        sys.modules["torch"].manual_seed(n)
    return np.random.default_rng(n)


def _image(rng, i):
    y, x = np.mgrid[:17 + 4*i, :25 + 6*i]
    return 0.12 + 0.25*(x/(x.max() + 1)) + 0.28*(y/(y.max() + 1))**2 + 0.28*rng.random(x.shape)


def _points(rng, i):
    return rng.normal(size=(19 + 5*i, 3)) * [0.6, 1.5, 2.4] + [2.5, -3.0, 0.75]


def _rotation(i, n=3):
    angle = 0.17 + 0.16*i
    c, s = np.cos(angle), np.sin(angle)
    result = np.eye(n)
    result[:2, :2] = [[c, -s], [s, c]]
    if n == 4:
        result[:3, 3] = [0.14 + 0.08*i, -0.22, 0.31]
    return result


def _adjacency_mask(i, ndim):
    """面・辺・角の接続が異なる形。Use separated components and face, edge and corner contacts."""
    if ndim == 3:
        volume = np.zeros((7+i, 10+i, 13+i), dtype=bool)
        volume[1:3, 2:5, 3:7] = True
        volume[3, 4, 7] = True
        volume[4, 5, 8] = True
        volume[5+i, 2, 9] = True
        return volume
    mask = np.zeros((11+i, 17+i), dtype=bool)
    mask[:2, 1:4] = mask[2:4, 4:7] = mask[4:7, 7:11+i] = True
    mask[5, 8] = False
    mask[8:10, 11+i:15+i] = True
    if i:
        mask[-2, 2] = True
    return mask


def _event_pair(i):
    y, x = np.mgrid[:11+i, :17+2*i]
    prev = 0.48 + 0.006*x + 0.012*y
    delta = 0.26*(x < 5+i) - 0.23*(x > 10+i) + 0.02*np.cos(y)
    return prev, prev + delta


def _contrast_image(i):
    y, x = np.mgrid[:23+i, :31+2*i]
    image = 0.46 + 0.003*x + 0.002*y
    light = (np.abs(y - (4 + 0.16*x)) < 1.35) & (x > 2+i) & (x < 25)
    dark = (np.abs(y - (18 - 0.09*x)) < 1.65) & (x > 5) & (x < 29+i)
    return image + (0.30 + 0.05*i)*light - (0.25 + 0.04*i)*dark


def _raster_sample(kind, name, rng, i):
    import op_probe

    if name == "blob_count":
        return _adjacency_mask(i, 2)
    if name in op_probe.OP_PROBE_OVERRIDE:
        return op_probe.OP_PROBE_OVERRIDE[name][0]()
    value = op_probe.sample_input(kind, rng, structured=i == 0)
    if kind == "volume" and isinstance(value, np.ndarray) and value.ndim == 3:
        return value[1:, :-2, 2:]
    if kind in {"image", "any", "region", "contour", "color", "rgbimage"} and isinstance(value, np.ndarray):
        if value.ndim >= 2 and value.shape[0] == value.shape[1]:
            value = value[:, :-3]
    return value


_LIVE = frozenset({
    "show", "show_image", "plot", "launch_studio", "open_poc", "camera_open", "open_camera", "acquire_live",
    "start_server", "serve", "connect_comm", "connect", "send_to", "draw_live", "show_point_cloud",
    "list_cameras", "list_devices",
})
# 実データが必要な入口。Entries that require external datasets or executable tools.
_EXTERNAL = frozenset({"tid2013_evaluate", "algo_difftest", "listen", "run_studio", "capture_camera"})
_COST = {
    "n_frames": 4, "n_steps": 12, "steps": 12, "n_iter": 12, "n_electrons": 240,
    "max_electrons": 540, "n_rays": 96, "n_sim": 20, "n_perm": 30, "n_bootstrap": 40,
    "iterations": 12, "max_iter": 20, "num_workers": 1, "threads": 1,
}
_IMAGE_NAMES = {"img", "im", "image", "image1", "image2", "frame1", "frame2", "ref", "mov",
                "gray", "grey", "depth", "rgb", "disp", "mask"}
_POINT_NAMES = {"points", "pts", "xyz", "pointcloud", "cloud", "points3d", "pts3d"}


def check_file_inputs(target, args, kw, folder, sources):
    """読み込み入口には試行内で作ったパスだけを渡す。Require staged inputs at file reader entry points."""
    name = target.name
    if not (name in {"load", "inspection_dataset", "inspection_fixture", "inspect_batch"}
            or name.startswith(("read_", "load_", "open_")) or name.endswith(("_read", "_load", "_open", "_read_csv"))):
        return
    values = parameters(target, args, kw)
    for key in ("path", "filename", "file_path", "source", "src_path", "input_path", "root", "folder", "directory"):
        value = values.get(key)
        if not isinstance(value, (str, Path)) or not value:
            continue
        path = Path(os.path.abspath(value))
        if not path.is_relative_to(folder) or (path != folder and path.relative_to(folder).as_posix() not in sources):
            raise ValueError(f"File fixture for {key} was not created in the case folder: {value}")


class Fixtures:
    """台帳の型プールと既存の専用入力を再利用する。Reuse the ledger type pool and specialized inputs."""

    def __init__(self, targets):
        import chain_fuzz as cf
        import ledger_contracts as lc

        self.cf, self.lc = cf, lc
        self.extra = dict(lc._io_builders(), **lc.probe_builders())
        gens = cf.make_generators()
        self.pools = [{kind: [gen(seed(f"{kind}/{i}"))] for kind, gen in sorted(gens.items())}
                      for i in range(2)]
        self.pools[0]["image2d"] = [_image(seed("ledger/image"), 1)]
        self.pools[0]["points"] = [_points(seed("ledger/points"), 1)]
        self.entries = {target.name: target for key, target in targets.items() if key.startswith("ledger:")}
        self.typed = {inspect.unwrap(target.fn): target for target in self.entries.values()}
        ledger = [(target.name, "", target.kinds, target.out, target.fn) for target in self.entries.values()]
        self.recipes = cf.type_recipes(ledger, gens)

    def _fill(self, kind, i, visited):
        pool = self.pools[i]
        if kind in pool or kind == "any":
            return
        if kind in visited:
            raise ValueError(f"Recursive sample type {kind}")
        for name in self.recipes.get(kind, ()):
            target = self.entries[name]
            if target.out not in pool:
                for dep in target.kinds:
                    self._fill(dep, i, visited | {kind})
                args, kw = self.lc.bind(name, target.fn, target.kinds, pool, self.cf, self.extra)
                value = target.fn(*args, **kw)
                pool[target.out] = [self.cf.ADAPTERS.get(name, lambda value: value)(value)]
        if kind not in pool:
            raise ValueError(f"No synthetic sample for data kind {kind}")

    def _ledger(self, target, rng, i):
        name, fn = target.name, target.fn
        # ファイル付きの型作成器は前の試行の一時パスを再利用しない。
        # File-backed builders must regenerate fixtures inside the current trial.
        caches = ("_FUZZ_TID", "_FUZZ_TCAL")
        if name == "fem_nodes_load":
            caches += ("_FUZZ_SLIP",)
        for cache in caches:
            saved = getattr(self.cf, cache, None)
            if isinstance(saved, dict):
                saved.clear()
        if special := _ledger_fixture(name, inspect.signature(fn), rng, i):
            return special
        if name not in self.extra and name not in self.cf.OP_ARG_BUILDERS:
            for kind in target.kinds:
                self._fill(kind, i, set())
        with patch.object(self.lc, "_rng", return_value=rng):
            args, kw = self.lc.bind(name, fn, target.kinds, self.pools[i], self.cf, self.extra)
        bound = inspect.signature(fn).bind(*args, **kw)
        for key, param in bound.signature.parameters.items():
            value = bound.arguments.get(key, param.default)
            if key == "seed" and value is None:
                bound.arguments[key] = int(rng.integers(1, 2**16))
            if key in _COST and type(value) is int and value > _COST[key]:
                bound.arguments[key] = _COST[key] - i
        return bound.args, bound.kwargs

    def _exercise(self, target, args, kw, i):
        """非自明な変換と別の同型入力を使う。Exercise nontrivial transforms and distinct compatible operands."""
        try:
            bound = inspect.signature(target.fn).bind(*args, **kw)
        except (TypeError, ValueError):
            return args, kw
        for lhs, rhs in _OPERANDS:
            a, b = bound.arguments.get(lhs), bound.arguments.get(rhs)
            if (isinstance(a, np.ndarray) and isinstance(b, np.ndarray) and b.ndim and b.size
                    and b.dtype.kind in "biufc" and np.array_equal(a, b)):
                moved = np.roll(b, 1+i, axis=-1)
                if not np.array_equal(b, moved):
                    bound.arguments[rhs] = moved
        for index, (name, value) in enumerate(bound.arguments.items()):
            if (name in {"R", "R1", "R2", "R_est", "R_true", "R_gt", "H", "T", "pose", "transform"}
                    and isinstance(value, np.ndarray) and value.shape in {(3, 3), (4, 4)}
                    and np.array_equal(value, np.eye(len(value)))
                    and getattr(target.fn, "__module__", "") not in {"kalman", "spc", "control"}):
                bound.arguments[name] = _rotation(i + index, len(value))
            elif name in {"pose", "estimate", "truth"} and isinstance(value, (list, tuple)) and len(value) == 2:
                R, t = value
                if isinstance(R, np.ndarray) and R.shape == (3, 3) and np.array_equal(R, np.eye(3)):
                    bound.arguments[name] = type(value)((_rotation(i + index), t))
        return bound.args, bound.kwargs

    def alternates(self, target, args, kw):
        """同じ見本でも別の有効値を試す。Try a different setting when the standard cases coincide or refuse."""
        if target.mode == "algo":
            return
        bound = inspect.signature(target.fn).bind(*args, **kw)

        def replace(key, value):
            updated = inspect.BoundArguments(bound.signature, bound.arguments | {key: value})
            return updated.args, updated.kwargs

        knobs = ("a", "b", "sigma", "radius", "threshold", "angle", "angle_deg", "min_area", "seed",
                 "iterations", "max_iter", "spacing", "pitch", "scale", "gain", "offset", "hi", "fps",
                 "normalize", "weighted", "holes", "signed", "keepdims")
        for key in knobs:
            if key not in bound.signature.parameters:
                continue
            value = bound.arguments.get(key, bound.signature.parameters[key].default)
            if type(value) is int and (0 <= value if key == "seed" else 0 < value) and value < 2**30:
                yield replace(key, value + 1)
            elif type(value) is float and np.isfinite(value):
                changed = (0.82*value + 0.08) if 0.0 <= value <= 1.0 else 0.89*value
                if changed != value:
                    yield replace(key, changed)
            elif type(value) is bool:
                yield replace(key, not value)
        for key, value in bound.arguments.items():
            if isinstance(value, np.ndarray) and value.dtype.kind == "f" and value.size and np.isfinite(value).all():
                slope = np.linspace(0.01, 0.08, value.shape[-1] if value.ndim else 1)
                changed = np.asarray(0.91*value + (slope if value.ndim else slope[0]), dtype=value.dtype)
                yield replace(key, changed)
            elif isinstance(value, np.ndarray) and value.ndim and value.dtype.kind in "biu":
                changed = np.roll(value, 1, axis=-1)
                if not np.array_equal(value, changed):
                    yield replace(key, changed)

    def case(self, target, op_id, i):
        """一つの呼び出しまたは理由付きの構築エラー。Build one call or raise a reasoned fixture error."""
        from algo_difftest import holdout_for

        rng = seed(f"{op_id}/{i}/fixture")
        name, mode = target.name, target.mode
        if name in _LIVE:
            raise ValueError("Needs a live window, device or service")
        if name in _EXTERNAL:
            raise ValueError("Needs an external data set or executable tool")
        if mode == "algo":
            return _algorithm_case(name, holdout_for, i)
        if mode == "ledger":
            args, kw = self._ledger(target, rng, i)
        elif mode in {"registry", "op", "nary"}:
            return self._operator(target, rng, i)
        elif mode == "realrun":
            args, kw = self._bind(target, _realrun_values(target, rng, i), rng, i)
        elif existing := self.typed.get(inspect.unwrap(target.fn)):
            args, kw = self._ledger(Target(target.fn, "ledger", existing.name, existing.kinds, existing.out), rng, i)
        else:
            args, kw = self._public(target, rng, i)
        return self._exercise(target, args, kw, i)

    @staticmethod
    def plain_cases(target):
        """Extra cases of an operator on one picture: one level, grey and colour / 一色の絵(灰色とカラー)の追加の例。"""
        return (4, 5) if target.mode == "op" and tuple(target.kinds) == ("image",) else ()

    @staticmethod
    def plain(target, i):
        return (np.full((40, 48) if i == 4 else (40, 48, 3), 0.3), 0.31, 0.63), {"fast": False, "on_error": "raise"}

    def _operator(self, target, rng, i):
        name, mode = target.name, target.mode
        a, b = ((0.31, 0.63), (0.71, 0.42))[i]
        nary = mode == "nary" or len(target.kinds) > 1
        if nary:
            image = _image(rng, i)
            inputs = [(_image(rng, i) if kind == "image" else (image > 0.45 + 0.1*j).astype(float))
                      for j, kind in enumerate(target.kinds)]
            if name == "convol_image":
                inputs[1] = np.array([[0., 0., 0.], [1., 2., -i], [0., i, 1.]])
            if name == "div_image":
                # 除算床の両側を通す。Exercise both sides of the denominator floor without clipping.
                inputs[0][0, :4] = [1e-5, 5e-4, 0.001, 0.025]
                inputs[1][0, :4] = [0., 2e-4, 2e-3, 0.15]
            if mode == "nary":
                return (inputs, a, b), {}
            value = inputs
        else:
            if name in {"ptile_threshold", "sigma_threshold"}:
                value, b = _contrast_image(i), (0.19, 0.57)[i]
            else:
                value = _raster_sample(target.kinds[0], name, rng, i)
            if value is None:
                raise ValueError(f"No registry sample for {target.kinds[0]}")
        kwargs = {"fast": False, "on_error": "raise"} if mode == "op" else {}
        if name == "blob_count" and "connectivity" in inspect.signature(target.fn, follow_wrapped=False).parameters:
            kwargs["connectivity"] = (4, 8)[i]
        return (value, a, b), kwargs

    def _bind(self, target, values, rng, i):
        bound = inspect.signature(target.fn).bind_partial()
        for key, param in bound.signature.parameters.items():
            if param.kind is param.VAR_POSITIONAL and key in values:
                bound.arguments[key] = tuple(values[key])
                continue
            if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
                continue
            if key in values:
                bound.arguments[key] = values[key]
            elif param.default is inspect.Parameter.empty:
                hint = self.cf.OP_PARAM_HINTS.get((target.name, key)) or self.cf.PARAM_HINTS.get(key)
                if hint is not None:
                    bound.arguments[key] = hint(rng)
                elif param.annotation in (float, "float"):
                    bound.arguments[key] = 0.35 + 0.2*i
                elif param.annotation in (int, "int"):
                    bound.arguments[key] = 2 + i
                elif param.annotation in (bool, "bool"):
                    bound.arguments[key] = bool(i)
                else:
                    raise ValueError(f"No fixture for required parameter {key}")
        return bound.args, bound.kwargs

    def _public(self, target, rng, i):
        import fslib
        import fullseye as fs

        image = _image(rng, i)
        other = _image(rng, i)
        points = _points(rng, i)
        module = getattr(target.fn, "__module__", "")
        signal = np.sin(np.linspace(0.19, 19.4 + i, 128 + 32*i)) + 0.17*rng.random(128 + 32*i)
        values = {name: image.copy() for name in _IMAGE_NAMES}
        values.update(image2=other, frame2=other, mov=other, im1=image, im2=other,
                      img1=image, img2=other, reference=image, moving=other, y=other)
        values.update({name: points.copy() for name in _POINT_NAMES})
        values.update(rows=points[:, 0], cols=points[:, 1], row=4.3 + i, col=6.7 + i, center=(3.8, 6.2 + i),
                      labels=(image > 0.44).astype(np.int32) + (image > 0.65), rgb=np.stack(
                          (image, image[::-1], image[:, ::-1]*0.72), axis=-1),
                      images=[image, image[::-1]], frames=np.stack([image, image[::-1], image[:, ::-1]]),
                      signal=signal, rate=128 + 32*i, fs=128 + 32*i, seq=[4, 7, -2, 2+i, 2],
                      threshold=0.4 + 0.1*i, sigma=0.7 + 0.4*i, radius=2+i, theta=0.21 + 0.13*i,
                      weights=np.linspace(0.6, 1.7, len(points)))
        values.update(_public_values(target.name, image, i))
        if target.name == "blob_count":
            values["v"] = _adjacency_mask(i, 2)
            if "connectivity" in inspect.signature(target.fn, follow_wrapped=False).parameters:
                values["connectivity"] = (4, 8)[i]
        if target.name in {"simulate_events", "event_count", "event_image"}:
            values["prev"], values["nxt"] = _event_pair(i)
            values.update(thr=0.12 + 0.06*i, polarity=("signed", "both")[i])
        if any(tag in module for tag in ("acoustics", "dsp", "func1d", "signal1d")):
            values.update(x=signal, y=signal[::-1], t=np.arange(len(signal))*0.007, data=signal, samples=signal)
        if module in {"camera", "twoview", "mvgeom", "camcalib", "camgeom"}:
            K = np.array([[33., 0., 12.6], [0., 41.2, 8.7], [0., 0., 1.]])
            P = points.copy()
            P[:, 2] += 12
            R, t = _rotation(i), np.array([0.4, i+0.2, 0.5])
            camera = P @ R.T + t
            uv = (camera @ K.T)[:, :2] / camera[:, 2:3]
            values.update(K=K, P=P, X=P, x=uv, uv=uv, uv1=uv, uv2=uv+[0.8, -0.4],
                          pixels=uv, object_points=P, image_points=uv, R=R, t=t)
        if target.carrier == "FullseyeEngine":
            values.update(self=fs.FullseyeEngine(values["stages"]), index=i, stage=0)
        elif target.carrier == "FullseyeGraph":
            values.update(self=fs.FullseyeGraph())
        if target.mode == "fslib" or module == "fslib":
            region = fslib.Region(_adjacency_mask(i, 2))
            values.update(im=fslib.FImage(image), img=fslib.FImage(image), image=fslib.FImage(image),
                          reg=region, objs=fslib.connection_opts(region, neighborhood=4+4*i), neighborhood=4+4*i,
                          lo=0.25 + 0.13*i, hi=0.64 + 0.1*i)
        if inspect.isclass(target.fn) and issubclass(target.fn, Exception):
            return (f"Synthetic diagnostic {i}",), {}
        return self._bind(target, values, rng, i)


def _algorithm_case(name, holdout_for, i):
    if name in ALGO_GRAPHS:
        # 探索の前後両向きで端点を渡す。Store edges both along and against traversal.
        route = [0, 3, 1, 4, 2] if not i else [4, 2, 0, 3, 1, 5]
        edges = [(b, a, j+2+i) if j % 3 == 2 else (a, b, j+2+i)
                 for j, (a, b) in enumerate(zip(route, route[1:]))]
        if name == "graph_component_count" and i:
            edges.pop()
        elif name in {"graph_dijkstra", "graph_mst_weight"}:
            edges.append((route[-1], route[1], 1+i))
        packed = [float(len(route)), float(len(edges))]
        if name == "graph_dijkstra":
            packed.append(float(route[0]))
        packed.extend(float(value) for edge in edges for value in edge)
        return (packed,), {}
    cases = holdout_for(name, seed=106)
    if not cases:
        raise ValueError("No repository holdout for this algorithm")
    return (cases[(2+i) % len(cases)],), {}


def _volume_half(value):
    """直列化できるタイル処理。A serializable tile callback."""
    return value * 0.5


def _ledger_fixture(name, signature, rng, i):
    if name == "ae_read_csv":
        samples = 32768 + np.rint((5700 + 1200*i) * np.sin(np.arange(53 + 20*i) / (3.1 + i))).astype(int)
        path = Path.cwd() / "acoustic.csv"
        path.write_text("header,0\n" * 12 + "".join(f"{sample}\n" for sample in samples), encoding="utf-8")
        return (path,), {}
    if name == "particle_size_read":
        from grind import particle_size_dx, particle_size_synth

        psd = particle_size_synth(72.0 + 13*i, 0.41 + 0.08*i)
        header = f"Sample Name,synthetic\nDx (50),{particle_size_dx(psd):.17g}\nSizeClasses(um),VolumeDensity(%)\n"
        path = Path.cwd() / "particle-size.csv"
        path.write_text(header + "".join(f"{x:.17g},{v:.17g}\n" for x, v in zip(psd["edges"], psd["volume"])),
                        encoding="utf-8")
        return (path,), {}
    if name in {"read_audio", "read_wav"}:
        from dsp import write_wav

        n, rate = 480 + 96*i, 8000 + 4000*i
        t = np.arange(n) / rate
        write_wav("source.wav", 0.37*np.sin(2*np.pi*(331+i*41)*t) + 0.18*np.cos(2*np.pi*940*t), rate)
        return ("source.wav",), {}
    if name == "istft":
        from acoustics import stft

        t = np.linspace(0.16, 12.5, 128+64*i)
        return (stft(np.cos(t) + 0.21*np.sin(7.3*t), rate=128, win=24+8*i),), {}
    if name == "vol_tiled_map":
        volume = rng.random((9+i, 13+i, 18+i))
        return (volume, _volume_half), {"tile": 6+i, "overlap": 2}
    if name in {"vol_rle_components", "vol_label", "label_components", "region_props", "largest_component",
                "filter_by_volume", "vol_boundary", "vol_boundary_points", "vol_euler_number"} and (
                    "connectivity" in signature.parameters):
        extra = {"min_voxels": 2+i} if name == "filter_by_volume" else {}
        return (_adjacency_mask(i, 3),), {"connectivity": (6, 26)[i], **extra}
    if name in {"blob_label", "blob_seeds", "blob_count_interval", "region_select_in", "region_select_at"} and (
            "connectivity" in signature.parameters):
        mask = _adjacency_mask(i, 2)
        data = {"region_select_in": (mask, (0, 0, *mask.shape)), "blob_label": (mask,),
                "blob_seeds": (mask.astype(float), 0.24 + 0.1*i),
                "blob_count_interval": (mask,), "region_select_at": (mask,)}
        extra = {"row": 2+i, "col": 5} if name == "region_select_at" else {}
        return data[name], {"connectivity": (4, 8)[i], **extra}
    if name in {"simulate_events", "event_count", "event_image"}:
        extra = {"polarity": ("signed", "both")[i]} if name == "event_image" else {}
        return _event_pair(i), {"thr": 0.12 + 0.06*i, **extra}
    if name in {"ptile_threshold", "sigma_threshold", "line_defects", "scratch_regions"} and (
            "polarity" in signature.parameters):
        light = "light" if name in {"line_defects", "scratch_regions"} else "bright"
        extra = {"p": 0.05 + 0.03*i} if name == "ptile_threshold" else {}
        return (_contrast_image(i),), {"polarity": (light, "dark")[i], **extra}
    if name == "vol_edge_probe":
        z, y, x = np.mgrid[:9+i, :11, :25+i]
        volume = 0.34 + 0.01*z + 0.006*y + 0.47*((x > 5+i) & (x < 15+i)) - 0.17*(x > 19+i)
        return (volume, (4, 5, 1), (4, 5, 23+i)), {"threshold": 0.06, "polarity": ("positive", "negative")[i]}
    if name == "gaussians_to_voxel" and "means" in signature.parameters:
        means = rng.uniform([0.2, -1.1, 0.2], [1.15, 1.4, 2.1], (7+i, 3))
        scales = rng.uniform(0.18, 0.46, means.shape)
        return (means, scales, rng.uniform(0.35, 0.96, len(means)), 11+i,
                ((0., -1.3, 0.), (1.5, 1.6, 2.4))), {}
    if name == "pose_error":
        d = 0.19 + 0.23*i
        c, s = np.cos(d), np.sin(d)
        R = np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])
        est = (R, np.array([1.3 + i, -2.1, 4.5]))
        truth = (_rotation(i + 2), np.array([0.2, -0.8, 2.3]))
        return ((*est, *truth) if "R_est" in signature.parameters else (est, truth)), {}
    if name == "mueller_checks":
        c, s = np.cos(0.37 + 0.25*i), np.sin(0.37 + 0.25*i)
        return (np.array([[1., 0., 0., 0.], [0., 1., 0., 0.], [0., 0., c, s], [0., 0., -s, c]]),), {}
    if name == "pose_to_matrix":
        return ((_rotation(i), np.array([0.1 + 0.15*i, -0.05, 3.0])),), {}
    return None


def _public_values(name, image, i):
    stages = [("gaussian" if i else "invert", 0.33 + 0.1*i, 0.51)]
    data_kind = "image" if i else "region"
    op = "threshold" if i else "invert"
    algo = "quicksort" if i else "heapsort"
    val = -3.5 - i
    env = {"fullseye_data_kind": "feature", "version": 1, "payload": {"value": val}}
    path = "fixture.json"
    if name in {"read_image", "inspection_fixture", "inspect_batch"}:
        path = "fixture.pgm"
        h, w = image.shape
        Path(path).write_bytes(f"P5\n{w} {h}\n255\n".encode() + (image * 255).astype(np.uint8).tobytes())
    elif name in {"load_json", "load", "load_pipeline", "load_pipeline_text"}:
        import json

        doc = {"stages": stages} if name != "load_json" else env
        Path(path).write_text(json.dumps(doc), encoding="utf-8")
    args = {
        "apply": {"name": op, "a": 0.25 + 0.2*i, "b": 0.78, "on_error": "raise", "fast": False},
        "run_pipeline": {"stages": stages, "on_error": "raise", "fast": False},
        "find_algo": {"name": algo},
        "run_algo": {"name": algo, "seq": [3, -4, i, 1, 20]},
        "algo_to_python": {"name": algo},
        "algo_to_c": {"name": algo},
        "from_pairs": {"inputs": [image, image[::-1]], "targets": [val, 7], "in_sort": data_kind},
        "FullseyeEngine": {"stages": stages},
        "from_ops": {"ops": stages[0][0], "a": 0.32 + 0.15*i},
        "from_dict": {"d": {"stages": stages}},
        "get_system": {"name": "border_mode" if i else "extra_checks"},
        "set_system": {"name": "extra_checks", "value": "on" if i else "off"},
        "process_tiled": {"fn": __import__("ops").RT["invert"], "tile": 9 + i},
        "process_tiled_mt": {"fn": __import__("ops").RT["invert"], "tile": 9 + i, "workers": 1},
        "process_tiled_memmap": {"fn": __import__("ops").RT["invert"], "tile": 9 + i},
    }
    values = {"x": image, "X": image, "value": val, "v": val, "arr": image, "array": image,
              "name": op, "path": path, "filename": path, "source": path, "out_path": "out.png",
              "data_kind": data_kind, "in_kind": data_kind, "out_kind": data_kind, "from_kind": data_kind,
              "to_kind": "region", "shape": image.shape, "query": op, "env": env, "device": "cpu",
              "stages": stages, "keys": ("border_mode",), "tile": 9 + i}
    if name in {"to_jsonable", "to_json", "to_markdown", "json_block", "save_json"}:
        values.update(data_kind="feature", path="out.json")
    if name in {"from_json", "from_json_lines", "extract_json", "is_envelope", "as_value"}:
        document = __import__("json").dumps(env)
        values.update(text=document, s=document, obj=env, v=env, value=env, data=env)
    if name == "write_image":
        values.update(path="out.png", filename="out.png")
    if name == "apply_json":
        values.update(image_json=__import__("fullseye").to_json(image, "image"))
    return values | args.get(name, {})


def _realrun_values(target, rng, i):
    import realrun as rr

    name = target.name
    connectivity = "connectivity" in inspect.signature(target.fn).parameters
    three_d = name in {"convex_hull3", "hull_volume", "iso_surface", "surface_area", "surface_area_crofton",
                       "mean_breadth", "sphericity", "sphericity_crofton", "intrinsic_volumes", "slice_at", "project",
                       "to_volrle", "from_volrle"}
    mask = _adjacency_mask(i, 3 if three_d else 2) if connectivity else None
    shape = mask.shape if connectivity else (7+i, 9+i, 12+i) if three_d else (11+i, 17+i)
    ndim = len(shape)
    frame = rr.Frame.make(ndim, pitch=(0.7+i*0.4, 1.25, 2.3)[:ndim], origin=(-3.5, 4.2, 1.)[:ndim])
    indices = np.indices(shape)
    if mask is None:
        mask = (sum((grid - (2+j))**2 / (3+j)**2 for j, grid in enumerate(indices)) < 1)
    other_mask = np.roll(mask, 2+i, axis=-1)
    a = rr.RunSet.from_dense(mask, frame=frame, native="off")
    b = rr.RunSet.from_dense(other_mask, frame=frame, native="off")
    family = rr.RunFamily.from_runsets([a, b])
    image = rng.random(shape)
    se = rr.disc(2+i) if ndim == 2 else rr.sphere(ndim, 2+i)
    point = tuple(2.39+j for j in range(ndim))
    extent = tuple((0, n) for n in shape)
    verts = np.array([[1.25, -0.5], [4., 1.2], [3.1, 4.5], [-1., 2.6+i]])
    domain = rr.DomainImage(image, a)
    carriers = dict(RunSet=a, RunFamily=family, Frame=frame, StructElem=se, DomainImage=domain)
    region = {"X": a, "Y": b, "F": family, "R": a, "A": a, "B": b, "a": a, "b": b, "X1": a, "X2": b,
              "region": a, "regions": [a, b], "runsets": [a, b], "marker": a, "seed": a, "image": domain,
              "img": domain, "domain": a, "allowed": a, "other": b, "se": se, "element": se, "families": [family, family]}
    vals = {"self": carriers.get(target.carrier), "ndim": ndim, "frame": frame, "pitch": frame.pitch,
            "origin": frame.origin, "native": "off", "mask": mask if name not in {"reconstruct"} else b,
            "shape": shape, "extent": extent, "box": extent, "radii": [1, 2+i, 4+i], "radius": 2+i,
            "threshold": 3+i, "axes": (0,), "axis": 0, "index": i, "idx": [i], "i": i, "indices": [i], "value": i,
            "point": point, "p": point, "points": _points(rng, i)[:, :ndim], "c": point,
            "offset": (1+i,) + (0,)*(ndim-1), "size": 2+i, "max_radius": 3+i, "k": 2+i,
            "labels": mask.astype(np.int32) + 2*other_mask.astype(np.int32), "contour": verts,
            "polygon": verts, "ring": verts, "rings": [verts], "verts": verts, "vertices": verts, "P": verts,
            "rows": a.rows(), "starts": a.starts, "ends": a.ends, "footprint": mask,
            "values": image, "data": image, "center": point, "quantum": a.quantum, "u": point,
            "min_area": 3+i, "x": point if target.carrier == "Frame" else image,
            "scale": 1.2 + 0.2*i, "factor": 1.2 + 0.2*i}
    if name == "from_region_tuples":
        vals["runs"] = a.to_region_tuples()
    if name == "from_volrle":
        vals["rle"] = a.to_volrle()
    if connectivity:
        vals["connectivity"] = (4, 8)[i] if ndim == 2 else (6, 26)[i]
    if name in {"expand_regions", "influence_zones"}:
        vals.update(mask=a, iterations=2+i)
    if name == "change_domain":
        vals.update(img=domain, region=b)
    if name == "extrude":
        vals.update(lo=-1-i, hi=3+i)
    if name == "reconstruct":
        marker = mask.copy()
        marker[:, shape[-1] // 2:] = False
        vals.update(marker=rr.RunSet.from_dense(marker, frame=frame, native="off"), mask=a)
    return region | vals
