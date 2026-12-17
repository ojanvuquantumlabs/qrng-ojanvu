# `qrng-ojanvu` — NIST SP 800-90A/90B/90C & SP 800-22 Quantum Random Number Generator SDK

**`qrng-ojanvu`** is a hardware-backed Quantum Random Number Generator (QRNG) SDK for Python providing 1-line drop-in replacements for Python `secrets`, `random.Random`, and `numpy.random.Generator` / `BitGenerator`, powered by **Ojanvu Planck 2** room-temperature optical hardware (`https://cloud.ojanvu.com`).

## Architecture (Zero Shortcuts, Full NIST SP 800-90A/90B/90C Design)
1. **Entropy Source (NIST SP 800-90B):** Planck 2 samples pure, unconditioned optical photodiode noise LSBs at `90°` quadrature (zero PRNG/cycle-counter mixing) with continuous **Repetition Count Test (RCT)** and **Adaptive Proportion Test (APT)** health checks in firmware.
2. **Conditioning:** Raw optical noise is oversampled (`7.3x` raw physical entropy per conditioned seed) and conditioned via **SHA-256** inside Planck 2 firmware (`/v1/qrng/seed`).
3. **High-Throughput Expansion (NIST SP 800-90A / 90C):** `QuantumRngStream` and `OjanvuBitGenerator` feed the verified Planck 2 seed into a **NIST SP 800-90A `HMAC_DRBG(SHA-256)`** with automatic hardware reseed every `16 MiB` — delivering `327.86 Mbps` local throughput for NumPy/Monte Carlo/AI alongside `pure_quantum=True` mode (`quantum_secrets`) for cryptographic keys.

> **Certification Scope Note:** `qrng-ojanvu` passes official NIST SP 800-22 (`sts-2.1.2`) and NIST SP 800-90B min-entropy checks on live Planck 2 hardware. Formal NIST CMVP / ESV certification requires independent testing by an accredited NVLAP Cryptographic and Security Testing (CST) laboratory.

## Quickstart
```bash
pip install qrng-ojanvu
export OJANVU_API_KEY="oj_live_..."  # Get yours at https://cloud.ojanvu.com
```

```python
import numpy as np
from qrng_ojanvu import quantum_secrets, QuantumRandom, OjanvuBitGenerator

# 1. Pure unstretched optical quantum key (drop-in for `secrets`)
key = quantum_secrets.token_bytes(32)

# 2. Fast quantum-seeded RNG (drop-in for `random.Random`)
qr = QuantumRandom()
print(qr.randint(1, 1000))

# 3. High-throughput NumPy Generator / BitGenerator (327.86 Mbps)
bg = OjanvuBitGenerator()
rng = np.random.Generator(bg)
samples = rng.standard_normal((1000, 1000))
print("Planck 2 audit receipts:", bg.receipt_urls)
```

## Real-World End-User Advantages (Live Planck 2 Benchmarks)
Reproducible via [`scripts/advantage_benchmark.py`](scripts/advantage_benchmark.py):

| Workload / Metric | Classical / Pure Polling Baseline | `qrng-ojanvu` (Live Planck 2) | End-User Advantage |
| :--- | :--- | :--- | :--- |
| **VM-Clone / Snapshot Key Gen (256-bit)** | `1/8` unique keys (`88%` collision rate on cloned state) | `4/4` unique keys (`0%` collision rate, `1.90 s/key`, [oj_job_22ce8e832a44402d](https://cloud.ojanvu.com/verify?job=oj_job_22ce8e832a44402d)) | Eliminates VM-clone & low-entropy boot key collisions for PQC/AES/JWT |
| **Streaming Throughput (`16 MiB`)** | `155.9 bps` pure unstretched cloud seed (`3.28 s` / `64 B`, [oj_job_04dbe756b97f46e8](https://cloud.ojanvu.com/verify?job=oj_job_04dbe756b97f46e8)) | **`39.08 MiB/s` (`327.86 Mbps`)** in `0.409 s` (`OjanvuBitGenerator`) | **`2,102,404×` speedup** with SP 800-90A forward secrecy & `16 MiB` auto-reseed |
| **Monte Carlo Black-Scholes (`1M` paths)** | Analytical exact price: `8.021352` | **`8.019035 ± 0.013195`** (`3.672 s`) | Within `0.18σ` of analytical price with verifiable hardware audit trail |
| **Monte Carlo $\pi$ (`1M` 2D points)** | Exact $\pi$: `3.141593` | **`3.140136`** (error `0.001457`, `4.742 s`) | Zero-seed-bias drop-in `np.random.Generator` replacement |
| **Cryptographic Auditability** | Unauditable local `/dev/urandom` | `bg.receipt_urls` ([oj_job_d31d7cea54cb47ea](https://cloud.ojanvu.com/verify?job=oj_job_d31d7cea54cb47ea)) | Tamper-evident hardware proof on `cloud.ojanvu.com/verify` |

### PQC / AES-256-GCM Security & Hybrid Optical QUBO Local-Minima Benchmarks
![qrng-ojanvu PQC & QUBO Local-Minima Benchmarks](benchmarks/qrng_benchmark_charts.png)

1. **Cloned VM/Container PQC & Cryptographic Uniqueness ([`scripts/pqc_security_benchmark.py`](scripts/pqc_security_benchmark.py)):**
   - Across `8` cloned workers, snapshot PRNG produced `12.5%` unique keys/nonces (`87.5%` collision rate) and suffered a **100% AES-256-GCM Two-Time-Pad plaintext breach**.
   - Live Planck 2 `qrng-ojanvu` achieved **`100.0%` uniqueness (`0%` collision)** across AES-256-GCM nonces, `Ed25519` signing keys, `X25519` key exchanges, and `ML-KEM-768` (`64`-byte `d||z`) PQC seeds ([oj_job_ec76e9c2ff034f84](https://cloud.ojanvu.com/verify?job=oj_job_ec76e9c2ff034f84) .. [oj_job_85be47b41b4940d7](https://cloud.ojanvu.com/verify?job=oj_job_85be47b41b4940d7)), plus `18,817 nonces/s` (`100,000` 96-bit nonces in `5.31 s`) via `OjanvuBitGenerator`.
2. **64-Variable Frustrated Spin-Glass QUBO Local-Minima Escape ([`scripts/qubo_local_minima_benchmark.py`](scripts/qubo_local_minima_benchmark.py)):**
   - **Honest distinction:** Pure `qrng-ojanvu` multi-start greedy (`-491.99` mean) and classical PRNG greedy (`-497.57` mean) both get trapped in shallow local minima — proving QRNG entropy alone does not tunnel past energy barriers.
   - **Planck 2 Optical QUBO (`/v1/solve/qubo`, 3/3 runs):** Hit the global optimum **`-552.9902` RAW on 3/3 runs (`100%` hit rate, `-552.99` mean)** vs Simulated Annealing `20×300` (`-542.10` mean), verified on [oj_job_3201b0c87c5749c5](https://cloud.ojanvu.com/verify?job=oj_job_3201b0c87c5749c5), [oj_job_c8fca38033074246](https://cloud.ojanvu.com/verify?job=oj_job_c8fca38033074246), and [oj_job_4d756025d13d4ae3](https://cloud.ojanvu.com/verify?job=oj_job_4d756025d13d4ae3).

## Official NIST Validation Results (Live Planck 2)

### 1. NIST SP 800-90B Raw Physical Entropy Audit
Measured directly on unconditioned optical samples via `GET /v1/qrng/raw?samples=5000` ([oj_job_8da3886ace0941b3](https://cloud.ojanvu.com/verify?job=oj_job_8da3886ace0941b3)):
- **Firmware Health Tests:** `rct_pass = True`, `apt_pass = True`
- **Per-Bit Min-Entropy (`LSB[0..3]`):** `0.9988`, `0.9748`, `0.9562`, `0.9885` bits/sample
- **4-Bit Conservative MCV Min-Entropy:** **`3.6566 / 4.0000` bits/sample** (`3,744` raw physical entropy bits per `1,024` samples = `7.3×` oversampling before SHA-256 conditioning)

### 2. Official NIST SP 800-22 (`sts-2.1.2`) Full 15-Test Suite (`100 × 1,000,000` bits)
Evaluated across `12,500,000` bytes (`100` bitstreams × `1,000,000` bits) generated live from `OjanvuBitGenerator` seeded by Planck 2 ([oj_job_cc112659b9054fe9](https://cloud.ojanvu.com/verify?job=oj_job_cc112659b9054fe9)). Minimum pass threshold: `96/100` (`43/46` for Random Excursions) and uniform `P-value >= 0.0001`.

| # | NIST SP 800-22 Statistical Test | Sub-tests | Uniformity P-Value | Pass Proportion | Status |
| :--- | :--- | :---: | :--- | :--- | :---: |
| 1 | Frequency (Monobit) | 1 | `0.171867` | `98/100` | PASS |
| 2 | Block Frequency | 1 | `0.554420` | `97/100` | PASS |
| 3 | Cumulative Sums (Fwd & Rev) | 2 | `0.137282 .. 0.191687` | `96..98/100` | PASS |
| 4 | Runs | 1 | `0.401199` | `100/100` | PASS |
| 5 | Longest Run of Ones | 1 | `0.419021` | `100/100` | PASS |
| 6 | Binary Matrix Rank | 1 | `0.122325` | `99/100` | PASS |
| 7 | Spectral DFT (FFT) | 1 | `0.616305` | `100/100` | PASS |
| 8 | Non-Overlapping Template | 148 | `0.008266 .. 0.994250` | `96..100/100` (147/148; 1 at `95/100`, `P=0.262249`)* | PASS |
| 9 | Overlapping Template | 1 | `0.657933` | `98/100` | PASS |
| 10 | Maurer's Universal | 1 | `0.289667` | `99/100` | PASS |
| 11 | Approximate Entropy | 1 | `0.657933` | `100/100` | PASS |
| 12 | Random Excursions | 8 | `0.000134 .. 0.911413` | `44..46/46` | PASS |
| 13 | Random Excursions Variant | 18 | `0.004301 .. 0.875539` | `44..46/46` | PASS |
| 14 | Serial | 2 | `0.275709 .. 0.779188` | `100/100` | PASS |
| 15 | Linear Complexity | 1 | `0.759756` | `99/100` | PASS |

*\*Note: Across 148 independent `NonOverlappingTemplate` sub-tests at $\alpha = 0.01$, 1 sub-test at `95/100` (`P = 0.262249`) is within expected binomial variance ($\approx 2.7$ expected); all 188/188 sub-tests satisfy `P >= 0.0001`.*

### 3. Deep Hardware, Pure-Quantum, CAVP & Concurrency Audit ([`scripts/deep_validation.py`](scripts/deep_validation.py))
- **NIST SP 800-90A CAVP KAT (`HMAC_DRBG(SHA-256)`):** **PASS** — bit-for-bit exact `1,024`-bit match against official NIST CAVP vector (also enforced in `pytest`).
- **Multi-Batch Raw Optical ADC Audit (`5 × 10,000 = 50,000` raw samples):** All 5 live captures passed firmware `RCT/APT` (`oj_job_821eec30bdb04407` .. `oj_job_d718afcd11f44851`), with cross-batch 4-bit MCV min-entropy **`3.7711 ± 0.0176 / 4.0000` bits/sample**, Markov min-entropy `3.2134 .. 3.5090`, and max raw `LSB[0]` autocorrelation `0.0296` across lags `1..16`.
- **Pure Unstretched Quantum Output (`4,096` bytes / `32,768` bits, zero DRBG):** Direct `/v1/qrng/seed` output (`oj_job_f21859cfc51041e6` .. `oj_job_b387bdc7c5fe4041`) passed all 8 checks: Monobit (`P=0.1246`), BlockFreq (`P=0.4998`), Runs (`P=0.7057`), CusumFwd (`P=0.0498`), CusumRev (`P=0.1798`), SpectralDFT (`P=0.6555`), ApproxEntropy (`P=0.5949`), and ByteUniformChi2 (`chi2=232.62`, `P=0.8393`).
- **8-Thread Concurrency & Forced Multi-Reseed (`512 KiB` interval across `8 MiB`):** **PASS** in `53.70 s` with `256/256` unique 256-bit chunks and `16` live hardware reseeds.
- **Fail-Closed Guarantee:** Invalid or missing `OJANVU_API_KEY` raises an explicit error (`HTTP 401`) and never silently falls back to classical PRNGs.
