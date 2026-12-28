"""Application shell and entry point."""
from __future__ import annotations

import argparse
import json
import tempfile
from collections.abc import Mapping
from . import appearance
from . import customize as custom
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

class Pages(Mapping):
    """Expose all routes without constructing expensive editors during startup."""
    def __init__(self,main):
        self.main=main
        self.built={}
        self.factories=dict(Dashboard=Dashboard,Courses=CourseCenter,Documents=Library,Assignments=Assignments,
            StudyBoard=StudyBoard,Planner=Planner,Calendar=Calendar,Grades=Grades,Research=ResearchDesk,
            Notes=lambda main:EditorPage(main,"notes"), Writing=WritingStudio, Flashcards=Flashcards,
            Focus=Focus,Insights=Insights,Settings=custom.Preferences)
        self.factories["Exam Prep"]=ExamPrep

    def __iter__(self):
        return iter(self.main.subtitles)

    def __len__(self):
        return len(self.factories)

    def __getitem__(self,name):
        if name not in self.built:
            page=self.factories[name](self.main)
            view=wrap_scroll(page)
            view.setFrameShape(W.QFrame.NoFrame)
            self.main.stack.addWidget(view)
            self.main.views[name]=view
            self.built[name]=page
        return self.built[name]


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
        "Settings": "Personalize StudyOS, manage local data and back up your work.",
    }

    def __init__(self,store,sample=False):
        super().__init__()
        self.store=store
        self.sample=sample
        self.auto=None
        self.prefs=custom.read_prefs(store)
        appearance.apply(W.QApplication.instance(),self.prefs)
        from .ui import apply_calendar_preference
        apply_calendar_preference(store)
        self.setWindowTitle("StudyOS · Temporary sample" if sample else "StudyOS")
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
        self.navigation=nav_scroll
        self.sidebar=sidebar
        self.adjust_display()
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
        if sample:
            self.sync4.setEnabled(False)
            self.sync4.setToolTip("Sync is off in the temporary sample.")
        content.addLayout(header)
        self.subtitle=label("","muted",True)
        content.addWidget(self.subtitle)
        self.alerts=custom.Alerts(self)
        content.addWidget(self.alerts)
        if sample:
            sample_note=label("TEMPORARY SAMPLE    ·    Changes disappear when you close this window.","heavy3",True)
            content.addWidget(sample_note)
        else:
            content.addSpacing(14)
        self.stack=W.QStackedWidget()
        content.addWidget(self.stack,1)
        outer.addWidget(surface,1)
        self.setCentralWidget(root)
        from .updates import show as show_updates
        help_menu = self.menuBar().addMenu("Help")
        help_menu.addAction("Check for updates…", lambda: show_updates(self))
        self.views={}
        self.pages=Pages(self)
        self.commands={}
        self.bind_keys()
        self.current=None
        self.navigate("Dashboard")
        self.statusBar().showMessage("Ready · saved locally")
        shortcut=G.QShortcut if hasattr(G,"QShortcut") else W.QShortcut
        self.save_shortcut=shortcut(G.QKeySequence.Save,self)
        self.save_shortcut.activated.connect(self.save_all)

    def adjust_display(self):
        width=218+int((self.prefs["scale"]-100)*1.15)
        self.sidebar.setMaximumWidth(width)
        self.navigation.setFixedWidth(width)
        self.sidebar.setMinimumWidth(width-24)

    def preferences(self,**changes):
        updated={**self.prefs,**changes}
        self.store.set_setting("preferences9",json.dumps(updated))
        self.prefs=updated
        if set(changes)&{"theme","contrast","scale","accent"}:
            appearance.apply(W.QApplication.instance(),updated)
            self.adjust_display()
            self.today.setVisible(updated["scale"]<=110)
            if "Settings" in self.pages.built:
                self.pages["Settings"].load_look(updated)
            if self.current and self.current not in ("Settings","Writing","Notes","Flashcards"):
                self.pages[self.current].refresh()
        if "keys" in changes:
            self.bind_keys()
        self.statusBar().showMessage("Preferences saved.",3500)

    def bind_keys(self):
        for name,value in self.prefs["keys"].items():
            if name not in self.commands:
                key=G.QShortcut(G.QKeySequence(),self)
                key.activated.connect(lambda n=name: self.command(n))
                self.commands[name]=key
            self.commands[name].setKey(G.QKeySequence(value))
            self.commands[name].setEnabled(bool(value))
            if name in self.nav:
                self.nav[name].setToolTip(name+"   "+custom.shown(value))

    def command(self,name):
        from .ui import guarded
        def act():
            if name=="Toggle theme":
                self.preferences(theme="Light" if self.prefs["theme"]=="Dark" else "Dark")
            elif name=="Show shortcuts":
                self.navigate("Settings")
                if self.current=="Settings":
                    self.pages["Settings"].tabs.setCurrentIndex(2)
            elif name in ("New assignment","New note"):
                page="Assignments" if name=="New assignment" else "Notes"
                self.navigate(page)
                if self.current==page:
                    self.pages[page].new()
            else:
                self.navigate(name)
        guarded(self,act)

    def tour(self):
        custom.tour(self)

    def open_sample(self):
        if self.sample:
            raise ValueError("You are already in the sample workspace.")
        args = ["--sample"] if getattr(sys, "frozen", False) else [str(Path(__file__).resolve().parent.parent/"main.py"), "--sample"]
        result=C.QProcess.startDetached(sys.executable,args)
        if not (result[0] if isinstance(result,tuple) else result):
            raise ValueError("Could not open a separate sample window. Restart StudyOS and try again.")
        self.statusBar().showMessage("Opened a temporary sample window.",4000)

    def save_all(self):
        for p in list(self.pages.built.values()):
            if not p.flush():
                return False
        return True

    def navigate(self,name):
        if self.current and not self.pages[self.current].flush():
            self.nav["Planner" if self.current=="Calendar" else self.current].setChecked(True)
            message(self,"Correct the unsaved title or save error before leaving this page.")
            return
        try:
            page=self.pages[name]
            page.refresh()
        except Exception as exc:
            from .ui import error
            if not self.current:
                raise
            self.nav[self.current].setChecked(True)
            error(self,exc)
            return
        self.current=name
        self.title.setText({"Writing":"Writing Studio","Insights":"Academic Intelligence"}.get(name,name))
        self.subtitle.setText(self.subtitles[name])
        self.nav["Planner" if name=="Calendar" else name].setChecked(True)
        self.stack.setCurrentWidget(self.views[name])
        self.navigation.ensureWidgetVisible(self.nav[name])
        self.views[name].verticalScrollBar().setValue(0)
        self.today.setVisible(self.prefs["scale"]<=110)

    def changed(self,notice="Saved."):
        if self.current:
            self.pages[self.current].refresh()
        self.statusBar().showMessage(notice,4000)

    def reset_views(self):
        if "Focus" in self.pages.built:
            self.pages["Focus"].reset()
        for name in {"Notes","Writing","Settings",self.current}:
            if name in self.pages.built:
                self.pages[name].refresh()

    def restored(self):
        if self.auto:
            self.auto.disable()
        self.prefs=custom.read_prefs(self.store)
        appearance.apply(W.QApplication.instance(),self.prefs)
        self.adjust_display()
        self.bind_keys()
        self.alerts.hide()
        self.alerts.last_check=None
        for name in ("Notes","Writing"):
            if name in self.pages.built:
                p=self.pages[name]
                p.dirty=False
                p.record_id=None
        self.pages["Settings"].load()
        self.reset_views()

    def closeEvent(self,event):
        if self.auto and self.auto.busy():
            self.statusBar().showMessage("Wait for the current sync to finish before closing.",5000)
            event.ignore()
            return
        if "Focus" in self.pages.built and self.pages["Focus"].duration:
            from .ui import confirm
            if not confirm(self,"Close without logging the open Focus session? Choose No to finish and log it first."):
                event.ignore()
                return
        if self.save_all():
            if self.auto and not self.auto.pause():
                self.statusBar().showMessage("Wait for the current sync to finish before closing.",5000)
                event.ignore()
                return
            self.alerts.clock.stop()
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
    if not a.property("studyStyleReady"):
        a.setStyle("Fusion")
        appearance.apply(a,custom.DEFAULTS)
    return a


def run(argv=None):
    parser=argparse.ArgumentParser(description="StudyOS academic workspace")
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--data-dir",type=Path,help="Use an alternate local data directory")
    modes.add_argument("--sample",action="store_true",help="Practice in a temporary sample workspace")
    args=parser.parse_args(argv)
    app=make_application(sys.argv[:1])
    temp=tempfile.TemporaryDirectory(prefix="studyos-sample-") if args.sample else None
    path=Path(temp.name) if temp else args.data_dir or Path(C.QStandardPaths.writableLocation(C.QStandardPaths.AppDataLocation))
    try:
        store=Store(path/"studyos.sqlite3")
        if temp:
            custom.seed_sample(store)
        window=MainWindow(store,sample=args.sample)
    except Exception as exc:
        W.QMessageBox.critical(None,"StudyOS could not start",str(exc)+"\n\nWorkspace folder  "+str(path))
        return 1
    from .ui import error
    from .automatic import AutoSync
    def failed(kind,value,tb):
        if isinstance(value,(KeyboardInterrupt,SystemExit)):
            app.quit()
            return
        sys.__excepthook__(kind,value,tb)
        error(window,value)
    sys.excepthook=failed
    window.show()
    if not temp:
        window.auto=AutoSync(window)
        window.auto.start()
        if not store.get_setting("welcome9") and not store.list("courses") and not store.list("assignments"):
            C.QTimer.singleShot(0,window.tour)
        C.QTimer.singleShot(700,window.alerts.tick)
    try:
        return app.exec()
    finally:
        if window.auto:
            window.auto.stop()
        if temp:
            temp.cleanup()
