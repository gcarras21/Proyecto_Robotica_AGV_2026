"""
Tema Visual Tokyo Night - Qt Style Sheets (QSS) para PyQt6.
Paleta de colores premium para software de robótica industrial.
"""

PALETTE = {
    "bg_dark": "#1A1B26",
    "bg_sidebar": "#16161E",
    "surface": "#24283B",
    "surface_light": "#2F3549",
    "border": "#414868",
    "border_light": "#565F89",
    "text_primary": "#C0CAF5",
    "text_secondary": "#787C99",
    "text_disabled": "#4E5579",
    "accent_blue": "#7AA2F7",
    "accent_blue_hover": "#89B4FA",
    "accent_cyan": "#7DCFFF",
    "accent_green": "#9ECE6A",
    "accent_green_hover": "#A6DA95",
    "accent_orange": "#FF9E64",
    "accent_red": "#F7768E",
    "accent_red_hover": "#EE99A0",
    "accent_purple": "#BB9AF7",
    "accent_yellow": "#E0AF68",
}

TOKYO_NIGHT_QSS = """
/* ================= GLOBAL STYLING ================= */
QWidget {
    background-color: #1A1B26;
    color: #C0CAF5;
    font-family: 'Segoe UI', 'Ubuntu', 'Roboto', sans-serif;
    font-size: 13px;
    selection-background-color: #7AA2F7;
    selection-color: #1A1B26;
    outline: none;
}

QMainWindow, QDialog {
    background-color: #1A1B26;
}

/* ================= SCROLL BARS ================= */
QScrollBar:vertical {
    border: none;
    background: #16161E;
    width: 8px;
    margin: 0px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #414868;
    min-height: 25px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #7AA2F7;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

/* ================= TAB WIDGET ================= */
QTabWidget::pane {
    border: 1px solid #414868;
    background-color: #1A1B26;
    border-radius: 8px;
    top: -1px;
}

QTabBar::tab {
    background: #16161E;
    color: #787C99;
    padding: 9px 18px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    border: 1px solid #2F3549;
    border-bottom: none;
    font-weight: bold;
}

QTabBar::tab:selected {
    background: #24283B;
    color: #7AA2F7;
    border: 1px solid #414868;
    border-bottom: 2px solid #7AA2F7;
}

QTabBar::tab:hover:!selected {
    background: #24283B;
    color: #C0CAF5;
}

/* ================= GROUP BOX ================= */
QGroupBox {
    background-color: #24283B;
    border: 1px solid #414868;
    border-radius: 10px;
    margin-top: 18px;
    padding: 12px 10px 10px 10px;
    font-weight: bold;
    color: #C0CAF5;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 2px 10px;
    left: 12px;
    background-color: #2F3549;
    color: #7AA2F7;
    border-radius: 4px;
    border: 1px solid #414868;
}

/* ================= BUTTONS ================= */
QPushButton {
    background-color: #2F3549;
    color: #C0CAF5;
    border: 1px solid #414868;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #414868;
    border-color: #7AA2F7;
    color: #FFFFFF;
}

QPushButton:pressed {
    background-color: #1A1B26;
}

QPushButton:disabled {
    background-color: #16161E;
    color: #4E5579;
    border-color: #24283B;
}

QPushButton#btn_primary {
    background-color: #7AA2F7;
    color: #1A1B26;
    border: none;
    font-weight: bold;
}
QPushButton#btn_primary:hover {
    background-color: #89B4FA;
}

QPushButton#btn_success {
    background-color: #9ECE6A;
    color: #1A1B26;
    border: none;
    font-weight: bold;
}
QPushButton#btn_success:hover {
    background-color: #A6DA95;
}

QPushButton#btn_danger {
    background-color: #F7768E;
    color: #1A1B26;
    border: none;
    font-weight: bold;
}
QPushButton#btn_danger:hover {
    background-color: #EE99A0;
}

QPushButton#btn_accent {
    background-color: #BB9AF7;
    color: #1A1B26;
    border: none;
    font-weight: bold;
}
QPushButton#btn_accent:hover {
    background-color: #C4A7E7;
}

/* ================= SLIDERS ================= */
QSlider::groove:horizontal {
    border: none;
    height: 6px;
    background: #16161E;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7AA2F7, stop:1 #BB9AF7);
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #7AA2F7;
    border: 2px solid #FFFFFF;
    width: 16px;
    margin-top: -5px;
    margin-bottom: -5px;
    border-radius: 8px;
}

QSlider::handle:horizontal:hover {
    background: #89B4FA;
    border-color: #7DCFFF;
}

/* ================= PROGRESS BARS ================= */
QProgressBar {
    border: 1px solid #414868;
    border-radius: 5px;
    background-color: #16161E;
    height: 12px;
    text-align: center;
    color: #C0CAF5;
    font-size: 10px;
    font-weight: bold;
}

QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7AA2F7, stop:1 #9ECE6A);
    border-radius: 4px;
}

/* ================= LINE EDITS & COMBOS ================= */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: #16161E;
    border: 1px solid #414868;
    border-radius: 6px;
    padding: 5px 8px;
    color: #C0CAF5;
    selection-background-color: #7AA2F7;
}

QLineEdit:focus, QComboBox:focus {
    border: 1px solid #7AA2F7;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 20px;
    border-left: 1px solid #414868;
}

QComboBox QAbstractItemView {
    background-color: #24283B;
    border: 1px solid #414868;
    selection-background-color: #7AA2F7;
    selection-color: #1A1B26;
}

/* ================= LABELS ================= */
QLabel {
    background: transparent;
}

QLabel#title_label {
    font-size: 18px;
    font-weight: bold;
    color: #7AA2F7;
}

QLabel#section_label {
    font-size: 14px;
    font-weight: bold;
    color: #BB9AF7;
}

QLabel#status_connected {
    color: #9ECE6A;
    font-weight: bold;
}

QLabel#status_disconnected {
    color: #F7768E;
    font-weight: bold;
}

/* ================= TABLES ================= */
QTableWidget {
    background-color: #24283B;
    border: 1px solid #414868;
    border-radius: 6px;
    gridline-color: #414868;
}

QHeaderView::section {
    background-color: #16161E;
    color: #7AA2F7;
    padding: 6px;
    border: 1px solid #414868;
    font-weight: bold;
}
"""

