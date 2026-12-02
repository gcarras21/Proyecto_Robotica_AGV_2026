"""Forward kinematics (Denavit-Hartenberg + coupled forearm/wrist model)."""
from src.core.kinematics import Kinematics

def forward_kinematics(b_deg, h_deg, c_deg, p_deg, y_deg=90.0):
    return Kinematics().forward_kinematics(b_deg, h_deg, c_deg, p_deg, y_deg)

def get_ee_pose(b_deg, h_deg, c_deg, p_deg, y_deg=90.0):
    return Kinematics().get_ee_pose(b_deg, h_deg, c_deg, p_deg, y_deg)
