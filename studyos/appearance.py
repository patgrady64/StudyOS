"""Shared display tokens for the shell, dialogs and per-page Qt styles."""
from __future__ import annotations
import re
from pathlib import Path
from .qt import QtGui as G, QtWidgets as W, QtCore as C

ACCENTS = {
    "Teal":   ("#086e65","#69dfcd","#dcf2ed","#184943"),
    "Blue":   ("#245aba","#90c1ff","#e0edff","#203f68"),
    "Violet": ("#6842ac","#c9acff","#eee7ff","#453267"),
    "Rose":   ("#a62d5c","#ffabcb","#ffe5ef","#612d49"),
    "Orange": ("#9e450b","#ffb47d","#ffeadd","#5a3829"),
    "Green":  ("#28703c","#8adf9d","#e0f5e4","#214d32")
}
DEFAULT = ("Light","Teal",100,False)
THEME = DEFAULT
ACCENT_INKS = set("""#08645a #0f6b61 #12665c #095a53 #0c6c68 #0e766c #047a70 #0b716b #096762
 #065a53 #135c94 #126862 #0e766d #0d695e #13756c #0e8375 #15796c #21443e #115f59 #153d3a #163f3a
 #174b49 #095550 #128276 #107d76 #108b82 #188b7e #214f55 #0a8074 #0f8575 #136d69 #127d71
 #1a897b #2bb6a3 #0b776d #0a756a #bfdbd6 #0f766e #138177""".split())
TINT = set("""#dcefeb #eefaf9 #e1f0ef #dff2ee #dcf2ec #d9f0ec #def3ef #e1efef #ccece8 #dff3ee
 #edf3f6 #dce8ee #edf7f5""".split())
MUTED = set("""#57687a #506780 #55718a #51697d #495d72 #62758a #52677d #455d73 #506579 #475769 #8b9bae #95a4b2""".split())
STATUS = {"#ad3846":"#ff9da9","#a3333a":"#ff9da9","#a23a16":"#ffb088","#9e3729":"#ffac97",
          "#942639":"#ff9da9","#9d3c18":"#ffac97","#b23c42":"#ff9da9","#8d4516":"#ffba83",
          "#b65225":"#ffb678","#963e13":"#ffbc96","#265cb5":"#94c1ff","#7152af":"#d0b7ff",
          "#ad5706":"#ffb677","#ad3550":"#ffabc3","#28803f":"#8fdfa6","#08786e":"#79ddce"}


def tokens():
    mode,name,scale,contrast = THEME
    dark = mode=="Dark"
    base,bright,tint,deep = ACCENTS[name]
    return dict(dark=dark,high=contrast,scale=scale/100,accent=base,link=bright if dark else base,
        selected=deep if dark else tint,text=("#ffffff" if contrast else "#e6edf7") if dark else
        ("#091321" if contrast else "#162b43"),muted=("#e7efff" if contrast else "#b2c2d7") if dark else
        ("#162638" if contrast else "#465e76"),border=("#a3b7cf" if contrast else "#40536e") if dark else
        ("#647890" if contrast else "#cbd7e5"),canvas=("#060a10" if contrast else "#111a28") if dark else "#f4f6f8",
        panel=("#0c1420" if contrast else "#192639") if dark else "#ffffff",
        alt="#23344a" if dark else "#eaf0f6",field="#101c2c" if dark else "#ffffff")


def ink(color):
    if not color:
        return color
    t = tokens()
    color = color.lower()
    if color in ACCENT_INKS:
        return t["link"]
    if color in MUTED:
        return t["muted"]
    if color in STATUS:
        return STATUS[color] if t["dark"] else color
    if t["dark"] or t["high"]:
        return t["text"]
    return color


def css(source):
    """Adapt palette properties while leaving measurements and user document content intact."""
    t = tokens()
    def replace(match):
        prop,val = match.groups()
        color = val.lower()
        if prop in ("color","selection-color"):
            if color in ("white","#fff","#ffffff","#dbfff7"):
                new = "#ffffff"
            elif color in ("#b0c4d4","#89a6ba","#c1d0dd"):
                new = "#ffffff" if t["high"] else "#c7d7ea"
            else:
                new = ink(color)
        elif color in ("#15283a","#12243b","#213c52","#243d52"):
            new = color if not t["dark"] else ("#1b3049" if color=="#243d52" else "#091423")
        elif color in ACCENT_INKS:
            new = t["accent"]
        elif color in TINT:
            new = t["selected"]
        elif color in ("#f4f6f8","#f4f7fa"):
            new = t["canvas"]
        elif color in ("white","#fff","#ffffff"):
            new = t["panel"]
        elif color in ("#fff2f2","#fff2dc"):
            new = "#4c3028" if t["dark"] else color
        else:
            new = t["alt"] if t["dark"] else color
        return prop+":"+new
    s = re.sub(r"(?<![\w-])(background-color|background|alternate-background-color|selection-background-color|selection-color|gridline-color|color)\s*:\s*(#[a-fA-F0-9]{3,6}|white)\b",replace,source)
    if t["dark"] or t["high"]:
        s = re.sub(r"(border(?:-\w+)?\s*:\s*\d+px solid )([#\w]+)",
                   lambda m:m[1]+(t["link"] if m[2] in ACCENT_INKS else t["border"]),s)
        s = re.sub(r"(border-color:)(#[0-9a-f]+)",lambda m:m[1]+t["link"],s)
    if t["scale"]!=1:
        s = re.sub(r"font-size:\s*(\d+)px",lambda m:f"font-size:{round(int(m[1])*t['scale'])}px",s)
    return s


def local_style(widget,source):
    widget._studyos_css = source
    widget.setStyleSheet(css(source))


def apply(app,prefs):
    global THEME
    selected = (prefs["theme"],prefs["accent"],prefs["scale"],prefs["contrast"])
    if THEME==selected and app.property("studyStyleReady"):
        return
    THEME = selected
    from .ui import STYLE
    from .board import CSS
    from .theme4 import DIALOG
    t = tokens()
    palette = G.QPalette()
    for key,value in {
        "Window":t["canvas"],"WindowText":t["text"],"Base":t["field"],"Text":t["text"],
        "AlternateBase":t["alt"],"Button":t["panel"],"ButtonText":t["text"],
        "Highlight":t["accent"],"HighlightedText":"#ffffff","PlaceholderText":t["muted"],
        "ToolTipBase":t["panel"],"ToolTipText":t["text"],"Link":t["link"],
        "LinkVisited":t["link"],"BrightText":"#ffffff","Light":t["border"],"Mid":t["border"],
        "Dark":t["border"]
    }.items():
        palette.setColor(getattr(G.QPalette,key),G.QColor(value))
    for role in (G.QPalette.Text,G.QPalette.ButtonText,G.QPalette.WindowText):
        palette.setColor(G.QPalette.Disabled,role,G.QColor(t["muted"]))
    app.setPalette(palette)
    focus = 3 if t["high"] else 2
    tail = """
    QPushButton:focus, QComboBox:focus, QAbstractSpinBox:focus, QLineEdit:focus, QPlainTextEdit:focus,
    QTextEdit:focus, QTableWidget:focus, QListWidget:focus, QKeySequenceEdit:focus, QToolButton:focus {
        border:%dpx solid %s;}
    QCheckBox:focus, QRadioButton:focus { background-color:%s; color:%s; }
    QPushButton#nav:focus, QPushButton#primary:focus {border:2px solid #ffffff;}
    QPushButton#nav:checked {background:%s;color:white;}
    QPushButton#primary:hover, QDialog QPushButton#primary:hover {background:%s;color:white;}
    QTableWidget::item:selected, QListWidget::item:selected {background:%s;color:%s;}
    QFrame#notice9 {background:%s;border:1px solid %s;border-radius:8px;}
    QFrame#notice9 QLabel {color:%s;}
    QLabel#brandMark {background:transparent;}
    QLineEdit:disabled,QComboBox:disabled,QPushButton:disabled {color:%s;background:%s;}
    QTabBar::tab:focus {border-bottom:2px solid %s;}
    """%(focus,t["link"],t["selected"],t["text"],t["accent"],
         G.QColor(t["accent"]).darker(118).name(),t["selected"],t["text"],t["selected"],t["border"],
         t["text"],t["muted"],t["alt"],t["link"])
    icon=(Path(__file__).resolve().parent/"assets"/"check.svg").as_posix()
    size=round(15*t["scale"])
    tail += """
    QCheckBox,QRadioButton { spacing:8px; }
    QCheckBox::indicator, QListWidget::indicator, QTableWidget::indicator, QRadioButton::indicator {
        width:%dpx;height:%dpx;border:2px solid %s;border-radius:4px;background:%s;}
    QCheckBox::indicator:checked, QListWidget::indicator:checked, QTableWidget::indicator:checked {
        image:url("%s");background:%s;border-color:%s;}
    QRadioButton::indicator {border-radius:%dpx;}
    QRadioButton::indicator:checked {border:5px solid %s;background:%s;width:%dpx;height:%dpx;}
    QCheckBox::indicator:hover, QRadioButton::indicator:hover {border-color:%s;}
    """%(size,size,t["muted"],t["field"],icon,t["accent"],t["link"],(size+4)//2,
         t["link"],t["field"],size-6,size-6,t["link"])
    app.setStyleSheet(css(STYLE+CSS+DIALOG)+tail)
    app.setProperty("studyStyleReady",True)
    for w in app.allWidgets():
        if hasattr(w,"_studyos_css"):
            w.setStyleSheet(css(w._studyos_css))
        if isinstance(w,W.QTableWidget):
            w.verticalHeader().setDefaultSectionSize(round(39*t["scale"]))
    app.setProperty("studyScale",int(prefs["scale"]))
