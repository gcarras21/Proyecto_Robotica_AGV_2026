"""Yoshikawa manipulability index and singular-value conditioning."""
import numpy as np
from src.core.kinematics import Kinematics

def yoshikawa_manipulability(b_deg, h_deg, c_deg, p_deg, y_deg=90.0):
    J = Kinematics().jacobian_full(b_deg, h_deg, c_deg, p_deg, y_deg)[:3, :4]
    det = float(np.linalg.det(J @ J.T))
    return float(np.sqrt(max(det, 0.0)))
