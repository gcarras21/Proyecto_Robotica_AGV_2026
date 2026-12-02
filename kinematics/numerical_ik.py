"""Numerical IK solvers (Newton-Raphson & Levenberg-Marquardt / DLS)."""
from src.core.kinematics import Kinematics

def solve_newton_raphson(target_xyz_pitch, initial_q=(0, 90, 0, 90)):
    return Kinematics().inverse_kinematics_iterative(*target_xyz_pitch, initial_angles=initial_q)

def solve_dls(target_xyz_pitch, initial_q=(0, 90, 0, 90)):
    return Kinematics().inverse_kinematics_dls(*target_xyz_pitch, *initial_q)
