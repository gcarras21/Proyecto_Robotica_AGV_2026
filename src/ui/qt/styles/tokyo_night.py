"""
Tema Visual Golden Taupe Industrial Aesthetic - Qt Style Sheets (QSS) para PyQt6.
Diseño de Alta Precisión tipo Teach Pendant / HMI SCADA Robótico con paleta Golden Taupe.
Paleta:
  - Metallic Gold (#D4AF37)
  - Golden Taupe / Khaki (#BDB76B)
  - Pale Cream Text (#FDFBD4)
  - Warm Caramel / Ochre (#CE8946)
  - Fondos Taupe Charcoal Profundo (#161512, #1D1B17, #24211C, #2E2A23, #3E3930)
"""

PALETTE = {
    "bg_dark": "#161512",
    "bg_secondary": "#1D1B17",
    "card_bg": "#24211C",
    "surface_light": "#2E2A23",
    "border": "#3E3930",
    "border_focus": "#D4AF37",
    "text_primary": "#FDFBD4",
    "text_muted": "#B8B2A2",
    "text_disabled": "#635F56",
    "accent_primary": "#D4AF37",       # Metallic Gold
    "accent_primary_hover": "#E5C358",
    "accent_secondary": "#BDB76B",     # Golden Taupe / Khaki
    "accent_secondary_hover": "#CCC77F",
    "accent_tertiary": "#CE8946",      # Warm Caramel / Ochre
    "accent_tertiary_hover": "#DB9A5C",
    "accent_blue": "#D4AF37",          # Redirigido a Gold
    "accent_blue_hover": "#E5C358",
    "accent_danger": "#FF4D4F",        # Rojo Neón E-STOP
    "accent_danger_hover": "#FF7875",
    "accent_warning": "#CE8946",       # Ochre Alerta
    "accent_purple": "#BDB76B",        # Golden Taupe
}

TOKYO_NIGHT_QSS = """
/* ================= GLOBAL STYLING ================= */
QWidget {
    background-color: #161512;
    color: #FDFBD4;
    font-family: 'Segoe UI', 'SF Pro Display', 'Ubuntu', sans-serif;
    font-size: 12px;
    selection-background-color: #D4AF37;
    selection-color: #161512;
    outline: none;
}

QMainWindow, QDialog {
    background-color: #161512;
}

/* ================= SCROLL BARS ================= */
QScrollBar:vertical {
    border: none;
    background: #1D1B17;
    width: 6px;
    margin: 0px;
    border-radius: 3px;
}
QScrollBar::handle:vertical {
    background: #3E3930;
    min-height: 25px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover {
    background: #D4AF37;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    border: none;
    background: #1D1B17;
    height: 6px;
    margin: 0px;
    border-radius: 3px;
}
QScrollBar::handle:horizontal {
    background: #3E3930;
    min-width: 25px;
    border-radius: 3px;
}
QScrollBar::handle:horizontal:hover {
    background: #D4AF37;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

/* ================= TAB WIDGET PRINCIPAL ================= */
QTabWidget::pane {
    border: 1px solid #3E3930;
    background-color: #24211C;
    border-radius: 8px;
    top: -1px;
}

QTabBar::tab {
    background: #1D1B17;
    color: #B8B2A2;
    padding: 8px 18px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    border: 1px solid #3E3930;
    border-bottom: none;
    font-weight: 600;
    font-size: 12px;
}

QTabBar::tab:selected {
    background: #24211C;
    color: #D4AF37;
    border: 1px solid #3E3930;
    border-bottom: 2px solid #D4AF37;
}

QTabBar::tab:hover:!selected {
    background: #24211C;
    color: #FDFBD4;
}

/* ================= SUB-TABS (SIDEBAR) ================= */
QTabWidget#sidebar_tabs::pane {
    border: 1px solid #3E3930;
    background-color: #24211C;
    border-radius: 6px;
}

QTabWidget#sidebar_tabs QTabBar::tab {
    padding: 6px 12px;
    font-size: 11px;
}

/* ================= GROUP BOX & CARDS ================= */
QGroupBox {
    background-color: #24211C;
    border: 1px solid #3E3930;
    border-radius: 8px;
    margin-top: 14px;
    padding: 10px 8px 8px 8px;
    font-weight: bold;
    color: #FDFBD4;
    font-size: 11px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 2px 8px;
    left: 10px;
    background-color: #2E2A23;
    color: #D4AF37;
    border-radius: 4px;
    border: 1px solid #3E3930;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 0.5px;
}

QFrame#card_frame {
    background-color: #24211C;
    border: 1px solid #3E3930;
    border-radius: 8px;
}

/* ================= BUTTONS ================= */
QPushButton {
    background-color: #2E2A23;
    color: #FDFBD4;
    border: 1px solid #3E3930;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 600;
    font-size: 12px;
    min-height: 20px;
}

QPushButton:hover {
    background-color: #3E3930;
    border-color: #D4AF37;
    color: #FFFFFF;
}

QPushButton:pressed {
    background-color: #1D1B17;
}

QPushButton:disabled {
    background-color: #1D1B17;
    color: #635F56;
    border-color: #24211C;
}

QPushButton#btn_primary {
    background-color: #D4AF37;
    color: #161512;
    border: none;
    font-weight: bold;
}
QPushButton#btn_primary:hover {
    background-color: #E5C358;
}

QPushButton#btn_success {
    background-color: #22C55E;
    color: #161512;
    border: none;
    font-weight: bold;
}
QPushButton#btn_success:hover {
    background-color: #34D399;
}

QPushButton#btn_danger {
    background-color: #FF4D4F;
    color: #FFFFFF;
    border: none;
    font-weight: bold;
}
QPushButton#btn_danger:hover {
    background-color: #FF7875;
}

QPushButton#btn_accent {
    background-color: #CE8946;
    color: #FFFFFF;
    border: none;
    font-weight: bold;
}
QPushButton#btn_accent:hover {
    background-color: #DB9A5C;
}

QPushButton#btn_chip {
    border-radius: 14px;
    padding: 4px 12px;
    font-size: 11px;
    min-height: 24px;
}

/* ================= SLIDERS ================= */
QSlider::groove:horizontal {
    border: none;
    height: 4px;
    background: #2E2A23;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #CE8946, stop:1 #D4AF37);
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #D4AF37;
    border: 2px solid #FDFBD4;
    width: 14px;
    height: 14px;
    margin-top: -5px;
    margin-bottom: -5px;
    border-radius: 7px;
}

QSlider::handle:horizontal:hover {
    background: #E5C358;
    border-color: #FFFFFF;
}

/* ================= PROGRESS BARS ================= */
QProgressBar {
    border: 1px solid #3E3930;
    border-radius: 4px;
    background-color: #1D1B17;
    height: 8px;
    text-align: center;
    color: #FDFBD4;
    font-size: 9px;
    font-weight: bold;
}

QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #CE8946, stop:1 #D4AF37);
    border-radius: 3px;
}

/* ================= INPUTS & SPINBOXES ================= */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: #2E2A23;
    border: 1px solid #3E3930;
    border-radius: 6px;
    padding: 4px 6px;
    color: #FDFBD4;
    selection-background-color: #D4AF37;
    selection-color: #161512;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 12px;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 1px solid #D4AF37;
}

QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    background: #24211C;
    border: none;
    width: 16px;
    border-radius: 2px;
}
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
    background: #3E3930;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 18px;
    border-left: 1px solid #3E3930;
}

QComboBox QAbstractItemView {
    background-color: #24211C;
    border: 1px solid #3E3930;
    selection-background-color: #D4AF37;
    selection-color: #161512;
}

/* ================= LABELS & DIGITAL DISPLAYS ================= */
QLabel {
    background: transparent;
    color: #FDFBD4;
}

QLabel#title_main {
    font-size: 15px;
    font-weight: 800;
    color: #D4AF37;
    letter-spacing: 0.5px;
}

QLabel#subtitle_main {
    font-size: 10px;
    color: #BDB76B;
}

QLabel#hero_metric {
    background-color: #1D1B17;
    border: 1px solid #D4AF37;
    border-radius: 6px;
    padding: 6px 12px;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 13px;
    font-weight: bold;
    color: #D4AF37;
}

QLabel#joint_val_badge {
    font-family: 'Consolas', monospace;
    font-weight: bold;
    color: #CE8946;
    font-size: 12px;
}

/* ================= TABLES ================= */
QTableWidget {
    background-color: #24211C;
    border: 1px solid #3E3930;
    border-radius: 6px;
    gridline-color: #3E3930;
    font-family: 'Consolas', monospace;
    font-size: 12px;
}

QTableWidget::item {
    padding: 4px;
}

QTableWidget::item:alternate {
    background-color: #1D1B17;
}

QHeaderView::section {
    background-color: #1D1B17;
    color: #D4AF37;
    padding: 6px;
    border: 1px solid #3E3930;
    font-weight: bold;
    font-size: 11px;
}

/* ================= SPLITTERS ================= */
QSplitter::handle {
    background-color: #1D1B17;
}
QSplitter::handle:horizontal {
    width: 4px;
}
QSplitter::handle:vertical {
    height: 4px;
}
"""
