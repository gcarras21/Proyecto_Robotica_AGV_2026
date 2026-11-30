"""Captura diferida: construir Camera no abre el dispositivo."""
from dataclasses import dataclass
import threading
import time
from urllib.parse import urlparse

import cv2


def parse_camera_source(value):
    text = str(value).strip()
    if text.isdigit():
        return int(text)
    if urlparse(text).scheme.lower() in ('http', 'https', 'rtsp'):
        return text
    raise ValueError('Cámara: indicar índice de Windows (0, 1, 2…) o URL http/https/rtsp de video')


@dataclass(frozen=True)
class FrameSample:
    frame: object
    captured_monotonic_s: float
    sequence: int


class Camera:
    def __init__(self, camera_index=2, width=640, height=480):
        self.camera_index, self.width, self.height = parse_camera_source(camera_index), width, height
        self.cap = None
        self.is_running = False
        self.current_frame = None
        self._lock = threading.Lock()
        self._lifecycle = threading.Lock()
        self._thread = None
        self._stop_event = threading.Event()
        self._captured_at = None
        self._sequence = 0

    def start(self):
        with self._lifecycle:
            if self.is_running:
                return True
            if self._thread is not None and self._thread.is_alive():
                return False
            if isinstance(self.camera_index, str):
                # Estos límites se configuran al abrir, para el backend FFmpeg.
                capture = cv2.VideoCapture(self.camera_index, cv2.CAP_FFMPEG,
                                          [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 3000,
                                           cv2.CAP_PROP_READ_TIMEOUT_MSEC, 1000])
            else:
                capture = cv2.VideoCapture(self.camera_index)
                if not capture.isOpened():
                    capture.release()
                    capture = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
            if not capture.isOpened():
                capture.release()
                return False
            if isinstance(self.camera_index, int):
                capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            self._stop_event = threading.Event()
            with self._lock:
                self.cap, self.is_running = capture, True
                self.current_frame, self._captured_at = None, None
            self._thread = threading.Thread(target=self._update,
                                            args=(capture, self._stop_event), daemon=True)
            self._thread.start()
            return True

    def _update(self, capture, stopped):
        while not stopped.is_set():
            try:
                ok, frame = capture.read()
            except cv2.error:
                ok, frame = False, None
            with self._lock:
                if stopped.is_set():
                    break
                if ok and frame is not None:
                    self.current_frame = frame
                    self._captured_at = time.monotonic()
                    self._sequence += 1
                else:
                    self.current_frame, self._captured_at = None, None
            stopped.wait(0.03)

    def read_sample(self, max_age_s=0.5):
        """Frame reciente con identidad para no contar el mismo dos veces."""
        with self._lock:
            if (not self.is_running or self.current_frame is None or self._captured_at is None
                    or time.monotonic() - self._captured_at > max_age_s):
                return None
            return FrameSample(self.current_frame.copy(), self._captured_at, self._sequence)

    def get_frame(self):
        sample = self.read_sample()
        return sample.frame if sample is not None else None

    def read(self):
        """Conserva el contrato histórico: devuelve imagen o None (no una tupla)."""
        return self.get_frame()

    def stop(self):
        with self._lifecycle:
            self._stop_event.set()
            with self._lock:
                capture, self.cap = self.cap, None
                self.is_running = False
                self.current_frame, self._captured_at = None, None
            if self._thread is not None:
                self._thread.join(timeout=1.0)
            if capture is not None:
                capture.release()
            if self._thread is not None and not self._thread.is_alive():
                self._thread = None
