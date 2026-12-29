"""Term management and the course workspace."""
from __future__ import annotations
from datetime import date,timedelta
from .appearance import local_style, ink, tokens
from .qt import QtCore as C, QtWidgets as W
from . import academic as A, materials as M
from .ui import (Page,combo,confirm,line,plain,fill_combo,course_label,table,populate,selected_id,
                 guarded,card)
from .board import Sheet,action,form,text_label,row,number,day_box,day_iso,set_key,PALETTE
from .store import COLORS
from .lecture_ui import LecturePanel

CSS = """
QListWidget#courseList {background:#ffffff; border-radius:10px; border:1px solid #d4dfe8; padding:4px;}
QListWidget#courseList::item {padding:13px 9px; border-bottom:1px solid #edf1f5;}
QListWidget#courseList::item:selected {background:#dff2ee; color:#095a53; border-radius:7px;}
QLabel#courseHeading {font-size:21px;font-weight:bold;color:#17334c;}
QLabel#termPill {font-weight:bold;color:#12665c;background:#dcf2ec; padding:5px 9px;border-radius:6px;}
QFrame#courseBanner {background:white; border:1px solid #d4dfe8; border-radius:10px;}
QWidget#coursePanel QTabBar::tab {padding:8px 11px;}
QWidget#coursePanel QPushButton {padding:8px 10px;}
"""


def compact(box):
    box.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(9)
    return box


def module_picker(box,store,course,key=None):
    records = A.query(store,"SELECT * FROM modules WHERE course_id IS ? ORDER BY week,title",(course,))
    fill_combo(box,records,"No module",lambda r:f"Week {r['week']} · {r['title']}",key)


def open_note(main,key):
    main.navigate("Notes")
    if main.current!="Notes":
        return
    page = main.pages["Notes"]
    page.search.clear()
    page.course_filter.setCurrentIndex(0)
    page.refresh()
    for i in range(page.list.count()):
        if page.list.item(i).data(C.Qt.UserRole)==key:
            page.list.setCurrentRow(i)
            page.fields["body"].setFocus()
            break


class CourseForm(Sheet):
    def __init__(self,hub,record=None):
        super().__init__(hub,"Edit course" if record else "New course",580,615)
        r = record or {}
        self.hub,self.key = hub,r.get("id")
        body,f = form()
        self.box.addWidget(body)
        self.inputs = {}
        for key,label,hint in [("name","Course name","Introduction to Networking"),("code","Code","NET 101")]:
            self.inputs[key]=line(hint,r.get(key))
            f.addRow(label,self.inputs[key])
        self.term = W.QComboBox()
        fill_combo(self.term,hub.terms,"No term",lambda t:t["name"],r.get("term_id",hub.term.currentData()))
        f.addRow("Academic term",self.term)
        self.color = combo(COLORS,r.get("color"))
        f.addRow("Course color",self.color)
        for key,label,hint in [("instructor","Instructor","Name"),("email","Email","name@school.edu"),
                ("phone","Phone","Number and extension"),("office","Office","Building, room or meeting link"),
                ("hours","Office hours","Tuesdays, 11 am to noon")]:
            self.inputs[key] = line(hint,r.get(key))
            f.addRow(label,self.inputs[key])
        self.detail = plain(r.get("detail",""),"Meeting schedule, requirements and other details…")
        f.addRow("Details",self.detail)
        self.buttons(self.save,"Save course")
        self.inputs["name"].setFocus()

    def save(self):
        data = {key:w.text().strip() for key,w in self.inputs.items()}
        data.update(term_id=self.term.currentData(),term=self.term.currentText() if self.term.currentData() else "",
                    color=self.color.currentText(),detail=self.detail.toPlainText())
        if self.key:
            self.hub.store.update("courses",self.key,data)
        else:
            self.key = self.hub.store.create("courses",data)


class CourseCenter(Page):
    def __init__(self,main):
        super().__init__(main)
        local_style(self,CSS)
        self.term = compact(W.QComboBox())
        self.search = line("Find a course or instructor…")
        row(self.layout,(self.search,2),(self.term,1),action(self,"Terms",self.manage_terms),action(self,"+ New course",self.new,True))
        split = W.QSplitter(C.Qt.Horizontal)
        split.setHandleWidth(10)
        self.list = W.QListWidget()
        self.list.setObjectName("courseList")
        self.list.setMinimumWidth(175)
        split.addWidget(self.list)
        self.panel = W.QWidget()
        self.panel.setObjectName("coursePanel")
        v = W.QVBoxLayout(self.panel)
        v.setContentsMargins(0,0,0,0)
        self.banner = W.QFrame()
        self.banner.setObjectName("courseBanner")
        top = W.QVBoxLayout(self.banner)
        top.setContentsMargins(16,12,16,12)
        self.heading = text_label("","courseHeading",True)
        self.term_title = text_label("","termPill")
        self.counts = text_label("","caption3",True)
        self.edit_btn = action(self,"Edit course",self.edit)
        row(top,(self.heading,1),self.edit_btn)
        row(top,self.term_title,(self.counts,1))
        v.addWidget(self.banner)
        self.tabs = W.QTabWidget()
        v.addWidget(self.tabs,1)
        overview = self.tab("Overview")
        self.office = text_label("","heavy3",True)
        self.office.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
        self.info = plain()
        self.info.setReadOnly(True)
        overview.addWidget(self.office)
        overview.addWidget(self.info,1)
        row(overview,action(self,"Import syllabus",self.syllabus,True),
            action(self,"Documents",self.documents),action(self,"Assignments",self.assignments),None,
            action(self,"Delete",self.remove))
        modules = self.tab("Modules")
        self.modules = table(["Module","Week","Notes"])
        modules.addWidget(self.modules,1)
        self.module_detail = text_label("","caption3",True)
        modules.addWidget(self.module_detail)
        row(modules,action(self,"+ Module",lambda:self.item("modules")),action(self,"Edit",lambda:self.item("modules",True)),
            action(self,"Remove",lambda:self.remove_item("modules")),None,action(self,"Lecture notes",self.lecture,True))
        reading = self.tab("Reading")
        self.readings = table(["Textbook or reading","Pages","Due","Progress"])
        reading.addWidget(self.readings,1)
        self.read_info = text_label("","caption3",True)
        reading.addWidget(self.read_info)
        row(reading,action(self,"+ Reading",lambda:self.item("readings"),True),action(self,"Update progress",lambda:self.item("readings",True)),
            action(self,"Finish",self.finish),None,action(self,"Remove",lambda:self.remove_item("readings")))
        self.live = LecturePanel(self,self.tab("Live Lectures"),overview)
        split.addWidget(self.panel)
        split.setChildrenCollapsible(False)
        split.setSizes([224,660])
        split.setStretchFactor(1,1)
        self.layout.addWidget(split,1)
        self.list.currentRowChanged.connect(self.selection)
        self.search.textChanged.connect(self.fill)
        self.term.currentIndexChanged.connect(self.fill)
        self.modules.itemSelectionChanged.connect(self.show_detail)
        self.readings.itemSelectionChanged.connect(self.show_detail)
        self.modules.cellDoubleClicked.connect(lambda *_:guarded(self,self.lecture))
        self.readings.cellDoubleClicked.connect(lambda *_:guarded(self,lambda:self.item("readings",True)))
        self.course = None

    def tab(self,title):
        tab = W.QWidget()
        self.tabs.addTab(tab,title)
        return W.QVBoxLayout(tab)

    def refresh(self,choose=None):
        self.terms = A.query(self.store,"SELECT * FROM terms ORDER BY begins DESC,name")
        fill_combo(self.term,self.terms,"All terms",lambda r:r["name"],self.term.currentData())
        self.fill(choose=choose)

    def fill(self,*_,choose=None):
        old = choose or (self.course or {}).get("id")
        self.list.blockSignals(True)
        self.list.clear()
        query = self.search.text().casefold().strip()
        self.entries = []
        for r in self.store.list("courses"):
            if self.term.currentData() and r["term_id"]!=self.term.currentData():
                continue
            if query not in " ".join(str(x or "") for x in r.values()).casefold():
                continue
            self.entries.append(r)
            item = W.QListWidgetItem((r["code"] or r["name"])+"\n"+(r["name"] if r["code"] else r["term"] or "No term"))
            item.setToolTip(course_label(r))
            self.list.addItem(item)
        if not self.term.currentData() and not query and A.query(self.store,
                "SELECT 1 FROM modules WHERE course_id IS NULL UNION SELECT 1 FROM readings WHERE course_id IS NULL"):
            self.entries.append(dict(id=None,name="Unassigned",code="",term="",term_id=None,color="Teal"))
            self.list.addItem("Unassigned\nRetained materials")
        self.list.setCurrentRow(next((i for i,r in enumerate(self.entries) if r["id"]==old and old),0))
        self.list.blockSignals(False)
        self.selection()

    def selection(self,*_):
        i = self.list.currentRow()
        self.course = self.entries[i] if i>=0 else None
        self.tabs.setVisible(bool(self.course))
        self.edit_btn.setVisible(bool(self.course and self.course["id"]))
        self.term_title.setVisible(bool(self.course))
        if not self.course:
            self.live.reload()
            local_style(self.banner,"")
            self.heading.setText("No matching courses" if self.search.text() or self.term.currentData() else "Plan your first course")
            self.counts.setText("Choose Terms to set the dates for a semester, then add a course.")
            return
        r = self.course
        key = r["id"]
        self.heading.setText(course_label(r))
        local_style(self.banner,"QFrame#courseBanner {border-left:5px solid "+PALETTE.get(r["color"],"#08786e")+";}")
        self.term_title.setText(r["term"] or "No term")
        self.tabs.setTabEnabled(0,key is not None)
        self.tabs.setTabEnabled(3,key is not None)
        self.live.reload()
        if key is None:
            self.tabs.setCurrentIndex(1)
        term = next((t for t in self.terms if t["id"]==r["term_id"]),{})
        contacts = [r.get("instructor"),r.get("email"),r.get("phone")]
        self.office.setText("   ·   ".join(x for x in contacts if x) or "Edit course to add instructor contacts.")
        body = []
        if term.get("begins"):
            body.append(term["begins"]+"   to   "+term["ends"])
        if r.get("office") or r.get("hours"):
            body.append("OFFICE HOURS\n"+"\n".join(x for x in (r["office"],r["hours"]) if x))
        if r.get("detail"):
            body.append(r["detail"])
        self.info.setPlainText("\n\n".join(body) or "Add meeting information in Edit course or import a syllabus below.")
        self.reload()

    def reload(self,selected=None):
        key = self.course["id"]
        self.mods = A.query(self.store,"""SELECT m.*,(SELECT count(*) FROM notes WHERE module_id=m.id) n
                          FROM modules m WHERE course_id IS ? ORDER BY week,title""",(key,))
        self.books = A.query(self.store,"""SELECT r.*,m.title module FROM readings r LEFT JOIN modules m ON r.module_id=m.id
                       WHERE r.course_id IS ? ORDER BY finished,due_date IS NULL,due_date,title""",(key,))
        for w in (self.modules,self.readings):
            w.blockSignals(True)
        populate(self.modules,self.mods,lambda r:(r["title"],str(r["week"]),"Open" if r["n"] else "Start"),
                 selected=selected or selected_id(self.modules))
        populate(self.readings,self.books,lambda r:(r["title"],f"{r['completed']} / {r['total'] or '—'}",r["due_date"] or "—",
              "Done" if r["finished"] else f"{100*r['completed']//r['total']}%" if r["total"] else "Reading" if r["completed"] else "To read"),
              selected=selected or selected_id(self.readings))
        for w in (self.modules,self.readings):
            if not selected_id(w) and w.rowCount():
                w.selectRow(0)
            w.blockSignals(False)
        done = sum(r["finished"] for r in self.books)
        n = A.query(self.store,"SELECT count(*) n FROM assignments WHERE course_id IS ? AND status NOT IN ('Submitted','Completed')",(key,))[0]["n"]
        self.counts.setText(f"{n} open assignments    ·    {len(self.mods)} modules    ·    {done}/{len(self.books)} readings complete")
        self.show_detail()

    def chosen(self,kind):
        key = selected_id(getattr(self,kind))
        return next((r for r in (self.mods if kind=="modules" else self.books) if r["id"]==key),None)

    def show_detail(self):
        mod = self.chosen("modules") or {}
        book = self.chosen("readings") or {}
        self.module_detail.setText(mod.get("detail","")[:250] or "Select a module and open Lecture notes to write in Notes.")
        self.read_info.setText("   ·   ".join(str(book.get(k)) for k in ("author","section","module") if book.get(k)) or
                               "Track a full textbook, individual chapter or article.")

    def reveal(self,key):
        self.search.clear()
        self.term.setCurrentIndex(0)
        self.refresh(key)
        self.tabs.setCurrentIndex(0 if key else 1)
        if key is None and self.entries and self.entries[-1]["id"] is None:
            self.list.setCurrentRow(len(self.entries)-1)

    def new(self):
        d = CourseForm(self)
        if d.exec():
            self.reveal(d.key)

    def edit(self):
        d = CourseForm(self,self.course)
        if d.exec():
            self.reveal(d.key)

    def remove(self):
        if confirm(self,"Delete this course? Its linked work, documents and modules will remain unassigned."):
            self.store.delete("courses",self.course["id"])
            self.refresh()

    def assignments(self):
        self.main.navigate("Assignments")
        self.main.pages["Assignments"].filter_course(self.course["id"])

    def documents(self):
        self.main.navigate("Documents")
        self.main.pages["Documents"].show_for(self.course["id"])

    def syllabus(self):
        self.documents()
        self.main.pages["Documents"].add(True)

    def manage_terms(self,choose=None):
        dlg = Sheet(self,"Academic terms",530,395)
        pick = W.QComboBox()
        name = line("Spring 2027")
        start,end = day_box(),day_box((date.today()+timedelta(days=112)).isoformat())
        body,f = form()
        dlg.box.addWidget(body)
        f.addRow("Term",pick)
        f.addRow("Name",name)
        f.addRow("Start",start)
        f.addRow("End",end)
        def show(*_):
            r = next((t for t in self.terms if t["id"]==pick.currentData()),{})
            name.setText(r.get("name",""))
            start.setDate(C.QDate.fromString(r.get("begins",""),"yyyy-MM-dd") if r.get("begins") else C.QDate.currentDate())
            end.setDate(C.QDate.fromString(r.get("ends",""),"yyyy-MM-dd") if r.get("ends") else start.date().addDays(112))
        fill_combo(pick,self.terms,"+ New term",lambda t:t["name"],choose)
        pick.currentIndexChanged.connect(show)
        show()
        dlg.box.addWidget(text_label("Select an existing term above to change its dates. Assign a term in New course or Edit course.","caption3",True))
        def save():
            M.save_term(self.store,name.text(),day_iso(start),day_iso(end),pick.currentData())
        def delete():
            if pick.currentData() and confirm(dlg,"Remove this term? Its courses will stay in All terms."):
                with self.store.connection() as db:
                    db.execute("UPDATE courses SET term='',term_id=NULL WHERE term_id=?",(pick.currentData(),))
                    db.execute("DELETE FROM terms WHERE id=?",(pick.currentData(),))
                dlg.accept()
        dlg.buttons(save,"Save term",[action(dlg,"Remove term",delete)])
        if dlg.exec():
            self.refresh()

    def item(self,kind,edit=False):
        module = kind=="modules"
        r = self.chosen(kind) if edit else {}
        if r is None:
            raise ValueError("Select a row to edit.")
        dlg = Sheet(self,"Course module" if module else "Textbook or reading",540,420 if module else 550)
        body,f = form()
        dlg.box.addWidget(body)
        title = line("Routing fundamentals" if module else "Book or article title",r.get("title"))
        course = compact(W.QComboBox())
        fill_combo(course,self.store.list("courses"),"Unassigned",course_label,self.course["id"])
        f.addRow("Course",course)
        f.addRow("Title",title)
        if module:
            week = number(r.get("week",max([x["week"] for x in self.mods]+[0])+1),999)
            week.setMinimum(1)
            notes = plain(r.get("detail",""),"Topics, learning objectives, class links…")
            f.addRow("Week",week)
            f.addRow("Overview",notes)
            dlg.box.addWidget(text_label("Moving a module also moves its linked lecture note, documents and readings.","caption3",True))
        else:
            linked = compact(W.QComboBox())
            module_picker(linked,self.store,course.currentData(),r.get("module_id"))
            course.currentIndexChanged.connect(lambda *_:module_picker(linked,self.store,course.currentData()))
            author = line("Author or editor",r.get("author"))
            section = line("Chapter, pages or URL",r.get("section"))
            done,total = [number(r.get(k,0),1000000) for k in ("completed","total")]
            total.setSpecialValueText("Unknown")
            has_due = W.QCheckBox("Due date")
            due = day_box(r.get("due_date"))
            has_due.toggled.connect(due.setEnabled)
            has_due.setChecked(bool(r.get("due_date")))
            due.setEnabled(has_due.isChecked())
            finished = W.QCheckBox("Finished reading")
            finished.setChecked(bool(r.get("finished")))
            for label,w in [("Module",linked),("Author",author),("Section",section),("Pages read",done),("Total pages",total),(has_due,due)]:
                f.addRow(label,w)
            f.addRow(finished)
        def save():
            values = dict(title=title.text().strip(),course_id=course.currentData())
            if module:
                values.update(week=week.value(),detail=notes.toPlainText())
            else:
                values.update(author=author.text(),section=section.text(),module_id=linked.currentData(),
                     completed=done.value(),total=total.value(),due_date=day_iso(due) if has_due.isChecked() else None,
                     finished=int(finished.isChecked()))
            key = M.save_item(self.store,kind,values,r.get("id"))
            self.reveal(course.currentData())
            self.tabs.setCurrentIndex(1 if module else 2)
            self.reload(key)
        dlg.buttons(save)
        dlg.exec()

    def finish(self):
        r = self.chosen("readings")
        if not r:
            raise ValueError("Select a reading first.")
        M.save_item(self.store,"readings",dict(r,finished=1),r["id"])
        self.reload(r["id"])

    def remove_item(self,kind):
        r = self.chosen(kind)
        if r and confirm(self,"Remove this item? Linked notes and documents will stay in StudyOS."):
            A.execute(self.store,f"DELETE FROM {kind} WHERE id=?",(r["id"],))
            self.refresh()

    def lecture(self):
        r = self.chosen("modules")
        if not r:
            raise ValueError("Create or select a module first.")
        open_note(self.main,M.lecture(self.store,r))
