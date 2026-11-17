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
        self.alpha_L2 = math.atan2(self.L2_a, self.L2_b) # Desfase angular ~26.565°
        self.beta_L2 = math.pi / 2.0 - self.alpha_L2     # Complemento ~63.435°
        self.L3 = 122.0  # Codo a Muñeca esférica (Pitch + Roll)
        self.L4 = 0.0    # Desacoplamiento concéntrico Pitch-Roll
        self.L5 = 110.0  # Muñeca esférica a Punta de Garra (TCP)

    def servo_to_math_angles(self, s1, s2, s3, s4, s5=90):
        """
        Convierte ángulos de servo/stepper calibrados a radianes trigonométricos.
        - s1 (Base): 0° = al frente (Eje +X)
        - s2 (Hombro): 90° = Home vertical
        - s3 (Codo): 0° = plegado arriba (como en la foto), 90° = al frente recto, 180° = abajo
        - s4 (Pitch): 0° = arriba (+90°), 90° = nivelado horizontal (0°), 180° = abajo (-90°)
        - s5 (Roll): 0° = izquierda, 90° = centro, 180° = derecha
        """
        q1 = math.radians(s1)
        q2 = math.radians(s2)
        q_forearm = math.radians(90.0 - s3)
        q3 = q_forearm - q2
        q4 = math.radians(90.0 - s4)
        q5 = math.radians(s5 - 90.0)
        return q1, q2, q3, q4, q5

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
        """Devuelve las matrices 4x4 evaluadas en el instante actual."""
        q1, q2, q3, q4, q5 = self.servo_to_math_angles(s1, s2, s3, s4, s5)
        
        # Parámetros DH estándar: [theta, a, d, alpha]
        T01 = self.dh_matrix(q1, 0.0, self.L1, math.pi / 2.0)
        T12 = self.dh_matrix(q2, self.L2, 0.0, 0.0)
        T23 = self.dh_matrix(q3, self.L3, 0.0, 0.0)
        T34 = self.dh_matrix(q4, self.L4, 0.0, -math.pi / 2.0)
        
        # T45: Extensión de garra L5 con rotación axial de Roll (q5)
        T45_ext = self.dh_matrix(0.0, self.L5, 0.0, 0.0)
        T45_roll = self.rot_x_matrix(q5)
        T45 = np.dot(T45_ext, T45_roll)
        
        T02 = np.dot(T01, T12)
        T03 = np.dot(T02, T23)
        T04 = np.dot(T03, T34)
        T05 = np.dot(T04, T45)
        
        return {
            'T01': T01, 'T12': T12, 'T23': T23, 'T34': T34, 'T45': T45,
            'T02': T02, 'T03': T03, 'T04': T04, 'T05': T05
        }

    def forward_kinematics(self, s1, s2, s3, s4, s5=90):
        """
        Calcula las coordenadas 3D de cada articulación y vértice del brazo.
        Retorna 6 puntos: [Base, Hombro, Vértice L (90°), Codo, Muñeca esférica, Punta Garra (TCP)]
        """
        q1 = math.radians(s1)
        q2 = math.radians(s2)
        q_forearm = math.radians(90.0 - s3)
        q_wrist = math.radians(90.0 - s4)
        ee_pitch_rad = q_forearm + q_wrist
        
        p0 = [0.0, 0.0, 0.0]
        p1 = [0.0, 0.0, self.L1]
        
        # Vértice intermedio en L del hombro (para reflejar fielmente la pieza física)
        r_bend = self.L2_a * math.cos(q2 + self.beta_L2)
        z_bend = self.L1 + self.L2_a * math.sin(q2 + self.beta_L2)
        p_bend = [r_bend * math.cos(q1), r_bend * math.sin(q1), z_bend]
        
        # Codo
        r_codo = self.L2 * math.cos(q2)
        z_codo = self.L1 + self.L2 * math.sin(q2)
        p_codo = [r_codo * math.cos(q1), r_codo * math.sin(q1), z_codo]
        
        # Muñeca esférica (centro concéntrico de Pitch y Roll)
        r_wrist = r_codo + self.L3 * math.cos(q_forearm)
        z_wrist = z_codo + self.L3 * math.sin(q_forearm)
        p_wrist = [r_wrist * math.cos(q1), r_wrist * math.sin(q1), z_wrist]
        
        # Punta de Garra (TCP)
        r_ee = r_wrist + self.L5 * math.cos(ee_pitch_rad)
        z_ee = z_wrist + self.L5 * math.sin(ee_pitch_rad)
        p_ee = [r_ee * math.cos(q1), r_ee * math.sin(q1), z_ee]
        
        return [p0, p1, p_bend, p_codo, p_wrist, p_ee]

    def get_ee_pose(self, s1, s2, s3, s4, s5=90):
        """Calcula la posición (X, Y, Z) y Pitch (grados) del efector final."""
        q1 = math.radians(s1)
        q2 = math.radians(s2)
        q_forearm = math.radians(90.0 - s3)
        q_wrist = math.radians(90.0 - s4)
        ee_pitch_rad = q_forearm + q_wrist
        
        r_codo = self.L2 * math.cos(q2)
        z_codo = self.L1 + self.L2 * math.sin(q2)
        
        r_wrist = r_codo + self.L3 * math.cos(q_forearm)
        z_wrist = z_codo + self.L3 * math.sin(q_forearm)
        
        r_ee = r_wrist + self.L5 * math.cos(ee_pitch_rad)
        z_ee = z_wrist + self.L5 * math.sin(ee_pitch_rad)
        
        x_ee = r_ee * math.cos(q1)
        y_ee = r_ee * math.sin(q1)
        return x_ee, y_ee, z_ee, math.degrees(ee_pitch_rad)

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
            q2 = phi + sign * gamma1
            s2 = math.degrees(q2)
            
            r_codo = self.L2 * math.cos(q2)
            z_codo = self.L1 + self.L2 * math.sin(q2)
            
            dr_forearm = r_wrist - r_codo
            dz_forearm = z_wrist - z_codo
            q_forearm = math.atan2(dz_forearm, dr_forearm)
            s3 = 90.0 - math.degrees(q_forearm)
            
            q_wrist = pitch_rad - q_forearm
            s4 = 90.0 - math.degrees(q_wrist)
            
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
