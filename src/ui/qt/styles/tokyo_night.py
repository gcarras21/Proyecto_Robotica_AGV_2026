"""
Tema Visual Industrial Dark - Qt Style Sheets (QSS) para PyQt6.
Diseño de Alta Precisión tipo Teach Pendant / HMI SCADA Robótico.
Paleta: Fondo profundo #0F111A, Paneles #1A1D2B, Cian Neón #00E5FF, Verde #00E676, Peligro #FF5252.
"""

PALETTE = {
    "bg_dark": "#0F111A",
    "bg_secondary": "#141721",
    "card_bg": "#1A1D2B",
    "surface_light": "#232738",
    "border": "#282C3D",
    "border_focus": "#00E5FF",
    "text_primary": "#E0E6ED",
    "text_muted": "#7A889B",
    "text_disabled": "#454D5D",
    "accent_primary": "#00E5FF",       # Cian Eléctrico
    "accent_primary_hover": "#33EBFF",
    "accent_secondary": "#00E676",     # Verde Neón
    "accent_secondary_hover": "#33EB91",
    "accent_blue": "#3D7BFF",          # Azul Cobalto
    "accent_blue_hover": "#6495FF",
    "accent_danger": "#FF5252",        # Rojo Neón E-STOP
    "accent_danger_hover": "#FF7575",
    "accent_warning": "#FFB300",       # Ámbar
    "accent_purple": "#B388FF",
}

TOKYO_NIGHT_QSS = """
/* ================= GLOBAL STYLING ================= */
QWidget {
    background-color: #0F111A;
    color: #E0E6ED;
    font-family: 'Segoe UI', 'SF Pro Display', 'Ubuntu', sans-serif;
    font-size: 12px;
    selection-background-color: #00E5FF;
    selection-color: #0F111A;
    outline: none;
}

QMainWindow, QDialog {
    background-color: #0F111A;
}

/* ================= SCROLL BARS ================= */
QScrollBar:vertical {
    border: none;
    background: #141721;
    width: 6px;
    margin: 0px;
    border-radius: 3px;
}
QScrollBar::handle:vertical {
    background: #282C3D;
    min-height: 25px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover {
    background: #00E5FF;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    border: none;
    background: #141721;
    height: 6px;
    margin: 0px;
    border-radius: 3px;
}
QScrollBar::handle:horizontal {
    background: #282C3D;
    min-width: 25px;
    border-radius: 3px;
}
QScrollBar::handle:horizontal:hover {
    background: #00E5FF;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

/* ================= TAB WIDGET PRINCIPAL ================= */
QTabWidget::pane {
    border: 1px solid #282C3D;
    background-color: #1A1D2B;
    border-radius: 8px;
    top: -1px;
}

QTabBar::tab {
    background: #141721;
    color: #7A889B;
    padding: 8px 18px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    border: 1px solid #282C3D;
    border-bottom: none;
    font-weight: 600;
    font-size: 12px;
}

QTabBar::tab:selected {
    background: #1A1D2B;
    color: #00E5FF;
    border: 1px solid #282C3D;
    border-bottom: 2px solid #00E5FF;
}

QTabBar::tab:hover:!selected {
    background: #1A1D2B;
    color: #E0E6ED;
}

/* ================= SUB-TABS (SIDEBAR) ================= */
QTabWidget#sidebar_tabs::pane {
    border: 1px solid #282C3D;
    background-color: #1A1D2B;
    border-radius: 6px;
}

QTabWidget#sidebar_tabs QTabBar::tab {
    padding: 6px 12px;
    font-size: 11px;
}

/* ================= GROUP BOX & CARDS ================= */
QGroupBox {
    background-color: #1A1D2B;
    border: 1px solid #282C3D;
    border-radius: 8px;
    margin-top: 14px;
    padding: 10px 8px 8px 8px;
    font-weight: bold;
    color: #E0E6ED;
    font-size: 11px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 2px 8px;
    left: 10px;
    background-color: #232738;
    color: #00E5FF;
    border-radius: 4px;
    border: 1px solid #282C3D;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 0.5px;
}

QFrame#card_frame {
    background-color: #1A1D2B;
    border: 1px solid #282C3D;
    border-radius: 8px;
}

/* ================= BUTTONS ================= */
QPushButton {
    background-color: #232738;
    color: #E0E6ED;
    border: 1px solid #282C3D;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 600;
    font-size: 12px;
    min-height: 20px;
}

QPushButton:hover {
    background-color: #282C3D;
    border-color: #00E5FF;
    color: #FFFFFF;
}

QPushButton:pressed {
    background-color: #141721;
}

QPushButton:disabled {
    background-color: #141721;
    color: #454D5D;
    border-color: #1A1D2B;
}

QPushButton#btn_primary {
    background-color: #00E5FF;
    color: #0F111A;
    border: none;
    font-weight: bold;
}
QPushButton#btn_primary:hover {
    background-color: #33EBFF;
}

QPushButton#btn_success {
    background-color: #00E676;
    color: #0F111A;
    border: none;
    font-weight: bold;
}
QPushButton#btn_success:hover {
    background-color: #33EB91;
}

QPushButton#btn_danger {
    background-color: #FF5252;
    color: #FFFFFF;
    border: none;
    font-weight: bold;
}
QPushButton#btn_danger:hover {
    background-color: #FF7575;
}

QPushButton#btn_accent {
    background-color: #3D7BFF;
    color: #FFFFFF;
    border: none;
    font-weight: bold;
}
QPushButton#btn_accent:hover {
    background-color: #6495FF;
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
    background: #232738;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3D7BFF, stop:1 #00E5FF);
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #00E5FF;
    border: 2px solid #FFFFFF;
    width: 14px;
    height: 14px;
    margin-top: -5px;
    margin-bottom: -5px;
    border-radius: 7px;
}

QSlider::handle:horizontal:hover {
    background: #33EBFF;
    border-color: #FFFFFF;
}

/* ================= PROGRESS BARS ================= */
QProgressBar {
    border: 1px solid #282C3D;
    border-radius: 4px;
    background-color: #141721;
    height: 8px;
    text-align: center;
    color: #E0E6ED;
    font-size: 9px;
    font-weight: bold;
}

QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3D7BFF, stop:1 #00E676);
    border-radius: 3px;
}

/* ================= INPUTS & SPINBOXES ================= */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: #232738;
    border: 1px solid #282C3D;
    border-radius: 6px;
    padding: 4px 6px;
    color: #E0E6ED;
    selection-background-color: #00E5FF;
    selection-color: #0F111A;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 12px;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 1px solid #00E5FF;
}

QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    background: #1A1D2B;
    border: none;
    width: 16px;
    border-radius: 2px;
}
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
    background: #282C3D;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 18px;
    border-left: 1px solid #282C3D;
}

QComboBox QAbstractItemView {
    background-color: #1A1D2B;
    border: 1px solid #282C3D;
    selection-background-color: #00E5FF;
    selection-color: #0F111A;
}

/* ================= LABELS & DIGITAL DISPLAYS ================= */
QLabel {
    background: transparent;
    color: #E0E6ED;
}

QLabel#title_main {
    font-size: 15px;
    font-weight: 800;
    color: #00E5FF;
    letter-spacing: 0.5px;
}

QLabel#subtitle_main {
    font-size: 10px;
    color: #7A889B;
}

QLabel#hero_metric {
    background-color: #141721;
    border: 1px solid #00E5FF;
    border-radius: 6px;
    padding: 6px 12px;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 13px;
    font-weight: bold;
    color: #00E5FF;
}

QLabel#joint_val_badge {
    font-family: 'Consolas', monospace;
    font-weight: bold;
    color: #00E5FF;
    font-size: 12px;
}

/* ================= TABLES ================= */
QTableWidget {
    background-color: #1A1D2B;
    border: 1px solid #282C3D;
    border-radius: 6px;
    gridline-color: #282C3D;
    font-family: 'Consolas', monospace;
    font-size: 12px;
}

QTableWidget::item {
    padding: 4px;
}

QTableWidget::item:alternate {
    background-color: #141721;
}

QHeaderView::section {
    background-color: #141721;
    color: #00E5FF;
    padding: 6px;
    border: 1px solid #282C3D;
    font-weight: bold;
    font-size: 11px;
}

/* ================= SPLITTERS ================= */
QSplitter::handle {
    background-color: #141721;
}
QSplitter::handle:horizontal {
    width: 4px;
}
QSplitter::handle:vertical {
    height: 4px;
}
"""
