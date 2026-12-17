"""Hybrid QRNG + Planck 2 Optical QUBO Local-Minima Escape Benchmark.

Evaluates a hard 64-variable frustrated spin-glass QUBO (minimizing x^T Q x)
across four methods:
1. Classical PRNG Greedy 1-Flip Local Search (20 restarts)
2. Pure QRNG Multi-Start Greedy 1-Flip (20 restarts, proving honestly that
   QRNG alone without QUBO coupling still gets trapped in local minima)
3. Classical Simulated Annealing (20 restarts x 300 sweeps)
4. Hybrid qrng-ojanvu + Planck 2 Optical QUBO (/v1/solve/qubo, shots=64)
"""

from __future__ import annotations

import json
import math
import os
import time
import urllib.request
from pathlib import Path

import numpy as np

from qrng_ojanvu import OjanvuBitGenerator


def build_frustrated_qubo_64(seed: int = 20261217) -> np.ndarray:
    """Create a dense 64x64 frustrated spin-glass QUBO matrix Q (minimize x^T Q x)."""
    rng = np.random.default_rng(seed)
    # Symmetric couplings J_ij in [-1, 1] with zero diagonal
    j_mat = rng.normal(0.0, 1.0, size=(64, 64))
    j_mat = 0.5 * (j_mat + j_mat.T)
    np.fill_diagonal(j_mat, 0.0)
    # External local fields h_i
    h = rng.normal(0.0, 0.5, size=64)
    # Convert spin s in {-1, +1} -> binary x in {0, 1} via s = 2x - 1:
    # E(s) = s^T J s + h^T s -> x^T Q x + const
    q = 4.0 * j_mat.copy()
    row_sums = np.sum(j_mat, axis=1)
    for i in range(64):
        q[i, i] += -4.0 * row_sums[i] + 2.0 * h[i]
    return np.round(q, 4)


def qubo_energy(q: np.ndarray, x: np.ndarray) -> float:
    return float(x @ q @ x)


def greedy_1flip(q: np.ndarray, x0: np.ndarray) -> tuple[float, np.ndarray]:
    x = x0.copy()
    e = qubo_energy(q, x)
    n = len(x)
    diag = np.diag(q)
    while True:
        # Delta E for flipping bit i: (1 - 2*x_i) * (2 * (Q[i] @ x - Q[i,i]*x_i) + Q[i,i])
        qx = q @ x
        best_delta = -1e-9
        best_i = -1
        for i in range(n):
            sign = 1.0 - 2.0 * x[i]
            other = qx[i] - diag[i] * x[i]
            delta = sign * (2.0 * other + diag[i])
            if delta < best_delta:
                best_delta = delta
                best_i = i
        if best_i == -1:
            break
        x[best_i] = 1 - x[best_i]
        e += best_delta
    return qubo_energy(q, x), x


def simulated_annealing(q: np.ndarray, rng: np.random.Generator, restarts: int = 20, sweeps: int = 300) -> list[float]:
    n = q.shape[0]
    diag = np.diag(q)
    energies = []
    for _ in range(restarts):
        x = rng.integers(0, 2, size=n, dtype=np.int8)
        e = qubo_energy(q, x)
        best_e = e
        t_start, t_end = 15.0, 0.05
        for step in range(sweeps):
            temp = t_start * ((t_end / t_start) ** (step / max(1, sweeps - 1)))
            for i in rng.permutation(n):
                sign = 1.0 - 2.0 * x[i]
                other = float(q[i] @ x) - diag[i] * x[i]
                delta = sign * (2.0 * other + diag[i])
                if delta <= 0.0 or rng.random() < math.exp(-delta / temp):
                    x[i] = 1 - x[i]
                    e += delta
                    if e < best_e:
                        best_e = e
        energies.append(best_e)
    return energies


def solve_planck2_qubo(q: np.ndarray, api_key: str, shots: int = 64) -> dict:
    payload = {
        "matrix": q.tolist(),
        "shots": shots,
        "name": "QRNG-Hybrid-QUBO-64",
    }
    req = urllib.request.Request(
        "https://api.ojanvu.com/v1/solve/qubo",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    dt = time.perf_counter() - t0
    return {"response": data, "wall_s": dt}


def main() -> None:
    api_key = os.environ.get("OJANVU_API_KEY")
    if not api_key:
        raise SystemExit("Set OJANVU_API_KEY before running qubo_local_minima_benchmark.py")

    q = build_frustrated_qubo_64()

    # 1. Classical PRNG Greedy 1-Flip (20 restarts)
    prng = np.random.default_rng(12345)
    t0 = time.perf_counter()
    prng_greedy = [greedy_1flip(q, prng.integers(0, 2, size=64, dtype=np.int8))[0] for _ in range(20)]
    dt_prng_greedy = time.perf_counter() - t0

    # 2. Pure QRNG Multi-Start Greedy 1-Flip (20 restarts, zero QUBO)
    qrng = np.random.Generator(OjanvuBitGenerator())
    t0 = time.perf_counter()
    qrng_greedy = [greedy_1flip(q, qrng.integers(0, 2, size=64, dtype=np.int8))[0] for _ in range(20)]
    dt_qrng_greedy = time.perf_counter() - t0

    # 3. Classical Simulated Annealing (20 restarts x 300 sweeps)
    t0 = time.perf_counter()
    sa_energies = simulated_annealing(q, prng, restarts=20, sweeps=300)
    dt_sa = time.perf_counter() - t0

    # 4. Hybrid qrng-ojanvu + Planck 2 Optical QUBO (/v1/solve/qubo, 3 runs x 64 shots)
    planck_raw_energies = []
    planck_hybrid_energies = []
    planck_receipts = []
    planck_times = []
    for _ in range(3):
        out = solve_planck2_qubo(q, api_key, shots=64)
        resp = out["response"]
        res = resp["result"]
        job_id = resp["job_id"]
        planck_receipts.append(f"https://cloud.ojanvu.com/verify?job={job_id}")
        planck_times.append(out["wall_s"])
        # Extract bitstring from result
        bits_raw = res.get("solution") or res.get("best_bitstring") or res.get("bitstring")
        if isinstance(bits_raw, str):
            x_raw = np.array([int(c) for c in bits_raw.strip()], dtype=np.int8)
        else:
            x_raw = np.array(bits_raw, dtype=np.int8)
        e_raw = qubo_energy(q, x_raw)
        e_pol, _ = greedy_1flip(q, x_raw)
        planck_raw_energies.append(e_raw)
        planck_hybrid_energies.append(e_pol)

    results = {
        "problem": "64-Variable Frustrated Spin-Glass QUBO (minimize x^T Q x)",
        "classical_prng_greedy_20": {
            "best": float(min(prng_greedy)),
            "mean": float(np.mean(prng_greedy)),
            "worst": float(max(prng_greedy)),
            "wall_s": dt_prng_greedy,
        },
        "qrng_only_greedy_20": {
            "best": float(min(qrng_greedy)),
            "mean": float(np.mean(qrng_greedy)),
            "worst": float(max(qrng_greedy)),
            "wall_s": dt_qrng_greedy,
        },
        "classical_sim_annealing_20x300": {
            "best": float(min(sa_energies)),
            "mean": float(np.mean(sa_energies)),
            "worst": float(max(sa_energies)),
            "wall_s": dt_sa,
        },
        "planck2_optical_qubo_raw": {
            "best": float(min(planck_raw_energies)),
            "mean": float(np.mean(planck_raw_energies)),
            "energies": planck_raw_energies,
            "wall_s": float(np.mean(planck_times)),
            "receipts": planck_receipts,
        },
        "hybrid_qrng_planck2_qubo": {
            "best": float(min(planck_hybrid_energies)),
            "mean": float(np.mean(planck_hybrid_energies)),
            "energies": planck_hybrid_energies,
        },
    }

    out_dir = Path("/Users/siddhuchelluru/Documents/Project-KerrQ/MyWork/Ojanvu/qrng-ojanvu/benchmarks")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_json = out_dir / "qubo_local_minima_results.json"
    out_json.write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
