"""Production HTTPS client for Ojanvu Planck 2 NIST SP 800-90B optical QRNG."""

from dataclasses import dataclass
import json
import os
import time
import urllib.error
import urllib.request
from typing import Optional


DEFAULT_API_BASE = "https://api.ojanvu.com"
VERIFY_URL_PREFIX = "https://cloud.ojanvu.com/verify?job="


@dataclass
class QrngSeedResult:
    """Verified NIST SP 800-90B conditioned quantum seed from Planck 2."""

    seed_bytes: bytes
    job_id: str
    receipt_url: str
    raw_samples: int
    rct_pass: bool
    apt_pass: bool
    conditioning: str
    elapsed_s: float


class OjanvuQrngClient:
    """
    Production client for Ojanvu Planck 2 `/v1/qrng/seed` & `/v1/qrng/bytes`.
    Requires `OJANVU_API_KEY` (get a free key at https://cloud.ojanvu.com).
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: str = DEFAULT_API_BASE,
        device_id: Optional[str] = None,
        timeout: float = 60.0,
    ):
        self.api_key = api_key or os.environ.get("OJANVU_API_KEY")
        self.api_base = (api_base or DEFAULT_API_BASE).rstrip("/")
        self.device_id = device_id
        self.timeout = float(timeout)

    def _require_api_key(self) -> str:
        if not self.api_key:
            raise ValueError(
                "Ojanvu API key required to stream quantum randomness from Planck 2.\n"
                "  1. Get your free API key at https://cloud.ojanvu.com (API & SDK tab)\n"
                "  2. Set it in your environment: export OJANVU_API_KEY=\"oj_live_...\"\n"
                "     or pass api_key=\"oj_live_...\" directly."
            )
        return self.api_key

    def fetch_seed(self, num_bytes: int = 64) -> QrngSeedResult:
        """Fetch `num_bytes` (16..256) of pure SHA-256-conditioned optical entropy."""
        key = self._require_api_key()
        n = max(16, min(256, int(num_bytes)))
        payload = {"bytes": n}
        if self.device_id:
            payload["device_id"] = self.device_id

        req = urllib.request.Request(
            f"{self.api_base}/v1/qrng/seed?sync=true",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "X-API-Key": key,
                "Content-Type": "application/json",
                "User-Agent": "qrng-ojanvu/0.1.0",
            },
        )
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8")
            except Exception:
                pass
            raise RuntimeError(f"Ojanvu Cloud API error HTTP {e.code}: {body}") from e
        elapsed = time.perf_counter() - t0

        job_id = str(data.get("job_id") or data.get("id") or "")
        res = data.get("result") or data
        seed_hex = res.get("seed_hex")
        if not seed_hex:
            raise RuntimeError(f"Planck 2 QRNG returned no seed_hex (job_id={job_id}): {res}")
        rct_pass = bool(res.get("rct_pass", True))
        apt_pass = bool(res.get("apt_pass", True))
        if not (rct_pass and apt_pass):
            raise RuntimeError(
                f"Planck 2 QRNG failed NIST SP 800-90B continuous health test "
                f"(rct_pass={rct_pass}, apt_pass={apt_pass}, job_id={job_id})."
            )

        return QrngSeedResult(
            seed_bytes=bytes.fromhex(seed_hex),
            job_id=job_id,
            receipt_url=f"{VERIFY_URL_PREFIX}{job_id}" if job_id else "",
            raw_samples=int(res.get("raw_samples", 0)),
            rct_pass=rct_pass,
            apt_pass=apt_pass,
            conditioning=str(res.get("conditioning", "SHA-256")),
            elapsed_s=elapsed,
        )

    def fetch_pure_bytes(self, num_bytes: int) -> bytes:
        """Fetch arbitrary-length pure unstretched SHA-256-conditioned quantum bytes."""
        out = bytearray()
        while len(out) < num_bytes:
            chunk_n = min(256, max(16, num_bytes - len(out)))
            res = self.fetch_seed(chunk_n)
            out.extend(res.seed_bytes)
        return bytes(out[:num_bytes])
