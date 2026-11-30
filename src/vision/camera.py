import cv2
import threading
import time

class Camera:
    def __init__(self, camera_index=2, width=640, height=480):
        self.camera_index = camera_index
        self.width = width
        self.height = height
        
        self.cap = None
        self.is_running = False
        self.current_frame = None
        self._lock = threading.Lock()
        self._thread = None
        
    def start(self):
        if self.is_running:
            return
            
        # Try normal init first, if fails try DSHOW (for Windows)
        self.cap = cv2.VideoCapture(self.camera_index)
        if not self.cap.isOpened():
            self.cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
            
        if not self.cap.isOpened():
            print(f"Error: No se pudo abrir la cámara {self.camera_index}")
            return False
            
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        
        self.is_running = True
        self._thread = threading.Thread(target=self._update, daemon=True)
        self._thread.start()
        return True
        
    def _update(self):
        while self.is_running:
            if self.cap is not None:
                ret, frame = self.cap.read()
                if ret:
                    with self._lock:
                        self.current_frame = frame
            time.sleep(0.03) # Cap to ~30 fps to save CPU
            
    def get_frame(self):
        with self._lock:
            if self.current_frame is not None:
                return self.current_frame.copy()
            return None

    def read(self):
        """Compatibilidad con API de captura estándar (alias de get_frame)."""
        return self.get_frame()
            
    def stop(self):
        self.is_running = False
        if self._thread:
            self._thread.join(timeout=1.0)
        if self.cap:
            self.cap.release()
