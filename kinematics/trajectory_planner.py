"""Trajectory & path planner (RRT + quintic/LSPB waypoint interpolation)."""
from src.core.path_planner import RRT
import numpy as np

def quintic_segment(q0, q1, duration_s=1.0, steps=50):
    t = np.linspace(0.0, duration_s, steps)
    tau = t / max(duration_s, 1e-6)
    s = 10 * tau**3 - 15 * tau**4 + 6 * tau**5
    q0_arr, q1_arr = np.asarray(q0, dtype=float), np.asarray(q1, dtype=float)
    return q0_arr + np.outer(s, q1_arr - q0_arr)

__all__ = ['RRT', 'quintic_segment']
