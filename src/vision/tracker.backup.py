import cv2
import numpy as np
import json
import os

class VisionTracker:
    def __init__(self, config_path="src/vision/vision_config.json"):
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
                "Blanco": {"bajos": [0, 0, 144], "altos": [180, 73, 255]},
                "Azul": {"bajos": [83, 76, 114], "altos": [130, 255, 255]},
                "Verde": {"bajos": [32, 100, 29], "altos": [85, 255, 255]},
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
            "Blanco": (255, 255, 255),
            "Azul": (255, 0, 0),
            "Verde": (0, 255, 0),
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
                        cx = int(x + w/2)
                        # Usar el píxel más bajo del cubo (la base que toca la mesa)
                        cy = int(y + h)
                        
                        detected_blocks.append({
                            'color': color_name,
                            'cx': cx,
                            'cy': cy,
                            'box': [x, y, w, h],
                            'contour': cnt
                        })
                        
                        # Dibujar en el frame anotado
                        color_bgr = draw_colors.get(color_name, (0, 255, 255))
                        cv2.rectangle(annotated_frame, (x, y), (x+w, y+h), color_bgr, 2)
                        cv2.putText(annotated_frame, f"{color_name} ({cx},{cy})", (x, y-10), 
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color_bgr, 2)
                        cv2.circle(annotated_frame, (cx, cy), 3, (0, 0, 255), -1)
                        
                        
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
