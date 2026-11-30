"""
Tema Visual Terracota Tech Industrial Aesthetic - Qt Style Sheets (QSS) para PyQt6.
Diseño de Alta Precisión tipo Teach Pendant / HMI SCADA Robótico con paleta Terracota Tech (Light Warm Mode).
Paleta Oficial:
  - Terracotta Primario (#C75F41)
  - Terracotta Oscuro / Madera (#5C2518)
  - Terracotta Suave / Peach (#E69273)
  - Slate Blue Contraste (#5D7B93)
  - Fondos Cálidos Cream / Sand (#FBF4EE, #F5EBE1, #FFFDFB)
  - Bordes Suaves Taupe / Clay (#EBDCD0, #E0CFC2)
  - Textos Café Espresso Profundo (#3D2E28, #8E7569)
"""

PALETTE = {
    "bg_dark": "#FBF4EE",              # Fondo general de la ventana
    "bg_secondary": "#F5EBE1",         # Contenedores y barras superiores
    "card_bg": "#FFFDFB",              # Tarjetas y paneles (blanco cálido)
    "surface_light": "#FFFFFF",        # Superficies de entrada
    "border": "#EBDCD0",               # Bordes suaves
    "border_focus": "#C75F41",         # Foco terracota
    "text_primary": "#3D2E28",         # Texto principal café oscuro / espresso
    "text_muted": "#8E7569",           # Texto secundario arcilla
    "text_disabled": "#BAA89E",        # Deshabilitado
    "accent_primary": "#C75F41",       # Terracotta Warm Clay
    "accent_primary_hover": "#D96F51",
    "accent_secondary": "#D7B465",     # Ocre cálido / Arena
    "accent_secondary_hover": "#E2C278",
    "accent_tertiary": "#E69273",      # Melocotón / Terracota claro
    "accent_tertiary_hover": "#EEA184",
    "accent_blue": "#5D7B93",          # Slate Blue para bloques/contraste
    "accent_blue_hover": "#7190A8",
    "accent_danger": "#C74B32",        # Terracota Rojo Ladrillo E-STOP
    "accent_danger_hover": "#D95B42",
    "accent_warning": "#D7B465",       # Alerta ocre
    "accent_purple": "#80584E",        # Acento terroso
}

TOKYO_NIGHT_QSS = """
/* ================= GLOBAL STYLING ================= */
QWidget {
    background-color: #FBF4EE;
    color: #3D2E28;
    font-family: 'Segoe UI', 'SF Pro Display', 'Ubuntu', sans-serif;
    font-size: 12px;
    selection-background-color: #C75F41;
    selection-color: #FFFFFF;
    outline: none;
}

QMainWindow, QDialog {
    background-color: #FBF4EE;
}

/* ================= SCROLL BARS ================= */
QScrollBar:vertical {
    border: none;
    background: #F5EBE1;
    width: 6px;
    margin: 0px;
    border-radius: 3px;
}
QScrollBar::handle:vertical {
    background: #D9C9BC;
    min-height: 25px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover {
    background: #C75F41;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    border: none;
    background: #F5EBE1;
    height: 6px;
    margin: 0px;
    border-radius: 3px;
}
QScrollBar::handle:horizontal {
    background: #D9C9BC;
    min-width: 25px;
    border-radius: 3px;
}
QScrollBar::handle:horizontal:hover {
    background: #C75F41;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

/* ================= TAB WIDGET PRINCIPAL ================= */
QTabWidget::pane {
    border: 1px solid #EBDCD0;
    background-color: #FFFDFB;
    border-radius: 8px;
    top: -1px;
}

QTabBar::tab {
    background: #F0E5DC;
    color: #6E5347;
    padding: 8px 18px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    border: 1px solid #EBDCD0;
    border-bottom: none;
    font-weight: 600;
    font-size: 12px;
}

QTabBar::tab:selected {
    background: #C75F41;
    color: #FFFFFF;
    border: 1px solid #C75F41;
}

QTabBar::tab:hover:!selected {
    background: #E8D9CD;
    color: #3D2E28;
}

/* ================= SUB-TABS (SIDEBAR) ================= */
QTabWidget#sidebar_tabs::pane {
    border: 1px solid #EBDCD0;
    background-color: #FFFDFB;
    border-radius: 6px;
}

QTabWidget#sidebar_tabs QTabBar::tab {
    padding: 6px 12px;
    font-size: 11px;
}

/* ================= GROUP BOX & CARDS ================= */
QGroupBox {
    background-color: #FFFDFB;
    border: 1px solid #EBDCD0;
    border-radius: 8px;
    margin-top: 14px;
    padding: 10px 8px 8px 8px;
    font-weight: bold;
    color: #3D2E28;
    font-size: 11px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 2px 8px;
    left: 10px;
    background-color: #F5EBE1;
    color: #C75F41;
    border-radius: 4px;
    border: 1px solid #EBDCD0;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 0.5px;
}

QFrame#card_frame {
    background-color: #FFFDFB;
    border: 1px solid #EBDCD0;
    border-radius: 8px;
}

/* ================= BUTTONS ================= */
QPushButton {
    background-color: #F3E9E0;
    color: #3D2E28;
    border: 1px solid #E0CFC2;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 600;
    font-size: 12px;
    min-height: 20px;
}

QPushButton:hover {
    background-color: #EBDCD0;
    border-color: #C75F41;
    color: #2E1F1A;
}

QPushButton:pressed {
    background-color: #DFCEBF;
}

QPushButton:disabled {
    background-color: #F5EDE6;
    color: #BAA89E;
    border-color: #EBDCD0;
}

QPushButton#btn_primary {
    background-color: #C75F41;
    color: #FFFFFF;
    border: none;
    font-weight: bold;
}
QPushButton#btn_primary:hover {
    background-color: #D96F51;
}

QPushButton#btn_success {
    background-color: #2EAE4E;
    color: #FFFFFF;
    border: none;
    font-weight: bold;
}
QPushButton#btn_success:hover {
    background-color: #3CBF5D;
}

QPushButton#btn_danger {
    background-color: #C74B32;
    color: #FFFFFF;
    border: none;
    font-weight: bold;
}
QPushButton#btn_danger:hover {
    background-color: #D95B42;
}

QPushButton#btn_accent {
    background-color: #E69273;
    color: #3D2E28;
    border: 1px solid #D98565;
    font-weight: bold;
}
QPushButton#btn_accent:hover {
    background-color: #EEA184;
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
    background: #E8D9CD;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #E69273, stop:1 #C75F41);
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #C75F41;
    border: 2px solid #FFFFFF;
    width: 14px;
    height: 14px;
    margin-top: -5px;
    margin-bottom: -5px;
    border-radius: 7px;
}

QSlider::handle:horizontal:hover {
    background: #D96F51;
    border-color: #FFFFFF;
}

/* ================= PROGRESS BARS ================= */
QProgressBar {
    border: 1px solid #EBDCD0;
    border-radius: 4px;
    background-color: #F5EBE1;
    height: 8px;
    text-align: center;
    color: #3D2E28;
    font-size: 9px;
    font-weight: bold;
}

QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #E69273, stop:1 #C75F41);
    border-radius: 3px;
}

/* ================= INPUTS & SPINBOXES ================= */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: #FFFFFF;
    border: 1px solid #E0CFC2;
    border-radius: 6px;
    padding: 4px 6px;
    color: #3D2E28;
    selection-background-color: #C75F41;
    selection-color: #FFFFFF;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 12px;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border: 1px solid #C75F41;
}

QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    background: #F3E9E0;
    border: none;
    width: 16px;
    border-radius: 2px;
}
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
    background: #E0CFC2;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 18px;
    border-left: 1px solid #E0CFC2;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    border: 1px solid #E0CFC2;
    selection-background-color: #C75F41;
    selection-color: #FFFFFF;
}

/* ================= LABELS & DIGITAL DISPLAYS ================= */
QLabel {
    background: transparent;
    color: #3D2E28;
}

QLabel#title_main {
    font-size: 15px;
    font-weight: 800;
    color: #5C2518;
    letter-spacing: 0.5px;
}

QLabel#subtitle_main {
    font-size: 10px;
    color: #8E7569;
}

QLabel#hero_metric {
    background-color: #FDF5EE;
    border: 1px solid #EAA88E;
    border-radius: 6px;
    padding: 6px 12px;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 13px;
    font-weight: bold;
    color: #7E2F18;
}

QLabel#joint_val_badge {
    font-family: 'Consolas', monospace;
    font-weight: bold;
    color: #C75F41;
    font-size: 12px;
}

/* ================= TABLES ================= */
QTableWidget {
    background-color: #FFFDFB;
    border: 1px solid #EBDCD0;
    border-radius: 6px;
    gridline-color: #EBDCD0;
    color: #3D2E28;
    font-family: 'Consolas', monospace;
    font-size: 12px;
}

QTableWidget::item {
    padding: 4px;
}

QTableWidget::item:alternate {
    background-color: #F7EFE8;
}

QHeaderView::section {
    background-color: #F0E5DC;
    color: #C75F41;
    padding: 6px;
    border: 1px solid #EBDCD0;
    font-weight: bold;
    font-size: 11px;
}

/* ================= SPLITTERS ================= */
QSplitter::handle {
    background-color: #EBDCD0;
}
QSplitter::handle:horizontal {
    width: 4px;
}
QSplitter::handle:vertical {
    height: 4px;
}
"""
