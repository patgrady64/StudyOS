"""Readable dialogs on both light and dark operating-system themes."""
from .qt import QtGui as G, QtWidgets as W, QtCore as C

DIALOG = """
QDialog, QMessageBox, QDialog QScrollArea, QDialog QScrollArea > QWidget,
QDialog QScrollArea > QWidget > QWidget, QDialog QTabWidget::pane,
QDialog QStackedWidget, QDialog QStackedWidget > QWidget {
    background-color:#f4f7fa; color:#162536;
}
QDialog QLabel, QDialog QCheckBox, QDialog QRadioButton, QDialog QGroupBox {
    color:#162536; background-color:transparent;
}
QDialog QLineEdit, QDialog QPlainTextEdit, QDialog QTextEdit, QDialog QComboBox,
QDialog QAbstractSpinBox, QDialog QAbstractItemView, QDialog QCalendarWidget QTableView,
QComboBox QAbstractItemView {
    color:#152639; background-color:#ffffff; alternate-background-color:#f1f5f9;
    selection-color:#ffffff; selection-background-color:#126862;
    border:1px solid #a3b4c4; border-radius:5px;
}
QDialog QAbstractSpinBox QLineEdit, QDialog QComboBox QLineEdit {border:0; padding:0;}
QDialog QLineEdit:focus, QDialog QPlainTextEdit:focus, QDialog QTextEdit:focus,
QDialog QComboBox:focus, QDialog QAbstractSpinBox:focus {border:1px solid #0b716b;}
QDialog QLineEdit:disabled, QDialog QAbstractSpinBox:disabled, QDialog QComboBox:disabled,
QDialog QAbstractSpinBox:disabled QLineEdit, QDialog QPushButton:disabled {
    color:#475769; background-color:#e3e9ef;
}
QDialog QAbstractItemView::item:selected, QComboBox QAbstractItemView::item:selected {
    background-color:#126862; color:white;
}
QDialog QMenu {background-color:#ffffff; color:#152639;}
QDialog QMenu::item:selected {background-color:#126862; color:#ffffff;}
QDialog QTabBar::tab {color:#243b50; background:#e1e9ef;}
QDialog QTabBar::tab:selected {background:#126862; color:white;}
QDialog QPushButton {color:#152639; background-color:#ffffff; border:1px solid #a8b9c8;}
QDialog QPushButton:hover {background-color:#e1efef;}
QDialog QPushButton#primary {color:white; background-color:#096762; border-color:#096762;}
QDialog QPushButton#primary:hover {background-color:#095550;}
QDialog QPushButton#danger {color:#942639; background-color:#fff2f2;}
QDialog QCalendarWidget QToolButton {color:#142434; background-color:#ffffff;}
QDialog QCalendarWidget QWidget#qt_calendar_navigationbar { background:#edf3f8; }
QToolTip {color:#112636; background:#ffffff; border:1px solid #91a7bc; padding:5px;}
QFrame#panel4 {background:white; border:1px solid #d4dfe8; border-radius:10px;}
QLabel#section4 {font-size:16px; font-weight:bold; color:#173249;}
QLabel#alert4 {color:#8d4516; background:#fff2dc; padding:7px; border-radius:5px;}
QListWidget#sources4 {border:0; background:#ffffff; outline:0;}
QListWidget#sources4::item {padding:10px 7px; border-bottom:1px solid #edf1f5;}
QListWidget#sources4::item:selected {background:#def3ef; color:#115f59;}
QListWidget#researchLane {border:0; background:#e9eff5; padding:4px;}
QListWidget#researchLane::item {background:white; color:#17324a; padding:12px 9px; border-radius:7px;}
QListWidget#researchLane::item:selected {background:#ccece8; color:#174b49;}
"""


def light(app):
    palette = G.QPalette()
    for role,hexcolor in {
        "Window":"#f4f7fa","WindowText":"#162536","Base":"#ffffff","Text":"#152639",
        "AlternateBase":"#edf3f8","Button":"#ffffff","ButtonText":"#152639",
        "Highlight":"#126862","HighlightedText":"#ffffff","PlaceholderText":"#57687a",
        "ToolTipBase":"#ffffff","ToolTipText":"#162536","Link":"#135c94",
        "LinkVisited":"#663c91","BrightText":"#ffffff"
    }.items():
        palette.setColor(getattr(G.QPalette.ColorRole,role),G.QColor(hexcolor))
    for r in (G.QPalette.Text,G.QPalette.ButtonText,G.QPalette.WindowText):
        palette.setColor(G.QPalette.Disabled,r,G.QColor("#475769"))
    app.setPalette(palette)
