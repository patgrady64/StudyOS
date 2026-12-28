"""Shared assignment editor and Kanban views."""
from __future__ import annotations

from datetime import date, timedelta
import json
from .appearance import local_style, ink, tokens
from .qt import QtCore as C, QtGui as G, QtWidgets as W
from .ui import (Page, label, line, button, plain, combo, fill_combo, course_label,
                 AttachmentsDialog, message, confirm, guarded, error)
from .store import KINDS, STATUS, PRIORITY
from . import academic as A

PALETTE = dict(Teal="#08786e", Blue="#265cb5", Purple="#7152af",
               Orange="#ad5706", Rose="#ad3550", Green="#28803f")
CSS = """
QWidget#lane {background:#e6edf3; border-radius:12px;}
QListWidget#deck {background:transparent; border:0; outline:0;}
QListWidget#deck::item {border:1px solid #dce3eb; border-radius:9px; background:white;}
QListWidget#deck::item:selected {border:2px solid #107d76; background:#eefaf9;}
QListWidget#deck::item:hover {border:1px solid #108b82;}
QLabel#smallCap {font-size:11px; font-weight:bold; color:#55718a;}
QLabel#metric {color:#0c6c68; font-size:24px; font-weight:bold;}
QLabel#caption3 {font-size:13px; color:#506780;}
QLabel#heavy3 {font-size:14px; font-weight:650; color:#152c44;}
QFrame#tile3 {background:white; border:1px solid #d9e3ed; border-radius:10px;}
QDateEdit,QTimeEdit,QDoubleSpinBox,QSpinBox {padding:5px; background:white;
 color:#182e43; border:1px solid #ced9e5; border-radius:6px; min-height:22px;}
QTabWidget::pane {border:0; top:0px;}
QTabBar::tab {background:#e8eff4; padding:8px 13px; border-radius:5px; margin-right:3px;}
QTabBar::tab:selected {background:#136d69; color:white;}
QScrollArea#navigation {background:#12243b; border:0;}
QPushButton#nav {padding:7px 12px; min-height:17px; text-align:left;}
"""
MIME = "application/x-studyos-assignment"


def text_label(s, style="caption3", wrap=False):
    w = label(str(s),style,wrap)
    w.setTextFormat(C.Qt.PlainText)
    return w


def action(parent, title, func, primary=False):
    b = button(title,lambda checked=False: guarded(parent,func),primary)
    b.setAutoDefault(False)
    return b


def row(layout, *widgets):
    h = W.QHBoxLayout()
    h.setSpacing(7)
    for w in widgets:
        if w is None:
            h.addStretch()
        elif isinstance(w,tuple):
            h.addWidget(*w)
        else:
            h.addWidget(w)
    layout.addLayout(h)
    return h


def number(value=0, maximum=100000, suffix="", decimal=False):
    w = W.QDoubleSpinBox() if decimal else W.QSpinBox()
    w.setRange(0,maximum)
    w.setValue(value)
    w.setSuffix(suffix)
    return w


def day_box(day=None):
    w = W.QDateEdit()
    w.setDisplayFormat("ddd, MMM d, yyyy")
    w.setCalendarPopup(True)
    from .ui import configure_calendar
    configure_calendar(w.calendarWidget())
    w.setDate(C.QDate.fromString(day or date.today().isoformat(),"yyyy-MM-dd"))
    return w


def day_iso(w):
    return w.date().toString("yyyy-MM-dd")


def form():
    body = W.QWidget()
    fields = W.QFormLayout(body)
    fields.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
    fields.setRowWrapPolicy(W.QFormLayout.WrapLongRows)
    fields.setSpacing(10)
    return body,fields


def set_key(box,key):
    box.setCurrentIndex(max(0,box.findData(key)))


class Sheet(W.QDialog):
    def __init__(self,parent,title,width=600,height=520):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(width,height)
        self.outer = W.QVBoxLayout(self)
        self.body = W.QWidget()
        self.box = W.QVBoxLayout(self.body)
        self.box.setContentsMargins(4,5,4,5)
        area = W.QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(W.QFrame.NoFrame)
        area.setWidget(self.body)
        self.outer.addWidget(area,1)

    def buttons(self,save,caption="Save",extra=()):
        def finish():
            if save() is not False:
                self.accept()
        row(self.outer,*extra,None,action(self,"Cancel",self.reject),action(self,caption,finish,True))


class CardEditor(Sheet):
    def __init__(self,main,record=None,course=None,project=None,when=None,column=None):
        super().__init__(main,"Edit card" if record else "New assignment",640,620)
        self.main,self.store = main,main.store
        r = record or {}
        self.key = r.get("id")
        self.name = line("Assignment or task title",r.get("title",""))
        self.box.addWidget(self.name)
        tabs = W.QTabWidget()
        self.box.addWidget(tabs)
        page,f = form()
        tabs.addTab(page,"Details")
        self.course,self.project,self.column = W.QComboBox(),W.QComboBox(),W.QComboBox()
        fill_combo(self.course,self.store.list("courses"),"No course",course_label,r.get("course_id",course))
        self.boards = A.projects(self.store)
        self.course.currentIndexChanged.connect(self.reload_projects)
        self.reload_projects()
        if self.key and any(p["anchor_id"]==self.key for p in self.boards):
            self.project.setEnabled(False)
            self.project.setToolTip("This is the main card of a project.")
        set_key(self.project,r.get("project_id",project))
        self.columns = A.lanes(self.store)
        for c in self.columns:
            self.column.addItem(c["name"],c["id"])
        initial = r.get("column_id",column) or next(c["id"] for c in self.columns if c["builtin"] and c["status"]==r.get("status","Not started"))
        set_key(self.column,initial)
        self.kind = combo(KINDS,r.get("kind","Assignment"))
        self.priority = combo(PRIORITY,r.get("priority","Normal"))
        for title,w in [("Course",self.course),("Project",self.project),("Column",self.column),
                        ("Type",self.kind),("Priority",self.priority)]:
            f.addRow(title,w)
        self.has_due = W.QCheckBox("Due")
        self.when = day_box(r.get("due_date",when))
        self.has_due.toggled.connect(self.when.setEnabled)
        self.has_due.setChecked(bool(r.get("due_date",when)))
        self.when.setEnabled(self.has_due.isChecked())
        f.addRow(self.has_due,self.when)
        self.repeat = combo(["Once","Daily","Weekly","Every 2 weeks","Monthly"])
        self.count = number(4,104," total")
        self.count.setMinimum(2)
        self.count.setEnabled(False)
        self.repeat.currentIndexChanged.connect(self.on_repeat)
        if not self.key:
            repeat = W.QHBoxLayout()
            repeat.addWidget(self.repeat)
            repeat.addWidget(self.count)
            f.addRow("Repeat",repeat)
        elif r.get("series_id"):
            f.addRow(text_label("Edits apply only to this occurrence."))
        self.labels = line("Comma-separated labels",r.get("labels",""))
        f.addRow("Labels",self.labels)
        self.detail = plain(r.get("detail",""),"Description and requirements")
        self.detail.setMinimumHeight(70)
        f.addRow("Description",self.detail)
        todo = W.QWidget()
        tabs.addTab(todo,"Checklist")
        box = W.QVBoxLayout(todo)
        self.checks = W.QListWidget()
        self.new_task = line("Add a step")
        row(box,(self.new_task,1),action(self,"Add",self.add_task))
        self.new_task.returnPressed.connect(self.add_task)
        box.addWidget(self.checks)
        for checked,title in json.loads(r.get("checklist","[]")):
            self.add_check(title,checked)
        row(box,action(self,"Move up",lambda:self.shift(-1)),action(self,"Move down",lambda:self.shift(1)),
            None,action(self,"Remove step",lambda:self.checks.takeItem(self.checks.currentRow())))
        box.addWidget(text_label("Check off steps as you work. Double-click the text to edit it."))
        page,f = form()
        tabs.addTab(page,"Notes & links")
        self.notes = plain(r.get("card_notes",""),"Card notes")
        self.links = plain(r.get("links",""),"One https:// address per line")
        f.addRow("Notes",self.notes)
        f.addRow("Links",self.links)
        f.addRow(action(self,"Open link at cursor",self.open_url))
        if self.key:
            f.addRow(action(self,"Manage attachments…",self.files))
            for table,title in [("notes","Course notes"),("sources","Sources")]:
                titles = [s["title"] for s in self.store.list(table,assignment_id=self.key)]
                if titles:
                    f.addRow(title,text_label(" • ".join(titles),"caption3",True))
            f.addRow(text_label("File changes save immediately, even if you cancel this form.","caption3",True))
        else:
            f.addRow(text_label("Save the card first, then open it to attach files.","caption3",True))
        page,f = form()
        tabs.addTab(page,"Rubric")
        self.rubric = plain(r.get("rubric",""),"Paste criteria, points and grade requirements…")
        f.addRow("Assignment rubric",self.rubric)
        page,f = form()
        tabs.addTab(page,"Time")
        self.estimate = number(r.get("estimate",0),100000," min")
        self.manual = number(r.get("manual_minutes",0),100000," min")
        self.total = text_label("","metric")
        timed = r.get("seconds",0)/60
        f.addRow("Planned",self.estimate)
        f.addRow("Manual time",self.manual)
        f.addRow("Focus timer",text_label(f"{timed:.1f} min"))
        f.addRow("Actual",self.total)
        self.manual.valueChanged.connect(lambda v:self.total.setText(f"{v+timed:.1f} min"))
        self.total.setText(f"{self.manual.value()+timed:.1f} min")
        f.addRow(text_label("Choose this assignment on the Focus page to add timed sessions automatically.","caption3",True))
        extras = []
        if r.get("status")=="Completed":
            extras.append(action(self,"Unarchive" if r.get("archived") else "Archive",
                                 lambda:self.archive(not r.get("archived"))))
        self.buttons(self.save,"Save card",extras)
        self.name.setFocus()

    def add_check(self,title,done=False):
        item = W.QListWidgetItem(title)
        item.setFlags(item.flags() | C.Qt.ItemIsEditable | C.Qt.ItemIsUserCheckable)
        item.setCheckState(C.Qt.Checked if done else C.Qt.Unchecked)
        self.checks.addItem(item)

    def shift(self,step):
        i = self.checks.currentRow()
        if i>=0 and 0<=i+step<self.checks.count():
            self.checks.insertItem(i+step,self.checks.takeItem(i))
            self.checks.setCurrentRow(i+step)

    def add_task(self):
        if self.new_task.text().strip():
            self.add_check(self.new_task.text().strip())
            self.new_task.clear()

    def on_repeat(self,i):
        self.count.setEnabled(i>0)
        if i:
            self.has_due.setChecked(True)

    def reload_projects(self,*_):
        choices = [p for p in self.boards if p["course_id"]==self.course.currentData()
                   and (not self.key or p["anchor_id"]!=self.key)]
        fill_combo(self.project,choices,"No project",lambda p:p["name"])

    def open_url(self):
        url = C.QUrl(self.links.textCursor().block().text().strip())
        if url.scheme() not in ("http","https") or not url.host() or not G.QDesktopServices.openUrl(url):
            raise ValueError("Choose a line containing a working http or https link.")

    def files(self):
        AttachmentsDialog(self,self.store,self.key).exec()

    def archive(self,flag):
        if self.save() is False:
            return
        A.execute(self.store,"UPDATE assignments SET archived=? WHERE id=? AND status='Completed'",(int(flag),self.key))
        self.accept()

    def save(self):
        self.add_task()
        items = [self.checks.item(i) for i in range(self.checks.count())]
        values = dict(title=self.name.text(),course_id=self.course.currentData(),
                      project_id=self.project.currentData(),lane_id=self.column.currentData(),
                      due_date=day_iso(self.when) if self.has_due.isChecked() else None,
                      kind=self.kind.currentText(),priority=self.priority.currentText(),
                      detail=self.detail.toPlainText(),rubric=self.rubric.toPlainText(),labels=self.labels.text().strip(),
                      checklist=json.dumps([[w.checkState()==C.Qt.Checked,w.text().strip()] for w in items if w.text().strip()]),
                      card_notes=self.notes.toPlainText(),links=self.links.toPlainText(),
                      estimate=self.estimate.value(),manual_minutes=self.manual.value())
        count = self.count.value() if self.repeat.currentIndex() else 1
        if count>1 and not confirm(self,f"Create {count} separate assignments, including the first one?"):
            return False
        self.keys = A.save_card(self.store,values,self.key,self.repeat.currentText(),count)
        return True


def edit_card(main,key=None,**kw):
    r = None
    if key is not None:
        r = next((a for a in A.cards(main.store) if a["id"]==key),None)
        if r is None:
            raise ValueError("This card no longer exists.")
    dialog = CardEditor(main,r,**kw)
    accepted = dialog.exec()
    main.changed("Saved." if accepted else "Ready")
    return accepted


def course_name(r):
    return r.get("course_code") or r.get("course_name") or "Independent"


def due(r):
    day = r.get("due_date")
    if not day:
        return "No date"
    d = date.fromisoformat(day)
    if r["status"] not in ("Submitted","Completed"):
        if d < date.today():
            return f"Overdue · {d:%b %d}"
        if d == date.today():
            return "Due today"
        if d == date.today()+timedelta(days=1):
            return "Tomorrow"
    return f"{d:%b %d, %Y}"


def tile(r,width):
    w = W.QWidget()
    w.setAttribute(C.Qt.WA_TransparentForMouseEvents)
    layout = W.QVBoxLayout(w)
    layout.setContentsMargins(11,10,11,10)
    layout.setSpacing(4)
    def add(s,style="caption3",color=None):
        x = text_label(str(s).replace("\n"," "),style)
        x.setText(x.fontMetrics().elidedText(x.text(),C.Qt.ElideRight,width-48))
        x.setMinimumWidth(0)
        if color:
            local_style(x,"color:"+color+";font-weight:600;")
        layout.addWidget(x)
    add(course_name(r).upper(),"smallCap",PALETTE.get(r["color"],"#55677e"))
    add(r["title"],"heavy3")
    d = due(r)
    add(d+"  ·  "+r["priority"],color="#a3333a" if d.startswith("Overdue") else None)
    if r["labels"]:
        tags = [v.strip() for v in r["labels"].split(",") if v.strip()]
        if tags:
            add("●  "+"  ·  ".join(tags),"smallCap",tuple(PALETTE.values())[sum(map(ord,tags[0].lower())) % len(PALETTE)])
    tasks = json.loads(r["checklist"])
    bits = []
    if tasks:
        bits.append(f"{sum(bool(t[0]) for t in tasks)}/{len(tasks)} steps")
    if r["files"]:
        bits.append(f"{r['files']} files")
    mins = r["manual_minutes"] + r["seconds"]/60
    if mins or r["estimate"]:
        bits.append(f"{mins:.1f}/{r['estimate']}m" if r["estimate"] else f"{mins:.1f}m")
    if bits:
        add("  ·  ".join(bits),"smallCap")
    return w


class Deck(W.QListWidget):
    def __init__(self,board,lane,records):
        super().__init__()
        self.board,self.lane = board,lane
        self.setObjectName("deck")
        self.setMinimumWidth(210)
        self.setMinimumHeight(260)
        self.setSpacing(4)
        self.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        self.setDragDropMode(W.QAbstractItemView.DragDrop)
        self.setDragEnabled(not board.archive.isChecked())
        self.setAcceptDrops(not board.archive.isChecked())
        self.setDefaultDropAction(C.Qt.MoveAction)
        self.setDropIndicatorShown(True)
        self.setVerticalScrollMode(W.QAbstractItemView.ScrollPerPixel)
        for r in records:
            item = W.QListWidgetItem()
            item.setData(C.Qt.UserRole,r["id"])
            item.setData(C.Qt.AccessibleTextRole,r["title"])
            item.setToolTip(r["title"]+"\n"+r["detail"][:200])
            content = tile(r,215)
            item.setSizeHint(C.QSize(175,content.sizeHint().height()+6))
            self.addItem(item)
            self.setItemWidget(item,content)
        self.itemDoubleClicked.connect(self.open_card)

    def keyPressEvent(self,event):
        if event.key() in (C.Qt.Key_Return,C.Qt.Key_Enter) and self.currentItem():
            self.open_card(self.currentItem())
        else:
            super().keyPressEvent(event)

    def open_card(self,item):
        key = item.data(C.Qt.UserRole)
        guarded(self.board,lambda:edit_card(self.board.main,key))

    def startDrag(self,actions):
        if self.currentItem() is None or self.board.archive.isChecked():
            return
        drag = G.QDrag(self)
        data = C.QMimeData()
        data.setData(MIME,str(self.currentItem().data(C.Qt.UserRole)).encode())
        drag.setMimeData(data)
        drag.setPixmap(self.viewport().grab(self.visualItemRect(self.currentItem())))
        drag.exec(C.Qt.MoveAction)

    def allowed(self,event):
        return isinstance(event.source(),Deck) and event.source().board is self.board and event.mimeData().hasFormat(MIME)

    def dragEnterEvent(self,event):
        if self.allowed(event):
            event.acceptProposedAction()

    def dragMoveEvent(self,event):
        if self.allowed(event):
            event.acceptProposedAction()
            y = event.position().toPoint().y()
            bar = self.verticalScrollBar()
            if y<22 or y>self.viewport().height()-22:
                bar.setValue(bar.value()+(-12 if y<22 else 12))
            edge = self.board.area.viewport()
            x = self.viewport().mapTo(edge,event.position().toPoint()).x()
            scroll = self.board.area.horizontalScrollBar()
            if x<36 or x>edge.width()-36:
                scroll.setValue(scroll.value()+(-15 if x<36 else 15))

    def dropEvent(self,event):
        if not self.allowed(event):
            return
        key = int(bytes(event.mimeData().data(MIME)))
        pt = event.position().toPoint()
        item = self.itemAt(pt)
        if item and pt.y()>self.visualItemRect(item).center().y():
            item = self.item(self.row(item)+1)
        before = item.data(C.Qt.UserRole) if item else None
        if guarded(self.board,lambda:self.apply_drop(key,before)):
            event.acceptProposedAction()
            C.QTimer.singleShot(0,self.board.refresh)

    def apply_drop(self,key,before):
        A.move(self.board.store,key,self.lane["id"],before)
        return True


class StudyBoard(Page):
    def __init__(self,main):
        super().__init__(main)
        self.scope = W.QComboBox()
        self.scope.setMinimumContentsLength(16)
        self.scope.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.scope.currentIndexChanged.connect(self.draw)
        self.project_button = action(self,"Project…",self.project_dialog)
        row(self.layout,(self.scope,1),self.project_button,action(self,"Columns…",self.manage),
            action(self,"+ Card",self.new,True))
        self.search = line("Find a card, label or step")
        self.filter = combo(["All priorities",*PRIORITY])
        self.dates = combo(["All dates","Overdue","Next 7 days","No date"])
        self.archive = W.QCheckBox("Archive")
        row(self.layout,(self.search,1),self.filter,self.dates,self.archive)
        self.note = text_label("","caption3",True)
        self.layout.addWidget(self.note)
        self.area = W.QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(W.QFrame.NoFrame)
        self.area.setMinimumHeight(360)
        self.layout.addWidget(self.area,1)
        for signal in [self.search.textChanged,self.filter.currentIndexChanged,self.dates.currentIndexChanged,
                       self.archive.toggled]:
            signal.connect(self.draw)

    def refresh(self):
        prior = self.scope.currentData()
        self.scope.blockSignals(True)
        self.scope.clear()
        self.scope.addItem("Master board","master")
        for c in self.store.list("courses"):
            self.scope.addItem("Course  /  "+course_label(c),"c"+str(c["id"]))
        self.projects = A.projects(self.store)
        for p in self.projects:
            self.scope.addItem("Project  /  "+p["name"]+"  ·  "+(p["course_name"] or "Independent"),"p"+str(p["id"]))
        set_key(self.scope,prior)
        self.scope.blockSignals(False)
        self.draw()

    def context(self):
        key = self.scope.currentData() or "master"
        project = next((p for p in self.projects if key=="p"+str(p["id"])),None)
        course = project["course_id"] if project else int(key[1:]) if key.startswith("c") else None
        return course,project

    def new(self,column=None):
        course,project = self.context()
        if self.archive.isChecked():
            self.archive.setChecked(False)
        edit_card(self.main,course=course,project=project["id"] if project else None,column=column)

    def draw(self,*_):
        if not hasattr(self,"projects"):
            return
        course,p = self.context()
        self.project_button.setText("Project…" if p else "+ Project")
        s = self.search.text().strip().casefold()
        today = date.today().isoformat()
        end = (date.today()+timedelta(days=6)).isoformat()
        def keep(a):
            if p and a["project_id"]!=p["id"] and p["anchor_id"]!=a["id"]:
                return False
            if course is not None and a["course_id"]!=course:
                return False
            if bool(a["archived"])!=self.archive.isChecked():
                return False
            if self.filter.currentIndex() and self.filter.currentText()!=a["priority"]:
                return False
            if s and s not in " ".join(str(a[k] or "") for k in ("title","priority","course_code","course_name",
                "project","detail","kind","labels","links","card_notes")).casefold()+" "+str(json.loads(a["checklist"])).casefold():
                return False
            mode = self.dates.currentIndex()
            d = a["due_date"]
            if mode==1:
                return d and d<today and a["status"] not in ("Completed","Submitted")
            if mode==2:
                return d and today<=d<=end
            if mode==3:
                return not d
            return True
        rows = [a for a in A.cards(self.store) if keep(a)]
        tip = "Open a card to restore it." if self.archive.isChecked() else "Drag to move. Double-click or press Return to edit."
        prefix = f"Main assignment · {p['anchor']}   /   " if p and p["anchor"] else ""
        self.note.setText(f"{prefix}{len(rows)} cards   ·   {tip}")
        old_scroll = self.area.horizontalScrollBar().value()
        body = W.QWidget()
        cols = W.QHBoxLayout(body)
        cols.setContentsMargins(0,0,0,0)
        cols.setSpacing(10)
        self.decks = []
        for col in A.lanes(self.store):
            if self.archive.isChecked() and col["status"]!="Completed":
                continue
            group = [r for r in rows if r["column_id"]==col["id"]]
            lane = W.QWidget()
            lane.setObjectName("lane")
            lane.setMinimumWidth(228)
            v = W.QVBoxLayout(lane)
            v.setContentsMargins(7,10,7,7)
            title = text_label(col["name"],"heavy3",True)
            title.setToolTip("Assignment status · "+col["status"])
            row(v,(title,1),text_label(str(len(group)),"smallCap"))
            deck = Deck(self,col,group)
            self.decks.append(deck)
            v.addWidget(deck,1)
            if not self.archive.isChecked():
                v.addWidget(action(self,"+ Add card",lambda k=col["id"]:self.new(k)))
            cols.addWidget(lane,1)
        prior_widget = self.area.takeWidget()
        if prior_widget:
            prior_widget.hide()
            prior_widget.deleteLater()
        self.area.setWidget(body)
        self.area.horizontalScrollBar().setValue(old_scroll)

    def project_dialog(self,new=False):
        course,p = self.context()
        if new:
            p = None
        dlg = Sheet(self,"Project board",525,320)
        body,f = form()
        dlg.box.addWidget(body)
        name = line("Project name",p["name"] if p else "")
        crs,anchor = W.QComboBox(),W.QComboBox()
        fill_combo(crs,self.store.list("courses"),"No course",course_label,course)
        crs.setEnabled(not p)
        def choices(*_):
            other = {b["anchor_id"] for b in self.projects if not p or b["id"]!=p["id"]}
            rows = [a for a in self.store.list("assignments") if a["course_id"]==crs.currentData()
                    and a["id"] not in other and a["project_id"] is None and not a["archived"]]
            fill_combo(anchor,rows,"Optional main assignment",lambda a:a["title"],p["anchor_id"] if p else None)
        crs.currentIndexChanged.connect(choices)
        choices()
        for title,w in [("Name",name),("Course",crs),("Main card",anchor)]:
            f.addRow(title,w)
        dlg.box.addWidget(text_label("Add steps as new cards here, or assign existing cards to this project in Details.","caption3",True))
        def save():
            title = name.text().strip()
            if not title:
                raise ValueError("Enter a project name.")
            if p:
                A.execute(self.store,"UPDATE projects SET name=?,anchor_id=? WHERE id=?",(title,anchor.currentData(),p["id"]))
                key = p["id"]
            else:
                key = A.execute(self.store,"INSERT INTO projects(name,course_id,anchor_id) VALUES(?,?,?)",
                                (title,crs.currentData(),anchor.currentData()))
            self.refresh()
            set_key(self.scope,"p"+str(key))
        def remove():
            if confirm(dlg,"Remove this project board and keep all of its assignments?"):
                A.execute(self.store,"DELETE FROM projects WHERE id=?",(p["id"],))
                dlg.accept()
                self.refresh()
        def create():
            dlg.reject()
            self.project_dialog(True)
        dlg.buttons(save,"Save project",[action(dlg,"New project",create),action(dlg,"Remove",remove)] if p else [])
        dlg.exec()

    def manage(self):
        dlg = Sheet(self,"Columns across all boards",520,445)
        dlg.box.addWidget(text_label("Each column maps to an assignment status. Standard columns can be renamed or moved.","caption3",True))
        lst = W.QListWidget()
        dlg.box.addWidget(lst)
        def reload(key=None):
            lst.clear()
            for c in A.lanes(self.store):
                it = W.QListWidgetItem(c["name"]+"   ·   "+c["status"])
                it.setData(C.Qt.UserRole,c)
                lst.addItem(it)
                if c["id"]==key:
                    lst.setCurrentItem(it)
            if lst.currentRow()<0:
                lst.setCurrentRow(0)
        def current():
            return lst.currentItem().data(C.Qt.UserRole)
        def shift(step):
            k = current()["id"]
            A.shift_column(self.store,k,step)
            reload(k)
        def rename(add):
            r = current()
            title,ok = W.QInputDialog.getText(dlg,"Column","Name",W.QLineEdit.Normal,"" if add else r["name"])
            if not ok or not title.strip():
                return
            if add:
                status,ok = W.QInputDialog.getItem(dlg,"Assignment status","Moving here sets",list(STATUS),1,False)
                if not ok:
                    return
                k = A.execute(self.store,"INSERT INTO lanes(name,status,position) SELECT ?,?,max(position)+1 FROM lanes",
                              (title.strip(),status))
            else:
                k = r["id"]
                A.execute(self.store,"UPDATE lanes SET name=? WHERE id=?",(title.strip(),k))
            reload(k)
        def remove():
            c = current()
            if c["builtin"]:
                raise ValueError("Keep one standard column for each status.")
            if confirm(dlg,"Remove this column and return its cards to the matching standard column?"):
                A.execute(self.store,"DELETE FROM lanes WHERE id=?",(c["id"],))
                reload()
        reload()
        row(dlg.box,action(dlg,"Add",lambda:rename(True)),action(dlg,"Rename",lambda:rename(False)),
            action(dlg,"Earlier",lambda:shift(-1)),action(dlg,"Later",lambda:shift(1)),action(dlg,"Remove",remove))
        row(dlg.outer,None,action(dlg,"Done",dlg.accept,True))
        dlg.exec()
        self.refresh()
