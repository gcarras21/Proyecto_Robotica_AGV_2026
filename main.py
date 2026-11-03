"""
Punto de Entrada Principal del Proyecto de Robótica AGV y Brazo.
Lanza la interfaz gráfica de control y monitoreo en tiempo real.
"""

import sys
import os

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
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
