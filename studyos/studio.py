"""Writing Studio — local paper library, rich editor and split-screen desk."""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import re
import uuid
from .appearance import local_style, ink, tokens
from .qt import QtCore as C, QtGui as G, QtWidgets as W
from . import academic as A, writing as model, documents as docs
from .ui import (Page, LinkFields, line, plain, combo, guarded, confirm,
                 course_text, fill_combo, course_label)
from .board import action, row, Sheet, text_label, number, form
from .research4 import evidence

CSS = """
QFrame#writingDesk, QFrame#tools5 {background:#ffffff;border:1px solid #d4dfe6;border-radius:11px;}
QFrame#writingDesk QLineEdit#paperTitle {background:white;border:0;font-size:21px;font-weight:bold;color:#162f48;padding:6px;}
QTextEdit#manuscript {font-family:"Georgia","Liberation Serif",serif;font-size:16px;color:#152b41;background:#fff;border:0;padding:0;}
QFrame#tools5 QTabWidget::pane {border:0;background:#fff;}
QFrame#tools5 QTabBar::tab {font-size:12px;padding:7px 8px;margin-right:1px;}
QFrame#tools5 QTabBar::tab:!selected {background:#f1f5f8;color:#25415b;}
QPushButton#format5 {padding:5px 6px;border:0;background:white;color:#25415b;font-size:15px;}
QPushButton#format5:checked, QPushButton#format5:hover {background:#d9f0ec;color:#08645a;}
QFrame#writingDesk QComboBox {padding:4px 15px 4px 6px;}
QProgressBar#goal5 {border:0;border-radius:3px;background:#dce8eb;min-height:6px;max-height:6px;}
QProgressBar#goal5::chunk {border-radius:3px;background:#0f8575;}
QLabel#saved5 {color:#0f6b61;font-size:12px;}
QLabel#warn5 {color:#9e3729;font-size:12px;}
QFrame#tools5 QPushButton {padding:6px 8px;}
QSplitter#split5::handle {background:transparent;width:9px;}
QSplitter#split5::handle:hover {background:#bfdbd6;}
QFrame#tools5 QListWidget::item {padding:7px 5px;}
"""


def flexible(box,width=10):
    box.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
    box.setMinimumWidth(width)
    return box


def panel(name,margin):
    frame = W.QFrame()
    frame.setObjectName(name)
    layout = W.QVBoxLayout(frame)
    layout.setContentsMargins(margin,margin,margin,margin)
    layout.setSpacing(7)
    return frame,layout


def separator():
    w = W.QFrame()
    w.setFixedHeight(1)
    local_style(w,"background:#e3eaf0;border:0")
    return w


class PaperSetup(Sheet):
    def __init__(self,studio,record=None):
        super().__init__(studio,"Paper settings" if record else "New paper",540,475)
        self.studio = studio
        self.original = record
        record = record or {}
        self.name = line("Give your paper a title",record.get("title",""))
        self.box.addWidget(self.name)
        self.kind = combo(list(model.TEMPLATES),record.get("template"))
        self.links = LinkFields(studio.store)
        self.links.load(record.get("course_id"),record.get("assignment_id"))
        self.goal = number(record.get("goal",0),1000000)
        self.goal.setSpecialValueText("No goal")
        self.goal.setSuffix(" words")
        self.style = combo(model.STYLES,record.get("style"))
        body,f = form()
        if not self.original:
            f.addRow("Template",self.kind)
        f.addRow("Course",flexible(self.links.course,170))
        f.addRow("Assignment",flexible(self.links.assignment,170))
        f.addRow("Word goal",self.goal)
        f.addRow("Citation style",self.style)
        self.box.addWidget(body)
        self.hint = text_label("","caption3",True)
        self.box.addWidget(self.hint)
        self.kind.currentTextChanged.connect(self.describe)
        self.describe()
        self.box.addStretch()
        self.buttons(self.apply,"Save settings" if self.original else "Create paper")
        self.name.setFocus()

    def describe(self,*_):
        sections = model.TEMPLATES[self.kind.currentText()]
        self.hint.setText("Your outline, draft and notes will stay in place." if self.original else
            ("Starts with section headings and a guided outline.\n\n"+"  ·  ".join(x for x,_ in sections)
             if sections else "Start with an empty page and your own outline."))

    def apply(self):
        if not self.name.text().strip():
            raise ValueError("Give the paper a title.")
        data = dict(title=self.name.text().strip(),course_id=self.links.course.currentData(),
                    assignment_id=self.links.assignment.currentData(),goal=self.goal.value(),
                    style=self.style.currentText())
        if self.original:
            self.studio.change_setup(data)
        else:
            self.studio.create_paper(self.kind.currentText(),data)


class DraftLibrary(Sheet):
    def __init__(self,studio):
        super().__init__(studio,"Your papers",595,480)
        self.studio = studio
        self.find = line("Search titles, outlines or drafts…")
        self.course = flexible(W.QComboBox(),135)
        fill_combo(self.course,studio.store.list("courses"),"All courses",course_label)
        self.archive = W.QCheckBox("Archived")
        row(self.box,(self.find,2),(self.course,1),self.archive)
        self.items = W.QListWidget()
        self.box.addWidget(self.items,1)
        self.items.itemDoubleClicked.connect(lambda *_:guarded(self,self.open_selected))
        self.find.textChanged.connect(self.refresh)
        self.course.currentIndexChanged.connect(self.refresh)
        self.archive.toggled.connect(self.refresh)
        self.refresh()
        self.buttons(self.open_selected,"Open paper")

    def refresh(self,*_):
        self.items.clear()
        for r in self.studio.store.list("papers",course_id=self.course.currentData(),search=self.find.text()):
            if bool(r["archived"])==self.archive.isChecked():
                item = W.QListWidgetItem(r["title"]+"\n"+course_text(r)+
                    f"   ·   {model.word_count(r['draft']):,} words   ·   "+r["updated_at"][:10])
                item.setData(C.Qt.UserRole,r["id"])
                self.items.addItem(item)
        self.items.setCurrentRow(0)

    def open_selected(self):
        item = self.items.currentItem()
        if not item:
            return False
        key = item.data(C.Qt.UserRole)
        if self.archive.isChecked():
            self.studio.store.update("papers",key,dict(archived=0))
        self.studio.open_paper(key)
        self.accept()
        return True


class RevisionHistory(Sheet):
    def __init__(self,studio):
        super().__init__(studio,"Revision history",835,590)
        self.studio = studio
        self.key = studio.record_id
        self.box.addWidget(text_label("Restoring saves a new revision. Course and assignment links stay as they are.","caption3",True))
        self.items = W.QListWidget()
        self.items.setMinimumWidth(205)
        self.view = docs.Manuscript()
        self.view.setReadOnly(True)
        self.details = plain()
        self.details.setReadOnly(True)
        tabs = W.QTabWidget()
        tabs.addTab(self.view,"Draft")
        tabs.addTab(self.details,"Details")
        row(self.box,(self.items,2),(tabs,4))
        with studio.store.connection() as db:
            for record in model.history(db,self.key):
                stamp = datetime.fromisoformat(record["stamp"]).astimezone().strftime("%b %d, %Y  ·  %H:%M:%S")
                item = W.QListWidgetItem(record["label"]+"\n"+stamp)
                item.setData(C.Qt.UserRole,record["id"])
                self.items.addItem(item)
        self.items.currentRowChanged.connect(lambda *_: guarded(self,self.preview))
        self.items.setCurrentRow(0)
        self.buttons(self.restore,"Restore revision",[action(self,"Open as new draft",self.copy)])

    def preview(self):
        with self.studio.store.connection() as db:
            self.data = model.version(db,self.key,self.items.currentItem().data(C.Qt.UserRole))
        self.view.load(self.data)
        self.details.setPlainText(model.preview(self.data))

    def copy(self):
        self.studio.make_copy(self.data)
        self.accept()

    def restore(self):
        if not confirm(self,"Restore this revision? You can return to the current version in History."):
            return False
        self.studio.restore(self.data)


class DraftPicker(W.QComboBox):
    def setCurrentRow(self,index):
        self.setCurrentIndex(index)


class WritingStudio(Page):
    def __init__(self,main):
        super().__init__(main)
        local_style(self,CSS)
        self.layout.setSpacing(10)
        self.record_id = self.record = None
        self.loading = self.dirty = self.rendering = False
        self.timer = C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(900)
        self.timer.timeout.connect(self.flush)
        self.list = flexible(DraftPicker(),100)
        self.list.currentIndexChanged.connect(self.choose)
        self.history_button = action(self,"History",self.history)
        self.options = action(self,"Options",lambda:None)
        menu = W.QMenu(self.options)
        for title,fn in [("Paper settings…",self.setup),("Duplicate draft",self.make_copy),
                         ("Name this revision…",self.checkpoint),("Archive paper",self.archive)]:
            menu.addAction(title,lambda checked=False,f=fn:guarded(self,f))
        self.options.setMenu(menu)
        self.export_button = action(self,"Export",lambda:None)
        menu = W.QMenu(self.export_button)
        for ext,name in docs.EXPORTS.items():
            menu.addAction(f"{name} ({ext})",lambda checked=False,e=ext:guarded(self,lambda:self.export(e)))
        self.export_button.setMenu(menu)
        row(self.layout,action(self,"Browse",self.library),(self.list,1),self.options,
            self.history_button,self.export_button,action(self,"+ New paper",self.new,True))
        self.empty = W.QWidget()
        empty = W.QVBoxLayout(self.empty)
        empty.addStretch()
        for title,name in [("WRITING STUDIO","smallCap"),("Start your first draft","pageTitle"),
                           ("Choose a template to get a guided outline and section headings.","caption3")]:
            t = text_label(title,name,True)
            t.setAlignment(C.Qt.AlignCenter)
            empty.addWidget(t)
        empty.addSpacing(14)
        row(empty,None,*[action(self,name,lambda k=name:self.new(k),name=="Blank") for name in model.TEMPLATES],None)
        empty.addStretch()
        self.layout.addWidget(self.empty,1)
        self.split = W.QSplitter(C.Qt.Horizontal)
        self.split.setObjectName("split5")
        self.split.setHandleWidth(10)
        self.split.setChildrenCollapsible(False)
        self.layout.addWidget(self.split,1)
        desk,box = panel("writingDesk",13)
        desk.setMinimumWidth(350)
        self.split.addWidget(desk)
        self.title = line("Paper title")
        self.title.setObjectName("paperTitle")
        self.tools_button = action(self,"Hide panel",self.toggle_panel)
        row(box,(self.title,1),self.tools_button)
        self.context = flexible(text_label("","caption3"))
        self.context.setMinimumHeight(19)
        box.addWidget(self.context)
        box.addWidget(separator())
        self.draft = docs.Manuscript()
        self.draft.setMinimumHeight(210)
        self.paragraph = combo(model.KINDS)
        self.paragraph.activated.connect(lambda i:self.draft.paragraph_style(model.KINDS[i]))
        self.formats = {}
        buttons = []
        for flag,name,caption,style in [(1,"B","Bold","font-weight:bold"),(2,"I","Italic","font-style:italic"),
                                        (4,"U","Underline","text-decoration:underline")]:
            fn = lambda f=flag:self.draft.toggle(f)
            b = self.tool(name,caption,fn)
            local_style(b,style)
            b.setCheckable(True)
            self.formats[flag] = b
            sc = G.QShortcut(G.QKeySequence("Ctrl+"+name),self.draft)
            sc.setContext(C.Qt.WidgetShortcut)
            sc.activated.connect(fn)
            buttons.append(b)
        row(box,self.paragraph,*buttons,None,self.tool("↶","Undo",self.draft.undo),self.tool("↷","Redo",self.draft.redo))
        self.draft.cursorPositionChanged.connect(self.format_state)
        self.draft.currentCharFormatChanged.connect(self.format_state)
        box.addWidget(separator())
        box.addWidget(self.draft,1)
        self.progress = W.QProgressBar()
        self.progress.setObjectName("goal5")
        self.progress.setTextVisible(False)
        box.addWidget(self.progress)
        self.words = text_label("","heavy3")
        self.save_status = text_label("","saved5",True)
        row(box,(self.save_status,1),self.words)
        self.tools,toolbox = panel("tools5",8)
        self.split.addWidget(self.tools)
        self.tools.setMinimumWidth(276)
        self.tabs = W.QTabWidget()
        toolbox.addWidget(self.tabs)
        self.build_tools()
        self.split.setStretchFactor(0,1)
        self.split.setStretchFactor(1,0)
        self.split.setSizes([540,310])
        self.fields = {"outline":self.outline,"draft":self.draft,"instructions":self.instructions,"rubric":self.rubric}
        for w in self.fields.values():
            w.textChanged.connect(self.mark_dirty)
        self.title.textChanged.connect(self.mark_dirty)
        self.goal.valueChanged.connect(self.mark_dirty)
        self.style.currentIndexChanged.connect(self.style_changed)
        self.tabs.currentChanged.connect(self.on_tab)
        self.display(False)

    def tool(self,name,caption,fn):
        b = action(self,name,fn)
        b.setObjectName("format5")
        b.setFixedSize(31,29)
        b.setToolTip(caption)
        b.setAccessibleName(caption)
        b.setFocusPolicy(C.Qt.NoFocus)
        return b

    def format_state(self,*_):
        cur = self.draft.textCursor()
        self.paragraph.setCurrentText(docs.kind_of(cur.block()))
        flags = docs.flags_of(self.draft.currentCharFormat())
        for flag,b in self.formats.items():
            b.setChecked(bool(flags & flag))

    def tab(self,title):
        pane = W.QWidget()
        v = W.QVBoxLayout(pane)
        v.setContentsMargins(3,10,3,2)
        v.setSpacing(7)
        self.tabs.addTab(pane,title)
        return v

    def build_tools(self):
        v = self.tab("Outline")
        self.goal = number(0,1000000)
        self.goal.setSpecialValueText("No goal")
        row(v,text_label("Word goal","heavy3"),(self.goal,1))
        v.addWidget(text_label("Paper outline","heavy3"))
        self.outline = plain(placeholder="Plan your sections and supporting ideas here…")
        v.addWidget(self.outline,1)
        v.addWidget(text_label("Only your title, draft and references appear in an export.","caption3",True))
        v = self.tab("Research")
        self.search = line("Search sources and cards…")
        self.scope = combo(["All research","Linked assignment","Same course","Research cards","Sources"])
        self.results = W.QListWidget()
        self.results.setMinimumHeight(78)
        self.results.setTextElideMode(C.Qt.ElideRight)
        self.detail = plain()
        self.detail.setReadOnly(True)
        self.detail.setMinimumHeight(75)
        self.page = line("Page, e.g. 24")
        self.insert = action(self,"Insert citation",self.cite,True)
        self.card_button = action(self,"Insert card text",self.insert_card)
        v.addWidget(self.search)
        v.addWidget(self.scope)
        v.addWidget(self.results,2)
        v.addWidget(self.detail,2)
        v.addWidget(self.card_button)
        row(v,(self.page,1),self.insert)
        self.search.textChanged.connect(self.filter_research)
        self.scope.currentIndexChanged.connect(self.filter_research)
        self.results.currentRowChanged.connect(self.show_source)
        v = self.tab("Brief")
        self.assignment = text_label("","heavy3",True)
        v.addWidget(self.assignment)
        self.brief = plain()
        self.brief.setReadOnly(True)
        v.addWidget(self.brief,1)
        v.addWidget(text_label("Additional instructions","heavy3"))
        self.instructions = plain(placeholder="Prompt, length or submission requirements…")
        v.addWidget(self.instructions,1)
        v.addWidget(text_label("Grading rubric","heavy3"))
        self.rubric = plain(placeholder="Paste each criterion and its points, or add your own…")
        v.addWidget(self.rubric,1)
        v.addWidget(action(self,"Change assignment",self.setup))
        v = self.tab("References")
        self.style = combo(model.STYLES)
        row(v,text_label("Style","heavy3"),(self.style,1))
        self.refs = W.QTextBrowser()
        self.refs.setOpenLinks(False)
        v.addWidget(self.refs,1)
        v.addWidget(action(self,"Refresh from library",self.refresh_sources))
        v.addWidget(text_label("Check source details and your instructor’s style guide before submitting.","caption3",True))

    def toggle_panel(self):
        hide = not self.tools.isHidden()
        self.tools.setVisible(not hide)
        self.tools_button.setText("Show panel" if hide else "Hide panel")

    def display(self,enabled):
        self.split.setVisible(enabled)
        self.empty.setVisible(not enabled)
        for w in (self.history_button,self.export_button,self.options,self.list):
            w.setEnabled(enabled)

    def refresh(self):
        if self.flush():
            self.open_paper(self.record_id)

    def open_paper(self,key=None):
        self.loading = True
        try:
            rows = A.query(self.store,"SELECT id,title FROM papers WHERE archived=0 ORDER BY updated_at DESC,id DESC")
            self.list.clear()
            for rec in rows:
                self.list.addItem(rec["title"],rec["id"])
            self.list.setCurrentIndex(max(0,self.list.findData(key)))
            self.record_id = self.list.currentData()
            with self.store.connection() as db:
                self.record = model.read(db,self.record_id)
            r = self.record
            self.display(bool(r))
            self.dirty = False
            if not r:
                self.citations = {}
                self.draft.clear()
                return
            self.title.setText(r["title"])
            self.title.setCursorPosition(0)
            self.title.setToolTip(r["title"])
            for k in ("outline","instructions","rubric"):
                self.fields[k].setPlainText(r[k])
            self.goal.setValue(r["goal"])
            self.style.setCurrentText(r["style"])
            self.citations = json.loads(r["citations"])
            self.ref_key = None
            self.draft.load(r)
            self.format_state()
            self.update_context()
            self.get_research()
            self.render_refs()
            self.update_words()
            self.status("Saved locally")
        finally:
            self.loading = False

    def update_context(self):
        r = self.record
        task = self.store.get("assignments",r["assignment_id"]) or {}
        course = self.store.get("courses",r["course_id"]) or {}
        context = [r["template"] if r["template"]!="Blank" else "Draft",course.get("code") or course.get("name"),
                   task.get("title"),("Due "+task["due_date"]) if task.get("due_date") else None]
        self.context.setText("   ·   ".join(s for s in context if s))
        self.context.setToolTip(self.context.text())
        self.assignment.setText(task.get("title","No linked assignment"))
        checklist = "\n".join(("✓ " if done else "☐ ")+text for done,text in json.loads(task.get("checklist","[]")))
        self.brief.setPlainText("\n\n".join(x for x in [task.get("detail"),("ASSIGNMENT RUBRIC\n"+task["rubric"]) if task.get("rubric") else "",checklist,task.get("card_notes"),task.get("links")] if x)
                                or "Add instructions in Assignments or write them below.")

    def choose(self,*_):
        if self.loading:
            return
        key = self.list.currentData()
        if key!=self.record_id:
            if self.flush():
                self.open_paper(key)
            else:
                self.list.blockSignals(True)
                self.list.setCurrentIndex(self.list.findData(self.record_id))
                self.list.blockSignals(False)

    def new(self,kind="Blank"):
        if self.flush():
            d = PaperSetup(self)
            d.kind.setCurrentText(kind)
            d.exec()

    def create_paper(self,kind,data):
        if self.flush():
            values = dict(model.template(kind),**data)
            with self.store.connection() as db:
                rec = model.save(db,values,label="First draft")
            self.open_paper(rec["id"])
            self.tabs.setCurrentIndex(0)
            self.draft.setFocus()
            if kind!="Blank":
                self.draft.moveCursor(G.QTextCursor.NextBlock)

    def library(self):
        if self.flush():
            DraftLibrary(self).exec()

    def setup(self):
        if self.flush():
            PaperSetup(self,self.record).exec()

    def change_setup(self,data):
        self.title.setText(data["title"])
        self.goal.setValue(data["goal"])
        self.style.setCurrentText(data["style"])
        self.record.update({k:data[k] for k in ("course_id","assignment_id")})
        self.mark_dirty()
        if not self.flush():
            raise ValueError(self.save_status.text())
        self.update_context()
        self.filter_research()

    def expected(self):
        return self.record["uid"],self.record["revision"]

    def make_copy(self,data=None):
        if self.flush():
            values = dict(self.record,**(data or {}))
            with self.store.connection() as db:
                rec = model.duplicate(db,values,values["title"]+" — copy")
            self.open_paper(rec["id"])

    def archive(self):
        if self.flush() and confirm(self,"Archive this paper and its revisions? Open it under Browse → Archived to bring it back."):
            with self.store.connection() as db:
                model.save(db,{"archived":1},self.record_id,self.expected(),"Archived")
            self.open_paper()

    def history(self):
        if self.flush():
            RevisionHistory(self).exec()

    def checkpoint(self):
        if self.flush():
            label,ok = W.QInputDialog.getText(self,"Name this revision","Milestone name")
            if ok and label.strip():
                with self.store.connection() as db:
                    db.execute("BEGIN IMMEDIATE")
                    current = model.read(db,self.record_id)
                    if not current or (current["uid"],current["revision"])!=self.expected():
                        raise ValueError("This paper changed in another window. Reopen it before naming this revision.")
                    model.checkpoint(db,current,label.strip())
                self.status("Revision saved")

    def restore(self,values):
        if self.flush():
            with self.store.connection() as db:
                model.save(db,dict(values,archived=0),self.record_id,self.expected(),"Restored revision")
            self.open_paper(self.record_id)

    def status(self,text,warning=False):
        self.save_status.setText(text)
        self.save_status.setToolTip(text)
        self.save_status.setObjectName("warn5" if warning else "saved5")
        self.save_status.style().unpolish(self.save_status)
        self.save_status.style().polish(self.save_status)

    def update_words(self):
        words = model.word_count(self.draft.toPlainText())
        goal = self.goal.value()
        self.words.setText(f"{words:,}"+(f" / {goal:,}" if goal else "")+" words")
        self.progress.setVisible(bool(goal))
        self.progress.setMaximum(max(1,goal))
        self.progress.setValue(min(words,goal))
        self.words.setToolTip(("Goal reached" if words>=goal else f"{goal-words:,} words left") if goal else "Set a goal in Outline")

    def mark_dirty(self,*_):
        if self.loading or self.rendering or not self.record:
            return
        self.dirty = True
        self.status("Saving…")
        self.update_words()
        self.timer.start()

    def values(self):
        used = self.render_refs()
        blocks = self.draft.data()
        values = dict(rich=model.compact(blocks),draft=model.plain_text(blocks),title=self.title.text().strip(),
                      citations=model.compact({k:self.citations[k] for k in used}),
                      goal=self.goal.value(),style=self.style.currentText(),
                      course_id=self.record["course_id"],assignment_id=self.record["assignment_id"])
        for field in ("outline","instructions","rubric"):
            values[field] = self.fields[field].toPlainText()
        return values

    def flush(self):
        self.timer.stop()
        if not self.dirty:
            return True
        try:
            data = self.values()
            with self.store.connection() as db:
                try:
                    saved = model.save(db,data,self.record_id,self.expected())
                    forked = False
                except model.StalePaper:
                    if not data["title"]:
                        raise ValueError("Enter a title to save.")
                    data.update(template=self.record["template"],archived=0)
                    saved = model.duplicate(db,data,data["title"]+" — concurrent edit")
                    forked = True
            self.record = saved
            self.dirty = False
            if forked:
                self.open_paper(saved["id"])
                self.main.statusBar().showMessage("Another window changed this paper. Both drafts are in Browse.",12000)
            else:
                self.title.setToolTip(saved["title"])
                self.list.setItemText(self.list.findData(self.record_id),saved["title"])
                self.status("Saved  ·  "+datetime.now().strftime("%H:%M"))
                self.update_words()
            return True
        except Exception as exc:
            self.status("Unsaved · "+str(exc),True)
            return False

    def get_research(self):
        rows = A.query(self.store,"""SELECT s.*,i.uid FROM sources s JOIN identities i
             ON i.entity='sources' AND i.local_id=s.id ORDER BY s.title COLLATE NOCASE""")
        self.sources = {r["id"]:r for r in rows}
        self.cards = evidence(self.store)
        self.filter_research()

    def filter_research(self,*_):
        if not self.record:
            return
        self.results.blockSignals(True)
        self.results.clear()
        self.hits = []
        mode = self.scope.currentIndex()
        query = self.search.text().strip().casefold()
        pairs = [(s,None) for s in self.sources.values()]
        pairs += [(self.sources.get(c["source_id"]),c) for c in self.cards]
        for src,card in pairs:
            s,c = src or {},card or {}
            if mode==1 and (not self.record["assignment_id"] or self.record["assignment_id"]!=s.get("assignment_id")):
                continue
            if mode==2 and (not self.record["course_id"] or self.record["course_id"]!=s.get("course_id")):
                continue
            if (mode==3 and not card) or (mode==4 and card):
                continue
            if query and query not in " ".join(str(x) for x in [*s.values(),*c.values()]).casefold():
                continue
            self.hits.append((s,c))
            label = ("Card  ·  "+c["title"] if c else s["title"])
            extra = (c.get("project") or s.get("title")) if c else "  ·  ".join(x for x in (s["author"],s["year"]) if x)
            item = W.QListWidgetItem(label+("\n"+extra if extra else ""))
            item.setToolTip(item.text())
            self.results.addItem(item)
        self.results.setCurrentRow(0)
        self.results.blockSignals(False)
        self.show_source()

    def show_source(self,*_):
        i = self.results.currentRow()
        s,c = self.hits[i] if 0<=i<len(self.hits) else ({},{})
        self.page.setText(c.get("locator",""))
        self.insert.setEnabled(bool(s))
        self.card_button.setVisible(bool(c))
        self.card_button.setEnabled(bool(c.get("body")))
        self.detail.setPlainText("\n\n".join(x for x in (c.get("body"),c.get("annotation"),s.get("title"),
            s.get("author"),s.get("notes"),s.get("rationale"),s.get("url") or s.get("doi")) if x)
            or "No results. Add a source on the Research page or try a different filter.")

    def insert_card(self):
        _,card = self.hits[self.results.currentRow()]
        self.draft.insertPlainText(card["body"])
        self.draft.setFocus()

    def cite(self):
        i = self.results.currentRow()
        if i<0 or not self.hits[i][0]:
            raise ValueError("Select a source or a source-linked research card.")
        src = self.hits[i][0]
        tag = str(uuid.uuid4())
        self.citations[tag] = dict(source=docs.source_copy(src),page=self.page.text().strip())
        cursor = self.draft.textCursor()
        cursor.setPosition(cursor.selectionEnd())
        self.draft.setTextCursor(cursor)
        self.draft.insert_token(tag)
        self.render_refs(joined=True)
        self.draft.setFocus()
        self.mark_dirty()

    def refresh_sources(self):
        self.get_research()
        self.ref_key = None
        sources = {s["uid"]:s for s in self.sources.values()}
        for item in self.citations.values():
            source = sources.get(item["source"]["id"])
            if source:
                item["source"] = docs.source_copy(source)
        self.render_refs()
        self.mark_dirty()

    def style_changed(self,*_):
        if not self.loading and self.record:
            self.mark_dirty()
            guarded(self,self.render_refs)

    def on_tab(self,index):
        if index==3 and self.record and not self.loading:
            guarded(self,self.render_refs)

    def render_refs(self,joined=False):
        tokens = self.draft.tokens()
        used = [t[0] for t in tokens]
        style = self.style.currentText()
        key = (style,tuple(used))
        if key!=self.ref_key:
            self.ref_values = docs.bibliography(used,self.citations,style)
            self.ref_key = key
        rendered,refs = self.ref_values
        self.rendering = True
        try:
            self.draft.update_tokens(tokens,rendered,joined)
            html = "<h3>"+docs.reference_title(style)+"</h3>"
            for r in refs:
                html += "<p>"+r["reference"]+"</p>"
                if r["missing"]:
                    html += '<p style="color:'+ink("#963e13")+'">Check '+", ".join(r["missing"])+"</p>"
            if not refs:
                html += "<p>Use Insert citation in Research to add a source. This page will follow your draft in the export.</p>"
            self.refs.setHtml(html)
        finally:
            self.rendering = False
        return used

    def export(self,ext):
        if not self.flush():
            return
        name = re.sub(r'[\\/:*?"<>|]',"-",self.record["title"]).strip()[:120]
        path,_ = W.QFileDialog.getSaveFileName(self,"Export paper",name+ext,docs.EXPORTS[ext]+" (*"+ext+")")
        if path:
            path = Path(path)
            if path.suffix.lower()!=ext:
                path = Path(str(path)+ext)
                if path.exists() and not confirm(self,"Replace "+str(path)+"?"):
                    return
            docs.export(self.record,path)
            self.main.statusBar().showMessage("Exported "+str(path),9000)
