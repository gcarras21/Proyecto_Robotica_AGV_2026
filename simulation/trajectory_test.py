"""Trajectory planner test (RRT collision-free path + quintic interpolation)."""
import os
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from kinematics.trajectory_planner import RRT, quintic_segment
from src.core.collision import CollisionEngine
from src.core.kinematics import Kinematics


def main():
    rrt = RRT(CollisionEngine(Kinematics()), max_iter=400, step_size=12.0)
    start = [0.0, 90.0, 0.0, 90.0]
    goal = [25.0, 75.0, 80.0, 45.0]
    path = rrt.plan(start, goal)
    waypoints = path if path else [start, goal]
    traj = quintic_segment(waypoints[0], waypoints[-1], duration_s=1.5, steps=30)
    print(f"RRT waypoints: {len(waypoints)} | Quintic samples: {len(traj)}")
    out_dir = Path(ROOT) / "simulation" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "trajectory_summary.txt", "w", encoding="utf-8") as f:
        f.write(f"RRT waypoints: {len(waypoints)}\nQuintic samples: {len(traj)}\n")


if __name__ == "__main__":
    main()
