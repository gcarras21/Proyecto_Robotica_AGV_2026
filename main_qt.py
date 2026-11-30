"""
Punto de Entrada Principal - Suite Industrial PyQt6 (Acelerada por GPU).
Lanza la nueva interfaz gráfica de alto rendimiento para el control del Robot Móvil AGV
y el Brazo Robótico 5/6 DOF a 60+ FPS con arquitectura multihilo.
"""

import sys
import os

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from src.ui.qt.main_window import IndustrialPendantWindow


def main():
    print("==================================================================")
    print("    ANTIGRAVITY TEACH PENDANT - TERRACOTA TECH (PyQt6)            ")
    print("    Sistema de Control: Base Móvil AGV + Brazo Robótico 5/6 DOF   ")
    print("    Aceleración Gráfica: GPU Nativa (OpenGL Shaders) @ 60 FPS      ")
    print("    Control Multihilo: QThread Gamepad Worker @ 60 Hz             ")
    print("==================================================================")
    print("[*] Inicializando motor gráfico de alto rendimiento...")

    # Configuración de renderizado para monitores de alta resolución y GPU
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    # Configuración de OpenGL: Antialiasing 4x MSAA y V-Sync a 60 FPS
    from PyQt6.QtGui import QSurfaceFormat
    gl_format = QSurfaceFormat()
    gl_format.setSamples(4)
    gl_format.setSwapInterval(1)
    gl_format.setDepthBufferSize(24)
    QSurfaceFormat.setDefaultFormat(gl_format)

    app = QApplication(sys.argv)
    app.setApplicationName("Antigravity Teach Pendant")
    app.setOrganizationName("DeepMind Advanced Robotics")

    window = IndustrialPendantWindow()
    window.show()

    print("[✓] Interfaz cargada y lista para operar.")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
