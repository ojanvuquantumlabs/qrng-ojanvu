"""
Drop-in replacements for Python `secrets`, `random.Random`, and `numpy.random.BitGenerator`
powered by Ojanvu Planck 2 NIST SP 800-90B optical entropy + SP 800-90A HMAC_DRBG.
"""

import base64
import ctypes
import random
import threading
from typing import Optional, Sequence, TypeVar

import numpy as np

from .client import DEFAULT_API_BASE, OjanvuQrngClient, QrngSeedResult
from .drbg import HmacDrbgSha256

_T = TypeVar("_T")


class QuantumRngStream:
    """
    Thread-safe, buffered NIST SP 800-90A `HMAC_DRBG(SHA-256)` stream seeded and
    periodically reseeded from Ojanvu Planck 2 (`/v1/qrng/seed`).
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: str = DEFAULT_API_BASE,
        device_id: Optional[str] = None,
        reseed_interval_bytes: int = 16 * 1024 * 1024,
        chunk_bytes: int = 65536,
    ):
        self.client = OjanvuQrngClient(api_key=api_key, api_base=api_base, device_id=device_id)
        self.reseed_interval_bytes = int(reseed_interval_bytes)
        self.chunk_bytes = int(chunk_bytes)
        self._lock = threading.Lock()
        self._drbg: Optional[HmacDrbgSha256] = None
        self._buf = bytearray()
        self._pos = 0
        self.last_seed_result: Optional[QrngSeedResult] = None
        self.receipt_urls: list[str] = []

    def _ensure_drbg(self) -> None:
        if self._drbg is None:
            seed = self.client.fetch_seed(64)
            self.last_seed_result = seed
            if seed.receipt_url:
                self.receipt_urls.append(seed.receipt_url)
            self._drbg = HmacDrbgSha256(
                entropy_input=seed.seed_bytes[:32],
                nonce=seed.seed_bytes[32:64],
                reseed_interval_bytes=self.reseed_interval_bytes,
            )
        elif self._drbg.needs_reseed():
            seed = self.client.fetch_seed(64)
            self.last_seed_result = seed
            if seed.receipt_url:
                self.receipt_urls.append(seed.receipt_url)
            self._drbg.reseed(seed.seed_bytes)

    def read_bytes(self, n: int, pure_quantum: bool = False) -> bytes:
        if n <= 0:
            return b""
        if pure_quantum:
            return self.client.fetch_pure_bytes(n)
        with self._lock:
            self._ensure_drbg()
            assert self._drbg is not None
            return self._drbg.generate(n)

    def next_uint64(self) -> int:
        with self._lock:
            if self._pos + 8 > len(self._buf):
                self._ensure_drbg()
                assert self._drbg is not None
                self._buf = bytearray(self._drbg.generate(self.chunk_bytes))
                self._pos = 0
            val = int.from_bytes(self._buf[self._pos : self._pos + 8], "little")
            self._pos += 8
            return val


class _NumpyBitGenStruct(ctypes.Structure):
    _fields_ = [
        ("state", ctypes.c_void_p),
        ("next_uint64", ctypes.CFUNCTYPE(ctypes.c_uint64, ctypes.c_void_p)),
        ("next_uint32", ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)),
        ("next_double", ctypes.CFUNCTYPE(ctypes.c_double, ctypes.c_void_p)),
        ("next_raw", ctypes.CFUNCTYPE(ctypes.c_uint64, ctypes.c_void_p)),
    ]


_PyCapsule_GetPointer = ctypes.pythonapi.PyCapsule_GetPointer
_PyCapsule_GetPointer.restype = ctypes.c_void_p
_PyCapsule_GetPointer.argtypes = [ctypes.py_object, ctypes.c_char_p]


class OjanvuBitGenerator(np.random.BitGenerator):
    """
    1-line drop-in `numpy.random.BitGenerator` backed by Ojanvu Planck 2.

    Example
    -------
    ```python
    import numpy as np
    from qrng_ojanvu import OjanvuBitGenerator

    rng = np.random.Generator(OjanvuBitGenerator())
    arr = rng.standard_normal((1000, 1000))
    ```
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: str = DEFAULT_API_BASE,
        device_id: Optional[str] = None,
        reseed_interval_bytes: int = 16 * 1024 * 1024,
    ):
        super().__init__(seed=None)
        self._stream = QuantumRngStream(
            api_key=api_key,
            api_base=api_base,
            device_id=device_id,
            reseed_interval_bytes=reseed_interval_bytes,
        )
        self._next64_cb = ctypes.CFUNCTYPE(ctypes.c_uint64, ctypes.c_void_p)(
            lambda _state: self._stream.next_uint64()
        )
        self._next32_cb = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)(
            lambda _state: self._stream.next_uint64() & 0xFFFFFFFF
        )
        self._next_double_cb = ctypes.CFUNCTYPE(ctypes.c_double, ctypes.c_void_p)(
            lambda _state: (self._stream.next_uint64() >> 11) * (1.0 / 9007199254740992.0)
        )
        self._bitgen_struct = self._build_bitgen()

    def _build_bitgen(self):
        ptr = _PyCapsule_GetPointer(self.capsule, b"BitGenerator")
        bg_struct = _NumpyBitGenStruct.from_address(ptr)
        bg_struct.state = None
        bg_struct.next_uint64 = self._next64_cb
        bg_struct.next_uint32 = self._next32_cb
        bg_struct.next_double = self._next_double_cb
        bg_struct.next_raw = self._next64_cb
        return bg_struct

    @property
    def receipt_urls(self) -> list[str]:
        return list(self._stream.receipt_urls)

    def random_raw(self, size=None, output=True):
        """Return raw uint64 values directly from the Planck 2 DRBG stream."""
        if size is None:
            val = self._stream.next_uint64()
            return val if output else None
        count = int(np.prod(size)) if isinstance(size, tuple) else int(size)
        raw = self._stream.read_bytes(count * 8)
        arr = np.frombuffer(raw, dtype=np.uint64).reshape(size)
        return arr if output else None


class QuantumRandom(random.Random):
    """
    1-line drop-in replacement for Python's built-in `random.Random`
    backed by Ojanvu Planck 2 quantum entropy.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: str = DEFAULT_API_BASE,
        device_id: Optional[str] = None,
    ):
        self._stream = QuantumRngStream(api_key=api_key, api_base=api_base, device_id=device_id)
        super().__init__()

    def seed(self, a=None, version=2):
        pass  # Quantum hardware entropy cannot be deterministically overridden

    def getrandbits(self, k: int) -> int:
        if k <= 0:
            return 0
        n_bytes = (k + 7) // 8
        raw = int.from_bytes(self._stream.read_bytes(n_bytes), "little")
        return raw >> (n_bytes * 8 - k)

    def random(self) -> float:
        return (self.getrandbits(53)) * (2.0 ** -53)


class QuantumSecrets:
    """
    1-line drop-in replacement for Python's `secrets` module.
    Uses `pure_quantum=True` by default for cryptographic keys and tokens.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: str = DEFAULT_API_BASE,
        device_id: Optional[str] = None,
        pure_quantum: bool = True,
    ):
        self.pure_quantum = pure_quantum
        self._stream = QuantumRngStream(api_key=api_key, api_base=api_base, device_id=device_id)

    def token_bytes(self, nbytes: int = 32) -> bytes:
        return self._stream.read_bytes(nbytes, pure_quantum=self.pure_quantum)

    def token_hex(self, nbytes: int = 32) -> str:
        return self.token_bytes(nbytes).hex()

    def token_urlsafe(self, nbytes: int = 32) -> str:
        return base64.urlsafe_b64encode(self.token_bytes(nbytes)).rstrip(b"=").decode("ascii")

    def randbits(self, k: int) -> int:
        if k <= 0:
            return 0
        n_bytes = (k + 7) // 8
        raw = int.from_bytes(self.token_bytes(n_bytes), "big")
        return raw >> (n_bytes * 8 - k)

    def randbelow(self, exclusive_upper_bound: int) -> int:
        if exclusive_upper_bound <= 0:
            raise ValueError("Upper bound must be positive.")
        k = exclusive_upper_bound.bit_length()
        while True:
            r = self.randbits(k)
            if r < exclusive_upper_bound:
                return r

    def choice(self, seq: Sequence[_T]) -> _T:
        if not seq:
            raise IndexError("Cannot choose from an empty sequence.")
        return seq[self.randbelow(len(seq))]


quantum_secrets = QuantumSecrets()
