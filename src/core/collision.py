import numpy as np

from config import ARM_BASE_Z_OFFSET


def distance_point_to_segment(p, a, b):
    """Calcula la distancia mínima entre un punto p y un segmento de línea a-b."""
    a = np.array(a)
    b = np.array(b)
    p = np.array(p)
    
    ab = b - a
    ap = p - a
    
    length_sq = np.dot(ab, ab)
    if length_sq == 0.0:
        return np.linalg.norm(p - a) # a y b son el mismo punto
        
    # Proyectar p sobre ab
    t = max(0, min(1, np.dot(ap, ab) / length_sq))
    projection = a + t * ab
    
    return np.linalg.norm(p - projection)

class CollisionEngine:
    def __init__(self, kinematics, floor_z=None):
        self.kin = kinematics
        self.floor_z = -float(ARM_BASE_Z_OFFSET) if floor_z is None else float(floor_z)
        self.obstacles = [] # Lista de diccionarios: {'center': [x,y,z], 'radius': r}
        
    def add_obstacle(self, center, radius):
        self.obstacles.append({'center': center, 'radius': radius})
        
    def clear_obstacles(self):
        self.obstacles = []
        
    def is_collision(self, s1, s2, s3, s4):
        """Devuelve True si la configuración choca con algo (el piso real o un obstáculo)."""
        points = self.kin.forward_kinematics(s1, s2, s3, s4)
        
        # 1. Colisión con el piso real (en marco de base del brazo: Z_piso = -ARM_BASE_Z_OFFSET)
        # Omitimos p[0] porque la base siempre está en Z=0 sobre el AGV
        for p in points[1:]:
            if p[2] < self.floor_z - 5.0: # Margen pequeño de tolerancia
                return True
                
        # 2. Colisión con obstáculos esféricos
        # Asumimos que los cilindros del robot tienen unos 30mm de radio en el mundo real
        ROBOT_THICKNESS = 30 
        
        for obs in self.obstacles:
            c = obs['center']
            r = obs['radius']
            
            # Para cada eslabón (segmento entre 2 articulaciones)
            for i in range(len(points) - 1):
                p0 = points[i]
                p1 = points[i+1]
                
                # Checar la distancia mínima de la esfera a este eslabón
                dist = distance_point_to_segment(c, p0, p1)
                
                # Si la distancia es menor a (Radio_Esfera + Radio_Brazo), hay choque
                if dist < (r + ROBOT_THICKNESS):
                    return True
                    
        return False
