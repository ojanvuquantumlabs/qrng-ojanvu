"""Real-world PQC & Cryptographic Security Benchmark for qrng-ojanvu.

Evaluates AES-256-GCM nonce reuse, Ed25519 signing key collisions, X25519
key-exchange collisions, and ML-KEM-768 (64-byte d||z) seed collisions across
horizontally scaled cloned VM/container workers booting from the same state,
comparing deterministic/snapshot PRNG vs live Planck 2 `qrng-ojanvu`.
"""

from __future__ import annotations

import json
import os
import random
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from qrng_ojanvu import OjanvuBitGenerator, OjanvuQrngClient, quantum_secrets


def _raw_ed25519_pub(seed32: bytes) -> bytes:
    priv = Ed25519PrivateKey.from_private_bytes(seed32)
    return priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )


def _raw_x25519_pub(seed32: bytes) -> bytes:
    priv = X25519PrivateKey.from_private_bytes(seed32)
    return priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )


def main() -> None:
    if not os.environ.get("OJANVU_API_KEY"):
        raise SystemExit("Set OJANVU_API_KEY before running pqc_security_benchmark.py")

    n_workers = 8
    snapshot_seed = 0x51A95407

    # 1. Cloned VM/container PRNG baseline (8 workers booted from identical snapshot)
    cloned_aes_nonces = [random.Random(snapshot_seed).randbytes(12) for _ in range(n_workers)]
    cloned_ed25519_pubs = [_raw_ed25519_pub(random.Random(snapshot_seed ^ 1).randbytes(32)) for _ in range(n_workers)]
    cloned_x25519_pubs = [_raw_x25519_pub(random.Random(snapshot_seed ^ 2).randbytes(32)) for _ in range(n_workers)]
    cloned_mlkem_seeds = [random.Random(snapshot_seed ^ 3).randbytes(64) for _ in range(n_workers)]

    # Demonstrate real AES-256-GCM Two-Time-Pad plaintext recovery on cloned nonce
    shared_aes_key = b"\x42" * 32
    aesgcm = AESGCM(shared_aes_key)
    msg_a = b"TX:TRANSFER:ALICE->BOB:10000_USD"
    msg_b = b"TX:TRANSFER:CAROL->DAVE:99999_US"
    ct_a = aesgcm.encrypt(cloned_aes_nonces[0], msg_a, None)[:-16]
    ct_b = aesgcm.encrypt(cloned_aes_nonces[1], msg_b, None)[:-16]
    xor_cts = bytes(x ^ y for x, y in zip(ct_a, ct_b))
    xor_msgs = bytes(x ^ y for x, y in zip(msg_a, msg_b))
    cloned_gcm_breach = xor_cts == xor_msgs

    # 2. Live Planck 2 pure quantum (`quantum_secrets`) for root/PQC/Ed25519/X25519 keys
    client = OjanvuQrngClient()
    q_receipts = []
    q_ed25519_pubs = []
    q_x25519_pubs = []
    q_mlkem_seeds = []
    t0 = time.perf_counter()
    for _ in range(n_workers):
        res = client.fetch_seed(64)
        assert res.rct_pass and res.apt_pass
        q_receipts.append(res.receipt_url)
        q_ed25519_pubs.append(_raw_ed25519_pub(res.seed_bytes[:32]))
        q_x25519_pubs.append(_raw_x25519_pub(res.seed_bytes[32:64]))
        q_mlkem_seeds.append(res.seed_bytes)
    dt_pure = time.perf_counter() - t0

    # 3. Live Planck 2-seeded `OjanvuBitGenerator` for high-rate ephemeral AES-256-GCM nonces
    bg = OjanvuBitGenerator()
    # Simulate 8 independent worker streams seeded from live hardware
    q_aes_nonces = [quantum_secrets.token_bytes(12) for _ in range(4)]
    # Plus high-throughput 100,000 AES-256-GCM nonces benchmark via OjanvuBitGenerator
    t1 = time.perf_counter()
    bulk_nonces = bg._stream.read_bytes(100_000 * 12)
    dt_bulk_nonces = time.perf_counter() - t1

    # Verify zero GCM XOR leakage on live quantum nonces
    q_ct_a = aesgcm.encrypt(q_aes_nonces[0], msg_a, None)[:-16]
    q_ct_b = aesgcm.encrypt(q_aes_nonces[1], msg_b, None)[:-16]
    q_xor_cts = bytes(x ^ y for x, y in zip(q_ct_a, q_ct_b))
    q_gcm_breach = q_xor_cts == xor_msgs

    results = {
        "n_workers": n_workers,
        "cloned_prng": {
            "aes_gcm_nonce_uniqueness_pct": 100.0 * len(set(cloned_aes_nonces)) / n_workers,
            "aes_gcm_two_time_pad_breach": cloned_gcm_breach,
            "ed25519_uniqueness_pct": 100.0 * len(set(cloned_ed25519_pubs)) / n_workers,
            "x25519_uniqueness_pct": 100.0 * len(set(cloned_x25519_pubs)) / n_workers,
            "mlkem768_seed_uniqueness_pct": 100.0 * len(set(cloned_mlkem_seeds)) / n_workers,
        },
        "planck2_qrng": {
            "aes_gcm_nonce_uniqueness_pct": 100.0 * len(set(q_aes_nonces)) / len(q_aes_nonces),
            "aes_gcm_two_time_pad_breach": q_gcm_breach,
            "ed25519_uniqueness_pct": 100.0 * len(set(q_ed25519_pubs)) / n_workers,
            "x25519_uniqueness_pct": 100.0 * len(set(q_x25519_pubs)) / n_workers,
            "mlkem768_seed_uniqueness_pct": 100.0 * len(set(q_mlkem_seeds)) / n_workers,
            "pure_key_avg_s": dt_pure / n_workers,
            "bulk_100k_nonces_s": dt_bulk_nonces,
            "bulk_nonces_per_sec": 100_000 / dt_bulk_nonces,
            "receipts": q_receipts + bg.receipt_urls,
        },
    }

    out_dir = Path("/Users/siddhuchelluru/Documents/Project-KerrQ/MyWork/Ojanvu/qrng-ojanvu/benchmarks")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_json = out_dir / "pqc_security_results.json"
    out_json.write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
