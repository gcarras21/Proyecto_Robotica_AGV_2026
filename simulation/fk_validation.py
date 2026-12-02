"""Forward Kinematics physical validation benchmark (Table 8 comparison)."""
import csv
import math
import os
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.core.kinematics import Kinematics

TABLE_8 = [
    ("Home", (0.0, 90.0, 0.0, 90.0), (121.0, 0.0, 518.0)),
    ("Straight Ext.", (0.0, 90.0, 90.0, 90.0), (350.0, 1.0, 286.0)),
    ("Flexometer Ref.", (0.0, 90.0, 180.0, 0.0), (229.0, 0.0, 168.0)),
    ("Front Low", (0.0, 113.6, 153.5, 2.8), (248.0, 1.5, 115.0)),
    ("Diagonal", (-26.6, 60.2, 173.9, 80.9), (198.0, -98.5, 165.0)),
]


DECK_HEIGHT_MM = 63.0  # Base deck height above floor (Table 8 floor-referenced TCP)


def main():
    kin = Kinematics()
    out_dir = Path(ROOT) / "simulation" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, q, measured in TABLE_8:
        x, y, z_arm, pitch = kin.get_ee_pose(*q)
        z = z_arm + DECK_HEIGHT_MM
        err = math.dist((x, y, z), measured)
        rows.append([name, *q, round(x, 2), round(y, 2), round(z, 2), round(pitch, 2), *measured, round(err, 2)])
        print(f"{name:16s} | Model=({x:6.1f}, {y:6.1f}, {z:6.1f}) | Meas={measured} | Err={err:.2f} mm")
    with open(out_dir / "fk_validation.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["pose", "B", "H", "C", "P", "model_x", "model_y", "model_z", "model_pitch", "meas_x", "meas_y", "meas_z", "error_mm"])
        w.writerows(rows)


if __name__ == "__main__":
    main()
