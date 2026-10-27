"""
Paleta de colores y estilos CSS/QSS para una interfaz moderna,
robusta y elegante de robótica.
"""

PALETTE = {
    "bg_main": "#0d1117",
    "bg_surface": "#161b22",
    "bg_card": "#21262d",
    "border": "#30363d",
    "accent_cyan": "#00d2ff",
    "accent_hover": "#33ddff",
    "text_primary": "#f0f6fc",
    "text_secondary": "#8b949e",
    "success": "#2ea043",
    "warning": "#d29922",
    "danger": "#f85149",
    "danger_hover": "#ff6e67"
}

DARK_THEME_QSS = f"""
QMainWindow, QWidget {{
    background-color: {PALETTE["bg_main"]};
    color: {PALETTE["text_primary"]};
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    font-size: 13px;
}}

/* Tarjetas y Contenedores */
QFrame.card {{
    background-color: {PALETTE["bg_surface"]};
    border: 1px solid {PALETTE["border"]};
    border-radius: 8px;
    padding: 12px;
}}

/* Encabezados */
QLabel.heading {{
    font-size: 16px;
    font-weight: 600;
    color: {PALETTE["accent_cyan"]};
}}

QLabel.subheading {{
    font-size: 12px;
    color: {PALETTE["text_secondary"]};
}}

/* Botones */
QPushButton {{
    background-color: {PALETTE["bg_card"]};
    color: {PALETTE["text_primary"]};
    border: 1px solid {PALETTE["border"]};
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: #2b323c;
    border-color: {PALETTE["accent_cyan"]};
}}

QPushButton.btn-primary {{
    background-color: #0366d6;
    border: 1px solid #0056b3;
    color: #ffffff;
}}

QPushButton.btn-primary:hover {{
    background-color: #0077ff;
}}

QPushButton.btn-success {{
    background-color: #238636;
    border: 1px solid {PALETTE["success"]};
    color: #ffffff;
}}

QPushButton.btn-success:hover {{
    background-color: #2ea043;
}}

QPushButton.btn-danger {{
    background-color: #da3633;
    border: 1px solid {PALETTE["danger"]};
    color: #ffffff;
    font-weight: 700;
}}

QPushButton.btn-danger:hover {{
    background-color: {PALETTE["danger_hover"]};
}}

/* Sliders de articulaciones */
QSlider::groove:horizontal {{
    height: 6px;
    background: {PALETTE["bg_card"]};
    border-radius: 3px;
}}

QSlider::sub-page:horizontal {{
    background: {PALETTE["accent_cyan"]};
    border-radius: 3px;
}}

QSlider::handle:horizontal {{
    background: #ffffff;
    border: 2px solid {PALETTE["accent_cyan"]};
    width: 16px;
    margin-top: -5px;
    margin-bottom: -5px;
    border-radius: 8px;
}}

/* Combo Box */
QComboBox {{
    background-color: {PALETTE["bg_card"]};
    border: 1px solid {PALETTE["border"]};
    border-radius: 6px;
    padding: 6px 12px;
    color: {PALETTE["text_primary"]};
}}
"""
