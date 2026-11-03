"""
Punto de Entrada Principal de la Aplicación de Robótica.
Inicia el Teach Pendant Premium (Tokyo Night Edition) basado en CustomTkinter,
con Gemelo Digital 3D, Cinemática Inversa, Visión Artificial, Control por Mando y AGV Móvil.
"""

import sys
import os

# Asegurar que el directorio raíz del proyecto esté en el PYTHONPATH
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.ui.gui_pendant import RobotPendantApp

def main():
    print("============================================================")
    print("    INICIANDO ANTIGRAVITY TEACH PENDANT - TOKYO NIGHT       ")
    print("    Sistema de Control: Brazo Robótico + Base Móvil AGV     ")
    print("============================================================")
    print("[*] Abriendo interfaz gráfica Premium...")
    app = RobotPendantApp()
    app.mainloop()

if __name__ == "__main__":
    main()
