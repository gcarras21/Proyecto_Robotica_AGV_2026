import math
import sys
import os
import numpy as np

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from config import JOINT_LIMITS


class Kinematics:
    def __init__(self):
        # Medidas físicas reales del brazo en mm (calibradas en banco físico)
        self.L1 = 60.0   # Altura Base al eje del Hombro NEMA 17
        self.L2_a = 60.0 # Tramo 1 del hombro (eje a vértice 90°)
        self.L2_b = 120.0# Tramo 2 del hombro (vértice 90° a codo)
        self.L2 = math.sqrt(self.L2_a**2 + self.L2_b**2) # Hipotenusa efectiva ~134.164 mm
        self.phi0 = math.atan2(self.L2_b, self.L2_a)     # Desfase angular del codo respecto a Tramo 1 (~63.435°)
        self.L3 = 122.0  # Codo a Muñeca esférica (Pitch + Roll)
        self.L4 = 0.0    # Desacoplamiento concéntrico Pitch-Roll
        self.L5 = 110.0  # Muñeca esférica a Punta de Garra (TCP)

    def servo_to_math_angles(self, s1, s2, s3, s4, s5=90):
        """
        Convierte ángulos de servo/stepper calibrados a radianes trigonométricos.
        - s1 (Base): 0° = al frente (Eje +X)
        - s2 (Hombro): 0° = Arriba (Subir), 90° = Home horizontal, 180° = Abajo (Bajar)
        - s3 (Codo): 0° = arriba (vertical +Z), 90° = al frente horizontal (+X), 180° = abajo (-Z)
        - s4 (Pitch): ángulo relativo respecto al antebrazo (90° = perpendicular en L, compensa inclinación)
        - s5 (Roll): 0° = izquierda, 90° = centro, 180° = derecha
        """
        q1 = math.radians(s1)
        q2 = math.radians(180.0 - s2)
        theta_forearm = math.radians(90.0 - s3)
        theta_pitch = theta_forearm - math.radians(s4)
        q5 = math.radians(s5 - 90.0)
        return q1, q2, theta_forearm, theta_pitch, q5

    def dh_matrix(self, theta, a, d, alpha):
        """Calcula la matriz de transformación homogénea 4x4 de Denavit-Hartenberg."""
        return np.array([
            [math.cos(theta), -math.sin(theta)*math.cos(alpha),  math.sin(theta)*math.sin(alpha), a*math.cos(theta)],
            [math.sin(theta),  math.cos(theta)*math.cos(alpha), -math.cos(theta)*math.sin(alpha), a*math.sin(theta)],
            [0,                math.sin(alpha),                  math.cos(alpha),                 d],
            [0,                0,                                0,                               1]
        ], dtype=float)

    def rot_x_matrix(self, theta):
        return np.array([
            [1.0, 0.0, 0.0, 0.0],
            [0.0, math.cos(theta), -math.sin(theta), 0.0],
            [0.0, math.sin(theta),  math.cos(theta), 0.0],
            [0.0, 0.0, 0.0, 1.0]
        ], dtype=float)

    def get_dh_matrices(self, s1, s2, s3, s4, s5=90):
        """Devuelve la matriz de transformación 4x4 evaluada para el efector final (Garra)."""
        x_ee, y_ee, z_ee, pitch_deg = self.get_ee_pose(s1, s2, s3, s4, s5)
        q1 = math.radians(s1)
        p_rad = math.radians(pitch_deg)
        q5 = math.radians(s5 - 90.0)
        
        # Matriz de rotación completa: Base (Z) * Pitch (-Y) * Roll (X)
        Rz = np.array([
            [math.cos(q1), -math.sin(q1), 0.0],
            [math.sin(q1),  math.cos(q1), 0.0],
            [0.0, 0.0, 1.0]
        ], dtype=float)
        Ry = np.array([
            [math.cos(-p_rad), 0.0, math.sin(-p_rad)],
            [0.0, 1.0, 0.0],
            [-math.sin(-p_rad), 0.0, math.cos(-p_rad)]
        ], dtype=float)
        Rx = np.array([
            [1.0, 0.0, 0.0],
            [0.0, math.cos(q5), -math.sin(q5)],
            [0.0, math.sin(q5),  math.cos(q5)]
        ], dtype=float)
        R = Rz @ Ry @ Rx
        
        T05 = np.eye(4, dtype=float)
        T05[:3, :3] = R
        T05[:3, 3] = [x_ee, y_ee, z_ee]
        
        return {'T05': T05}

    def forward_kinematics(self, s1, s2, s3, s4, s5=90):
        """
        Calcula las coordenadas 3D de cada articulación y vértice del brazo.
        Retorna 6 puntos: [Base, Hombro, Vértice L (90°), Codo, Muñeca esférica, Punta Garra (TCP)]
        """
        q1 = math.radians(s1)
        q2 = math.radians(180.0 - s2)
        
        p0 = [0.0, 0.0, 0.0]
        p1 = [0.0, 0.0, self.L1]
        
        # Tramo 1 del hombro: va del eje del hombro al vértice de 90° (vertical a 90°)
        r_bend = self.L2_a * math.cos(q2)
        z_bend = self.L1 + self.L2_a * math.sin(q2)
        p_bend = [r_bend * math.cos(q1), r_bend * math.sin(q1), z_bend]
        
        # Tramo 2 del hombro: va del vértice al codo (horizontal a 90°)
        theta_sc = q2 - self.phi0
        r_codo = self.L2 * math.cos(theta_sc)
        z_codo = self.L1 + self.L2 * math.sin(theta_sc)
        p_codo = [r_codo * math.cos(q1), r_codo * math.sin(q1), z_codo]
        
        # Antebrazo: Codo a Muñeca esférica (s3=0° es vertical arriba, 90° recto horizontal, 180° abajo)
        theta_forearm = math.radians(90.0 - s3)
        r_wrist = r_codo + self.L3 * math.cos(theta_forearm)
        z_wrist = z_codo + self.L3 * math.sin(theta_forearm)
        p_wrist = [r_wrist * math.cos(q1), r_wrist * math.sin(q1), z_wrist]
        
        # Punta de Garra (TCP): orientada con el pitch relativo acoplado al antebrazo
        theta_gripper = theta_forearm - math.radians(s4)
        r_ee = r_wrist + self.L5 * math.cos(theta_gripper)
        z_ee = z_wrist + self.L5 * math.sin(theta_gripper)
        p_ee = [r_ee * math.cos(q1), r_ee * math.sin(q1), z_ee]
        
        return [p0, p1, p_bend, p_codo, p_wrist, p_ee]

    def get_ee_pose(self, s1, s2, s3, s4, s5=90):
        """Calcula la posición (X, Y, Z) y Pitch (grados) del efector final."""
        q1 = math.radians(s1)
        q2 = math.radians(180.0 - s2)
        
        theta_sc = q2 - self.phi0
        r_codo = self.L2 * math.cos(theta_sc)
        z_codo = self.L1 + self.L2 * math.sin(theta_sc)
        
        theta_forearm = math.radians(90.0 - s3)
        r_wrist = r_codo + self.L3 * math.cos(theta_forearm)
        z_wrist = z_codo + self.L3 * math.sin(theta_forearm)
        
        theta_gripper = theta_forearm - math.radians(s4)
        pitch_deg = math.degrees(theta_gripper)
        r_ee = r_wrist + self.L5 * math.cos(theta_gripper)
        z_ee = z_wrist + self.L5 * math.sin(theta_gripper)
        
        x_ee = r_ee * math.cos(q1)
        y_ee = r_ee * math.sin(q1)
        return x_ee, y_ee, z_ee, pitch_deg

    def inverse_kinematics(self, x, y, z, pitch_deg):
        """
        Cinemática Inversa Analítica Exacta.
        Retorna (s1, s2, s3, s4) dentro de límites o None si es inalcanzable.
        """
        pitch_rad = math.radians(pitch_deg)
        q1 = math.atan2(y, x)
        s1 = math.degrees(q1)
        
        r = math.sqrt(x**2 + y**2)
        r_wrist = r - self.L5 * math.cos(pitch_rad)
        z_wrist = z - self.L5 * math.sin(pitch_rad)
        
        dr = r_wrist
        dz = z_wrist - self.L1
        D = math.sqrt(dr**2 + dz**2)
        
        max_reach = self.L2 + self.L3
        min_reach = abs(self.L2 - self.L3)
        
        if D > max_reach:
            if D - max_reach < 1.0:
                D = max_reach
            else:
                return None
        if D < min_reach:
            return None
            
        cos_gamma1 = (self.L2**2 + D**2 - self.L3**2) / (2.0 * self.L2 * D)
        cos_gamma1 = max(-1.0, min(1.0, cos_gamma1))
        gamma1 = math.acos(cos_gamma1)
        
        phi = math.atan2(dz, dr)
        
        b_min, b_max = JOINT_LIMITS['B']['min'], JOINT_LIMITS['B']['max']
        h_min, h_max = JOINT_LIMITS['H']['min'], JOINT_LIMITS['H']['max']
        c_min, c_max = JOINT_LIMITS['C']['min'], JOINT_LIMITS['C']['max']
        p_min, p_max = JOINT_LIMITS['P']['min'], JOINT_LIMITS['P']['max']
        
        best_sol = None
        # Probar configuraciones: codo arriba (-1) y codo abajo (+1)
        for sign in [-1, 1]:
            theta_sc = phi + sign * gamma1
            q2 = theta_sc + self.phi0
            s2 = 180.0 - math.degrees(q2)
            
            r_codo = self.L2 * math.cos(theta_sc)
            z_codo = self.L1 + self.L2 * math.sin(theta_sc)
            
            dr_forearm = r_wrist - r_codo
            dz_forearm = z_wrist - z_codo
            theta_forearm = math.atan2(dz_forearm, dr_forearm)
            s3 = 90.0 - math.degrees(theta_forearm)
            
            # Ángulo relativo de muñeca pitch: theta_gripper = theta_forearm - s4 => s4 = theta_forearm - pitch
            s4 = math.degrees(theta_forearm) - pitch_deg
            
            if (b_min - 2 <= s1 <= b_max + 2 and
                h_min - 2 <= s2 <= h_max + 2 and
                c_min - 2 <= s3 <= c_max + 2 and
                p_min - 2 <= s4 <= p_max + 2):
                best_sol = (int(round(s1)), int(round(s2)), int(round(s3)), int(round(s4)))
                break
                
        return best_sol

    def clamp(self, v, vmin, vmax):
        return max(vmin, min(vmax, v))

    def jacobian_full(self, s1, s2, s3, s4, h=1.0):
        """Calcula el Jacobiano numérico 4x4."""
        x0, y0, z0, p0 = self.get_ee_pose(s1, s2, s3, s4, 90)
        J = np.zeros((4, 4), dtype=float)
        for j in range(4):
            b, h_sh, c, p = s1, s2, s3, s4
            if j == 0: b += h
            elif j == 1: h_sh += h
            elif j == 2: c += h
            elif j == 3: p += h
            
            xp, yp, zp, pp = self.get_ee_pose(b, h_sh, c, p, 90)
            J[0, j] = (xp - x0) / h
            J[1, j] = (yp - y0) / h
            J[2, j] = (zp - z0) / h
            J[3, j] = (pp - p0) / h
        return J

    def inverse_kinematics_dls(self, Xt, Yt, Zt, Pt, s1_seed, s2_seed, s3_seed, s4_seed, max_iters=100, tol_pos=1.0, tol_ang=2.0):
        """Algoritmo Numérico Damped Least Squares (DLS)."""
        s = np.array([s1_seed, s2_seed, s3_seed, s4_seed], dtype=float)
        best_cost = None
        best_err_pos = None
        best_err_ang = None
        best_s = np.copy(s)
        lam = 0.5
        
        b_min, b_max = JOINT_LIMITS['B']['min'], JOINT_LIMITS['B']['max']
        h_min, h_max = JOINT_LIMITS['H']['min'], JOINT_LIMITS['H']['max']
        c_min, c_max = JOINT_LIMITS['C']['min'], JOINT_LIMITS['C']['max']
        p_min, p_max = JOINT_LIMITS['P']['min'], JOINT_LIMITS['P']['max']
        
        for _ in range(max_iters):
            x0, y0, z0, p0 = self.get_ee_pose(s[0], s[1], s[2], s[3], 90)
            e = np.array([Xt - x0, Yt - y0, Zt - z0, Pt - p0])
            
            err_pos = math.sqrt(e[0]**2 + e[1]**2 + e[2]**2)
            err_ang = abs(e[3])
            cost = err_pos + (err_ang * 2.0)
            
            if best_cost is None or cost < best_cost:
                best_cost = cost
                best_err_pos = err_pos
                best_err_ang = err_ang
                best_s = np.copy(s)
                
            if err_pos < tol_pos and err_ang < tol_ang:
                break
                
            J = self.jacobian_full(s[0], s[1], s[2], s[3], h=1.0)
            Jt = J.T
            
            try:
                ds = np.linalg.inv(Jt @ J + (lam**2)*np.eye(4)) @ Jt @ e
            except np.linalg.LinAlgError:
                break
                
            norm_ds = np.linalg.norm(ds)
            max_step = 8.0
            if norm_ds > max_step:
                ds = ds * (max_step / norm_ds)
                
            s += ds
            s[0] = np.clip(s[0], b_min, b_max)
            s[1] = np.clip(s[1], h_min, h_max)
            s[2] = np.clip(s[2], c_min, c_max)
            s[3] = np.clip(s[3], p_min, p_max)
            
        return best_s[0], best_s[1], best_s[2], best_s[3], best_err_pos, best_err_ang

    def inverse_kinematics_iterative(self, x, y, z, pitch, seed_s1=0, seed_s2=90, seed_s3=0, seed_s4=90):
        """
        Resuelve la Cinemática Inversa priorizando la solución analítica exacta instantánea.
        Si la solución analítica está en singularidad o fuera de límites, recurre a DLS numérico.
        """
        # 1. Intentar analítica exacta (0 ms)
        sol_ana = self.inverse_kinematics(x, y, z, pitch)
        if sol_ana is not None:
            return sol_ana
            
        # 2. Respaldo numérico con múltiples semillas
        seeds = [
            (seed_s1, seed_s2, seed_s3, seed_s4),
            (0, 90, 0, 90),
            (seed_s1, 45, 90, 90),
            (seed_s1, 120, 45, 90),
            (seed_s1, 60, 135, 90)
        ]
        
        best_sol = None
        best_cost = float('inf')
        
        for (s1_s, s2_s, s3_s, s4_s) in seeds:
            res = self.inverse_kinematics_dls(
                x, y, z, pitch, s1_s, s2_s, s3_s, s4_s, max_iters=40, tol_pos=1.0, tol_ang=2.0
            )
            if res[0] is None:
                continue
            s1_new, s2_new, s3_new, s4_new, err_pos, err_ang = res
            
            ds1 = s1_new - seed_s1
            ds2 = s2_new - seed_s2
            ds3 = s3_new - seed_s3
            ds4 = s4_new - seed_s4
            dqn = math.sqrt(ds1*ds1 + ds2*ds2 + ds3*ds3 + ds4*ds4)
            
            cost = err_pos + err_ang + 0.05 * dqn
            
            if best_sol is None or cost < best_cost:
                best_cost = cost
                best_sol = (s1_new, s2_new, s3_new, s4_new, err_pos, err_ang)
                
        if best_sol and best_sol[4] < 15.0:
            return int(round(best_sol[0])), int(round(best_sol[1])), int(round(best_sol[2])), int(round(best_sol[3]))
            
        return None

    def inverse_kinematics_auto_pitch(self, x, y, z):
        """Busca automáticamente el Pitch óptimo entre -90° (abajo) y 45° (arriba)."""
        for p in range(-90, 46, 5):
            res = self.inverse_kinematics(x, y, z, pitch_deg=p)
            if res is not None:
                s1, s2, s3, s4 = res
                return (s1, s2, s3, s4, p)
        return None
