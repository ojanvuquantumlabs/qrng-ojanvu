"""Generate publication-quality visual comparison charts for qrng-ojanvu benchmarks."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


def main() -> None:
    bdir = Path("/Users/siddhuchelluru/Documents/Project-KerrQ/MyWork/Ojanvu/qrng-ojanvu/benchmarks")
    pqc = json.loads((bdir / "pqc_security_results.json").read_text())
    qubo = json.loads((bdir / "qubo_local_minima_results.json").read_text())

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.size": 10,
        "axes.edgecolor": "#cbd5e1",
        "axes.linewidth": 0.8,
    })

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2), dpi=180)
    fig.patch.set_facecolor("#ffffff")

    # Panel 1: PQC / Cryptographic Key & Nonce Uniqueness under VM/Container Cloning
    categories = ["AES-256-GCM\nNonces", "Ed25519\nSigning Keys", "X25519\nKey Exchange", "ML-KEM-768\nPQC Seeds"]
    cloned_vals = [
        pqc["cloned_prng"]["aes_gcm_nonce_uniqueness_pct"],
        pqc["cloned_prng"]["ed25519_uniqueness_pct"],
        pqc["cloned_prng"]["x25519_uniqueness_pct"],
        pqc["cloned_prng"]["mlkem768_seed_uniqueness_pct"],
    ]
    planck_vals = [
        pqc["planck2_qrng"]["aes_gcm_nonce_uniqueness_pct"],
        pqc["planck2_qrng"]["ed25519_uniqueness_pct"],
        pqc["planck2_qrng"]["x25519_uniqueness_pct"],
        pqc["planck2_qrng"]["mlkem768_seed_uniqueness_pct"],
    ]

    x = np.arange(len(categories))
    w = 0.36
    b1 = ax1.bar(x - w / 2, cloned_vals, w, label="Cloned-State PRNG (87.5% collision)", color="#ef4444", alpha=0.88)
    b2 = ax1.bar(x + w / 2, planck_vals, w, label="Planck 2 qrng-ojanvu (0% collision)", color="#0f172a", alpha=0.92)
    ax1.set_ylim(0, 135)
    ax1.set_ylabel("Unique Key / Nonce Rate (%)")
    ax1.set_title("Cloned VM/Container Cryptographic Uniqueness\n(AES-GCM Two-Time-Pad Breach: PRNG=YES, Planck 2=NO)", fontweight="bold", fontsize=10.5)
    ax1.set_xticks(x)
    ax1.set_xticklabels(categories)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.legend(loc="upper left", frameon=True, fontsize=8.5)
    for bar in b1:
        ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 2, f"{bar.get_height():.1f}%", ha="center", va="bottom", fontsize=8, color="#b91c1c")
    for bar in b2:
        ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 2, f"{bar.get_height():.0f}%", ha="center", va="bottom", fontsize=8, fontweight="bold", color="#0f172a")

    # Panel 2: 64-Variable Frustrated Spin-Glass QUBO (Mean Energy, more negative = better)
    methods = [
        "QRNG-Only\nGreedy (20x)",
        "PRNG\nGreedy (20x)",
        "Simulated\nAnnealing (20x300)",
        "Planck 2\nQUBO RAW (3/3)",
    ]
    means = [
        abs(qubo["qrng_only_greedy_20"]["mean"]),
        abs(qubo["classical_prng_greedy_20"]["mean"]),
        abs(qubo["classical_sim_annealing_20x300"]["mean"]),
        abs(qubo["planck2_optical_qubo_raw"]["mean"]),
    ]
    raw_labels = [
        f"-{m:.2f}" for m in means
    ]
    colors = ["#94a3b8", "#64748b", "#3b82f6", "#10b981"]
    bars2 = ax2.bar(methods, means, width=0.55, color=colors, alpha=0.92)
    ax2.set_ylim(450, 575)
    ax2.set_ylabel("Mean Energy Magnitude |-E| (Higher = Deeper Minimum)")
    ax2.set_title("64-Var Frustrated Spin-Glass Local-Minima Escape\n(QRNG alone traps at -491.99; Planck 2 QUBO hits -552.99 RAW 3/3)", fontweight="bold", fontsize=10.5)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    for bar, lbl in zip(bars2, raw_labels):
        ax2.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 2.5, lbl, ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    plt.tight_layout(pad=2.0)
    out_png = bdir / "qrng_benchmark_charts.png"
    fig.savefig(out_png, dpi=180)
    print(f"Saved chart: {out_png}")


if __name__ == "__main__":
    main()
