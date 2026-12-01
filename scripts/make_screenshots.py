import os
import sys
import time
import traceback

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

def main():
    try:
        from PyQt6.QtWidgets import QApplication
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QSurfaceFormat

        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
        gl_format = QSurfaceFormat()
        gl_format.setSamples(4)
        gl_format.setSwapInterval(1)
        gl_format.setDepthBufferSize(24)
        QSurfaceFormat.setDefaultFormat(gl_format)

        app = QApplication(sys.argv)

        from src.ui.qt.main_window import IndustrialPendantWindow

        out_dir = os.path.join(PROJECT_ROOT, "docs", "images")
        os.makedirs(out_dir, exist_ok=True)

        win = IndustrialPendantWindow()
        win.resize(1280, 720)
        win.show()

        tabs = [
            (0, "tab0_gemelo_3d.png"),
            (1, "tab1_mando_dual.png"),
            (2, "tab2_cinematica_dh.png"),
            (3, "tab3_vision.png"),
            (4, "tab4_agv_arena.png"),
            (5, "tab5_diag_brazo.png"),
        ]

        for _ in range(15):
            app.processEvents()
            time.sleep(0.02)

        for idx, filename in tabs:
            win.tab_widget.setCurrentIndex(idx)
            for _ in range(12):
                app.processEvents()
                time.sleep(0.02)

            target_path = os.path.join(out_dir, filename)
            pix = win.grab()
            pix.save(target_path, "PNG")
            print(f"[✓] Captura guardada: {filename} ({os.path.getsize(target_path)} bytes)")

        win.close()
        print("[✓] Todas las 5 capturas generadas exitosamente.")
    except Exception as e:
        traceback.print_exc()

if __name__ == "__main__":
    main()
