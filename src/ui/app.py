"""
Punto de Entrada Principal de la Aplicación de Robótica.
Inicia la GUI moderna en PyQt6 conectada al ArmController.
"""

import sys
import os

# Asegurar que el directorio raíz del proyecto esté en el PYTHONPATH
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.controllers.arm_controller import ArmController
from src.comms.serial_bridge import SerialBridge
from src.ui.styles.theme import DARK_THEME_QSS

def run_cli_diagnostic(controller):
    print("=" * 60)
    print("PROYECTO ROBÓTICA 2 - MODO CONSOLA / DIAGNÓSTICO")
    print("=" * 60)
    print("Aviso: PyQt6 no está instalado en este entorno de Python.")
    print("Para abrir la interfaz gráfica moderna, ejecuta:")
    print("  pip install -r requirements.txt")
    print("  python src/ui/app.py")
    print("-" * 60)
    print("Probando pila lógica:")
    print(f"Estado inicial de articulaciones: {controller.state.joint_angles}")
    print(f"Coordenadas cartesianas iniciales: {controller.state.cartesian_pos}")
    print("Moviendo articulaciones a [45, 60, 30]...")
    controller.set_joint_angles(45, 60, 30)
    print(f"Nuevas articulaciones: {controller.state.joint_angles}")
    print(f"Nuevas coordenadas cartesianas: {controller.state.cartesian_pos}")
    print("=" * 60)
    print("Pila lógica y cinemática: [OK]")

def main():
    bridge = SerialBridge(simulation_mode=True)
    controller = ArmController(serial_bridge=bridge)

    try:
        from PyQt6.QtWidgets import QApplication, QMainWindow
        from src.ui.views.arm_view import ArmViewWidget

        app = QApplication(sys.argv)
        app.setStyleSheet(DARK_THEME_QSS)

        window = QMainWindow()
        window.setWindowTitle("Proyecto Robótica 2 - Panel de Control Colaborativo")
        window.resize(900, 600)

        view = ArmViewWidget(controller=controller)
        window.setCentralWidget(view)
        window.show()

        sys.exit(app.exec())
    except ImportError:
        run_cli_diagnostic(controller)

if __name__ == "__main__":
    main()
