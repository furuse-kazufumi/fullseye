"""Child-process probe for the C API's allocation-failure boundary."""

from __future__ import annotations

import ctypes as C
import json
import os
from pathlib import Path

from test_c_api_pybind11 import InitOptions, _bind, _error, _library_path


FS_OK = 0
FS_E_OUT_OF_MEMORY = 7
ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    lib = C.CDLL(str(_library_path()))
    _bind(lib)
    root = os.fsencode(ROOT)
    options = InitOptions(C.sizeof(InitOptions), root, None, 3, 0, 3, len(root), 0)
    runtime = C.c_void_p()
    if lib.fs_runtime_create(C.byref(options), C.byref(runtime)) != FS_OK:
        return 2
    try:
        payload = json.dumps(
            {"fullseye_pipeline": 1, "name": "child", "stages": [["threshold", 0.5, 0.5]]}
        ).encode("utf-8")
        if lib.fs_test_fail_next_text_copies(1) != FS_OK:
            return 3
        pipeline = C.c_void_p(0x1234)
        status = lib.fs_pipeline_load_json_n(runtime, payload, len(payload), C.byref(pipeline))
        print(f"status={status} out={pipeline.value} error={_error(lib, runtime)}")
        if status != FS_E_OUT_OF_MEMORY or pipeline.value:
            return 4
        return 0
    finally:
        lib.fs_runtime_destroy(runtime)


if __name__ == "__main__":
    raise SystemExit(main())
