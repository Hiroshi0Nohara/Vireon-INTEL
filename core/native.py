"""
ctypes loader for the vireon_native shared library (DLL / SO / dylib).

Locates the compiled native library next to the package (or in native/) and
exposes typed Python wrappers. If the library is not found, the caller falls
back to pure-Python implementations, so native acceleration is optional but
preferred.
"""

import ctypes
import ctypes.util
import sys
from pathlib import Path

_LIB_NAMES = ["vireon_native.dll", "vireon_native.so", "vireon_native.dylib",
              "libvireon_native.so", "libvireon_native.dylib"]

_loaded = None


def _find_lib():
    candidates = []
    here = Path(__file__).resolve().parent
    # repo root
    root = here.parent
    for base in (root, root / "native", here, Path.cwd()):
        for name in _LIB_NAMES:
            p = base / name
            if p.exists():
                candidates.append(str(p))
    # system search
    found = ctypes.util.find_library("vireon_native")
    if found:
        candidates.append(found)
    return candidates


def _load():
    global _loaded
    if _loaded is not None:
        return _loaded
    for path in _find_lib():
        try:
            lib = ctypes.CDLL(path)
            # configure signatures
            lib.vi_b32_encode.argtypes = [ctypes.c_char_p, ctypes.c_int]
            lib.vi_b32_encode.restype = ctypes.c_void_p
            lib.vi_b32_decode.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_ubyte),
                                          ctypes.POINTER(ctypes.c_int)]
            lib.vi_b32_decode.restype = ctypes.c_int
            lib.vi_is_valid_v3_host.argtypes = [ctypes.c_char_p]
            lib.vi_is_valid_v3_host.restype = ctypes.c_int
            lib.vi_fnv1a64.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
            lib.vi_fnv1a64.restype = ctypes.c_uint64
            lib._libpath = path
            _loaded = lib
            return lib
        except Exception:
            continue
    _loaded = False
    return None


def available() -> bool:
    return _load() is not False


def libpath() -> str:
    lib = _load()
    return getattr(lib, "_libpath", None) if lib else None


def native_b32_encode(data: bytes) -> str:
    lib = _load()
    if not lib:
        raise RuntimeError("native lib unavailable")
    buf = ctypes.create_string_buffer(data, len(data))
    ptr = lib.vi_b32_encode(ctypes.cast(buf, ctypes.c_char_p), len(data))
    if not ptr:
        raise RuntimeError("vi_b32_encode failed")
    s = ctypes.string_at(ptr).decode("ascii")
    ctypes.CDLL(None).free(ctypes.c_void_p(ptr)) if False else None
    # On POSIX free via libc; on Windows use the runtime free.
    try:
        ctypes.CDLL(None).free(ctypes.c_void_p(ptr))
    except Exception:
        pass
    return s


def native_b32_decode(text: str) -> bytes:
    lib = _load()
    if not lib:
        raise RuntimeError("native lib unavailable")
    out = (ctypes.c_ubyte * 128)()
    outlen = ctypes.c_int(0)
    ok = lib.vi_b32_decode(text.encode("ascii"), out, ctypes.byref(outlen))
    if not ok:
        raise RuntimeError("vi_b32_decode failed")
    return bytes(out[:outlen.value])


def native_is_valid_v3(host: str) -> bool:
    lib = _load()
    if not lib:
        raise RuntimeError("native lib unavailable")
    return bool(lib.vi_is_valid_v3_host(host.encode("ascii")))


def native_fnv1a64(text: str) -> str:
    lib = _load()
    if not lib:
        raise RuntimeError("native lib unavailable")
    h = lib.vi_fnv1a64(text.encode("utf-8", "ignore"), len(text.encode("utf-8", "ignore")))
    return format(h, "016x")
