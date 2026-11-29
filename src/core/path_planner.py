import numpy as np
import random
import time
from config import JOINT_LIMITS

class Node:
    def __init__(self, q, parent=None):
        self.q = q # Tupla de ángulos (s1, s2, s3, s4)
        self.parent = parent

class RRT:
    def __init__(self, collision_engine, step_size=8.0, max_iter=3000):
        self.ce = collision_engine
        self.step_size = step_size
        self.max_iter = max_iter

    def plan(self, start_q, goal_q):
        """Encuentra una ruta segura desde start_q a goal_q esquivando obstáculos."""
        if not self._within_limits(start_q) or not self._within_limits(goal_q):
            return None
        
        # Validar que inicio y destino sean seguros
        if self.ce.is_collision(*start_q):
            print("[RRT] Error: La posición actual choca con un obstáculo.")
            return None
        if self.ce.is_collision(*goal_q):
            print("[RRT] Error: El destino está dentro de un obstáculo o es inalcanzable.")
            return None
        if not self._check_edge(start_q, goal_q):
            return [tuple(start_q), tuple(goal_q)]
            
        tree = [Node(start_q)]
        start_time = time.time()
        
        for i in range(self.max_iter):
            # 1. Punto aleatorio en el espacio articular (Bias hacia el destino del 15%)
            if random.random() < 0.15:
                q_rand = goal_q
            else:
                q_rand = tuple(random.uniform(JOINT_LIMITS[k]['min'], JOINT_LIMITS[k]['max'])
                               for k in ('B', 'H', 'C', 'P'))
                          
            # 2. Nodo más cercano
            nearest_idx = self._get_nearest(tree, q_rand)
            nearest_node = tree[nearest_idx]
            
            # 3. Avanzar hacia q_rand por 'step_size' grados
            q_new = self._steer(nearest_node.q, q_rand)
            
            # 4. Checar si hay choque en el trayecto
            if not self._check_edge(nearest_node.q, q_new):
                new_node = Node(q_new, parent=nearest_idx)
                tree.append(new_node)
                
                # 5. Checar si ya llegamos al destino
                dist_to_goal = np.linalg.norm(np.array(q_new) - np.array(goal_q))
                if dist_to_goal <= self.step_size:
                    if not self._check_edge(q_new, goal_q):
                        final_node = Node(goal_q, parent=len(tree)-1)
                        tree.append(final_node)
                        
                        path = self._extract_path(tree)
                        elapsed = time.time() - start_time
                        print(f"[RRT] Ruta encontrada en {elapsed:.2f}s ({len(path)} waypoints).")
                        return path
                        
        print("[RRT] Timeout. No se encontró ruta segura tras", self.max_iter, "iteraciones.")
        return None

    def _get_nearest(self, tree, q):
        min_dist = float('inf')
        nearest = -1
        q_np = np.array(q)
        for i, node in enumerate(tree):
            dist = np.linalg.norm(np.array(node.q) - q_np)
            if dist < min_dist:
                min_dist = dist
                nearest = i
        return nearest

    def _steer(self, q_from, q_to):
        qf = np.array(q_from)
        qt = np.array(q_to)
        dist = np.linalg.norm(qt - qf)
        if dist < self.step_size:
            return q_to
        
        direction = (qt - qf) / dist
        q_new = qf + direction * self.step_size
        return tuple(q_new)

    def _check_edge(self, q1, q2, steps=10):
        """Verifica si el camino recto entre q1 y q2 es seguro interpolando."""
        if not self._within_limits(q1) or not self._within_limits(q2):
            return True
        q1_np = np.array(q1)
        q2_np = np.array(q2)
        dist = np.linalg.norm(q2_np - q1_np)
        dynamic_steps = max(steps, int(dist)) # Al menos un paso por grado de distancia
        
        for t in np.linspace(0, 1, dynamic_steps):
            q_t = q1_np + t * (q2_np - q1_np)
            if self.ce.is_collision(*q_t):
                return True # Hay colisión
        return False

    @staticmethod
    def _within_limits(q):
        return len(q) == 4 and all(np.isfinite(v) and JOINT_LIMITS[k]['min'] <= v <= JOINT_LIMITS[k]['max']
                                   for k, v in zip(('B', 'H', 'C', 'P'), q))

    @staticmethod
    def interpolate_path(path, max_step=2.0, joint_keys=('B', 'H', 'C', 'P')):
        """Densifica rutas sin introducir saltos articulares entre waypoints."""
        if not path or not np.isfinite(max_step) or max_step <= 0:
            return []
        if any(len(q) != len(joint_keys) or any(k not in JOINT_LIMITS or not np.isfinite(v) or
                   not JOINT_LIMITS[k]['min'] <= v <= JOINT_LIMITS[k]['max']
                   for k, v in zip(joint_keys, q)) for q in path):
            return []
        result = [tuple(path[0])]
        for start, end in zip(path, path[1:]):
            start, end = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
            steps = max(1, int(np.ceil(np.max(np.abs(end - start)) / max_step)))
            result.extend(tuple(start + (end - start) * t / steps) for t in range(1, steps + 1))
        return result

    def _extract_path(self, tree):
        path = []
        curr_idx = len(tree) - 1
        while curr_idx is not None:
            path.append(tree[curr_idx].q)
            curr_idx = tree[curr_idx].parent
        path.reverse()
        return self._smooth_path(path)
        
    def _smooth_path(self, path, iterations=100):
        """Suaviza la ruta eliminando zig-zags del árbol aleatorio."""
        if len(path) <= 2: return path
        smoothed = path.copy()
        
        for _ in range(iterations):
            if len(smoothed) <= 2: break
            
            # Asegurar que idx1 permita un idx2 que sea al menos idx1 + 2
            if len(smoothed) - 3 < 0: break
            idx1 = random.randint(0, len(smoothed)-3)
            idx2 = random.randint(idx1+2, len(smoothed)-1)
            
            # Checar si la línea directa entre idx1 y idx2 es segura
            if not self._check_edge(smoothed[idx1], smoothed[idx2], steps=20):
                # Es seguro cortar camino!
                smoothed = smoothed[:idx1+1] + smoothed[idx2:]
                
        return smoothed
