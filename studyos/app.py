"""Application shell and entry point."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from . import __version__
from .qt import QtCore as C, QtGui as G, QtWidgets as W
from .store import Store
from .study import Flashcards, Focus
from .exam_ui import ExamPrep
from .insights_ui import Insights
from .board import StudyBoard, CSS
from .planner import Planner
from .grades import Grades
from .theme4 import DIALOG, light
from .research4 import ResearchDesk
from .sync_ui import open_sync
from .studio import WritingStudio
from .courses6 import CourseCenter
from .library6 import Library, find_all
from .board import action
ICON = Path(__file__).parent / "assets" / "studyos.png"
from .ui import (STYLE, Assignments, Calendar, Courses, Dashboard, EditorPage,
                 Research, Settings, button, label, message, wrap_scroll)

class MainWindow(W.QMainWindow):
    subtitles = {
        "Dashboard": "Your academic workspace at a glance.",
        "Courses": "Manage terms, instructor contacts, weekly modules and readings.",
        "Documents": "Browse course materials, assignment attachments and research PDFs.",
        "Assignments": "Track deadlines, requirements and completed work.",
        "StudyBoard": "Move assignments across columns or open a card to plan the work.",
        "Planner": "Plan deadlines and study time together. Select a day for its full agenda.",
        "Calendar": "View assignment deadlines by date.",
        "Grades": "Record scores and test how your next assignment affects your grade.",
        "Research": "Evaluate sources, connect evidence to projects and prepare your bibliography.",
        "Notes": "Capture and organize course and assignment notes.",
        "Writing": "Draft your paper alongside your outline, research and assignment instructions.",
        "Flashcards": "Build decks, import a CSV and rate your recall after revealing each answer.",
        "Exam Prep": "Choose your cards, practice under a timer and plan for your next exam.",
        "Focus": "Track study time by course, assignment and subject.",
        "Insights": "Track your goals, review progress and plan what to study next.",
        "Settings": "Manage local data, backups and exports.",
    }

    def __init__(self,store):
        super().__init__()
        self.store=store
        from .ui import apply_calendar_preference
        apply_calendar_preference(store)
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
        sl.setSpacing(4)
        brand=W.QHBoxLayout()
        mark=label("","brandMark")
        mark.setPixmap(G.QPixmap(str(ICON)).scaled(34,34,C.Qt.KeepAspectRatio,C.Qt.SmoothTransformation))
        mark.setAlignment(C.Qt.AlignCenter)
        mark.setFixedSize(34,34)
        brand.addWidget(mark)
        brand.addWidget(label("StudyOS","brand"),1)
        sl.addLayout(brand)
        sl.addSpacing(14)
        sl.addWidget(label("WORKSPACE","navLabel"))
        self.nav={}
        self.nav_group=W.QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for name in self.subtitles:
            if name=="Calendar":
                continue
            if name=="Flashcards":
                sl.addSpacing(9)
                sl.addWidget(label("STUDY TOOLS","navLabel"))
            if name=="Research":
                sl.addSpacing(12)
                sl.addWidget(label("RESEARCH & WRITING","navLabel"))
            if name=="Settings":
                sl.addStretch()
            b=button("Writing Studio" if name=="Writing" else name,lambda _checked=False,n=name:self.navigate(n))
            b.setObjectName("nav")
            b.setCheckable(True)
            self.nav_group.addButton(b)
            self.nav[name]=b
            sl.addWidget(b)
        self.nav["Calendar"]=self.nav["Planner"]
        sl.addSpacing(9)
        sl.addWidget(label("Local workspace  ·  v"+__version__,"muted"))
        nav_scroll = W.QScrollArea()
        nav_scroll.setObjectName("navigation")
        nav_scroll.setFrameShape(W.QFrame.NoFrame)
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        nav_scroll.setFixedWidth(218)
        sidebar.setMinimumWidth(194)
        sidebar.setMaximumWidth(218)
        sl.setSizeConstraint(W.QLayout.SetMinimumSize)
        nav_scroll.setWidget(sidebar)
        outer.addWidget(nav_scroll)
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
        self.search6 = action(self,"Search",lambda:find_all(self))
        self.search6.setToolTip("Find anything in StudyOS  ·  Ctrl+K / Command-K")
        self.search_key = G.QShortcut(G.QKeySequence("Ctrl+K"),self)
        self.search_key.activated.connect(self.search6.click)
        header.addWidget(self.search6)
        self.sync4 = action(self,"Sync",lambda:open_sync(self),True)
        self.sync4.setToolTip("Pair or sync a nearby StudyOS workspace")
        header.addWidget(self.sync4)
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
            "Courses":CourseCenter(self),
            "Documents":Library(self),
            "Assignments":Assignments(self),
            "StudyBoard":StudyBoard(self),
            "Planner":Planner(self),
            "Calendar":Calendar(self),
            "Grades":Grades(self),
            "Research":ResearchDesk(self),
            "Notes":EditorPage(self,"notes"),
            "Writing":WritingStudio(self),
            "Flashcards":Flashcards(self),
            "Exam Prep":ExamPrep(self),
            "Focus":Focus(self),
            "Insights":Insights(self),
            "Settings":Settings(self),
        }
        settings = self.pages["Settings"]
        settings.layout.insertWidget(0,action(self,"Local Sync · Devices, invitations and conflicts",lambda:open_sync(self)))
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
            self.nav["Planner" if self.current=="Calendar" else self.current].setChecked(True)
            message(self,"Correct the unsaved title or save error before leaving this page.")
            return
        self.current=name
        self.title.setText({"Writing":"Writing Studio","Insights":"Academic Intelligence"}.get(name,name))
        self.subtitle.setText(self.subtitles[name])
        self.nav["Planner" if name=="Calendar" else name].setChecked(True)
        self.stack.setCurrentWidget(self.views[name])
        self.pages[name].refresh()

    def changed(self,notice="Saved."):
        if self.current:
            self.pages[self.current].refresh()
        self.statusBar().showMessage(notice,4000)

    def reset_views(self):
        self.pages["Focus"].reset()
        for p in self.pages.values():
            p.refresh()

    def closeEvent(self,event):
        if self.pages["Focus"].duration:
            from .ui import confirm
            if not confirm(self,"Close without logging the open Focus session? Choose No to finish and log it first."):
                event.ignore()
                return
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
    light(a)
    a.setStyleSheet(STYLE + CSS + DIALOG)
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
    return app.exec()
