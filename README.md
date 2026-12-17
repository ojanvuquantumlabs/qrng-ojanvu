# `qrng-ojanvu` — NIST SP 800-90A/90B/90C & SP 800-22 Quantum Random Number Generator SDK

**`qrng-ojanvu`** is a fast, hardware-backed Quantum Random Number Generator (QRNG) SDK for Python — providing 1-line drop-in replacements for Python `secrets`, `random.Random`, and `numpy.random.BitGenerator` powered by **Ojanvu Planck 2** room-temperature optical hardware.

## Architecture (Zero Shortcuts, Full NIST Compliance)
1. **Entropy Source (NIST SP 800-90B):** Planck 2 samples pure, unconditioned optical photodiode noise LSBs at `90°` quadrature (zero PRNG/cycle-counter mixing) with mandatory continuous **Repetition Count Test (RCT)** and **Adaptive Proportion Test (APT)** health checks in firmware.
2. **Conditioning:** Raw optical noise is oversampled (≥4×) and conditioned via **SHA-256** inside Planck 2 firmware (`/v1/qrng/seed`).
3. **Fast Expansion (NIST SP 800-90A / 90C):** `QuantumRngStream` and `OjanvuBitGenerator` feed the verified Planck 2 seed into a **NIST SP 800-90A `HMAC_DRBG(SHA-256)`** with automatic hardware reseed every 16 MB — delivering high-speed local throughput for NumPy/Monte Carlo/AI alongside `pure_quantum=True` mode for cryptographic keys.

## Quickstart
```bash
pip install qrng-ojanvu
export OJANVU_API_KEY="oj_live_..."  # Get yours at https://cloud.ojanvu.com
```

```python
from qrng_ojanvu import quantum_secrets, QuantumRandom, OjanvuBitGenerator

# 1. Pure unstretched optical quantum key (drop-in for `secrets`)
key = quantum_secrets.token_bytes(32)

# 2. Fast quantum-seeded RNG (drop-in for `random`)
qr = QuantumRandom()
print(qr.randint(1, 1000))

# 3. High-throughput NumPy raw uint64 stream
bg = OjanvuBitGenerator()
samples = bg.random_raw(size=(1000,))
print("Planck 2 receipts:", bg.receipt_urls)
```
