"""Daily agenda, seven-day planner and month grid using the same assignments."""
from __future__ import annotations
from datetime import date, timedelta
from .week import first_day, week_start, month_weeks, headers
from .appearance import local_style, ink, tokens
from .qt import QtCore as C, QtGui as G, QtWidgets as W
from .ui import Page, line, plain, combo, course_label, fill_combo, confirm, guarded, message
from .board import (Sheet, action, form, text_label, row, day_box, day_iso, number,
                    edit_card, PALETTE, course_name, due)
from . import academic as A
from .calendar6 import open_calendar


class Planner(Page):
    def __init__(self,main):
        super().__init__(main)
        self.mode = combo(["Day","Week","Month"],"Week")
        self.day = day_box()
        self.course = W.QComboBox()
        self.course.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.course.setMinimumContentsLength(11)
        row(self.layout,self.mode,action(self,"‹",lambda:self.step(-1)),self.day,
            action(self,"›",lambda:self.step(1)),action(self,"Today",self.today),(self.course,1))
        self.range = text_label("","heavy3",True)
        row(self.layout,(self.range,1),action(self,"Calendar files",lambda:open_calendar(self)),action(self,"+ Study time",self.schedule),action(self,"+ Assignment",self.new,True))
        self.grid = W.QTableWidget()
        self.grid.setMinimumHeight(265)
        self.grid.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.grid.setSelectionMode(W.QAbstractItemView.SingleSelection)
        self.grid.verticalHeader().hide()
        self.grid.setWordWrap(False)
        self.grid.setTextElideMode(C.Qt.ElideRight)
        self.grid.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
        self.grid.cellDoubleClicked.connect(self.open_cell)
        self.grid.cellClicked.connect(self.pick)
        self.layout.addWidget(self.grid,3)
        self.info = text_label("","caption3",True)
        self.layout.addWidget(self.info)
        self.list = W.QListWidget()
        self.list.setMinimumHeight(118)
        self.list.itemActivated.connect(lambda it:guarded(self,lambda:self.open_entry(it.data(C.Qt.UserRole))))
        self.layout.addWidget(self.list,2)
        for sig in [self.day.dateChanged,self.course.currentIndexChanged,self.mode.currentIndexChanged]:
            sig.connect(self.draw)

    def today(self):
        self.day.setDate(C.QDate.currentDate())

    def step(self,n):
        d = self.day.date()
        self.day.setDate(d.addMonths(n) if self.mode.currentIndex()==2 else d.addDays(n*(7 if self.mode.currentIndex() else 1)))

    def refresh(self):
        fill_combo(self.course,self.store.list("courses"),"All courses",course_label,self.course.currentData())
        self.draw()

    def new(self):
        edit_card(self.main,course=self.course.currentData(),when=day_iso(self.day))

    def schedule(self,key=None):
        r = next((b for b in self.blocks if b["id"]==key),{})
        dlg = Sheet(self,"Study session",525,480)
        page,f = form()
        dlg.box.addWidget(page)
        course,work = W.QComboBox(),W.QComboBox()
        fill_combo(course,self.store.list("courses"),"No course",course_label,r.get("course_id",self.course.currentData()))
        def refill(*_):
            items = [a for a in self.store.list("assignments") if a["course_id"]==course.currentData()]
            fill_combo(work,items,"Optional assignment",lambda a:a["title"],r.get("assignment_id"))
        course.currentIndexChanged.connect(refill)
        refill()
        title = line("e.g. Review chapter 2",r.get("title",""))
        day = day_box(r.get("day",day_iso(self.day)))
        start = W.QTimeEdit()
        start.setDisplayFormat("h:mm AP")
        start.setTime(C.QTime.fromString(r.get("start","09:00"),"HH:mm"))
        duration = number(r.get("minutes",25),1440," minutes")
        duration.setMinimum(1)
        notes = plain(r.get("notes",""),"Plan for the session")
        for title_text,w in [("Course",course),("Assignment",work),("Activity",title),("Day",day),
                             ("Start",start),("Duration",duration),("Notes",notes)]:
            f.addRow(title_text,w)
        def save():
            name = title.text().strip() or (work.currentText() if work.currentData() else "Study session")
            values = (course.currentData(),work.currentData(),name,day_iso(day),
                      start.time().toString("HH:mm"),duration.value(),notes.toPlainText())
            if r:
                A.execute(self.store,"UPDATE blocks SET course_id=?,assignment_id=?,title=?,day=?,start=?,minutes=?,notes=? WHERE id=?",
                          values+(key,))
            else:
                A.execute(self.store,"INSERT INTO blocks(course_id,assignment_id,title,day,start,minutes,notes) VALUES(?,?,?,?,?,?,?)",values)
            self.day.setDate(day.date())
        def delete():
            if confirm(dlg,"Remove this planned study session?"):
                A.execute(self.store,"DELETE FROM blocks WHERE id=?",(key,))
                dlg.accept()
        dlg.buttons(save,"Save session",[action(dlg,"Delete",delete)] if r else [])
        if dlg.exec():
            self.refresh()

    def open_entry(self,data):
        kind,key = data
        if kind=="block":
            self.schedule(key)
        else:
            edit_card(self.main,key)

    def pick(self,i,j):
        item = self.grid.item(i,j)
        if item and self.mode.currentIndex():
            self.selected = item.data(C.Qt.UserRole)
            self.day.blockSignals(True)
            self.day.setDate(C.QDate.fromString(self.selected,"yyyy-MM-dd"))
            self.day.blockSignals(False)
            self.details()

    def open_cell(self,i,j):
        item = self.grid.item(i,j)
        if item:
            if self.mode.currentIndex():
                self.pick(i,j)
                self.mode.setCurrentIndex(0)
            else:
                guarded(self,lambda:self.open_entry(item.data(C.Qt.UserRole)))

    def draw(self,*_):
        self.selected = day_iso(self.day)
        d = date.fromisoformat(self.selected)
        group = self.course.currentData()
        today = date.today()
        self.entries = {}
        self.deadlines = []
        for a in A.cards(self.store):
            if not a["due_date"] or a["archived"] or (group and group!=a["course_id"]):
                continue
            open_work = a["status"] not in ("Submitted","Completed")
            entry = ("assignment",a["id"],a["status"],a["title"],course_name(a),a["color"])
            self.entries.setdefault(a["due_date"],[]).append(entry)
            if open_work and a["due_date"]<=(today+timedelta(days=6)).isoformat():
                self.deadlines.append((a["due_date"],entry))
        self.blocks = A.query(self.store,"""SELECT b.*,c.name course_name,c.code course_code,c.color
                            FROM blocks b LEFT JOIN courses c ON b.course_id=c.id ORDER BY day,start""")
        for b in self.blocks:
            if group and b["course_id"]!=group:
                continue
            entry = ("block",b["id"],f"{b['start']} · {b['minutes']}m",b["title"],course_name(b),b["color"])
            self.entries.setdefault(b["day"],[]).append(entry)
        self.grid.clear()
        mode = self.mode.currentIndex()
        if not mode:
            self.range.setText(d.strftime("%A, %B %d"))
            values = self.entries.get(self.selected,[])
            self.grid.setColumnCount(3)
            self.grid.setHorizontalHeaderLabels(["Status or time","Assignment or study plan","Course"])
            self.grid.setRowCount(len(values))
            for i,e in enumerate(values):
                self.grid.setRowHeight(i,43)
                for j,txt in enumerate(e[2:5]):
                    cell = W.QTableWidgetItem(txt)
                    cell.setData(C.Qt.UserRole,e[:2])
                    cell.setToolTip(txt)
                    cell.setForeground(G.QColor(ink(PALETTE.get(e[5],"#3b5368"))))
                    self.grid.setItem(i,j,cell)
        else:
            first = first_day(self.store.get_setting("first_day_of_week", "Sunday"))
            start = week_start(d, first)
            weeks = month_weeks(d, first) if mode==2 else [[start+timedelta(days=i) for i in range(7)]]
            self.range.setText(d.strftime("%B %Y") if mode==2 else f"{start:%b %d} – {weeks[0][-1]:%b %d, %Y}")
            self.grid.setColumnCount(7)
            self.grid.setHorizontalHeaderLabels(headers(first))
            self.grid.setRowCount(len(weeks))
            for i,week in enumerate(weeks):
                self.grid.setRowHeight(i,90 if mode==2 else 218)
                for j,day in enumerate(week):
                    vals = self.entries.get(day.isoformat(),[])
                    cell = W.QTableWidgetItem()
                    cell.setData(C.Qt.UserRole,day.isoformat())
                    self.grid.setItem(i,j,cell)
                    box = W.QWidget()
                    box.setAttribute(C.Qt.WA_TransparentForMouseEvents)
                    v = W.QVBoxLayout(box)
                    v.setContentsMargins(4,3,4,3)
                    v.setSpacing(2)
                    n = text_label(day.strftime("%d") + ("  •" if day==today else ""),"heavy3")
                    if day.month!=d.month and mode==2:
                        local_style(n,"color:#8b9bae")
                    if day==today:
                        local_style(n,"color:#047a70; font-weight:bold")
                    v.addWidget(n)
                    cap = 2 if mode==2 else 7
                    for e in vals[:cap]:
                        prefix = e[2][:5]+" " if e[0]=="block" else ""
                        t = text_label(prefix+e[3],"smallCap")
                        local_style(t,"color:"+PALETTE.get(e[5],"#324b65")+";font-size:11px;")
                        t.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
                        v.addWidget(t)
                    if len(vals)>cap:
                        v.addWidget(text_label(f"+{len(vals)-cap} more","smallCap"))
                    v.addStretch()
                    self.grid.setCellWidget(i,j,box)
                    cell.setToolTip("\n".join(f"{e[4]} · {e[3]} · {e[2]}" for e in vals))
                    if day==d:
                        self.grid.setCurrentCell(i,j)
        self.details()

    def details(self):
        self.list.clear()
        chosen = self.entries.get(self.selected,[])
        late = sum(1 for day,_ in self.deadlines if day<date.today().isoformat())
        self.info.setText(f"{self.selected}  ·  {len(chosen)} planned    /    {late} overdue    /    {len(self.deadlines)-late} due in 7 days     ·     Double-click an entry to edit.")
        def append(prefix,e):
            item = W.QListWidgetItem(f"{prefix}   ·   {e[4]}   /   {e[3]}   ·   {e[2]}")
            item.setForeground(G.QColor(ink(PALETTE.get(e[5],"#455d73"))))
            item.setData(C.Qt.UserRole,e[:2])
            self.list.addItem(item)
        for e in chosen:
            append("Selected day",e)
        for day,e in sorted(self.deadlines):
            if day!=self.selected:
                append(("Overdue " if day<date.today().isoformat() else "Due ")+day,e)
        if not self.list.count():
            empty = W.QListWidgetItem("Nothing scheduled. Choose a date to add a session or an assignment.")
            empty.setFlags(C.Qt.NoItemFlags)
            self.list.addItem(empty)
