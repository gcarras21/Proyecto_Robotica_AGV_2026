"""Closed-form analytical inverse kinematics solver."""
from src.core.kinematics import Kinematics

def solve_analytical_ik(x, y, z, pitch_deg=0.0):
    return Kinematics().inverse_kinematics(x, y, z, pitch_deg)
