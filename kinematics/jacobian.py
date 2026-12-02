"""Geometric / analytical Jacobian computation."""
from src.core.kinematics import Kinematics

def compute_jacobian(b_deg, h_deg, c_deg, p_deg, y_deg=90.0):
    return Kinematics().jacobian_full(b_deg, h_deg, c_deg, p_deg, y_deg)
