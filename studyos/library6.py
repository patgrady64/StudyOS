"""Document library, reviewed syllabus imports and workspace-wide search."""
from __future__ import annotations
from pathlib import Path
from .qt import QtWidgets as W, QtCore as C, QtGui as G
from . import academic as A, materials as M
from .ui import Page,combo,line,plain,fill_combo,course_label,confirm,guarded,message
from .board import Sheet,row,action,form,text_label,set_key,number
from .courses6 import compact,module_picker,open_note


def size_name(n):
    return f"{n/1048576:.1f} MiB" if n>=1048576 else f"{max(1,round(n/1024))} KiB" if n else "0 B"


class FileForm(Sheet):
    def __init__(self,hub,name,data,syllabus=False,original=None):
        super().__init__(hub,"Import syllabus" if syllabus else "Document details",685,640 if syllabus else 455)
        self.hub,self.data,self.name = hub,data,name
        self.original = r = original or {}
        self.key = r.get("id")
        self.box.addWidget(text_label(name+"    ·    "+size_name(len(data)),"section4",True))
        self.course = compact(W.QComboBox())
        fill_combo(self.course,hub.store.list("courses"),"No course",course_label,r.get("course_id",hub.course.currentData()))
        self.module = compact(W.QComboBox())
        self.category = combo(M.CATEGORIES,"Syllabus" if syllabus else r.get("category"))
        self.tags = line("Separate tags with commas",r.get("tags"))
        self.description = line("What is this file for?",r.get("description"))
        body,f = form()
        self.box.addWidget(body)
        f.addRow("Course",self.course)
        f.addRow("Module",self.module)
        f.addRow("Category",self.category)
        f.addRow("Tags",self.tags)
        f.addRow("Description",self.description)
        self.review = W.QWidget()
        v = W.QVBoxLayout(self.review)
        v.setContentsMargins(0,2,0,2)
        self.year = number(C.QDate.currentDate().year(),9999)
        self.year.setMinimum(1900)
        row(v,text_label("Year for short dates"),self.year,None,action(self,"Scan dates",self.scan),action(self,"+ Row",lambda:self.add_row("","")))
        self.suggestions = W.QTableWidget(0,3)
        self.suggestions.setHorizontalHeaderLabels(["Add","Title","Date (YYYY-MM-DD)"])
        self.suggestions.setColumnWidth(0,48)
        self.suggestions.horizontalHeader().setSectionResizeMode(1,W.QHeaderView.Stretch)
        self.suggestions.setColumnWidth(2,170)
        self.suggestions.verticalHeader().hide()
        self.suggestions.setMinimumHeight(130)
        v.addWidget(self.suggestions)
        self.hint = text_label("","caption3",True)
        v.addWidget(self.hint)
        self.box.addWidget(self.review)
        self.box.addStretch()
        self.refresh_course()
        set_key(self.module,r.get("module_id"))
        self.course.currentIndexChanged.connect(self.refresh_course)
        self.category.currentIndexChanged.connect(self.toggle)
        self.toggle()
        self.buttons(self.save,"Save changes" if original else "Import")

    def refresh_course(self,*_):
        module_picker(self.module,self.hub.store,self.course.currentData())
        term = A.query(self.hub.store,"SELECT begins FROM terms t JOIN courses c ON c.term_id=t.id WHERE c.id=?",(self.course.currentData(),))
        if term and term[0]["begins"]:
            self.year.setValue(int(term[0]["begins"][:4]))

    def toggle(self,*_):
        visible = self.category.currentText()=="Syllabus"
        self.review.setVisible(visible)
        if visible:
            self.resize(self.width(),650)
            if not self.suggestions.rowCount():
                self.scan()

    def add_row(self,title,day):
        i = self.suggestions.rowCount()
        self.suggestions.insertRow(i)
        tick = W.QTableWidgetItem("")
        tick.setFlags(C.Qt.ItemIsEnabled|C.Qt.ItemIsUserCheckable)
        tick.setCheckState(C.Qt.Unchecked)
        self.suggestions.setItem(i,0,tick)
        self.suggestions.setItem(i,1,W.QTableWidgetItem(title))
        self.suggestions.setItem(i,2,W.QTableWidgetItem(day))

    def scan(self):
        try:
            text = M.extract(self.name,self.data)
        except Exception:
            text = ""
        rows = M.suggest_deadlines(text,self.year.value())
        self.suggestions.setRowCount(0)
        for title,day in rows:
            self.add_row(title,day)
        self.hint.setText(("Check only the deadlines you want. Double-click a title or date to correct it." if rows else
                           "No readable dates found. Add rows manually or just save the file.")+
                           " Scan dates replaces the suggested rows.")

    def save(self):
        deadlines = []
        if self.category.currentText()=="Syllabus":
            if not self.course.currentData():
                raise ValueError("Choose the syllabus course first.")
            for i in range(self.suggestions.rowCount()):
                if self.suggestions.item(i,0).checkState()==C.Qt.Checked:
                    deadlines.append(tuple(self.suggestions.item(i,j).text() for j in (1,2)))
        values = dict(course_id=self.course.currentData(),module_id=self.module.currentData(),name=self.name,
                      tags=self.tags.text().strip(),description=self.description.text().strip(),category=self.category.currentText())
        self.key,n = M.save_document(self.hub.store,values,self.key,self.data,deadlines)
        self.hub.main.statusBar().showMessage(f"Saved {self.name}  ·  {n} new deadlines",8000)


class Library(Page):
    def __init__(self,main):
        super().__init__(main)
        self.setStyleSheet("""
        QFrame#viewer6 {background:white;border:1px solid #d4dfe8;border-radius:10px;}
        QFrame#viewer6 QPushButton {padding:7px 9px;}
        QListWidget#files6::item {padding:11px 8px;}
        QLabel#fileTitle {color:#18354f;font-size:17px;font-weight:bold;}
        QScrollArea#paper6 {background:#e7edf2;border-radius:6px;}
        """)
        self.find = line("Filter names and tags…")
        self.course = compact(W.QComboBox())
        self.filter = compact(combo(["All types",*M.CATEGORIES,"Assignment","Research PDF"]))
        row(self.layout,(self.find,2),(self.course,1),(self.filter,1),action(self,"Syllabus",lambda:self.add(True)),action(self,"+ Add file",self.add,True))
        self.split = W.QSplitter()
        self.split.setHandleWidth(10)
        self.files = W.QListWidget()
        self.files.setObjectName("files6")
        self.files.setMinimumWidth(195)
        self.split.addWidget(self.files)
        panel = W.QFrame()
        panel.setObjectName("viewer6")
        v = W.QVBoxLayout(panel)
        v.setContentsMargins(15,14,15,14)
        self.title = text_label("","fileTitle",True)
        v.addWidget(self.title)
        self.meta = text_label("","caption3",True)
        self.meta.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
        v.addWidget(self.meta)
        self.viewer = W.QStackedWidget()
        self.text = plain()
        self.text.setReadOnly(True)
        self.viewer.addWidget(self.text)
        self.scroll = W.QScrollArea()
        self.scroll.setVerticalScrollBarPolicy(C.Qt.ScrollBarAlwaysOn)
        self.scroll.setObjectName("paper6")
        self.scroll.setAlignment(C.Qt.AlignCenter)
        self.image = W.QLabel()
        self.scroll.setWidget(self.image)
        self.viewer.addWidget(self.scroll)
        v.addWidget(self.viewer,1)
        self.pdf_controls = W.QWidget()
        controls = W.QHBoxLayout(self.pdf_controls)
        controls.setContentsMargins(0,1,0,1)
        self.page = text_label("")
        self.prev = action(self,"‹",lambda:self.show_page(-1))
        self.next = action(self,"›",lambda:self.show_page(1))
        self.zoom = combo(["Fit","75%","100%","150%","200%"])
        self.zoom.setMaximumWidth(105)
        for w in (self.prev,self.page,self.next,self.zoom):
            controls.addWidget(w)
        v.addWidget(self.pdf_controls)
        self.save_btn = action(self,"Save as",self.save_as,True)
        self.edit_btn = action(self,"Edit",self.edit)
        self.delete_btn = action(self,"Remove",self.remove)
        row(v,self.edit_btn,None,self.delete_btn,self.save_btn)
        self.split.addWidget(panel)
        self.split.setSizes([315,580])
        self.split.setStretchFactor(1,1)
        self.layout.addWidget(self.split,1)
        self.summary = text_label("","caption3",True)
        self.layout.addWidget(self.summary)
        self.current,self.pix,self.content = None,None,None
        self.entries = []
        self.files.currentRowChanged.connect(self.preview)
        self.find.textChanged.connect(self.fill)
        self.course.currentIndexChanged.connect(self.fill)
        self.filter.currentIndexChanged.connect(self.fill)
        self.zoom.currentIndexChanged.connect(self.fit)
        self.scroll.viewport().installEventFilter(self)

    def eventFilter(self,obj,event):
        if event.type()==C.QEvent.Resize and self.pix is not None:
            self.fit()
        return super().eventFilter(obj,event)

    def refresh(self,choose=None):
        fill_combo(self.course,self.store.list("courses"),"All courses",course_label,self.course.currentData())
        self.entries = M.all_files(self.store)
        self.fill(choose=choose)

    def show_for(self,course=None,key=None):
        self.find.clear()
        self.filter.setCurrentIndex(0)
        set_key(self.course,course)
        self.refresh(key)

    def fill(self,*_,choose=None):
        prev = choose or (self.current or {}).get("key")
        self.files.blockSignals(True)
        self.files.clear()
        self.visible = []
        query = self.find.text().strip().casefold()
        for r in self.entries:
            if self.course.currentData() and r["course_id"]!=self.course.currentData():
                continue
            if self.filter.currentIndex() and self.filter.currentText()!=r["category"]:
                continue
            if query and query not in " ".join(str(r[k] or "") for k in ("name","category","description","tags","course","parent")).casefold():
                continue
            self.visible.append(r)
            item = W.QListWidgetItem(r["name"]+"\n"+r["category"]+"  ·  "+size_name(r["size"]))
            item.setToolTip(r["name"])
            self.files.addItem(item)
        index = next((i for i,r in enumerate(self.visible) if r["key"]==prev),0)
        self.files.setCurrentRow(index)
        self.files.blockSignals(False)
        self.summary.setText(f"{len(self.visible)} of {len(self.entries)} files   ·   Use Search in the header to find text inside files.")
        self.preview()

    def preview(self,*_):
        i = self.files.currentRow()
        self.current = r = self.visible[i] if 0<=i<len(self.visible) else None
        self.viewer.setCurrentIndex(0)
        self.pdf_controls.hide()
        self.pix = self.content = None
        self.image.clear()
        self.text.clear()
        self.save_btn.setEnabled(False)
        self.delete_btn.setEnabled(bool(r))
        self.edit_btn.setVisible(bool(r and r["origin"]=="library_files"))
        self.title.setText(r["name"] if r else "Your course files")
        self.meta.setText("")
        if not r:
            self.text.setPlainText("Add a document or import a syllabus. Assignment files and research PDFs also appear here." if not self.entries else "No matches. Try a different filter.")
            return
        self.meta.setText("   ·   ".join(x for x in [r["course"],r["parent"],r["tags"],r["description"]] if x))
        self.meta.setToolTip("SHA-256  "+r["sha256"])
        self.edit_btn.setText("Review dates" if r["category"]=="Syllabus" else "Edit details")
        try:
            self.content = M.file_bytes(self.store,r)
            self.save_btn.setEnabled(True)
            ext = Path(r["name"]).suffix.lower()
            if ext==".pdf":
                self.page_index = 0
                self.show_page(0)
            elif ext in M.IMAGES:
                self.show_image(G.QImage.fromData(self.content),1)
            else:
                text = M.extract(r["name"],self.content)
                self.text.setPlainText(text or "No inline preview for this format. Use Save as to export the original file.")
        except Exception as exc:
            self.text.setPlainText("Preview unavailable. "+str(exc))

    def show_page(self,step):
        i = self.page_index+step
        image,count = M.pdf_page(self.content,i)
        self.page_index = i
        self.show_image(G.QImage(image.tobytes(),image.width,image.height,image.width*3,G.QImage.Format_RGB888).copy(),count)

    def show_image(self,image,count):
        if image.isNull():
            raise ValueError("This image could not be decoded.")
        self.pix = G.QPixmap.fromImage(image)
        self.viewer.setCurrentIndex(1)
        self.pdf_controls.show()
        self.prev.setVisible(count>1)
        self.next.setVisible(count>1)
        self.prev.setEnabled(getattr(self,"page_index",0)>0)
        self.next.setEnabled(getattr(self,"page_index",0)+1<count)
        self.page.setText(f"Page {self.page_index+1} / {count}" if count>1 else "Preview")
        self.fit()
        self.scroll.verticalScrollBar().setValue(0)

    def fit(self,*_):
        if self.pix is not None:
            width = max(60,self.scroll.viewport().width()-16) if self.zoom.currentIndex()==0 else int(self.pix.width()*int(self.zoom.currentText()[:-1])/100)
            limit = min(4096,int(4096*self.pix.width()/max(1,self.pix.height())))
            self.image.setPixmap(self.pix.scaledToWidth(max(1,min(width,limit)),C.Qt.SmoothTransformation))
            self.image.adjustSize()

    def add(self,syllabus=False):
        path,_ = W.QFileDialog.getOpenFileName(self,"Import syllabus" if syllabus else "Add document","",
                         "Syllabi (*.pdf *.docx *.txt *.md);;All files (*)" if syllabus else "All files (*)")
        if path:
            dlg = FileForm(self,Path(path).name,M.data_from(path),syllabus)
            if dlg.exec():
                self.show_for(dlg.course.currentData(),("library_files",dlg.key))

    def edit(self):
        r = self.current
        dlg = FileForm(self,r["name"],M.file_bytes(self.store,r),r["category"]=="Syllabus",r)
        if dlg.exec():
            self.show_for(dlg.course.currentData(),r["key"])

    def save_as(self):
        r = self.current
        dest,_ = W.QFileDialog.getSaveFileName(self,"Save a copy",Path(r["name"]).name)
        if dest:
            if Path(dest).resolve()==self.store.path.resolve():
                raise ValueError("Choose a destination outside your database.")
            Path(dest).write_bytes(M.file_bytes(self.store,r))
            self.main.statusBar().showMessage("Saved a verified copy.",4000)

    def remove(self):
        r = self.current
        if confirm(self,"Remove the file from StudyOS and any linked assignment or source? The assignment or source will remain. The file deletion will sync."):
            A.execute(self.store,"DELETE FROM "+r["origin"]+" WHERE id=? AND sha256=?",(r["id"],r["sha256"]))
            self.refresh()


TITLES = dict(courses="Course",terms="Term",modules="Module",readings="Reading",assignments="Assignment",
              projects="Board",blocks="Study session",notes="Note",papers="Paper",sources="Source",
              research_cards="Research card",flashcards="Flashcard",files="Document")


class FindAll(Sheet):
    def __init__(self,main):
        super().__init__(main,"Search StudyOS",745,530)
        self.main = main
        self.query = line("Find a phrase, course code or author…")
        self.type = compact(combo(["All results",*TITLES.values()]))
        row(self.box,(self.query,1),self.type,action(self,"Search",self.run,True))
        self.results = W.QListWidget()
        self.results.setMinimumHeight(235)
        self.info = text_label("Search coursework, papers, notes, sources and readable document text.","caption3",True)
        self.box.addWidget(self.info)
        self.box.addWidget(self.results,1)
        self.detail = plain()
        self.detail.setReadOnly(True)
        self.detail.setMaximumHeight(92)
        self.box.addWidget(self.detail)
        self.hits = []
        self.query.returnPressed.connect(lambda:guarded(self,self.run))
        self.results.itemActivated.connect(lambda *_:guarded(self,self.open))
        self.results.currentRowChanged.connect(self.select)
        self.type.currentIndexChanged.connect(self.filter)
        row(self.outer,None,action(self,"Close",self.reject),action(self,"Open result",self.open,True))
        self.query.setFocus()

    def run(self):
        W.QApplication.setOverrideCursor(C.Qt.WaitCursor)
        try:
            self.hits = M.search(self.main.store,self.query.text())
            self.filter()
        finally:
            W.QApplication.restoreOverrideCursor()

    def filter(self,*_):
        self.results.clear()
        self.matches = [r for r in self.hits if not self.type.currentIndex() or TITLES[r[0]]==self.type.currentText()]
        for kind,key,title,snippet in self.matches:
            self.results.addItem(TITLES[kind]+"    ·    "+title)
        self.results.setCurrentRow(0)
        self.info.setText(f"{len(self.matches)} matches. Double-click to open.")

    def select(self,i):
        self.detail.setPlainText(self.matches[i][3] if i>=0 else "")

    def open(self):
        i = self.results.currentRow()
        if i<0:
            return
        kind,key,title,_ = self.matches[i]
        self.accept()
        main = self.main
        page = {"terms":"Courses","courses":"Courses","modules":"Courses","readings":"Courses","files":"Documents",
                "papers":"Writing","assignments":"Assignments","notes":"Notes","sources":"Research",
                "research_cards":"Research","flashcards":"Flashcards","projects":"StudyBoard","blocks":"Planner"}[kind]
        main.navigate(page)
        ui = main.pages[page]
        if kind=="files":
            ui.show_for(key=key)
        elif kind=="papers":
            if main.store.get("papers",key)["archived"]:
                if not confirm(main,"This paper is archived. Reopen it?"):
                    return
                main.store.update("papers",key,dict(archived=0))
            ui.open_paper(key)
        elif kind=="courses":
            ui.reveal(key)
        elif kind=="terms":
            ui.manage_terms(key)
        elif kind in ("modules","readings"):
            rec = A.query(main.store,"SELECT course_id FROM "+kind+" WHERE id=?",(key,))[0]
            ui.reveal(rec["course_id"])
            ui.tabs.setCurrentIndex(1 if kind=="modules" else 2)
            ui.reload(key)
        elif kind=="assignments":
            ui.edit(key)
        elif kind=="notes":
            open_note(main,key)
        elif kind=="blocks":
            ui.course.setCurrentIndex(0)
            ui.schedule(key)
        elif kind=="sources":
            ui.tabs4.setCurrentIndex(0)
            ui.search4.clear()
            ui.course4.setCurrentIndex(0)
            ui.cred4.setCurrentIndex(0)
            ui.rebuild(key)
        elif kind=="research_cards":
            ui.tabs4.setCurrentIndex(1)
            ui.card(key)
        elif kind=="projects":
            set_key(ui.scope,"p"+str(key))
        elif kind=="flashcards":
            ui.course.setCurrentIndex(0)
            ui.refresh()
            for n in range(ui.cards.rowCount()):
                if ui.cards.item(n,0).data(C.Qt.UserRole)==key:
                    ui.cards.selectRow(n)
                    break


def find_all(main):
    if main.save_all():
        FindAll(main).exec()
