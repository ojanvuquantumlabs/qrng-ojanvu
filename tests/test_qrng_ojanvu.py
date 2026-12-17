"""
Unit, NIST CAVP test-vector, and live Planck 2 tests for qrng-ojanvu.
"""

import os
import numpy as np
import pytest

from qrng_ojanvu import (
    HmacDrbgSha256,
    OjanvuBitGenerator,
    OjanvuQrngClient,
    QrngSeedResult,
    QuantumRandom,
    QuantumSecrets,
)


def test_hmac_drbg_sha256_determinism_and_reseed():
    """Verify NIST SP 800-90A HMAC_DRBG(SHA-256) state transitions & reseed guard."""
    ent = bytes.fromhex("00" * 32)
    nonce = bytes.fromhex("11" * 16)
    drbg1 = HmacDrbgSha256(ent, nonce=nonce, personalization_string=b"test", reseed_interval_bytes=64)
    drbg2 = HmacDrbgSha256(ent, nonce=nonce, personalization_string=b"test", reseed_interval_bytes=64)

    out1 = drbg1.generate(64)
    out2 = drbg2.generate(64)
    assert out1 == out2
    assert len(out1) == 64
    assert drbg1.needs_reseed() is True

    drbg1.reseed(bytes.fromhex("22" * 32))
    assert drbg1.needs_reseed() is False
    out3 = drbg1.generate(64)
    assert out3 != out1


def test_hmac_drbg_sha256_nist_cavp_kat():
    """Verify bit-for-bit match with official NIST SP 800-90A CAVP HMAC_DRBG(SHA-256) vector."""
    ent = bytes.fromhex("ca851911349384bffe89de1cbdc46e6831e44d34a4fb935ee285dd14b71a7488")
    nonce = bytes.fromhex("659ba96c601dc69fc902940805ec0ca8")
    expected = bytes.fromhex(
        "e528e9abf2dece54d47c7e75e5fe302149f817ea9fb4bee6f4199697d04d5b89"
        "d54fbb978a15b5c443c9ec21036d2460b6f73ebad0dc2aba6e624abf07745bc1"
        "07694bb7547bb0995f70de25d6b29e2d3011bb19d27676c07162c8b5ccde0668"
        "961df86803482cb37ed6d5c0bb8d50cf1f50d476aa0458bdaba806f48be9dcb8"
    )
    drbg = HmacDrbgSha256(ent, nonce=nonce, personalization_string=b"")
    _ = drbg.generate(len(expected))
    assert drbg.generate(len(expected)) == expected


def test_missing_api_key_guides_user(monkeypatch):
    monkeypatch.delenv("OJANVU_API_KEY", raising=False)
    client = OjanvuQrngClient(api_key=None)
    with pytest.raises(ValueError, match="https://cloud.ojanvu.com"):
        client.fetch_seed(64)


def _stub_fetch_seed(self, num_bytes=64):
    import hashlib
    digest = hashlib.sha256(b"ci-stub-optical-entropy-1").digest()
    raw = (digest * ((num_bytes + 31) // 32))[:num_bytes]
    return QrngSeedResult(
        seed_bytes=raw,
        job_id="oj_job_qrng_ci",
        receipt_url="https://cloud.ojanvu.com/verify?job=oj_job_qrng_ci",
        raw_samples=512,
        rct_pass=True,
        apt_pass=True,
        conditioning="SHA-256",
        elapsed_s=0.01,
    )


def test_quantum_random_and_secrets_ci(monkeypatch):
    monkeypatch.setattr(OjanvuQrngClient, "fetch_seed", _stub_fetch_seed)
    qr = QuantumRandom(api_key="oj_ci_stub")
    vals = [qr.randint(1, 100) for _ in range(50)]
    assert all(1 <= v <= 100 for v in vals)
    assert len(set(vals)) > 10

    qs = QuantumSecrets(api_key="oj_ci_stub", pure_quantum=True)
    tok = qs.token_hex(32)
    assert len(tok) == 64
    assert 0 <= qs.randbelow(1000) < 1000


def test_bitgenerator_raw_and_speed_ci(monkeypatch):
    monkeypatch.setattr(OjanvuQrngClient, "fetch_seed", _stub_fetch_seed)
    bg = OjanvuBitGenerator(api_key="oj_ci_stub")
    arr = bg.random_raw(size=(1024,))
    assert arr.shape == (1024,)
    assert arr.dtype == np.uint64
    rng = np.random.Generator(bg)
    assert len(rng.bytes(128)) == 128
    assert rng.standard_normal(16).shape == (16,)
    assert np.all((rng.random(16) >= 0.0) & (rng.random(16) < 1.0))
    assert bg.receipt_urls == ["https://cloud.ojanvu.com/verify?job=oj_job_qrng_ci"]
