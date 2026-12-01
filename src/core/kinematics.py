import math
import sys
import os
import numpy as np

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from config import JOINT_LIMITS


class Kinematics:
    IK_POSITION_TOL = 1.0  # mm, comprobados con FK antes de aceptar DLS
    IK_ANGLE_TOL = 2.0     # grados de pitch
    JOINT_KEYS = ('B', 'H', 'C', 'P')
    _EPS = 1e-7

    def __init__(self):
        # Medidas físicas reales del brazo en mm (verificadas con flexómetro desde la base del AGV)
        # Base AGV (Frame 0, a 63 mm del suelo) -> Torreta (85 mm) -> Eje Hombro NEMA 17 (+80 mm) = 165 mm
        self.L1 = 165.0  # Altura Base AGV (Frame 0) al eje del Hombro NEMA 17 (228 mm desde el suelo)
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
        theta_forearm = math.radians(180.0 - s2 - s3)
        theta_pitch = theta_forearm + math.radians(90.0 - s4)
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
        
        # Marcos acumulados y relativos para ambos visores. El codo se modela
        # con orientación absoluta: no sumar otra vez el ángulo del hombro.
        points = self.forward_kinematics(s1, s2, s3, s4, s5)
        _, q2, forearm, tool, _ = self.servo_to_math_angles(s1, s2, s3, s4, s5)

        def frame(position, angle):
            c, s = math.cos(angle), math.sin(angle)
            transform = np.eye(4)
            transform[:3, :3] = Rz @ np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
            transform[:3, 3] = position
            return transform

        frames = [np.eye(4), frame(points[1], 0),
                  frame(points[3], q2 - self.phi0), frame(points[4], forearm),
                  frame(points[4], tool), T05]
        matrices = {f'T0{i}': frames[i] for i in range(1, 6)}
        for i in range(1, 5):
            matrices[f'T{i}{i+1}'] = np.linalg.inv(frames[i]) @ frames[i+1]
        return matrices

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
        
        # Antebrazo: Codo acoplado físicamente al hombro (en H=90°: C=0° arriba, 90° recto, 180° abajo)
        theta_forearm = math.radians(180.0 - s2 - s3)
        r_wrist = r_codo + self.L3 * math.cos(theta_forearm)
        z_wrist = z_codo + self.L3 * math.sin(theta_forearm)
        p_wrist = [r_wrist * math.cos(q1), r_wrist * math.sin(q1), z_wrist]
        
        # Punta de Garra (TCP): orientada con pitch relativo al antebrazo (P=90° recto, P=0° +90°, P=180° -90°)
        theta_gripper = theta_forearm + math.radians(90.0 - s4)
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
        
        theta_forearm = math.radians(180.0 - s2 - s3)
        r_wrist = r_codo + self.L3 * math.cos(theta_forearm)
        z_wrist = z_codo + self.L3 * math.sin(theta_forearm)
        
        theta_gripper = theta_forearm + math.radians(90.0 - s4)
        pitch_deg = math.degrees(theta_gripper)
        r_ee = r_wrist + self.L5 * math.cos(theta_gripper)
        z_ee = z_wrist + self.L5 * math.sin(theta_gripper)
        
        x_ee = r_ee * math.cos(q1)
        y_ee = r_ee * math.sin(q1)
        return x_ee, y_ee, z_ee, pitch_deg

    def valid_joint_angles(self, angles):
        """Valida B/H/C/P sin ampliar los límites mecánicos."""
        return len(angles) == 4 and all(
            math.isfinite(v) and JOINT_LIMITS[k]['min'] <= v <= JOINT_LIMITS[k]['max']
            for k, v in zip(self.JOINT_KEYS, angles)
        )

    def solution_within_tolerance(self, angles, target, tol_pos=None, tol_ang=None):
        """La aceptación siempre incluye límites, posición Y orientación."""
        if not self.valid_joint_angles(angles) or not all(math.isfinite(v) for v in target):
            return False
        actual = self.get_ee_pose(*angles)
        pos_error = math.dist(actual[:3], target[:3])
        angle_error = abs(actual[3] - target[3])
        return (pos_error <= (self.IK_POSITION_TOL if tol_pos is None else tol_pos) and
                angle_error <= (self.IK_ANGLE_TOL if tol_ang is None else tol_ang))

    def _equivalent_angles(self, angle, key):
        limits = JOINT_LIMITS[key]
        first = math.ceil((limits['min'] - angle - self._EPS) / 360.0)
        last = math.floor((limits['max'] - angle + self._EPS) / 360.0)
        return [max(limits['min'], min(limits['max'], angle + 360.0 * turn))
                for turn in range(first, last + 1)]

    def inverse_kinematics_solutions(self, x, y, z, pitch_deg, seed=None):
        """Enumera las ramas geométricas válidas, sin redondear las articulaciones."""
        target = (x, y, z, pitch_deg)
        if not all(math.isfinite(v) for v in target):
            return []
        min_pitch = 270 - JOINT_LIMITS['H']['max'] - JOINT_LIMITS['C']['max'] - JOINT_LIMITS['P']['max']
        max_pitch = 270 - JOINT_LIMITS['H']['min'] - JOINT_LIMITS['C']['min'] - JOINT_LIMITS['P']['min']
        if not (min_pitch - self._EPS <= pitch_deg <= max_pitch + self._EPS):
            return []
        reference = seed if seed is not None else tuple(JOINT_LIMITS[k]['init'] for k in self.JOINT_KEYS)
        if not self.valid_joint_angles(reference):
            return []
        pitch_rad = math.radians(pitch_deg)
        radius = math.hypot(x, y)
        azimuth = math.degrees(math.atan2(y, x)) if radius > self._EPS else reference[0]
        dz = z - self.L5 * math.sin(pitch_rad) - self.L1
        max_reach = self.L2 + self.L3
        min_reach = abs(self.L2 - self.L3)
        solutions = []
        # El TCP puede quedar detrás del eje de la base: conservar el radio
        # con signo evita perder posturas alcanzables al usar siempre hypot.
        for radial_sign in (1, -1):
            bases = self._equivalent_angles(azimuth + (180 if radial_sign < 0 else 0), 'B')
            dr = radial_sign * radius - self.L5 * math.cos(pitch_rad)
            distance = math.hypot(dr, dz)
            if distance < min_reach - self._EPS or distance > max_reach + self._EPS or distance < self._EPS:
                continue
            distance = max(min_reach, min(max_reach, distance))
            cosine = (self.L2**2 + distance**2 - self.L3**2) / (2 * self.L2 * distance)
            gamma = math.acos(max(-1.0, min(1.0, cosine)))
            phi = math.atan2(dz, dr)
            for sign in (-1, 1):
                theta = phi + sign * gamma
                shoulder = 180 - math.degrees(theta + self.phi0)
                forearm = math.atan2(dz - self.L2 * math.sin(theta), dr - self.L2 * math.cos(theta))
                forearm_deg = math.degrees(forearm)
                for base in bases:
                    for h in self._equivalent_angles(shoulder, 'H'):
                        for elbow in self._equivalent_angles(180 - h - forearm_deg, 'C'):
                            wrist = (180 - h - elbow) + 90 - pitch_deg
                            raw = (base, h, elbow, wrist)
                            if not all(JOINT_LIMITS[k]['min'] - self._EPS <= v <= JOINT_LIMITS[k]['max'] + self._EPS
                                       for k, v in zip(self.JOINT_KEYS, raw)):
                                continue
                            candidate = tuple(max(JOINT_LIMITS[k]['min'], min(JOINT_LIMITS[k]['max'], v))
                                              for k, v in zip(self.JOINT_KEYS, raw))
                            if self.solution_within_tolerance(candidate, target, 1e-5, 1e-5):
                                solutions.append(candidate)
        return solutions

    def inverse_kinematics(self, x, y, z, pitch_deg, seed=None):
        """Selecciona la rama más cercana a la postura actual (o Home)."""
        solutions = self.inverse_kinematics_solutions(x, y, z, pitch_deg, seed)
        reference = seed if seed is not None else tuple(JOINT_LIMITS[k]['init'] for k in self.JOINT_KEYS)
        return min(solutions, key=lambda q: math.dist(q, reference)) if solutions else None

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
        if not all(math.isfinite(v) for v in (Xt, Yt, Zt, Pt, *s)):
            return (None, None, None, None, float('inf'), float('inf'))
        s = np.clip(s, [JOINT_LIMITS[k]['min'] for k in self.JOINT_KEYS],
                    [JOINT_LIMITS[k]['max'] for k in self.JOINT_KEYS])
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
                ds = np.linalg.solve(Jt @ J + (lam**2)*np.eye(4), Jt @ e)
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
        target = (x, y, z, pitch)
        reference = (seed_s1, seed_s2, seed_s3, seed_s4)
        if not all(math.isfinite(v) for v in target) or not self.valid_joint_angles(reference):
            return None
        sol_ana = self.inverse_kinematics(x, y, z, pitch, seed=reference)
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
            if not self.solution_within_tolerance((s1_new, s2_new, s3_new, s4_new), target):
                continue
            
            ds1 = s1_new - seed_s1
            ds2 = s2_new - seed_s2
            ds3 = s3_new - seed_s3
            ds4 = s4_new - seed_s4
            dqn = math.sqrt(ds1*ds1 + ds2*ds2 + ds3*ds3 + ds4*ds4)
            
            cost = err_pos + err_ang + 0.05 * dqn
            
            if best_sol is None or cost < best_cost:
                best_cost = cost
                best_sol = (s1_new, s2_new, s3_new, s4_new, err_pos, err_ang)
                
        if best_sol:
            return tuple(float(v) for v in best_sol[:4])
            
        return None

    def inverse_kinematics_jog(self, angles, dx, dy, dz, max_joint_step=8.0):
        """Paso de mando desde la FK actual; reduce el paso al llegar a un borde.

        Conserva pitch y rechaza cambios de rama o vueltas de base que exijan
        saltos grandes. No acumula objetivos rechazados fuera del alcance.
        """
        if not self.valid_joint_angles(angles) or not all(math.isfinite(v) for v in (dx, dy, dz)):
            return None
        x, y, z, pitch = self.get_ee_pose(*angles)
        for fraction in (1.0, 0.5, 0.25, 0.125, 0.0625):
            target = (x + dx * fraction, y + dy * fraction, z + dz * fraction, pitch)
            # La geometría analítica es completa para este brazo. En jogging
            # no aceptar aproximaciones DLS que consuman pasos pequeños.
            solution = self.inverse_kinematics(*target, seed=angles)
            if solution is not None and max(abs(a-b) for a, b in zip(solution, angles)) <= max_joint_step:
                return solution
        return None

    def inverse_kinematics_jog_local(self, angles, radial_mm, base_deg, dz_mm, max_joint_step=8.0):
        """Mando del brazo: avance radial, giro de base y altura independientes.

        Un giro puro no necesita IK ni aumentar el alcance. Los botones de
        coordenadas y inverse_kinematics_jog conservan el marco XYZ global.
        """
        if (not self.valid_joint_angles(angles) or max_joint_step <= 0 or
                not all(math.isfinite(v) for v in (radial_mm, base_deg, dz_mm, max_joint_step))):
            return None
        base_delta = max(-max_joint_step, min(max_joint_step, base_deg))
        base = max(JOINT_LIMITS['B']['min'], min(JOINT_LIMITS['B']['max'], angles[0] + base_delta))
        rotated = (base, *angles[1:])
        if radial_mm == 0 and dz_mm == 0:
            return rotated
        heading = math.radians(base)
        solution = self.inverse_kinematics_jog(
            rotated, radial_mm * math.cos(heading), radial_mm * math.sin(heading), dz_mm, max_joint_step
        )
        if solution is not None:
            return solution
        # En el borde de alcance todavía debe ser posible girar la base.
        return rotated if base != angles[0] else None

    def inverse_kinematics_auto_pitch(self, x, y, z):
        """Busca automáticamente el Pitch óptimo entre -90° (abajo) y 45° (arriba)."""
        for p in range(-90, 46, 5):
            res = self.inverse_kinematics(x, y, z, pitch_deg=p)
            if res is not None:
                s1, s2, s3, s4 = res
                return (s1, s2, s3, s4, p)
        return None
