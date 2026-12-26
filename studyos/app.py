"""Application shell and entry point."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from . import __version__
from .qt import QtCore as C, QtGui as G, QtWidgets as W
from .store import Store
from .study import Flashcards, Focus
ICON = Path(__file__).parent / "assets" / "studyos.png"
from .ui import (STYLE, Assignments, Calendar, Courses, Dashboard, EditorPage,
                 Research, Settings, button, label, message, wrap_scroll)

class MainWindow(W.QMainWindow):
    subtitles = {
        "Dashboard": "Your academic workspace at a glance.",
        "Courses": "Organize your classes, instructors and terms.",
        "Assignments": "Track deadlines, requirements and completed work.",
        "Calendar": "View assignment deadlines by date.",
        "Research": "Collect sources, reference details and research notes.",
        "Notes": "Capture and organize course and assignment notes.",
        "Writing": "Plan papers and work on drafts.",
        "Flashcards": "Practice active recall and review due cards.",
        "Focus": "Time and log your study sessions.",
        "Settings": "Manage local data, backups and exports.",
    }

    def __init__(self,store):
        super().__init__()
        self.store=store
        self.setWindowTitle("StudyOS")
        self.resize(1180,780)
        self.setMinimumSize(860,620)
        root=W.QWidget()
        outer=W.QHBoxLayout(root)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        sidebar=W.QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(210)
        sl=W.QVBoxLayout(sidebar)
        sl.setContentsMargins(15,23,15,15)
        sl.setSpacing(7)
        brand=W.QHBoxLayout()
        mark=label("","brandMark")
        mark.setPixmap(G.QPixmap(str(ICON)).scaled(34,34,C.Qt.KeepAspectRatio,C.Qt.SmoothTransformation))
        mark.setAlignment(C.Qt.AlignCenter)
        mark.setFixedSize(34,34)
        brand.addWidget(mark)
        brand.addWidget(label("StudyOS","brand"),1)
        sl.addLayout(brand)
        sl.addSpacing(27)
        sl.addWidget(label("WORKSPACE","navLabel"))
        self.nav={}
        self.nav_group=W.QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for name in self.subtitles:
            if name=="Research":
                sl.addSpacing(12)
                sl.addWidget(label("KNOWLEDGE","navLabel"))
            if name=="Settings":
                sl.addStretch()
            b=button(name,lambda _checked=False,n=name:self.navigate(n))
            b.setObjectName("nav")
            b.setCheckable(True)
            self.nav_group.addButton(b)
            self.nav[name]=b
            sl.addWidget(b)
        sl.addSpacing(9)
        sl.addWidget(label("Local workspace  ·  v"+__version__,"muted"))
        outer.addWidget(sidebar)
        surface=W.QWidget()
        surface.setObjectName("mainSurface")
        content=W.QVBoxLayout(surface)
        content.setContentsMargins(25,23,25,20)
        content.setSpacing(6)
        header=W.QHBoxLayout()
        self.title=label("","pageTitle")
        header.addWidget(self.title,1)
        self.today=label(C.QDate.currentDate().toString("MMM d, yyyy"),"muted")
        header.addWidget(self.today)
        content.addLayout(header)
        self.subtitle=label("","muted",True)
        content.addWidget(self.subtitle)
        content.addSpacing(14)
        self.stack=W.QStackedWidget()
        content.addWidget(self.stack,1)
        outer.addWidget(surface,1)
        self.setCentralWidget(root)
        self.pages={
            "Dashboard":Dashboard(self),
            "Courses":Courses(self),
            "Assignments":Assignments(self),
            "Calendar":Calendar(self),
            "Research":Research(self),
            "Notes":EditorPage(self,"notes"),
            "Writing":EditorPage(self,"papers"),
            "Flashcards":Flashcards(self),
            "Focus":Focus(self),
            "Settings":Settings(self),
        }
        self.views={}
        for name,p in self.pages.items():
            # Scroll vertically on short laptop screens; keep text editors and tables responsive.
            view=wrap_scroll(p)
            view.setFrameShape(W.QFrame.NoFrame)
            self.views[name]=view
            self.stack.addWidget(view)
        self.current=None
        self.navigate("Dashboard")
        self.statusBar().showMessage("Ready · saved locally")
        shortcut=G.QShortcut if hasattr(G,"QShortcut") else W.QShortcut
        self.save_shortcut=shortcut(G.QKeySequence.Save,self)
        self.save_shortcut.activated.connect(self.save_all)

    def save_all(self):
        for p in self.pages.values():
            if not p.flush():
                return False
        return True

    def navigate(self,name):
        if self.current and not self.pages[self.current].flush():
            self.nav[self.current].setChecked(True)
            message(self,"Correct the unsaved title or save error before leaving this page.")
            return
        self.current=name
        self.title.setText(name)
        self.subtitle.setText(self.subtitles[name])
        self.nav[name].setChecked(True)
        self.stack.setCurrentWidget(self.views[name])
        self.pages[name].refresh()

    def changed(self,notice="Saved."):
        if self.current:
            self.pages[self.current].refresh()
        self.statusBar().showMessage(notice,4000)

    def reset_views(self):
        for p in self.pages.values():
            p.refresh()

    def closeEvent(self,event):
        if self.save_all():
            event.accept()
        else:
            message(self,"Some edits could not be saved. Correct them before closing StudyOS.")
            event.ignore()


def make_application(argv=None):
    a=W.QApplication.instance() or W.QApplication(argv or [])
    a.setApplicationName("StudyOS")
    a.setWindowIcon(G.QIcon(str(ICON)))
    a.setApplicationVersion(__version__)
    a.setOrganizationName("PGDevHouse")
    a.setStyle("Fusion")
    a.setStyleSheet(STYLE)
    return a


def run(argv=None):
    parser=argparse.ArgumentParser(description="StudyOS academic workspace")
    parser.add_argument("--data-dir",type=Path,help="Use an alternate local data directory")
    args=parser.parse_args(argv)
    app=make_application(sys.argv[:1])
    path=args.data_dir or Path(C.QStandardPaths.writableLocation(C.QStandardPaths.AppDataLocation))
    try:
        store=Store(path/"studyos.sqlite3")
        window=MainWindow(store)
    except Exception as exc:
        W.QMessageBox.critical(None,"StudyOS could not start",str(exc))
        return 1
    window.show()
    return app.exec_()
