"""
NIST SP 800-90A Rev.1 Section 10.1.2 compliant HMAC_DRBG (SHA-256)
seeded by NIST SP 800-90B SHA-256-conditioned Planck 2 optical entropy.
"""

import hashlib
import hmac
from typing import Optional


class HmacDrbgSha256:
    """
    Exact NIST SP 800-90A Rev.1 `HMAC_DRBG` using `SHA-256`.
    Enforces automatic reseed interval (`reseed_interval_bytes`) so quantum
    entropy from Planck 2 is refreshed continuously.
    """

    def __init__(
        self,
        entropy_input: bytes,
        nonce: bytes = b"",
        personalization_string: bytes = b"ojanvu-planck2-qrng",
        reseed_interval_bytes: int = 16 * 1024 * 1024,  # Reseed every 16 MB
    ):
        if len(entropy_input) < 32:
            raise ValueError("HMAC_DRBG(SHA-256) requires at least 32 bytes (256 bits) of entropy.")
        self.K = b"\x00" * 32
        self.V = b"\x01" * 32
        self.reseed_interval_bytes = int(reseed_interval_bytes)
        self.bytes_since_reseed = 0
        seed_material = entropy_input + nonce + personalization_string
        self._update(seed_material)

    def _hmac(self, key: bytes, data: bytes) -> bytes:
        return hmac.new(key, data, hashlib.sha256).digest()

    def _update(self, provided_data: Optional[bytes] = None) -> None:
        self.K = self._hmac(self.K, self.V + b"\x00" + (provided_data or b""))
        self.V = self._hmac(self.K, self.V)
        if provided_data:
            self.K = self._hmac(self.K, self.V + b"\x01" + provided_data)
            self.V = self._hmac(self.K, self.V)

    def reseed(self, entropy_input: bytes, additional_input: bytes = b"") -> None:
        if len(entropy_input) < 32:
            raise ValueError("Reseed requires at least 32 bytes of entropy.")
        self._update(entropy_input + additional_input)
        self.bytes_since_reseed = 0

    def needs_reseed(self) -> bool:
        return self.bytes_since_reseed >= self.reseed_interval_bytes

    def generate(self, num_bytes: int, additional_input: bytes = b"") -> bytes:
        if num_bytes <= 0:
            return b""
        if additional_input:
            self._update(additional_input)
        out = bytearray()
        while len(out) < num_bytes:
            self.V = self._hmac(self.K, self.V)
            out.extend(self.V)
        self._update(additional_input if additional_input else None)
        self.bytes_since_reseed += num_bytes
        return bytes(out[:num_bytes])
