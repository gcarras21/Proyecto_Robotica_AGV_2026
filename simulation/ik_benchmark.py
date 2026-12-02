"""Inverse Kinematics solver benchmark (Analytical vs. Newton-Raphson vs. DLS/LM)."""
import csv
import math
import os
import sys
import time
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.core.kinematics import Kinematics


def main():
    kin = Kinematics()
    targets = [
        kin.get_ee_pose(0, 45, 60, 60),
        kin.get_ee_pose(30, 70, 90, 45),
        kin.get_ee_pose(-45, 80, 110, 30),
        kin.get_ee_pose(15, 100, 130, 15),
    ]
    out_dir = Path(ROOT) / "simulation" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for idx, tgt in enumerate(targets, 1):
        for name, fn in [
            ("Analytical", lambda t: kin.inverse_kinematics(*t)),
            ("Newton-Raphson", lambda t: kin.inverse_kinematics_iterative(*t)),
            ("LM/DLS", lambda t: kin.inverse_kinematics_dls(*t, 0, 90, 0, 90)),
        ]:
            t0 = time.perf_counter()
            sol = fn(tgt)
            ms = (time.perf_counter() - t0) * 1000.0
            err = math.dist(kin.get_ee_pose(*sol[:4])[:3], tgt[:3]) if sol else float("nan")
            rows.append([idx, name, round(ms, 3), round(err, 4)])
            print(f"Target {idx} | {name:15s} | {ms:6.3f} ms | err={err:.4f} mm")
    with open(out_dir / "ik_benchmark.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["target_idx", "solver", "time_ms", "pos_error_mm"])
        w.writerows(rows)


if __name__ == "__main__":
    main()
