"""RandomX hashes through the reference library, built by build_randomx.sh into vendor/.

Light mode: a 256 MiB cache per seed and no dataset, which is enough to verify, not to mine.
"""
import ctypes
import os
import threading

_LIB_PATH = os.environ.get("WORKRECEIPT_RANDOMX") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor", "librandomx.so")


class RandomXUnavailable(RuntimeError):
    pass


class Hasher:
    """Keeps one cache and VM for the most recent seed; a new seed replaces them."""

    def __init__(self, path: str = _LIB_PATH):
        try:
            lib = ctypes.CDLL(path)
        except OSError as error:
            raise RandomXUnavailable(f"cannot load {path}; run build_randomx.sh first ({error})")
        lib.randomx_get_flags.restype = ctypes.c_int
        lib.randomx_alloc_cache.restype = ctypes.c_void_p
        lib.randomx_alloc_cache.argtypes = [ctypes.c_int]
        lib.randomx_init_cache.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
        lib.randomx_release_cache.argtypes = [ctypes.c_void_p]
        lib.randomx_create_vm.restype = ctypes.c_void_p
        lib.randomx_create_vm.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
        lib.randomx_destroy_vm.argtypes = [ctypes.c_void_p]
        lib.randomx_calculate_hash.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t,
                                               ctypes.c_char_p]
        self._lib, self._lock = lib, threading.Lock()
        self._flags = lib.randomx_get_flags()
        self._seed = self._cache = self._vm = None

    def _use_seed(self, seed: bytes) -> None:
        if seed == self._seed:
            return
        self._release()
        cache = self._lib.randomx_alloc_cache(self._flags)
        if not cache:  # JIT may be refused, as on a W^X system; fall back to the interpreter.
            self._flags &= ~8
            cache = self._lib.randomx_alloc_cache(self._flags)
        if not cache:
            raise RandomXUnavailable("RandomX could not allocate its 256 MiB cache")
        self._lib.randomx_init_cache(cache, seed, len(seed))
        vm = self._lib.randomx_create_vm(self._flags, cache, None)
        if not vm:
            self._lib.randomx_release_cache(cache)
            raise RandomXUnavailable("RandomX could not create a virtual machine")
        self._seed, self._cache, self._vm = seed, cache, vm

    def hash(self, seed: bytes, data: bytes) -> bytes:
        out = ctypes.create_string_buffer(32)
        with self._lock:
            self._use_seed(seed)
            self._lib.randomx_calculate_hash(self._vm, data, len(data), out)
        return out.raw

    def _release(self) -> None:
        if self._vm:
            self._lib.randomx_destroy_vm(self._vm)
        if self._cache:
            self._lib.randomx_release_cache(self._cache)
        self._seed = self._cache = self._vm = None

    def close(self) -> None:
        with self._lock:
            self._release()
