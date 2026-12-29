"""StudyOS desktop interface."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import re

from .appearance import ink
from .qt import QtCore as C, QtGui as G, QtWidgets as W
from .store import COLORS, KINDS, PRIORITY, SOURCE_TYPES, STATUS, apa_reference

Qt = C.Qt

def apply_calendar_preference(store):
    day = Qt.Monday if store.get_setting("first_day_of_week", "Sunday") == "Monday" else Qt.Sunday
    app = W.QApplication.instance()
    app.setProperty("studyosFirstDay", int(day.value) if hasattr(day, "value") else int(day))
    for widget in app.allWidgets():
        if isinstance(widget, W.QCalendarWidget):
            widget.setFirstDayOfWeek(day)

def configure_calendar(widget):
    value = W.QApplication.instance().property("studyosFirstDay")
    widget.setFirstDayOfWeek(Qt.Monday if value == 1 else Qt.Sunday)

TODAY = date.today
COLOR_MAP = {"Teal": "#0e766c", "Blue": "#3066b5", "Purple": "#7656ae", "Orange": "#b86626", "Rose": "#a64869", "Green": "#36754a"}

STYLE = """
* { font-family: "Inter", "Segoe UI", "Helvetica Neue", "Arial"; font-size: 13px; color:#243349; }
QMainWindow, QWidget#mainSurface, QWidget#pageBody { background:#f4f6f8; }
QWidget#sidebar {background:#15283a; border:0;}
QWidget#sidebar QLabel {color:#b0c4d4;}
QWidget#sidebar QLabel#brand {color:#ffffff;font-size:26px;font-weight:700;}
QWidget#sidebar QLabel#brandMark {background:#2bb6a3;color:#112e35;border-radius:9px;font-weight:700;font-size:17px;padding:6px;}
QLabel#navLabel {color:#89a6ba;font-size:11px;font-weight:700;letter-spacing:1px;}
QPushButton#nav {text-align:left;background:transparent;border:0;color:#c1d0dd;padding:13px 14px;border-radius:7px;font-weight:500;}
QPushButton#nav:hover {background:#243d52;color:white;}
QPushButton#nav:checked {background:#214f55;color:#dbfff7;font-weight:700;}
QLabel#pageTitle {font-size:29px;font-weight:700;color:#172c43;}
QLabel#muted {color:#62758a;}
QLabel#sectionTitle {font-size:17px;font-weight:700;color:#1c354c;}
QLabel#metric {font-size:30px;font-weight:700;color:#153c4b;}
QLabel#metricLabel {color:#52677d;font-size:12px;font-weight:600;}
QFrame#card {background:white;border:1px solid #dfe5eb;border-radius:11px;}
QFrame#card QLabel {background:transparent;}
QPushButton {background:#fff;border:1px solid #d2dae3;border-radius:7px;padding:9px 13px;font-weight:600;}
QPushButton:hover {background:#edf3f6;border-color:#91a6b6;}
QPushButton:pressed {background:#dce8ee;}
QPushButton:disabled {color:#95a4b2;background:#edf0f2;border-color:#e1e6ea;}
QPushButton#primary {background:#127d71;border:1px solid #127d71;color:white;}
QPushButton#primary:hover {background:#0d695e;border-color:#0d695e;}
QPushButton#danger {color:#b23c42;}
QLineEdit,QComboBox,QTextEdit,QPlainTextEdit,QDateEdit {background:white;border:1px solid #d3dde6;border-radius:7px;padding:8px;selection-background-color:#1a897b;selection-color:white;}
QLineEdit:focus,QComboBox:focus,QPlainTextEdit:focus,QTextEdit:focus,QDateEdit:focus {border:1px solid #188b7e;}
QComboBox {min-height:18px;padding-right:20px;}
QComboBox QAbstractItemView {background:white;selection-background-color:#e1f0ef;selection-color:#21443e;}
QTableWidget {background:white;alternate-background-color:#f8fafb;border:1px solid #dfe5eb;border-radius:8px;gridline-color:#e8edf1;selection-background-color:#dcefeb;selection-color:#153d3a;}
QHeaderView::section {background:#e9eef3;color:#495d72;font-weight:700;padding:9px 7px;border:0;border-bottom:1px solid #dce4ea;}
QTableWidget::item {padding:5px;}
QListWidget {background:white;border:1px solid #dfe5eb;border-radius:8px;outline:none;padding:3px;}
QListWidget::item {padding:12px 8px;border-bottom:1px solid #ebeff2;}
QListWidget::item:selected {background:#dcefeb;color:#163f3a;border-radius:5px;}
QTabWidget::pane {border:1px solid #dce4eb;background:white;border-radius:6px;}
QTabBar::tab {background:#e7edf2;padding:10px 18px;border-top-left-radius:6px;border-top-right-radius:6px;margin-right:3px;}
QTabBar::tab:selected {background:#ffffff;color:#0e766c;font-weight:700;}
QScrollArea {border:none;background:transparent;}
QDialog {background:#f4f6f8;}
QCalendarWidget QWidget#qt_calendar_navigationbar {background:#213c52;}
QCalendarWidget QToolButton {color:white;background:#213c52;border:0;padding:6px;}
QCalendarWidget QAbstractItemView {background:white;selection-background-color:#15796c;selection-color:white;}
QStatusBar {background:#e8eef2;color:#51697d;}
"""

def label(text="", name=None, wrap=False):
    x = W.QLabel(str(text))
    if name:
        x.setObjectName(name)
    x.setWordWrap(wrap)
    return x


def button(text, action, primary=False, danger=False):
    b = W.QPushButton(text)
    if primary:
        b.setObjectName("primary")
    elif danger:
        b.setObjectName("danger")
    b.clicked.connect(action)
    return b


def line(placeholder="", value=""):
    x = W.QLineEdit(str(value or ""))
    x.setPlaceholderText(placeholder)
    if placeholder:
        x.setAccessibleName(placeholder)
    return x


def plain(value="", placeholder=""):
    x = W.QPlainTextEdit(str(value or ""))
    x.setPlaceholderText(placeholder)
    if placeholder:
        x.setAccessibleName(placeholder)
    return x


def combo(choices, value=None):
    x = W.QComboBox()
    x.addItems(list(choices))
    if value in choices:
        x.setCurrentText(value)
    return x


def fill_combo(box, records, placeholder, text_fn, selected=None):
    box.blockSignals(True)
    box.clear()
    box.addItem(placeholder, None)
    for r in records:
        box.addItem(text_fn(r), r["id"])
    at = box.findData(selected)
    box.setCurrentIndex(max(0, at))
    box.blockSignals(False)


def course_label(r):
    return (r.get("code") + " · " if r.get("code") else "") + r["name"]


def course_text(r):
    return r.get("course_code") or r.get("course_name") or "Unassigned"


def due_text(r):
    return r.get("due_date") or "No date"


def status_color(r):
    if r.get("status") in ("Completed", "Submitted"):
        return "#277754"
    if r.get("due_date") and r["due_date"] < TODAY().isoformat():
        return "#ad3846"
    if r.get("priority") == "Urgent":
        return "#b65225"
    return "#506579"


def message(parent, text):
    W.QMessageBox.information(parent, "StudyOS", text)


def error_text(exc):
    import sqlite3
    if isinstance(exc,PermissionError):
        return "Access was denied. Choose a writable folder or check file permissions."
    if isinstance(exc,FileNotFoundError):
        return "The file could not be found. Check its location and try again."
    if isinstance(exc,sqlite3.OperationalError) and "locked" in str(exc).lower():
        return "The workspace is busy. Finish the other operation or close another copy of StudyOS, then retry."
    if "disk is full" in str(exc).lower() or getattr(exc,"errno",None)==28:
        return "The disk is full. Free up space, then save again before closing."
    return str(exc)[:600] or "The operation could not finish. Check your entries and try again."


def error(parent, exc):
    box=W.QMessageBox(parent)
    box.setWindowTitle("StudyOS")
    box.setIcon(W.QMessageBox.Warning)
    box.setTextFormat(Qt.PlainText)
    box.setText(error_text(exc))
    box.exec()


def confirm(parent, text):
    return W.QMessageBox.question(parent, "StudyOS", text, W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) == W.QMessageBox.Yes


def guarded(parent, fn):
    try:
        return fn()
    except Exception as exc:
        error(parent, exc)
        return None


def wrap_scroll(widget):
    area = W.QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(widget)
    return area


def card():
    f = W.QFrame()
    f.setObjectName("card")
    l = W.QVBoxLayout(f)
    l.setContentsMargins(17, 15, 17, 15)
    l.setSpacing(9)
    return f, l


def table(headers, stretch_column=0):
    t = W.QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setAccessibleName("Table of "+", ".join(headers))
    t.setSelectionBehavior(W.QAbstractItemView.SelectRows)
    t.setSelectionMode(W.QAbstractItemView.SingleSelection)
    t.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.verticalHeader().setDefaultSectionSize(round(39*(W.QApplication.instance().property("studyScale") or 100)/100))
    h = t.horizontalHeader()
    h.setSectionResizeMode(W.QHeaderView.ResizeToContents)
    h.setSectionResizeMode(stretch_column, W.QHeaderView.Stretch)
    t.setMinimumHeight(160)
    return t


def populate(t, rows, render, color=None, selected=None):
    t.setUpdatesEnabled(False)
    t.setRowCount(len(rows))
    match = -1
    for i, r in enumerate(rows):
        vals = render(r)
        for j, v in enumerate(vals):
            item = W.QTableWidgetItem(str(v or ""))
            item.setData(Qt.UserRole, r["id"])
            if color:
                shade = color(r, j)
                if shade:
                    item.setForeground(G.QColor(ink(shade)))
            t.setItem(i, j, item)
        if r["id"] == selected:
            match = i
    t.setUpdatesEnabled(True)
    if match >= 0:
        t.selectRow(match)
    else:
        t.clearSelection()


def selected_id(t):
    selected = t.selectedItems()
    return selected[0].data(Qt.UserRole) if selected else None


def row_or_warn(parent, t):
    rid = selected_id(t)
    if rid is None:
        message(parent, "Select a row first.")
    return rid


class FormDialog(W.QDialog):
    def __init__(self, parent, title, width=540):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(width, 480)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(21, 19, 21, 19)
        layout.addWidget(label(title, "sectionTitle"))
        content = W.QWidget()
        self.form = W.QFormLayout(content)
        self.form.setFieldGrowthPolicy(W.QFormLayout.ExpandingFieldsGrow)
        self.form.setVerticalSpacing(11)
        self.form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        layout.addWidget(wrap_scroll(content), 1)
        bb = W.QDialogButtonBox(W.QDialogButtonBox.Save | W.QDialogButtonBox.Cancel)
        bb.button(W.QDialogButtonBox.Save).setObjectName("primary")
        bb.accepted.connect(self.validate_and_accept)
        bb.rejected.connect(self.reject)
        layout.addWidget(bb)
        self.required = None

    def validate_and_accept(self):
        if self.required is not None and not self.required.text().strip():
            message(self, "Please enter a name or title.")
            self.required.setFocus()
            return
        self.accept()

    def add(self, name, widget):
        self.form.addRow(name, widget)
        return widget


class CourseDialog(FormDialog):
    def __init__(self, parent, record=None):
        r = record or {}
        super().__init__(parent, "Edit course" if record else "New course")
        self.name = self.add("Course name", line("e.g. Introduction to Networking", r.get("name")))
        self.required = self.name
        self.code = self.add("Course code", line("e.g. NETW 101", r.get("code")))
        self.instructor = self.add("Instructor", line("", r.get("instructor")))
        self.term = self.add("Term", line("e.g. January 2027", r.get("term")))
        self.color = self.add("Color", combo(COLORS, r.get("color")))
        self.detail = self.add("Course details", plain(r.get("detail"), "Syllabus notes, meeting information, links…"))
        self.detail.setMinimumHeight(100)

    def values(self):
        return {k: getattr(self, k).text().strip() for k in ("name", "code", "instructor", "term")} | {
            "color": self.color.currentText(), "detail": self.detail.toPlainText()}


class AssignmentDialog(FormDialog):
    def __init__(self, parent, store, record=None, preset_course=None, preset_date=None):
        r = record or {}
        super().__init__(parent, "Edit assignment" if record else "New assignment")
        self.title = self.add("Assignment title", line("e.g. Week 1: Discussion post", r.get("title")))
        self.required = self.title
        self.course = W.QComboBox()
        fill_combo(self.course, store.list("courses"), "No course", course_label, r.get("course_id", preset_course))
        self.add("Course", self.course)
        self.kind = self.add("Type", combo(KINDS, r.get("kind")))
        self.priority = self.add("Priority", combo(PRIORITY, r.get("priority", "Normal")))
        self.status = self.add("Status", combo(STATUS, r.get("status")))
        self.has_due = W.QCheckBox("Set a due date")
        d = r.get("due_date") or preset_date
        self.has_due.setChecked(bool(d))
        self.due = W.QDateEdit(C.QDate.fromString(d, "yyyy-MM-dd") if d else C.QDate.currentDate())
        self.due.setCalendarPopup(True)
        configure_calendar(self.due.calendarWidget())
        self.due.setDisplayFormat("MMM d, yyyy")
        self.due.setEnabled(self.has_due.isChecked())
        self.has_due.toggled.connect(self.due.setEnabled)
        date_row = W.QWidget()
        dl = W.QHBoxLayout(date_row)
        dl.setContentsMargins(0,0,0,0)
        dl.addWidget(self.has_due)
        dl.addWidget(self.due, 1)
        self.add("Due date", date_row)
        self.detail = self.add("Instructions / notes", plain(r.get("detail"), "Assignment requirements, rubric or links…"))
        self.detail.setMinimumHeight(80)
        self.rubric = self.add("Rubric",plain(r.get("rubric"),"Grading criteria and points…"))
        self.rubric.setMinimumHeight(70)

    def values(self):
        return {"title":self.title.text(), "course_id":self.course.currentData(), "kind":self.kind.currentText(),
                "priority":self.priority.currentText(), "status":self.status.currentText(),
                "due_date":self.due.date().toString("yyyy-MM-dd") if self.has_due.isChecked() else None,
                "detail":self.detail.toPlainText(),"rubric":self.rubric.toPlainText()}


class LinkFields:
    def __init__(self, store):
        self.store = store
        self.course = W.QComboBox()
        self.assignment = W.QComboBox()
        self.course.currentIndexChanged.connect(self.on_course)
        self.assignment.currentIndexChanged.connect(self.on_assignment)

    def load(self, course_id=None, assignment_id=None):
        fill_combo(self.course, self.store.list("courses"), "No course", course_label, course_id)
        self.fill_assignments(assignment_id)

    def fill_assignments(self, current=None):
        fill_combo(self.assignment, self.store.list("assignments", course_id=self.course.currentData()),
                   "No assignment", lambda r: r["title"] + " · " + course_text(r), current)

    def on_course(self, *args):
        self.fill_assignments(self.assignment.currentData())

    def on_assignment(self, *args):
        rid = self.assignment.currentData()
        if rid is not None and self.course.currentData() is None:
            a = self.store.get("assignments", rid)
            if a and a.get("course_id") is not None:
                at = self.course.findData(a["course_id"])
                if at >= 0:
                    self.course.setCurrentIndex(at)


class AttachmentsDialog(W.QDialog):
    def __init__(self, parent, store, assignment_id):
        super().__init__(parent)
        self.store, self.assignment_id = store, assignment_id
        self.setWindowTitle("Assignment attachments")
        self.resize(570, 400)
        l = W.QVBoxLayout(self)
        l.addWidget(label("Attachments", "sectionTitle"))
        l.addWidget(label("Files up to 50 MiB each are copied into StudyOS. Local Sync shares them with paired desktops.", "muted", True))
        self.t = table(["File", "Size", "Added"])
        l.addWidget(self.t, 1)
        row = W.QHBoxLayout()
        row.addWidget(button("Add file", self.add, True))
        row.addWidget(button("Save a copy", self.export))
        row.addWidget(button("Remove", self.delete, danger=True))
        row.addStretch()
        row.addWidget(button("Close", self.accept))
        l.addLayout(row)
        self.refresh()

    def refresh(self):
        populate(self.t, self.store.attachments(self.assignment_id),
                 lambda r: (r["name"], f'{r["size"]/1024:,.1f} KB', r["created_at"]))

    def add(self):
        paths, _ = W.QFileDialog.getOpenFileNames(self, "Add assignment files")
        for p in paths:
            guarded(self, lambda p=p: self.store.attach(self.assignment_id, p))
        self.refresh()

    def export(self):
        rid = row_or_warn(self, self.t)
        if rid is None:
            return
        current = next(r for r in self.store.attachments(self.assignment_id) if r["id"] == rid)
        path, _ = W.QFileDialog.getSaveFileName(self, "Save attachment", current["name"])
        if path:
            guarded(self, lambda: self.store.export_attachment(rid, path))

    def delete(self):
        rid = row_or_warn(self, self.t)
        if rid is not None and confirm(self, "Remove this stored attachment? The original external file is unaffected."):
            guarded(self, lambda: self.store.delete_attachment(rid))
            self.refresh()


class Page(W.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main, self.store = main, main.store
        self.setObjectName("pageBody")
        self.layout = W.QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(13)

    def refresh(self):
        pass

    def flush(self):
        return True


class Dashboard(Page):
    def __init__(self, main):
        super().__init__(main)
        welcome = W.QWidget()
        l = W.QVBoxLayout(welcome)
        l.setContentsMargins(0,0,0,4)
        self.greeting = label("", "sectionTitle")
        l.addWidget(self.greeting)
        self.exam_button = button("Exam Prep",self.exam_prep)
        self.exam_button.setObjectName("primary")
        exam_row = W.QHBoxLayout()
        self.exam_count = label("","muted",True)
        self.exam_count.setTextFormat(Qt.PlainText)
        exam_row.addWidget(self.exam_count,1)
        exam_row.addWidget(button("Insights",lambda:main.navigate("Insights")))
        exam_row.addWidget(self.exam_button)
        l.addLayout(exam_row)
        summary,deadlines,links = W.QWidget(),W.QWidget(),W.QWidget()
        self.panels = (welcome,summary,deadlines,links)
        metrics = W.QHBoxLayout(summary)
        metrics.setContentsMargins(0,0,0,0)
        metrics.setSpacing(13)
        self.metrics = {}
        for name in ("Courses", "Open assignments", "Due in 7 days", "Overdue"):
            c, cl = card()
            cl.addWidget(label(name,"metricLabel"))
            v = label("0", "metric")
            cl.addWidget(v)
            self.metrics[name] = v
            metrics.addWidget(c, 1)
        due_box = W.QVBoxLayout(deadlines)
        due_box.setContentsMargins(0,0,0,0)
        row = W.QHBoxLayout()
        row.addWidget(label("Upcoming & overdue", "sectionTitle"))
        row.addStretch()
        row.addWidget(button("New assignment", lambda: main.pages["Assignments"].new(), True))
        due_box.addLayout(row)
        self.t = table(["Assignment", "Course", "Due", "Priority", "Status"])
        self.t.setMinimumHeight(175)
        self.t.cellDoubleClicked.connect(lambda *_: self.open_assignment())
        due_box.addWidget(self.t, 2)
        self.empty = label("", "muted", True)
        due_box.addWidget(self.empty)
        bottom = W.QHBoxLayout(links)
        bottom.setContentsMargins(0,0,0,0)
        course_card, cl = card()
        cl.addWidget(label("Your courses", "sectionTitle"))
        self.courses_list = label("", "muted", True)
        cl.addWidget(self.courses_list)
        cl.addStretch()
        cl.addWidget(button("Manage courses", lambda: main.navigate("Courses")))
        bottom.addWidget(course_card, 1)
        quick, ql = card()
        ql.addWidget(label("Start working", "sectionTitle"))
        ql.addWidget(button("New course", lambda: main.pages["Courses"].new()))
        ql.addWidget(button("Add research source", lambda: main.pages["Research"].new()))
        ql.addWidget(button("New note", lambda: main.pages["Notes"].new()))
        ql.addStretch()
        bottom.addWidget(quick, 1)
        self.lecture_card, self.lecture_layout = card()
        self.lecture_layout.addWidget(
            label("Upcoming Live Lectures", "sectionTitle")
        )
        self.lecture_rows = W.QVBoxLayout()
        self.lecture_layout.addLayout(self.lecture_rows)
        self.lecture_signature = None
        self.lecture_labels = []
        self.lecture_timer = C.QTimer(self)
        self.lecture_timer.timeout.connect(
            self.refresh_lecture_countdowns
        )
        self.lecture_timer.start(1000)
        self.order = ()

    def refresh_lecture_countdowns(self):
        if not self.isVisible():
            return

        from . import lectures
        from .lecture_ui import zone_label
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        courses = {
            r["id"]: course_label(r)
            for r in self.store.list("courses")
        }

        with self.store.connection() as db:
            records = [
                dict(r) for r in
                db.execute("SELECT * FROM live_lectures")
            ]

        upcoming = {}
        for r in records:
            try:
                when = lectures.instant(r)
            except (ValueError, KeyError):
                continue
            cid = r["course_id"]
            if cid not in courses or when < now:
                continue
            if cid not in upcoming or when < lectures.instant(upcoming[cid]):
                upcoming[cid] = r

        rows = sorted(upcoming.values(), key=lectures.instant)
        signature = [
            (r["id"], courses[r["course_id"]], r["title"],
             r["day"], r["start"], r["zone"], r["url"])
            for r in rows
        ]

        if signature != self.lecture_signature:
            self.lecture_signature = signature
            while self.lecture_rows.count():
                item = self.lecture_rows.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            self.lecture_labels = []

            for r in rows:
                panel, layout = card()
                name = label(
                    courses[r["course_id"]], "sectionTitle", True
                )
                name.setTextFormat(Qt.PlainText)
                layout.addWidget(name)

                details = datetime.fromisoformat(
                    r["day"] + "T" + r["start"]
                ).strftime("%A, %B %d - %I:%M %p")

                info = label(
                    r["title"] + " | " + details +
                    " " + zone_label(r["zone"]), "muted", True
                )
                info.setTextFormat(Qt.PlainText)
                layout.addWidget(info)

                countdown = label("", "metric")
                layout.addWidget(countdown)
                self.lecture_labels.append(countdown)

                if r["url"]:
                    layout.addWidget(button(
                        "Join lecture",
                        lambda checked=False, url=r["url"]:
                            G.QDesktopServices.openUrl(C.QUrl(url))
                            if C.QUrl(url).scheme() in ("http", "https")
                            else None,
                        True
                    ))

                self.lecture_rows.addWidget(panel)

            if not rows:
                self.lecture_rows.addWidget(label(
                    "No upcoming live lectures.", "muted", True
                ))

        for r, widget in zip(rows, self.lecture_labels):
            widget.setText(lectures.countdown(r, now))

    def arrange(self):
        from .customize import SECTIONS
        enabled = tuple(self.main.prefs["sections"])
        if enabled==self.order:
            return
        self.order=enabled
        while self.layout.count():
            self.layout.takeAt(0)
        for p in self.panels:
            p.hide()
        for name in enabled:
            i=SECTIONS.index(name)
            self.layout.addWidget(self.panels[i],(0,0,2,1)[i])
            self.panels[i].show()
        self.layout.insertWidget(
            min(2, self.layout.count()), self.lecture_card
        )
        self.lecture_card.show()
        if not any(s in enabled for s in SECTIONS[2:]):
            self.layout.addStretch()

    def exam_prep(self):
        from .board import set_key
        from .exam import active_exams
        upcoming = active_exams(self.store)
        self.main.navigate("Exam Prep")
        if upcoming and self.main.current == "Exam Prep":
            page = self.main.pages["Exam Prep"]
            set_key(page.course,upcoming[0]["course_id"])
            page.deck.setCurrentIndex(0)
            set_key(page.exam,upcoming[0]["id"])
            page.tabs.setCurrentIndex(0)

    def refresh(self):
        self.arrange()
        today = TODAY()
        from .exam import active_exams, countdown
        exams = active_exams(self.store,today=today)
        self.exam_count.setText(("Next exam   ·   "+exams[0]["title"]+"   ·   "+countdown(exams[0],today))
                                if exams else "Prepare for an exam with your flashcards or set a date.")
        self.greeting.setText(today.strftime("%A, %B %d, %Y").replace(" 0", " "))
        courses, assignments = self.store.list("courses"), self.store.list("assignments")
        pending = [r for r in assignments if r["status"] not in ("Completed", "Submitted")]
        dated = [r for r in pending if r["due_date"]]
        near = [r for r in dated if today.isoformat()<=r["due_date"]<=(today+timedelta(days=6)).isoformat()]
        overdue = [r for r in dated if r["due_date"]<today.isoformat()]
        for name, val in zip(self.metrics, (len(courses), len(pending), len(near), len(overdue))):
            self.metrics[name].setText(str(val))
        due = sorted(dated,key=lambda r:r["due_date"])[:self.main.prefs["limit"]]
        populate(self.t, due, lambda r: (r["title"], course_text(r), due_text(r), r["priority"], r["status"]),
                 lambda r,j: status_color(r) if j in (2,3,4) else None)
        self.empty.setText("No dated assignments yet. Add a course and your first assignment." if not due else "")
        self.empty.setVisible(not due)
        self.courses_list.setText("\n".join(course_label(r) for r in courses[:5]) or "Add your first course to organize assignments, research and notes.")

    def open_assignment(self):
        rid = selected_id(self.t)
        if rid is not None:
            self.main.navigate("Assignments")
            self.main.pages["Assignments"].edit(rid)


class Courses(Page):
    def __init__(self, main):
        super().__init__(main)
        row = W.QHBoxLayout()
        self.search = line("Search courses…")
        self.search.textChanged.connect(self.refresh)
        row.addWidget(self.search, 1)
        row.addWidget(button("New course", self.new, True))
        row.addWidget(button("Edit", self.edit))
        row.addWidget(button("Delete", self.delete, danger=True))
        self.layout.addLayout(row)
        self.t = table(["Course", "Code", "Term", "Instructor", "Open work", "Color"])
        self.t.cellDoubleClicked.connect(lambda *_: self.edit())
        self.layout.addWidget(self.t, 1)
        self.info = label("", "muted", True)
        self.layout.addWidget(self.info)
        self.layout.addWidget(button("View course assignments", self.assignments))
        self.t.itemSelectionChanged.connect(self.selection)

    def refresh(self, *_):
        rows = self.store.list("courses", search=self.search.text())
        assignments = self.store.list("assignments")
        counts = {}
        for a in assignments:
            if a["status"] not in ("Completed", "Submitted"):
                counts[a["course_id"]] = counts.get(a["course_id"], 0) + 1
        populate(self.t, rows, lambda r: (r["name"],r["code"],r["term"],r["instructor"],str(counts.get(r["id"],0)),r["color"]),
                 lambda r,j: COLOR_MAP.get(r["color"]) if j == 5 else None, selected_id(self.t))
        self.info.setText("Select a course to view its details." if rows else "No courses yet. Create one to get started.")
        if selected_id(self.t) is not None:
            self.selection()

    def selection(self):
        r = self.store.get("courses", selected_id(self.t)) if selected_id(self.t) is not None else None
        if r:
            self.info.setText(r["detail"] or "No course details saved.")

    def new(self):
        d = CourseDialog(self)
        if d.exec_() == W.QDialog.Accepted:
            rid = guarded(self, lambda: self.store.create("courses", d.values()))
            if rid:
                self.search.clear()
                self.main.changed("Course added.")

    def edit(self):
        rid = row_or_warn(self, self.t)
        if rid is None:
            return
        d = CourseDialog(self, self.store.get("courses",rid))
        if d.exec_() == W.QDialog.Accepted:
            guarded(self, lambda: self.store.update("courses",rid,d.values()))
            self.main.changed("Course updated.")

    def delete(self):
        rid = row_or_warn(self, self.t)
        if rid is not None and confirm(self, "Delete this course? Its assignments, notes, sources and papers will remain, but will be unassigned."):
            guarded(self, lambda: self.store.delete("courses",rid))
            self.main.changed("Course removed.")

    def assignments(self):
        rid = row_or_warn(self, self.t)
        if rid is not None:
            self.main.navigate("Assignments")
            self.main.pages["Assignments"].filter_course(rid)


class Assignments(Page):
    def __init__(self, main):
        super().__init__(main)
        filters = W.QHBoxLayout()
        self.search = line("Search assignments…")
        self.course_filter = W.QComboBox()
        self.status_filter = combo(("All statuses", *STATUS))
        for w in (self.search, self.course_filter, self.status_filter):
            filters.addWidget(w, 1)
        self.layout.addLayout(filters)
        row = W.QHBoxLayout()
        for text, fn, primary in (("New assignment",self.new,True),("Edit",self.edit,False),("Mark completed",self.complete,False),("Files",self.files,False)):
            row.addWidget(button(text,fn,primary))
        row.addStretch()
        row.addWidget(button("Delete",self.delete,danger=True))
        self.layout.addLayout(row)
        self.t = table(["Assignment","Course","Type","Due","Priority","Status"])
        self.t.cellDoubleClicked.connect(lambda *_: self.edit())
        self.t.itemSelectionChanged.connect(self.selection)
        self.layout.addWidget(self.t, 1)
        f, l = card()
        l.addWidget(label("Assignment details","sectionTitle"))
        self.detail = label("", "muted", True)
        l.addWidget(self.detail)
        self.layout.addWidget(f)
        self.search.textChanged.connect(self.load_rows)
        self.course_filter.currentIndexChanged.connect(self.load_rows)
        self.status_filter.currentIndexChanged.connect(self.load_rows)

    def refresh(self):
        fill_combo(self.course_filter,self.store.list("courses"),"All courses",course_label,self.course_filter.currentData())
        self.load_rows()

    def load_rows(self,*_):
        rows = self.store.list("assignments",course_id=self.course_filter.currentData(),search=self.search.text())
        status = self.status_filter.currentText()
        if status != "All statuses":
            rows = [r for r in rows if r["status"] == status]
        populate(self.t,rows,lambda r:(r["title"],course_text(r),r["kind"],due_text(r),r["priority"],r["status"]),
                 lambda r,j:status_color(r) if j in (3,4,5) else None,selected_id(self.t))
        self.selection()

    def filter_course(self, rid):
        self.search.clear()
        self.status_filter.setCurrentIndex(0)
        self.course_filter.setCurrentIndex(max(0,self.course_filter.findData(rid)))

    def selection(self):
        if not hasattr(self,"detail"):
            return
        rid = selected_id(self.t)
        r = self.store.get("assignments",rid) if rid is not None else None
        self.detail.setText((r["detail"] or "No instructions or notes saved.") if r else "Select an assignment to see its instructions and notes.")

    def new(self, preset_date=None):
        if isinstance(preset_date,bool):
            preset_date=None
        d=AssignmentDialog(self,self.store,preset_course=self.course_filter.currentData(),preset_date=preset_date)
        if d.exec_() == W.QDialog.Accepted:
            rid=guarded(self,lambda:self.store.create("assignments",d.values()))
            if rid:
                self.main.changed("Assignment added.")

    def edit(self, rid=None):
        if isinstance(rid,bool):
            rid=None
        rid=rid if rid is not None else row_or_warn(self,self.t)
        if rid is None:
            return
        rec=self.store.get("assignments",rid)
        if not rec:
            message(self,"Assignment no longer exists.")
            return
        d=AssignmentDialog(self,self.store,rec)
        if d.exec_() == W.QDialog.Accepted:
            guarded(self,lambda:self.store.update("assignments",rid,d.values()))
            self.main.changed("Assignment updated.")

    def complete(self):
        rid=row_or_warn(self,self.t)
        if rid is not None:
            guarded(self,lambda:self.store.update("assignments",rid,{"status":"Completed"}))
            self.main.changed("Assignment marked completed.")

    def delete(self):
        rid=row_or_warn(self,self.t)
        if rid is not None and confirm(self,"Delete this assignment and its stored attachments? Linked notes, papers and sources will remain."):
            guarded(self,lambda:self.store.delete("assignments",rid))
            self.main.changed("Assignment removed.")

    def files(self):
        rid=row_or_warn(self,self.t)
        if rid is not None:
            AttachmentsDialog(self,self.store,rid).exec_()


class Calendar(Page):
    def __init__(self, main):
        super().__init__(main)
        self.calendar = W.QCalendarWidget()
        configure_calendar(self.calendar)
        self.calendar.setGridVisible(True)
        self.calendar.setVerticalHeaderFormat(W.QCalendarWidget.NoVerticalHeader)
        self.calendar.setMinimumHeight(290)
        self.layout.addWidget(self.calendar, 2)
        row=W.QHBoxLayout()
        self.day_title=label("","sectionTitle")
        row.addWidget(self.day_title);row.addStretch()
        row.addWidget(button("New assignment on this day",self.new,True))
        self.layout.addLayout(row)
        self.t=table(["Assignment","Course","Priority","Status"])
        self.t.cellDoubleClicked.connect(lambda *_:self.edit())
        self.layout.addWidget(self.t,1)
        self.layout.addWidget(label("Highlighted dates have assignments. Red dates include overdue work; teal dates contain scheduled work.", "muted", True))
        self.highlighted=[]
        self.calendar.selectionChanged.connect(self.day)
        self.calendar.currentPageChanged.connect(lambda *_:self.mark())

    def refresh(self):
        self.mark()
        self.day()

    def mark(self):
        for d in self.highlighted:
            self.calendar.setDateTextFormat(d,G.QTextCharFormat())
        self.highlighted=[]
        groups={}
        for r in self.store.list("assignments"):
            if r.get("due_date"):
                groups.setdefault(r["due_date"],[]).append(r)
        for iso,rows in groups.items():
            d=C.QDate.fromString(iso,"yyyy-MM-dd")
            if not d.isValid():
                continue
            f=G.QTextCharFormat()
            overdue=iso<TODAY().isoformat() and any(r["status"] not in ("Completed","Submitted") for r in rows)
            f.setBackground(G.QColor("#f6dce0" if overdue else "#cdebe4"))
            f.setForeground(G.QColor("#9d3545" if overdue else "#17675a"))
            f.setFontWeight(G.QFont.Bold)
            self.calendar.setDateTextFormat(d,f)
            self.highlighted.append(d)

    def day(self):
        d=self.calendar.selectedDate()
        self.day_title.setText(d.toString("dddd, MMMM d"))
        rows=self.store.due(d.toString("yyyy-MM-dd"),d.toString("yyyy-MM-dd"),include_done=True)
        populate(self.t,rows,lambda r:(r["title"],course_text(r),r["priority"],r["status"]),
                 lambda r,j:status_color(r) if j in (2,3) else None)

    def new(self):
        self.main.pages["Assignments"].new(self.calendar.selectedDate().toString("yyyy-MM-dd"))

    def edit(self):
        rid=row_or_warn(self,self.t)
        if rid is not None:
            self.main.pages["Assignments"].edit(rid)


class SourceDialog(FormDialog):
    def __init__(self,parent,store,record=None,preset_course=None,preset_assignment=None):
        r=record or {}
        super().__init__(parent,"Edit research source" if record else "New research source",620)
        self.resize(620,650)
        self.title=self.add("Source title",line("Article, book or webpage title",r.get("title")))
        self.required=self.title
        self.links=LinkFields(store)
        self.links.load(r.get("course_id",preset_course),r.get("assignment_id",preset_assignment))
        self.add("Course",self.links.course)
        self.add("Assignment",self.links.assignment)
        self.source_type=self.add("Type",combo(SOURCE_TYPES,r.get("source_type")))
        self.fields={}
        for key,name,placeholder in (
              ("author","Author(s)","e.g. Smith, J., & Doe, A."),
              ("year","Publication year","e.g. 2026 or n.d."),
              ("publisher","Publisher / site",""),
              ("journal","Journal title","For journal articles"),
              ("volume_issue","Volume and issue","e.g. 12(3)"),
              ("pages","Page range","e.g. 14–29"),
              ("url","URL","https://…"),
              ("doi","DOI","10.…"),
              ("tags","Tags","Separate with commas")):
            self.fields[key]=self.add(name,line(placeholder,r.get(key)))
        self.notes=self.add("Research notes",plain(r.get("notes"),"Summarize the evidence, quotations, page numbers and relevance."))
        self.notes.setMinimumHeight(125)

    def values(self):
        return {"title":self.title.text(),"course_id":self.links.course.currentData(),
                "assignment_id":self.links.assignment.currentData(),"source_type":self.source_type.currentText(),
                "notes":self.notes.toPlainText(),**{k:v.text().strip() for k,v in self.fields.items()}}


class Research(Page):
    def __init__(self,main):
        super().__init__(main)
        row=W.QHBoxLayout()
        self.search=line("Search title, author, tags or notes…")
        self.filter=W.QComboBox()
        self.assignment_filter=W.QComboBox()
        row.addWidget(self.search,2);row.addWidget(self.filter,1);row.addWidget(self.assignment_filter,1)
        self.layout.addLayout(row)
        toolbar=W.QHBoxLayout()
        toolbar.addWidget(button("Add source",self.new,True))
        toolbar.addWidget(button("Edit",self.edit))
        toolbar.addWidget(button("Copy reference",self.copy))
        toolbar.addWidget(button("Copy all shown",self.copy_all))
        toolbar.addWidget(button("Open link",self.open_link))
        toolbar.addStretch()
        toolbar.addWidget(button("Delete",self.delete,danger=True))
        self.layout.addLayout(toolbar)
        self.t=table(["Source","Author","Year","Course","Type"])
        self.t.cellDoubleClicked.connect(lambda *_:self.edit())
        self.layout.addWidget(self.t,2)
        f,l=card()
        l.addWidget(label("Reference preview","sectionTitle"))
        self.reference=plain()
        self.reference.setReadOnly(True)
        self.reference.setMaximumHeight(74)
        l.addWidget(self.reference)
        l.addWidget(label("Basic APA-style plain-text draft. Verify capitalization, italics, author ordering and publication details before submitting.", "muted",True))
        l.addWidget(label("Research notes","sectionTitle"))
        self.excerpt=plain()
        self.excerpt.setReadOnly(True)
        self.excerpt.setPlaceholderText("Select a source to review your notes.")
        self.excerpt.setMinimumHeight(65)
        l.addWidget(self.excerpt,1)
        self.layout.addWidget(f,1)
        self.search.textChanged.connect(self.load_rows)
        self.filter.currentIndexChanged.connect(self.course_changed)
        self.assignment_filter.currentIndexChanged.connect(self.load_rows)
        self.t.itemSelectionChanged.connect(self.selection)

    def refresh(self):
        fill_combo(self.filter,self.store.list("courses"),"All courses",course_label,self.filter.currentData())
        self.course_changed()

    def course_changed(self,*_):
        fill_combo(self.assignment_filter,self.store.list("assignments",course_id=self.filter.currentData()),
                   "All assignments",lambda r:r["title"],self.assignment_filter.currentData())
        self.load_rows()

    def visible_sources(self):
        return self.store.list("sources",course_id=self.filter.currentData(),assignment_id=self.assignment_filter.currentData(),search=self.search.text())

    def load_rows(self,*_):
        rows=self.visible_sources()
        populate(self.t,rows,lambda r:(r["title"],r["author"],r["year"],course_text(r),r["source_type"]),selected=selected_id(self.t))
        self.selection()

    def current(self):
        rid=selected_id(self.t)
        return self.store.get("sources",rid) if rid is not None else None

    def selection(self):
        r=self.current()
        self.reference.setPlainText(apa_reference(r) if r else "")
        self.excerpt.setPlainText(r["notes"] if r else "")

    def new(self):
        d=SourceDialog(self,self.store,preset_course=self.filter.currentData(),preset_assignment=self.assignment_filter.currentData())
        if d.exec_()==W.QDialog.Accepted:
            rid=guarded(self,lambda:self.store.create("sources",d.values()))
            if rid:
                self.main.changed("Research source added.")

    def edit(self):
        r=self.current()
        if not r:
            message(self,"Select a source first.");return
        d=SourceDialog(self,self.store,r)
        if d.exec_()==W.QDialog.Accepted:
            guarded(self,lambda:self.store.update("sources",r["id"],d.values()))
            self.main.changed("Research source updated.")

    def copy(self):
        r=self.current()
        if r:
            W.QApplication.clipboard().setText(apa_reference(r))
            self.main.statusBar().showMessage("Reference copied. Verify formatting before submitting.",5000)
        else:
            message(self,"Select a source first.")

    def copy_all(self):
        rows=sorted(self.visible_sources(),key=lambda r:(r["author"] or r["title"]).casefold())
        if not rows:
            message(self,"No sources match the current filters.");return
        W.QApplication.clipboard().setText("\n\n".join(apa_reference(r) for r in rows))
        self.main.statusBar().showMessage(f"Copied {len(rows)} reference drafts.",5000)

    def open_link(self):
        r=self.current()
        if not r:
            message(self,"Select a source first.");return
        u=r.get("url") or r.get("doi") or ""
        if not r.get("url") and u and not u.startswith(("http://","https://")):
            u="https://doi.org/"+u
        url=C.QUrl(u)
        if not url.isValid() or url.scheme() not in ("https","http") or not url.host():
            message(self,"This source does not have a valid HTTP or HTTPS link.")
            return
        G.QDesktopServices.openUrl(url)

    def delete(self):
        r=self.current()
        if r and confirm(self,"Delete this source and its research notes?"):
            guarded(self,lambda:self.store.delete("sources",r["id"]))
            self.main.changed("Research source removed.")
        elif not r:
            message(self,"Select a source first.")


class EditorPage(Page):
    """Shared note / paper editor with debounced local autosave."""
    def __init__(self,main,kind):
        super().__init__(main)
        self.kind=kind
        self.record_id=None
        self.loading=False
        self.dirty=False
        self.timer=C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(650)
        self.timer.timeout.connect(self.flush)
        self.noun="note" if kind=="notes" else "paper"
        bar=W.QHBoxLayout()
        self.search=line("Search "+("notes" if kind=="notes" else "papers")+"…")
        self.course_filter=W.QComboBox()
        bar.addWidget(self.search,2);bar.addWidget(self.course_filter,1)
        bar.addWidget(button("New "+self.noun,self.new,True))
        self.layout.addLayout(bar)
        splitter=W.QSplitter(Qt.Horizontal)
        self.list=W.QListWidget()
        self.list.setMinimumWidth(185)
        splitter.addWidget(self.list)
        editor,el=card()
        head=W.QHBoxLayout()
        self.title=line("Title")
        head.addWidget(self.title,1)
        head.addWidget(button("Export",self.export))
        head.addWidget(button("Delete",self.delete,danger=True))
        el.addLayout(head)
        self.links=LinkFields(self.store)
        links=W.QHBoxLayout()
        links.addWidget(label("Course","muted"))
        links.addWidget(self.links.course,1)
        links.addWidget(label("Assignment","muted"))
        links.addWidget(self.links.assignment,1)
        el.addLayout(links)
        self.fields={}
        if kind=="notes":
            self.tags=line("Tags (comma-separated)")
            el.addWidget(self.tags)
            body=plain(placeholder="Capture lecture notes, key ideas, questions and anything you want to remember…")
            self.fields["body"]=body
            el.addWidget(body,1)
        else:
            tabs=W.QTabWidget()
            self.fields["outline"]=plain(placeholder="Introduction\n\nKey arguments and supporting sources\n\nConclusion")
            self.fields["draft"]=plain(placeholder="Start your draft here…")
            tabs.addTab(self.fields["outline"],"Outline")
            tabs.addTab(self.fields["draft"],"Draft")
            el.addWidget(tabs,1)
        footer=W.QHBoxLayout()
        self.save_status=label("Select or create a "+self.noun+".","muted",True)
        self.words=label("0 words","muted")
        footer.addWidget(self.save_status,1)
        footer.addWidget(self.words)
        footer.addWidget(button("Save now",self.flush))
        el.addLayout(footer)
        splitter.addWidget(editor)
        splitter.setStretchFactor(1,1)
        splitter.setSizes([235,650])
        self.layout.addWidget(splitter,1)
        self.editor=editor
        self.editor.setEnabled(False)
        self.search.textChanged.connect(self.refresh_list)
        self.course_filter.currentIndexChanged.connect(self.refresh_list)
        self.list.currentItemChanged.connect(self.choose)
        self.title.textChanged.connect(self.mark_dirty)
        self.links.course.currentIndexChanged.connect(self.mark_dirty)
        self.links.assignment.currentIndexChanged.connect(self.mark_dirty)
        if kind=="notes":
            self.tags.textChanged.connect(self.mark_dirty)
        for w in self.fields.values():
            w.textChanged.connect(self.mark_dirty)

    def refresh(self):
        if not self.flush():
            return
        fill_combo(self.course_filter,self.store.list("courses"),"All courses",course_label,self.course_filter.currentData())
        self.refresh_list()

    def refresh_list(self,*_):
        if self.loading or not self.flush():
            return
        rows=self.store.list(self.kind,course_id=self.course_filter.currentData(),search=self.search.text())
        current=self.record_id
        self.list.blockSignals(True)
        self.list.clear()
        found=None
        for r in rows:
            item=W.QListWidgetItem(r["title"]+"\n"+course_text(r))
            item.setData(Qt.UserRole,r["id"])
            self.list.addItem(item)
            if r["id"]==current:
                found=item
        if found:
            self.list.setCurrentItem(found)
        self.list.blockSignals(False)
        if found:
            self.load(current)
        else:
            self.load(None)

    def choose(self,current,previous):
        if self.loading:
            return
        rid=current.data(Qt.UserRole) if current else None
        if not self.flush():
            self.list.blockSignals(True)
            self.list.setCurrentItem(previous)
            self.list.blockSignals(False)
            return
        self.load(rid)

    def load(self,rid):
        self.loading=True
        self.timer.stop()
        r=self.store.get(self.kind,rid) if rid is not None else None
        self.record_id=rid if r else None
        self.editor.setEnabled(bool(r))
        self.title.setText(r["title"] if r else "")
        self.links.load(r.get("course_id") if r else None,r.get("assignment_id") if r else None)
        if self.kind=="notes":
            self.tags.setText(r.get("tags","") if r else "")
        for key,w in self.fields.items():
            w.setPlainText(r.get(key,"") if r else "")
        self.dirty=False
        self.loading=False
        self.update_word_count()
        self.save_status.setText("All changes saved locally." if r else "Select or create a "+self.noun+".")

    def update_word_count(self):
        text=" ".join(w.toPlainText() for w in self.fields.values())
        count = len(text.split())
        self.words.setText(f"{count:,} words")

    def mark_dirty(self,*_):
        if self.loading or self.record_id is None:
            return
        self.dirty=True
        self.save_status.setText("Saving…")
        self.update_word_count()
        self.timer.start()

    def flush(self):
        if self.loading or not self.dirty or self.record_id is None:
            return True
        self.timer.stop()
        title=self.title.text().strip()
        if not title:
            self.save_status.setText("Enter a title to save.")
            return False
        data={"title":title,"course_id":self.links.course.currentData(),"assignment_id":self.links.assignment.currentData()}
        data.update({k:w.toPlainText() for k,w in self.fields.items()})
        if self.kind=="notes":
            data["tags"]=self.tags.text()
        try:
            self.store.update(self.kind,self.record_id,data)
        except Exception as exc:
            self.save_status.setText("Save failed: "+str(exc))
            return False
        self.dirty=False
        self.save_status.setText("All changes saved locally.")
        current=self.list.currentItem()
        if current is not None and current.data(Qt.UserRole)==self.record_id:
            course=self.links.course.currentText() if self.links.course.currentData() is not None else "Unassigned"
            current.setText(title+"\n"+course)
        return True

    def new(self):
        if not self.flush():
            message(self,"Finish or correct the current title before creating a new item.");return
        d=FormDialog(self,"New "+self.noun)
        d.resize(500,260)
        title=d.add("Title",line("e.g. Week 1 lecture notes" if self.kind=="notes" else "e.g. Week 1 research paper"))
        d.required=title
        links=LinkFields(self.store)
        links.load(self.course_filter.currentData())
        d.add("Course",links.course)
        d.add("Assignment",links.assignment)
        if d.exec_()==W.QDialog.Accepted:
            rid=guarded(self,lambda:self.store.create(self.kind,{"title":title.text(),"course_id":links.course.currentData(),
                                                                "assignment_id":links.assignment.currentData()}))
            if rid:
                self.main.navigate("Notes" if self.kind=="notes" else "Writing")
                self.search.clear()
                self.course_filter.setCurrentIndex(0)
                self.record_id=rid
                self.refresh_list()
                self.load(rid)
                self.main.statusBar().showMessage("Created. Changes save automatically.",5000)

    def delete(self):
        if self.record_id is None:
            message(self,"Select a "+self.noun+" first.");return
        if confirm(self,"Permanently delete this "+self.noun+"?"):
            self.timer.stop()
            success=guarded(self,lambda:(self.store.delete(self.kind,self.record_id),True)[1])
            if success:
                self.dirty=False;self.record_id=None
                self.refresh_list()
                self.main.statusBar().showMessage("Item deleted.",4000)

    def export(self):
        if self.record_id is None or not self.flush():
            message(self,"Select and save a "+self.noun+" first.");return
        r=self.store.get(self.kind,self.record_id)
        safe=re.sub(r"[^\w .-]","_",r["title"]).strip() or self.noun
        path,_=W.QFileDialog.getSaveFileName(self,"Export "+self.noun,safe+".md","Markdown (*.md);;Text (*.txt)")
        if path:
            content="# "+r["title"]+"\n\n"
            if self.kind=="notes":
                content+=r["body"]
            else:
                content+="## Outline\n\n"+r["outline"]+"\n\n## Draft\n\n"+r["draft"]
            guarded(self,lambda:Path(path).write_text(content,encoding="utf-8"))


class Settings(Page):
    def __init__(self,main):
        super().__init__(main)
        f,l=card()
        l.addWidget(label("Calendar preferences","sectionTitle"))
        l.addWidget(label("First day of the week", "muted"))
        self.week_choice=combo(["Sunday","Monday"], self.store.get_setting("first_day_of_week", "Sunday"))
        self.week_choice.currentTextChanged.connect(self.save_week_choice)
        l.addWidget(self.week_choice)
        self.layout.addWidget(f)
        f,l=card()
        l.addWidget(label("Local data","sectionTitle"))
        l.addWidget(label("Your courses and files are stored locally. No account or internet connection is required.", "muted",True))
        path=line(value=str(self.store.path))
        path.setReadOnly(True)
        l.addWidget(path)
        row=W.QHBoxLayout()
        row.addWidget(button("Copy data path",lambda:W.QApplication.clipboard().setText(str(self.store.path))))
        guide = Path(__file__).resolve().parent.parent/"StudyOS-Guide.html"
        row.addWidget(button("Open user guide",lambda:G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(guide)))))
        row.addStretch()
        l.addLayout(row)
        self.layout.addWidget(f)
        f,l=card()
        l.addWidget(label("Backup and restore","sectionTitle"))
        l.addWidget(label("Back up coursework, all documents, research PDFs, attachments, settings and draft history. Keep the backup in a safe place. Pairing keys stay on this computer.", "muted",True))
        row=W.QHBoxLayout()
        row.addWidget(button("Create backup",self.backup,True))
        row.addWidget(button("Restore backup",self.restore))
        row.addWidget(button("Show backups folder",lambda:G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(self.store.path.parent)))))
        row.addStretch()
        l.addLayout(row)
        self.layout.addWidget(f)
        f,l=card()
        l.addWidget(label("Export academic data","sectionTitle"))
        l.addWidget(label("Export assignments to CSV. Notes and papers can be exported from their editors.", "muted",True))
        row=W.QHBoxLayout();row.addWidget(button("Export assignments CSV",self.export_csv));row.addStretch();l.addLayout(row)
        self.layout.addWidget(f)
        self.layout.addStretch(1)

    def refresh(self):
        self.week_choice.blockSignals(True)
        self.week_choice.setCurrentText(self.store.get_setting("first_day_of_week", "Sunday"))
        self.week_choice.blockSignals(False)
        apply_calendar_preference(self.store)

    def save_week_choice(self, value):
        self.store.set_setting("first_day_of_week", value)
        apply_calendar_preference(self.store)
        self.main.pages["Planner"].draw()

    def backup(self):
        if not self.main.save_all():
            message(self,"Correct unsaved edits first.");return
        path,_=W.QFileDialog.getSaveFileName(self,"Create StudyOS backup",f"StudyOS-backup-{TODAY().isoformat()}.sqlite3","StudyOS database (*.sqlite3)")
        if path:
            if guarded(self,lambda:(self.store.backup(path),True)[1]):
                message(self,"Backup saved successfully.")

    def restore(self):
        if self.main.sample:
            message(self,"Close the sample window and use your main workspace to restore a backup.")
            return
        if self.main.auto and not self.main.auto.pause():
            message(self,"Wait for the current sync to finish before restoring.")
            return
        try:
            self.restore_data()
        finally:
            if self.main.auto:
                self.main.auto.start()

    def restore_data(self):
        if self.main.pages["Focus"].duration:
            message(self,"Please finish or reset the current Focus session before restoring.")
            return
        if not self.main.save_all():
            message(self,"Correct unsaved edits first.");return
        path,_=W.QFileDialog.getOpenFileName(self,"Restore StudyOS backup","","StudyOS database (*.sqlite3);;All files (*)")
        if path and confirm(self,"Replace the current workspace with this backup? A safety copy of the current database will be created first."):
            safety=guarded(self,lambda:self.store.restore(path))
            if safety:
                self.main.restored()
                message(self,"Restored successfully. The prior database was backed up to:\n"+str(safety))

    def export_csv(self):
        path,_=W.QFileDialog.getSaveFileName(self,"Export assignments","StudyOS-assignments.csv","CSV files (*.csv)")
        if path:
            if guarded(self,lambda:(self.store.export_assignments(path),True)[1]):
                message(self,"Assignments exported.")
