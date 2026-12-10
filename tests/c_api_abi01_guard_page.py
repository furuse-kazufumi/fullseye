"""Child probe for ABI 0.1 bounded C strings / ABI 0.1 文字列境界の子 process 探針。"""
from __future__ import annotations

import ctypes as C
import json
import sys


PAGE_READWRITE = 0x04
PAGE_NOACCESS = 0x01
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MAX_RUNTIME_PATH_BYTES = 98_301


class InitOptions(C.Structure):
    _fields_ = [
        ("struct_size", C.c_uint32),
        ("runtime_root", C.c_char_p),
        ("python_home", C.c_char_p),
        ("flags", C.c_uint32),
        ("abi_major", C.c_uint32),
        ("abi_minor", C.c_uint32),
        ("runtime_root_bytes", C.c_size_t),
        ("python_home_bytes", C.c_size_t),
    ]


def main(library: str, field: str) -> int:
    """Put an unterminated maximum scan directly before a guard page / 上限の直後を保護する。"""
    kernel32 = C.WinDLL("kernel32", use_last_error=True)
    kernel32.GetSystemInfo.argtypes = [C.c_void_p]
    kernel32.VirtualAlloc.restype = C.c_void_p
    kernel32.VirtualAlloc.argtypes = [C.c_void_p, C.c_size_t, C.c_uint32, C.c_uint32]
    kernel32.VirtualProtect.argtypes = [C.c_void_p, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)]

    class SystemInfo(C.Structure):
        _fields_ = [("processor_architecture", C.c_uint16), ("reserved", C.c_uint16),
                    ("page_size", C.c_uint32), ("minimum_address", C.c_void_p),
                    ("maximum_address", C.c_void_p), ("active_processor_mask", C.c_size_t),
                    ("number_of_processors", C.c_uint32), ("processor_type", C.c_uint32),
                    ("allocation_granularity", C.c_uint32), ("processor_level", C.c_uint16),
                    ("processor_revision", C.c_uint16)]

    info = SystemInfo()
    kernel32.GetSystemInfo(C.byref(info))
    page = int(info.page_size)
    scan_bytes = MAX_RUNTIME_PATH_BYTES + 1
    readable = ((scan_bytes + page - 1) // page) * page
    base = kernel32.VirtualAlloc(None, readable + page, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
    if not base:
        raise OSError(C.get_last_error(), "VirtualAlloc")
    old = C.c_uint32()
    if not kernel32.VirtualProtect(C.c_void_p(base + readable), page, PAGE_NOACCESS, C.byref(old)):
        raise OSError(C.get_last_error(), "VirtualProtect")
    C.memset(base, ord("A"), readable)

    lib = C.CDLL(library)
    lib.fs_runtime_create.argtypes = [C.POINTER(InitOptions), C.POINTER(C.c_void_p)]
    lib.fs_runtime_create.restype = C.c_int
    path = C.cast(base, C.c_char_p)
    options = InitOptions(C.sizeof(InitOptions), path if field == "runtime_root" else None,
                          path if field == "python_home" else None, 1, 0, 1, 0, 0)
    out = C.c_void_p()
    status = int(lib.fs_runtime_create(C.byref(options), C.byref(out)))
    print(json.dumps({"status": status, "out": out.value, "field": field}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
