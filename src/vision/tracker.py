import cv2
import numpy as np
import json
import os

class VisionTracker:
    def __init__(self, config_path=None):
        if config_path is None:
            import os
            self.config_path = os.path.join(os.path.dirname(__file__), "vision_config.json")
        else:
            self.config_path = config_path
        self.colors = {}
        self.load_config()
        
    def load_config(self):
        if os.path.exists(self.config_path):
            with open(self.config_path, "r") as f:
                self.colors = json.load(f)
        else:
            print("Configuracion de vision no encontrada. Usando valores por defecto.")
            self.colors = {
                "Rojo": {"bajos": [0, 100, 100], "altos": [10, 255, 255]},
                "Azul": {"bajos": [83, 76, 114], "altos": [130, 255, 255]},
                "Amarillo": {"bajos": [20, 100, 100], "altos": [35, 255, 255]},
                "Negro": {"bajos": [0, 0, 0], "altos": [180, 255, 50]}
            }
            
    def save_config(self):
        with open(self.config_path, "w") as f:
            json.dump(self.colors, f, indent=4)
            
    def set_color_threshold(self, color_name, bajos, altos):
        self.colors[color_name] = {"bajos": bajos, "altos": altos}
        
    def process_frame(self, frame):
        """
        Procesa el frame y devuelve una lista de diccionarios con los cubos encontrados:
        [{'color': 'Verde', 'cx': 320, 'cy': 240, 'box': [x, y, w, h], 'contour': cnt}]
        """
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        
        # Opcional: difuminar para reducir ruido
        hsv = cv2.GaussianBlur(hsv, (5, 5), 0)
        
        detected_blocks = []
        
        # Copia para dibujar
        annotated_frame = frame.copy()
        
        # Mapeo de colores para dibujo (BGR)
        draw_colors = {
            "Rojo": (0, 0, 255),
            "Azul": (255, 0, 0),
            "Amarillo": (0, 255, 255),
            "Negro": (0, 0, 0)
        }
        
        for color_name, thresholds in self.colors.items():
            lower = np.array(thresholds['bajos'])
            upper = np.array(thresholds['altos'])
            
            mask = cv2.inRange(hsv, lower, upper)
            
            # Operaciones morfológicas para limpiar
            kernel = np.ones((5, 5), np.uint8)
            mask = cv2.erode(mask, kernel, iterations=1)
            mask = cv2.dilate(mask, kernel, iterations=2)
            
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            for cnt in contours:
                area = cv2.contourArea(cnt)
                # Filtrar por área (cubos de 2x2cm, el área en píxeles depende de la distancia)
                # Asumimos que están a una distancia fija de la cámara
                # Este valor se puede ajustar en calibración. Por ahora: 500 a 5000 píxeles
                if 500 < area < 10000:
                    x, y, w, h = cv2.boundingRect(cnt)
                    
                    # Filtrar por forma (debe ser más o menos cuadrado)
                    aspect_ratio = float(w)/h
                    if 0.5 <= aspect_ratio <= 2.0:
                        # Usar minAreaRect para detectar la inclinación real del cubo
                        rect = cv2.minAreaRect(cnt)
                        box_points = cv2.boxPoints(rect)
                        box_points = np.int32(box_points)
                        
                        # Ordenar los puntos por Y (los mayores Y están en la parte inferior de la imagen)
                        sorted_by_y = sorted(box_points, key=lambda pt: pt[1], reverse=True)
                        # Los dos puntos más bajos forman la base del cubo
                        p_bottom1 = sorted_by_y[0]
                        p_bottom2 = sorted_by_y[1]
                        
                        # Los dos puntos más altos forman el final (profundidad) del cubo
                        p_top1 = sorted_by_y[2]
                        p_top2 = sorted_by_y[3]
                        
                        # Ordenar la base de izquierda a derecha
                        if p_bottom1[0] < p_bottom2[0]:
                            p_bl = p_bottom1
                            p_br = p_bottom2
                        else:
                            p_bl = p_bottom2
                            p_br = p_bottom1
                            
                        # Punto central del cubo
                        center_x, center_y = rect[0]
                        
                        # Calcular los 3 puntos en la arista inferior
                        dx = p_br[0] - p_bl[0]
                        dy = p_br[1] - p_bl[1]
                        
                        pt_025 = (int(p_bl[0] + 0.25 * dx), int(p_bl[1] + 0.25 * dy))
                        pt_050 = (int(p_bl[0] + 0.50 * dx), int(p_bl[1] + 0.50 * dy))
                        pt_075 = (int(p_bl[0] + 0.75 * dx), int(p_bl[1] + 0.75 * dy))
                        pt_center = (int(center_x), int(center_y))
                        
                        # Punto de profundidad (mitad de la arista superior)
                        pt_depth = (int((p_top1[0] + p_top2[0]) / 2), int((p_top1[1] + p_top2[1]) / 2))
                        
                        # Promedio de los 4 puntos para obtener el punto de agarre final (como acordamos)
                        cx = int((pt_025[0] + pt_050[0] + pt_075[0] + pt_center[0]) / 4)
                        cy = int((pt_025[1] + pt_050[1] + pt_075[1] + pt_center[1]) / 4)
                        
                        detected_blocks.append({
                            'color': color_name,
                            'cx': cx,
                            'cy': cy,
                            'depth_pt': pt_depth,
                            'box': [x, y, w, h],
                            'contour': cnt
                        })
                        
                        # Dibujar en el frame anotado
                        color_bgr = draw_colors.get(color_name, (0, 255, 255))
                        # Dibujar la caja rotada
                        cv2.drawContours(annotated_frame, [box_points], 0, color_bgr, 2)
                        
                        cv2.putText(annotated_frame, f"{color_name} ({cx},{cy})", (x, y-10), 
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color_bgr, 2)
                        
                        # Dibujar los 4 puntos propuestos
                        cv2.circle(annotated_frame, pt_025, 4, (255, 0, 0), -1)   # Azul: 0.25
                        cv2.circle(annotated_frame, pt_050, 4, (0, 255, 0), -1)   # Verde: 0.50
                        cv2.circle(annotated_frame, pt_075, 4, (255, 255, 0), -1) # Cian: 0.75
                        cv2.circle(annotated_frame, pt_center, 4, (0, 165, 255), -1) # Naranja: Centro
                        
                        # Dibujar el 5to punto de profundidad (Magenta)
                        cv2.circle(annotated_frame, pt_depth, 5, (255, 0, 255), -1)
                        # Dibujar una línea desde el centro hacia el punto de profundidad
                        cv2.line(annotated_frame, pt_center, pt_depth, (255, 0, 255), 1)
                        
                        # Dibujar el punto promedio final (Rojo)
                        cv2.circle(annotated_frame, (cx, cy), 6, (0, 0, 255), -1)
                        
        return detected_blocks, annotated_frame

    def get_calibration_result(self, frame, color_name):
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        hsv = cv2.GaussianBlur(hsv, (5, 5), 0)
        
        thresholds = self.colors.get(color_name)
        if not thresholds:
            return np.zeros_like(frame)
            
        lower = np.array(thresholds['bajos'])
        upper = np.array(thresholds['altos'])
        
        mask = cv2.inRange(hsv, lower, upper)
        
        kernel = np.ones((5, 5), np.uint8)
        mask = cv2.erode(mask, kernel, iterations=1)
        mask = cv2.dilate(mask, kernel, iterations=2)
        
        resultado = cv2.bitwise_and(frame, frame, mask=mask)
        return resultado

    def detect_aruco_capsule(self, frame, target_id=5):
        """
        Detecta el ArUco tag sobre la Cápsula Víctima (Dictionary 4x4_50, ID 5).
        Retorna: (encontrado: bool, centro: (cx, cy), esquinas, frame_anotado)
        """
        annotated = frame.copy()
        if not hasattr(cv2, 'aruco'):
            return False, None, None, annotated

        try:
            aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
            
            # Compatibilidad con OpenCV 4.7+ y versiones anteriores
            if hasattr(cv2.aruco, 'ArucoDetector'):
                detector = cv2.aruco.ArucoDetector(aruco_dict, cv2.aruco.DetectorParameters())
                corners, ids, _ = detector.detectMarkers(frame)
            else:
                parameters = cv2.aruco.DetectorParameters_create()
                corners, ids, _ = cv2.aruco.detectMarkers(frame, aruco_dict, parameters=parameters)

            if ids is not None and len(ids) > 0:
                for idx, marker_id in enumerate(ids.flatten()):
                    if marker_id == target_id or target_id is None:
                        # Extraer centro
                        c = corners[idx][0]
                        cx = int(c[:, 0].mean())
                        cy = int(c[:, 1].mean())
                        
                        cv2.aruco.drawDetectedMarkers(annotated, corners)
                        cv2.circle(annotated, (cx, cy), 5, (0, 255, 0), -1)
                        cv2.putText(annotated, f"Victim Capsule ArUco #{marker_id}", (cx - 40, cy - 15),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
                        return True, (cx, cy), c, annotated
        except Exception as e:
            print(f"[Aviso ArUco] Error procesando marcador: {e}")

        return False, None, None, annotated
