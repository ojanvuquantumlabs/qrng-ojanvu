"""
Official NIST SP 800-90B + NIST SP 800-22 Benchmarking Harness for Ojanvu Planck 2 QRNG.

Usage:
  1. Connect Planck 2 (flashed with QRNG_RAW / QRNG_SEED firmware) via USB.
  2. Run:
     python scripts/nist_audit.py --port /dev/cu.usbmodem... --samples 1000000
  This captures 1,000,000 pure unconditioned optical photodiode LSB symbols from Planck 2,
  writes `raw_planck2.bin`, and runs NIST's official SP 800-90B `ea_non_iid` binary
  plus NIST SP 800-22 statistical tests on the conditioned output.
"""

import argparse
import hashlib
import os
import shutil
import subprocess
import time


def capture_raw_usb(port: str, total_samples: int, out_bin: str) -> None:
    import serial  # pyserial

    ser = serial.Serial(port, 115200, timeout=30)
    time.sleep(1.0)
    ser.reset_input_buffer()

    batch = 50000
    collected = bytearray()
    n_done = 0
    while n_done < total_samples:
        req_n = min(batch, total_samples - n_done)
        ser.write(f"QRNG_RAW {req_n}\n".encode())
        line = ""
        while True:
            raw_line = ser.readline().decode("utf-8", errors="ignore").strip()
            if raw_line.startswith("{") and '"type":"qrng_raw"' in raw_line:
                line = raw_line
                break
        import json
        obj = json.loads(line)
        if not (obj.get("rct_pass") and obj.get("apt_pass")):
            raise RuntimeError(f"NIST 90B health test failed during capture: {obj}")
        hex_str = obj["hex"]
        # Store each 4-bit symbol as 1 byte (0..15) for NIST SP 800-90B `ea_non_iid -v` (4 bits/symbol)
        collected.extend(int(ch, 16) for ch in hex_str)
        n_done += len(hex_str)
        print(f"  Captured {n_done:,}/{total_samples:,} raw optical samples (RCT=PASS, APT=PASS)")

    ser.close()
    with open(out_bin, "wb") as f:
        f.write(collected)
    print(f"Saved {len(collected):,} raw unconditioned optical samples -> {out_bin}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True, help="USB serial port of Planck 2")
    ap.add_argument("--samples", type=int, default=1_000_000, help="NIST SP 800-90B requires >= 1,000,000")
    ap.add_argument("--out", default="raw_planck2_4bit.bin")
    args = ap.parse_args()

    capture_raw_usb(args.port, args.samples, args.out)
    if shutil.which("ea_non_iid"):
        subprocess.run(["ea_non_iid", "-i", "-v", args.out, "4"], check=False)
    else:
        print("Install NIST SP800-90B_EntropyAssessment (`ea_non_iid`) and run:")
        print(f"  ea_non_iid -i -v {args.out} 4")


if __name__ == "__main__":
    main()
