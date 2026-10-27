import math
import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from config import JOINT_LIMITS

class Kinematics:
    def __init__(self):
        # Medidas físicas reales del brazo en mm (provistas por el usuario)
        self.L1 = 119.1  # Altura Base al eje del Hombro (69.1 + 50 Bancada)
        self.L2 = 120.0  # Hombro a Codo
        self.L3 = 89.5   # Codo a Muñeca Pitch
        self.L4 = 32.0   # Muñeca Pitch a Muñeca Yaw
        self.L5 = 105.0  # Muñeca Yaw a Punta de Garra

    def servo_to_math_angles(self, s1, s2, s3, s4, s5=90):
        """
        Convierte ángulos de servo (0-180, siendo 90 el HOME) 
        a radianes trigonométricos para los cálculos.
        """
        q1 = math.radians(s1 - 90) # Base: 90º = al frente (Eje X)
        q2 = math.radians(s2)      # Hombro: 90º = Vertical apuntando arriba
        q3 = math.radians(s3 - 90) # Codo: 90º = En línea recta con el hombro
        q4 = math.radians(s4 - 90) # Muñeca Pitch
        q5 = math.radians(s5 - 90) # Muñeca Yaw
        return q1, q2, q3, q4, q5

    def dh_matrix(self, theta, a, d, alpha):
        """Calcula la matriz de transformación de Denavit-Hartenberg."""
        import numpy as np
        return np.array([
            [math.cos(theta), -math.sin(theta)*math.cos(alpha),  math.sin(theta)*math.sin(alpha), a*math.cos(theta)],
            [math.sin(theta),  math.cos(theta)*math.cos(alpha), -math.cos(theta)*math.sin(alpha), a*math.sin(theta)],
            [0,                math.sin(alpha),                  math.cos(alpha),                 d],
            [0,                0,                                0,                               1]
        ])
        
    def rot_x_matrix(self, theta):
        import numpy as np
        return np.array([
            [1, 0,               0,                0],
            [0, math.cos(theta), -math.sin(theta), 0],
            [0, math.sin(theta),  math.cos(theta), 0],
            [0, 0,               0,                1]
        ])

    def get_dh_matrices(self, s1, s2, s3, s4, s5=90):
        """Devuelve las matrices 4x4 evaluadas en el instante actual."""
        import numpy as np
        q1, q2, q3, q4, q5 = self.servo_to_math_angles(s1, s2, s3, s4, s5)
        
        # Parámetros DH [theta, a, d, alpha]
        T01 = self.dh_matrix(q1, 0, self.L1, math.pi/2)
        T12 = self.dh_matrix(q2, self.L2, 0, 0)
        T23 = self.dh_matrix(q3, self.L3, 0, 0)
        T34 = self.dh_matrix(q4, self.L4, 0, 0)
        
        # T45 es la garra, como es una extensión rígida del eslabón L4, la rotación Yaw 
        # realmente pasa por un eje distinto. Simplificamos extendiendo L5.
        # Yaw (q5) girará sobre X para el dibujo del gripper.
        T45_extension = self.dh_matrix(0, self.L5, 0, 0)
        T45_yaw = self.rot_x_matrix(q5)
        T45 = np.dot(T45_extension, T45_yaw)
        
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
        Calcula las coordenadas X, Y, Z de cada articulación.
        Retorna una lista de 6 puntos: [Base, Hombro, Codo, MuñecaPitch, MuñecaYaw, Punta]
        """
        matrices = self.get_dh_matrices(s1, s2, s3, s4, s5)
        
        p0 = [0, 0, 0]
        p1 = [0, 0, self.L1]
        p2 = matrices['T02'][0:3, 3].tolist()
        p3 = matrices['T03'][0:3, 3].tolist()
        p4 = matrices['T04'][0:3, 3].tolist()
        p5 = matrices['T05'][0:3, 3].tolist()
        
        return [p0, p1, p2, p3, p4, p5]

    def get_ee_pose(self, s1, s2, s3, s4, s5=90):
        matrices = self.get_dh_matrices(s1, s2, s3, s4, s5)
        T05 = matrices['T05']
        p_ee = T05[0:3, 3]
        
        # Pitch del efector final es la suma de los ángulos q2, q3 y q4
        q1, q2, q3, q4, q5 = self.servo_to_math_angles(s1, s2, s3, s4, s5)
        pitch_rad = q2 + q3 + q4
        pitch_deg = math.degrees(pitch_rad)
        
        return p_ee[0], p_ee[1], p_ee[2], pitch_deg

    def inverse_kinematics(self, x, y, z, pitch_deg):
        """
        Calcula la Cinemática Inversa.
        Retorna (s1, s2, s3, s4) o None si es inalcanzable.
        """
        # 1. Ángulo de la Base (q1)
        q1 = math.atan2(y, x)
        s1 = math.degrees(q1) + 90
        
        # 2. Distancia radial proyectada al plano del brazo
        r = math.sqrt(x**2 + y**2)
        
        # 3. Restamos el vector de la garra (L4 + L5) para saber dónde debe quedar la muñeca Pitch
        pitch_rad = math.radians(pitch_deg)
        total_wrist_len = self.L4 + self.L5
        r_wrist = r - total_wrist_len * math.cos(pitch_rad)
        z_wrist = z - total_wrist_len * math.sin(pitch_rad)
        
        # 4. Resolver triángulo Hombro-Codo-MuñecaPitch (L2 y L3)
        dz = z_wrist - self.L1
        D = math.sqrt(r_wrist**2 + dz**2)
        
        # Tolerancia para punto flotante en el borde del alcance (brazo estirado)
        max_reach = self.L2 + self.L3
        if D > max_reach:
            if D - max_reach < 1.0:
                D = max_reach
            else:
                return None # Inalcanzable (Singularidad verdadera)
                
        if D < abs(self.L2 - self.L3):
            return None # El punto está demasiado lejos o muy cerca para doblar el brazo

        # Ley de cosenos para sacar el ángulo del codo
        cos_q3_calc = (D**2 - self.L2**2 - self.L3**2) / (2 * self.L2 * self.L3)
        cos_q3_calc = max(-1.0, min(1.0, cos_q3_calc)) # Prevenir error de flotante
        
        # Probar ambas configuraciones de codo: hacia arriba (negativo) y hacia abajo (positivo)
        q3_candidates = [math.acos(cos_q3_calc), -math.acos(cos_q3_calc)]
        
        best_sol = None
        for q3 in q3_candidates:
            # Ángulo del hombro
            q2 = math.atan2(dz, r_wrist) - math.atan2(self.L3 * math.sin(q3), self.L2 + self.L3 * math.cos(q3))
    
            # 5. Ángulo de la muñeca para alcanzar el Pitch deseado
            q4 = pitch_rad - q2 - q3
    
            # 6. Convertir los ángulos matemáticos de vuelta a ángulos de Servo (0-180)
            s2 = math.degrees(q2)
            s3 = math.degrees(q3) + 90
            s4 = math.degrees(q4) + 90
            
            # LÍMITES ESTRICTOS (Comportamiento Industrial)
            b_min, b_max = JOINT_LIMITS['B']['min'], JOINT_LIMITS['B']['max']
            h_min, h_max = JOINT_LIMITS['H']['min'], JOINT_LIMITS['H']['max']
            c_min, c_max = JOINT_LIMITS['C']['min'], JOINT_LIMITS['C']['max']
            p_min, p_max = JOINT_LIMITS['P']['min'], JOINT_LIMITS['P']['max']
            
            if (b_min - 5 <= s1 <= b_max + 5 and 
                h_min - 5 <= s2 <= h_max + 5 and 
                c_min - 5 <= s3 <= c_max + 5 and 
                p_min - 5 <= s4 <= p_max + 5):
                best_sol = (int(s1), int(s2), int(s3), int(s4))
                break # Encontramos una solución válida

        return best_sol

    def clamp(self, v, vmin, vmax):
        return max(vmin, min(vmax, v))

    def jacobian_full(self, s1, s2, s3, s4, h=1.0):
        import numpy as np
        x0, y0, z0, p0 = self.get_ee_pose(s1, s2, s3, s4, 90)
        J = np.zeros((4, 4))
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

    def inverse_kinematics_dls(self, Xt, Yt, Zt, Pt, s1_seed, s2_seed, s3_seed, s4_seed, max_iters=200, tol_pos=1.0, tol_ang=2.0):
        import numpy as np
        import math
        s = np.array([s1_seed, s2_seed, s3_seed, s4_seed], dtype=float)
        best_cost = None
        best_err_pos = None
        best_err_ang = None
        best_s = np.copy(s)
        lam = 0.5
        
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
            max_step = 10.0
            if norm_ds > max_step:
                ds = ds * (max_step / norm_ds)
                
            s += ds
            s = np.clip(s, 0, 180)
            
        return best_s[0], best_s[1], best_s[2], best_s[3], best_err_pos, best_err_ang


    def inverse_kinematics_iterative(self, x, y, z, pitch, seed_s1=90, seed_s2=90, seed_s3=90, seed_s4=90):
        import math
        seeds = [
            (seed_s1, seed_s2, seed_s3, seed_s4),
            (90, 90, 90, 90),
            (seed_s1, 120, 45, 90),   # Codo hacia arriba
            (seed_s1, 60, 135, 90),   # Codo hacia abajo (para mayor alcance)
            (0, 90, 90, 90),
            (180, 90, 90, 90)
        ]
        
        best_sol = None
        best_cost = float('inf')
        
        for (s1_s, s2_s, s3_s, s4_s) in seeds:
            res = self.inverse_kinematics_dls(
                x, y, z, pitch, s1_s, s2_s, s3_s, s4_s, max_iters=50, tol_pos=1.0, tol_ang=2.0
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
                
        if best_sol and best_sol[4] < 20.0:
            return int(best_sol[0]), int(best_sol[1]), int(best_sol[2]), int(best_sol[3])
            
        return None

    def inverse_kinematics_auto_pitch(self, x, y, z):
        """
        Intenta encontrar una solución cinemática iterando el pitch desde 90 (estirado verticalmente hacia abajo según convención del usuario)
        hasta 0 (horizontal), en pasos de 5 grados.
        Devuelve (s1, s2, s3, s4, pitch) o None si no hay solución.
        """
        # Iteraremos desde -90 (apuntando hacia abajo) hasta 0 (horizontal) en pasos de 5 grados.
        for p in range(-90, 1, 5):
            res = self.inverse_kinematics_iterative(x, y, z, pitch=p)
            if res is not None:
                s1, s2, s3, s4 = res
                # Validar límites físicos estrictos según config.py
                b_min, b_max = JOINT_LIMITS['B']['min'], JOINT_LIMITS['B']['max']
                h_min, h_max = JOINT_LIMITS['H']['min'], JOINT_LIMITS['H']['max']
                c_min, c_max = JOINT_LIMITS['C']['min'], JOINT_LIMITS['C']['max']
                p_min, p_max = JOINT_LIMITS['P']['min'], JOINT_LIMITS['P']['max']
                
                if (b_min <= s1 <= b_max) and (h_min <= s2 <= h_max) and (c_min <= s3 <= c_max) and (p_min <= s4 <= p_max):
                    return (s1, s2, s3, s4, p)
        return None
