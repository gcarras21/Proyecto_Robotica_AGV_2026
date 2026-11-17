"""
Tema Visual Industrial Orange Aesthetic - Qt Style Sheets (QSS) para PyQt6.
Diseño de Alta Precisión tipo Teach Pendant / HMI SCADA Robótico con estética Sunset Warm Amber & Tangerine.
Paleta: Fondo profundo #141211, Paneles #1B1816, Naranja Eléctrico #FF7A00, Ámbar Cálido #FFA940, Coral #FF5722, Éxito #22C55E, Peligro #FF4D4F.
"""

PALETTE = {
    "bg_dark": "#141211",
    "bg_secondary": "#1B1816",
    "card_bg": "#221E1C",
    "surface_light": "#2C2623",
    "border": "#3D352F",
    "border_focus": "#FF7A00",
    "text_primary": "#FBF7F5",
    "text_muted": "#A49990",
    "text_disabled": "#5E554E",
    "accent_primary": "#FF7A00",       # Naranja Neón / Tangerine Aesthetic
    "accent_primary_hover": "#FF9133",
    "accent_secondary": "#FFA940",     # Ámbar Cálido / Sunset Gold
    "accent_secondary_hover": "#FFBC66",
    "accent_tertiary": "#FF5722",      # Coral Profundo
    "accent_blue": "#FF7A00",          # Redirigido a acento cálido
    "accent_blue_hover": "#FF9133",
    "accent_danger": "#FF4D4F",        # Rojo Neón E-STOP
    "accent_danger_hover": "#FF7875",
    "accent_warning": "#FFB020",       # Ámbar Alerta
    "accent_purple": "#FF8A65",        # Peach / Salmón Aesthetic
}

TOKYO_NIGHT_QSS = """
/* ================= GLOBAL STYLING ================= */
QWidget {
    background-color: #141211;
    color: #FBF7F5;
    font-family: 'Segoe UI', 'SF Pro Display', 'Ubuntu', sans-serif;
    font-size: 12px;
    selection-background-color: #FF7A00;
    selection-color: #141211;
    outline: none;
}

QMainWindow, QDialog {
    background-color: #141211;
}

/* ================= SCROLL BARS ================= */
QScrollBar:vertical {
    border: none;
    background: #1B1816;
    width: 6px;
    margin: 0px;
    border-radius: 3px;
}
QScrollBar::handle:vertical {
    background: #3D352F;
    min-height: 25px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover {
    background: #FF7A00;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    border: none;
    background: #1B1816;
    height: 6px;
    margin: 0px;
    border-radius: 3px;
}
QScrollBar::handle:horizontal {
    background: #3D352F;
    min-width: 25px;
    border-radius: 3px;
}
QScrollBar::handle:horizontal:hover {
    background: #FF7A00;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

/* ================= TAB WIDGET PRINCIPAL ================= */
QTabWidget::pane {
    border: 1px solid #3D352F;
    background-color: #221E1C;
    border-radius: 8px;
    top: -1px;
}

QTabBar::tab {
    background: #1B1816;
    color: #A49990;
    padding: 8px 18px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    border: 1px solid #3D352F;
    border-bottom: none;
    font-weight: 600;
    font-size: 12px;
}

QTabBar::tab:selected {
    background: #221E1C;
    color: #FF7A00;
    border: 1px solid #3D352F;
    border-bottom: 2px solid #FF7A00;
}

QTabBar::tab:hover:!selected {
    background: #221E1C;
    color: #FBF7F5;
}

/* ================= SUB-TABS (SIDEBAR) ================= */
QTabWidget#sidebar_tabs::pane {
    border: 1px solid #3D352F;
    background-color: #221E1C;
    border-radius: 6px;
}

QTabWidget#sidebar_tabs QTabBar::tab {
    padding: 6px 12px;
    font-size: 11px;
}

/* ================= GROUP BOX & CARDS ================= */
QGroupBox {
    background-color: #221E1C;
    border: 1px solid #3D352F;
    border-radius: 8px;
    margin-top: 14px;
    padding: 10px 8px 8px 8px;
    font-weight: bold;
    color: #FBF7F5;
    font-size: 11px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 2px 8px;
    left: 10px;
    background-color: #2C2623;
    color: #FF9E64;
    border-radius: 4px;
    border: 1px solid #3D352F;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 0.5px;
}

QFrame#card_frame {
    background-color: #221E1C;
    border: 1px solid #3D352F;
    border-radius: 8px;
}

/* ================= BUTTONS ================= */
QPushButton {
    background-color: #2C2623;
    color: #FBF7F5;
    border: 1px solid #3D352F;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 600;
    font-size: 12px;
    min-height: 20px;
}

QPushButton:hover {
    background-color: #3D352F;
    border-color: #FF7A00;
    color: #FFFFFF;
}

QPushButton:pressed {
    background-color: #1B1816;
}

QPushButton:disabled {
    background-color: #1B1816;
    color: #5E554E;
    border-color: #221E1C;
}

QPushButton#btn_primary {
    background-color: #FF7A00;
    color: #141211;
    border: none;
    font-weight: bold;
}
QPushButton#btn_primary:hover {
    background-color: #FF9133;
}

QPushButton#btn_success {
    background-color: #22C55E;
    color: #141211;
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
    background-color: #FF5722;
    color: #FFFFFF;
    border: none;
    font-weight: bold;
}
QPushButton#btn_accent:hover {
    background-color: #FF7043;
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
    background: #2C2623;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FF5722, stop:1 #FF7A00);
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #FF7A00;
    border: 2px solid #FFFFFF;
    width: 14px;
    height: 14px;
    margin-top: -5px;
    margin-bottom: -5px;
    border-radius: 7px;
}

QSlider::handle:horizontal:hover {
    background: #FF9133;
    border-color: #FFFFFF;
}

/* ================= PROGRESS BARS ================= */
QProgressBar {
    border: 1px solid #3D352F;
    border-radius: 4px;
    background-color: #1B1816;
    height: 8px;
    text-align: center;
    color: #FBF7F5;
    font-size: 9px;
    font-weight: bold;
}

QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FF5722, stop:1 #FFA940);
    border-radius: 3px;
}

/* ================= INPUTS & SPINBOXES ================= */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: #2C2623;
    border: 1px solid #3D352F;
    border-radius: 6px;
    padding: 4px 6px;
    color: #FBF7F5;
    selection-background-color: #FF7A00;
    selection-color: #141211;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 12px;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 1px solid #FF7A00;
}

QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    background: #221E1C;
    border: none;
    width: 16px;
    border-radius: 2px;
}
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
    background: #3D352F;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 18px;
    border-left: 1px solid #3D352F;
}

QComboBox QAbstractItemView {
    background-color: #221E1C;
    border: 1px solid #3D352F;
    selection-background-color: #FF7A00;
    selection-color: #141211;
}

/* ================= LABELS & DIGITAL DISPLAYS ================= */
QLabel {
    background: transparent;
    color: #FBF7F5;
}

QLabel#title_main {
    font-size: 15px;
    font-weight: 800;
    color: #FF7A00;
    letter-spacing: 0.5px;
}

QLabel#subtitle_main {
    font-size: 10px;
    color: #A49990;
}

QLabel#hero_metric {
    background-color: #1B1816;
    border: 1px solid #FF7A00;
    border-radius: 6px;
    padding: 6px 12px;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 13px;
    font-weight: bold;
    color: #FF8438;
}

QLabel#joint_val_badge {
    font-family: 'Consolas', monospace;
    font-weight: bold;
    color: #FF8438;
    font-size: 12px;
}

/* ================= TABLES ================= */
QTableWidget {
    background-color: #221E1C;
    border: 1px solid #3D352F;
    border-radius: 6px;
    gridline-color: #3D352F;
    font-family: 'Consolas', monospace;
    font-size: 12px;
}

QTableWidget::item {
    padding: 4px;
}

QTableWidget::item:alternate {
    background-color: #1B1816;
}

QHeaderView::section {
    background-color: #1B1816;
    color: #FF7A00;
    padding: 6px;
    border: 1px solid #3D352F;
    font-weight: bold;
    font-size: 11px;
}

/* ================= SPLITTERS ================= */
QSplitter::handle {
    background-color: #1B1816;
}
QSplitter::handle:horizontal {
    width: 4px;
}
QSplitter::handle:vertical {
    height: 4px;
}
"""
