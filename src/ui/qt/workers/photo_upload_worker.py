"""Compartir una sesión de fotos sin bloquear la interfaz ni usar los motores."""
from PyQt6.QtCore import QThread, pyqtSignal

from src.vision.photo_archive import publish_photos


class PhotoUploadWorker(QThread):
    completed = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, repo, folder, parent=None):
        super().__init__(parent)
        self.repo, self.folder = repo, folder

    def run(self):
        try:
            result = publish_photos(self.repo, self.folder, cancel_requested=self.isInterruptionRequested)
            self.completed.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))
