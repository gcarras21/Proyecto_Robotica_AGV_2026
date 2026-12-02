"""Monte Carlo reachable workspace envelope analysis."""
import csv
import math
import os
import random
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config import JOINT_LIMITS
from src.core.kinematics import Kinematics


def main(samples=500):
    random.seed(42)
    kin = Kinematics()
    radii, zs = [], []
    for _ in range(samples):
        b = random.uniform(JOINT_LIMITS["B"]["min"], JOINT_LIMITS["B"]["max"])
        h = random.uniform(JOINT_LIMITS["H"]["min"], JOINT_LIMITS["H"]["max"])
        c = random.uniform(JOINT_LIMITS["C"]["min"], JOINT_LIMITS["C"]["max"])
        p = random.uniform(JOINT_LIMITS["P"]["min"], JOINT_LIMITS["P"]["max"])
        x, y, z, _ = kin.get_ee_pose(b, h, c, p)
        radii.append(math.hypot(x, y))
        zs.append(z)
    print(f"Samples: {samples} | Radial: [{min(radii):.1f}, {max(radii):.1f}] mm | Z: [{min(zs):.1f}, {max(zs):.1f}] mm")
    out_dir = Path(ROOT) / "simulation" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "workspace_envelope.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["radial_mm", "z_mm"])
        for r, z in zip(radii, zs):
            w.writerow([round(r, 2), round(z, 2)])


if __name__ == "__main__":
    main()
