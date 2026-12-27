"""Local library, annotations, evidence boards and bibliography builder."""
from __future__ import annotations
from datetime import date
import hashlib
from html import escape,unescape
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
import unicodedata

from PySide6.QtQml import QJSEngine
from .qt import QtCore as C, QtGui as G, QtWidgets as W
from . import academic as A
from .ui import (Page, Research, line, plain, combo, course_label, fill_combo,
                 guarded, confirm, message)
from .board import Sheet, action, row, form, text_label, set_key
from .store import SOURCE_TYPES, now
from .schema import DETAILS

STAGES = ["Collect","Evaluate","Use in draft"]
STYLES = ["APA 7","MLA 9","IEEE"]
SOURCE_FIELDS = ("title","source_type","author","year","publisher","journal","volume_issue","pages",
                 "url","doi","tags","notes","course_id","assignment_id","updated_at")+DETAILS


def references(rows,style="APA 7",locators=None):
    # Pass data as JSON arguments. Never interpolate user text into code.
    engine = QJSEngine()
    code = Path(__file__).with_name("citations.js").read_text(encoding="utf8")
    f = engine.evaluate(code+"\n(function(data){return JSON.stringify(renderReferences.apply(null,JSON.parse(data)));})")
    if f.isError() or not f.isCallable():
        raise ValueError("Citation engine could not start. "+f.toString())
    from PySide6.QtQml import QJSValue
    result = f.call([QJSValue(json.dumps([rows,style,locators or {}]))])
    if result.isError():
        raise ValueError(result.toString())
    return json.loads(result.toString())


def plain_cite(s):
    return unescape(s.replace("<i>","").replace("</i>","").replace("<br>","\n").replace("</p>","\n\n").replace("<p>","")).strip()


def copy_rich(html):
    mime = C.QMimeData()
    mime.setHtml(html)
    mime.setText(plain_cite(html))
    W.QApplication.clipboard().setMimeData(mime)


def match_keys(r):
    norm = lambda s: re.sub(r"[\W_]+","",unicodedata.normalize("NFKC",s or "").casefold())
    doi = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)","",r.get("doi","").strip().casefold())
    url = r.get("url","").strip()
    link = ""
    if url:
        try:
            u = urlsplit(url)
            if u.hostname in ("doi.org","dx.doi.org"):
                doi = doi or u.path.strip("/").casefold()
            elif u.hostname:
                link = u.hostname.removeprefix("www.")+u.path.rstrip("/")+"?"+u.query
        except ValueError:
            pass
    return doi,link,norm(r.get("title")),norm(r.get("author")),norm(r.get("year"))


def duplicate(a,b):
    d,u,t,n,y = match_keys(a)
    e,v,s,m,z = match_keys(b)
    if d and d==e:
        return "same DOI"
    if u and u==v:
        return "same URL"
    if t and t==s and (n==m or not n or not m) and (y==z or not y or not z):
        return "similar title and author"
    return ""


def save_source(store,data,key=None):
    data = dict(data,updated_at=now())
    if not data["title"].strip():
        raise ValueError("Enter a title.")
    if data.get("url"):
        u = urlsplit(data["url"])
        if u.scheme not in ("http","https") or not u.hostname:
            raise ValueError("Enter an http or https URL.")
    for f in ("accessed","published"):
        if data.get(f):
            date.fromisoformat(data[f])
    if data.get("published"):
        data["year"] = data["published"][:4]
    values = [data.get(k,None if k.endswith("_id") else "") for k in SOURCE_FIELDS]
    if key is not None:
        A.execute(store,"UPDATE sources SET "+",".join(k+"=?" for k in SOURCE_FIELDS)+" WHERE id=?",values+[key])
        return key
    return A.execute(store,"INSERT INTO sources("+",".join(SOURCE_FIELDS)+") VALUES("+",".join("?" for _ in values)+")",values)


def add_pdf(store,key,path):
    path = Path(path)
    if path.stat().st_size>50*1024*1024:
        raise ValueError("Choose a PDF under 50 MB.")
    data = path.read_bytes()
    if not data.startswith(b"%PDF-"):
        raise ValueError("This file has no PDF header.")
    digest = hashlib.sha256(data).hexdigest()
    if A.query(store,"SELECT id FROM source_pdfs WHERE source_id=? AND sha256=?",(key,digest)):
        raise ValueError("This PDF is already attached to that source.")
    from .schema import identify_pdf
    with store.connection() as db:
        file_id = db.execute("INSERT INTO source_pdfs(source_id,name,sha256,content,size) VALUES(?,?,?,?,?)",
                      (key,path.name,digest,data,len(data))).lastrowid
        identify_pdf(db,file_id)
        return file_id


def evidence(store):
    return A.query(store,"""SELECT r.*,s.title source,p.name project FROM research_cards r
        LEFT JOIN sources s ON s.id=r.source_id LEFT JOIN projects p ON p.id=r.project_id
        ORDER BY r.position,r.id""")


class SourceSheet(Sheet):
    def __init__(self,hub,existing):
        super().__init__(hub,"Edit source" if existing else "New source",655,610)
        self.hub,self.store = hub,hub.store
        r = existing or {}
        self.key = r.get("id")
        self.name = line("Source title",r.get("title",""))
        self.box.addWidget(self.name)
        tabs = W.QTabWidget()
        self.box.addWidget(tabs)
        pg,f = form()
        tabs.addTab(pg,"Source")
        self.course,self.work = W.QComboBox(),W.QComboBox()
        fill_combo(self.course,self.store.list("courses"),"No course",course_label,r.get("course_id",hub.course4.currentData()))
        def refresh(*_):
            opts = [a for a in self.store.list("assignments") if a["course_id"]==self.course.currentData()]
            fill_combo(self.work,opts,"No assignment",lambda a:a["title"],r.get("assignment_id"))
        self.course.currentIndexChanged.connect(refresh)
        refresh()
        self.fields = {}
        self.kind = combo(SOURCE_TYPES,r.get("source_type","Webpage"))
        f.addRow("Course",self.course)
        f.addRow("Assignment",self.work)
        f.addRow("Type",self.kind)
        def add(field,title,hint):
            self.fields[field] = line(hint,r.get(field,""))
            f.addRow(title,self.fields[field])
        add("author","Authors","Rivera, Jean; Chen, Lee   or   {Institute Name}")
        f.addRow(text_label("Separate authors with semicolons. Put organizations in braces.","caption3",True))
        add("year","Year","2026")
        add("url","URL","https://…")
        add("doi","DOI","10.…")
        add("tags","Tags","Comma-separated topics")
        pg,f = form()
        tabs.addTab(pg,"Publication")
        for args in [("publisher","Publisher","Publisher or imprint"),("site","Website","Site or collection"),
                     ("journal","Journal","Journal title"),("volume_issue","Volume and issue","12(3)"),
                     ("pages","Pages","42–56"),("published","Published","YYYY-MM-DD, overrides year"),
                     ("accessed","Accessed","YYYY-MM-DD")]:
            add(*args)
        pg,f = form()
        tabs.addTab(pg,"Evaluation")
        self.cred = combo(["Unreviewed","High","Moderate","Low"],r.get("credibility") or "Unreviewed")
        self.why = plain(r.get("rationale",""),"Authority, evidence, currency and bias")
        self.notes = plain(r.get("notes",""),"Your source notes")
        f.addRow("Credibility",self.cred)
        f.addRow("Reason",self.why)
        f.addRow("Notes",self.notes)
        self.buttons(self.save,"Save source")

    def save(self):
        data = {k:v.text().strip() for k,v in self.fields.items()}
        data.update(title=self.name.text().strip(),course_id=self.course.currentData(),assignment_id=self.work.currentData(),
                    source_type=self.kind.currentText(),notes=self.notes.toPlainText(),
                    credibility=self.cred.currentText(),rationale=self.why.toPlainText())
        hits = [a["title"] for a in self.store.list("sources") if a["id"]!=self.key and duplicate(a,data)]
        if hits and not confirm(self,"Possible duplicate of "+", ".join(hits[:3])+". Keep both entries?"):
            return False
        self.key = save_source(self.store,data,self.key)


class EvidenceSheet(Sheet):
    def __init__(self,hub,card=None,stage="Collect",source=None):
        r = card or {}
        super().__init__(hub,"Research card",620,610)
        self.hub = hub
        self.key = r.get("id")
        pg,f = form()
        self.box.addWidget(pg)
        self.title4 = line("Short heading",r.get("title",""))
        self.source,self.project = W.QComboBox(),W.QComboBox()
        fill_combo(self.source,hub.store.list("sources"),"Independent idea",lambda s:s["title"],r.get("source_id",source))
        fill_combo(self.project,A.projects(hub.store),"No project",lambda p:p["name"],r.get("project_id",hub.project4.currentData()))
        self.kind = combo(["Idea","Quote","Paraphrase","Question","Finding"],r.get("kind","Idea"))
        self.stage = combo(STAGES,r.get("stage",stage))
        self.body4 = plain(r.get("body",""),"Evidence, quotation or idea")
        self.annotation = plain(r.get("annotation",""),"How does this support your argument?")
        self.locator = line("Page number or range",r.get("locator",""))
        self.tags = line("Comma-separated topics",r.get("tags",""))
        for title,w in [("Heading",self.title4),("Source",self.source),("Project",self.project),
                        ("Stage",self.stage),("Type",self.kind),("Excerpt",self.body4),("Page",self.locator),
                        ("Annotation",self.annotation),("Tags",self.tags)]:
            f.addRow(title,w)
        self.buttons(self.save,"Save card",[action(self,"Delete",self.remove)] if self.key else [])

    def remove(self):
        if confirm(self,"Delete this research card? The source stays in your library."):
            A.execute(self.hub.store,"DELETE FROM research_cards WHERE id=?",(self.key,))
            self.accept()

    def save(self):
        args = (self.title4.text().strip(),self.source.currentData(),self.project.currentData(),
                self.stage.currentText(),self.kind.currentText(),self.body4.toPlainText(),
                self.locator.text().strip(),self.annotation.toPlainText(),self.tags.text().strip())
        if not args[0]:
            raise ValueError("Give this card a heading.")
        if self.key:
            A.execute(self.hub.store,"""UPDATE research_cards SET title=?,source_id=?,project_id=?,stage=?,kind=?,
                      body=?,locator=?,annotation=?,tags=? WHERE id=?""",args+(self.key,))
        else:
            A.execute(self.hub.store,"""INSERT INTO research_cards(title,source_id,project_id,stage,kind,body,
                      locator,annotation,tags,position) VALUES(?,?,?,?,?,?,?,?,?,(SELECT coalesce(max(position),0)+1 FROM research_cards))""",args)


class EvidenceLane(W.QListWidget):
    def __init__(self,hub,stage):
        super().__init__()
        self.hub,self.stage = hub,stage
        self.setObjectName("researchLane")
        self.setMinimumSize(190,260)
        self.setWordWrap(True)
        self.setSpacing(5)
        self.setDragDropMode(W.QAbstractItemView.DragDrop)
        self.setDefaultDropAction(C.Qt.MoveAction)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.itemActivated.connect(lambda it:guarded(self,lambda:hub.card(it.data(C.Qt.UserRole))))
        self.itemSelectionChanged.connect(lambda:hub.select_evidence(self))

    def startDrag(self,*_):
        if self.currentItem():
            d = G.QDrag(self)
            mime = C.QMimeData()
            mime.setData("application/x-studyos-evidence",str(self.currentItem().data(C.Qt.UserRole)).encode())
            d.setMimeData(mime)
            d.exec(C.Qt.MoveAction)

    def dragEnterEvent(self,event):
        if event.source() in self.hub.lanes and event.mimeData().hasFormat("application/x-studyos-evidence"):
            event.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self,event):
        if event.source() not in self.hub.lanes:
            return
        key = int(bytes(event.mimeData().data("application/x-studyos-evidence")))
        def commit():
            A.execute(self.hub.store,"UPDATE research_cards SET stage=?,position=(SELECT max(position)+1 FROM research_cards) WHERE id=?",(self.stage,key))
            event.acceptProposedAction()
            C.QTimer.singleShot(0,self.hub.rebuild)
        guarded(self,commit)


def bibliography(rr):
    return "".join("<p>"+r["reference"]+"</p>" for r in rr)


class ResearchDesk(Research):
    """Keep the original search and assignment filters available in the last tab."""
    def __init__(self,main):
        super().__init__(main)
        classic = W.QWidget()
        classic.setLayout(self.layout)
        self.layout = W.QVBoxLayout(self)
        self.layout.setContentsMargins(0,0,0,0)
        self.tabs4 = W.QTabWidget()
        self.layout.addWidget(self.tabs4)
        self.lib = W.QWidget()
        self.tabs4.addTab(self.lib,"Sources")
        v = W.QVBoxLayout(self.lib)
        self.course4,self.cred4 = W.QComboBox(),combo(["All ratings","High","Moderate","Low","Unreviewed","Duplicates"])
        self.search4 = line("Find a title, author, tag or note")
        row(v,(self.search4,2),(self.course4,1),self.cred4,action(self,"+ Source",self.add_source,True))
        split = W.QSplitter(C.Qt.Horizontal)
        v.addWidget(split,1)
        self.sources4 = W.QListWidget()
        self.sources4.setObjectName("sources4")
        self.sources4.setMinimumWidth(185)
        split.addWidget(self.sources4)
        panel = W.QFrame()
        panel.setObjectName("panel4")
        box = W.QVBoxLayout(panel)
        self.head4 = text_label("","section4",True)
        box.addWidget(self.head4)
        self.details4 = W.QTextBrowser()
        self.details4.setOpenExternalLinks(False)
        box.addWidget(self.details4,1)
        row(box,action(self,"Edit",self.edit4),action(self,"PDFs",self.files4),
            action(self,"Open link",self.browse4),action(self,"Delete",self.remove4))
        row(box,action(self,"+ Research card",lambda:self.card(source=self.selected4()["id"]),True),
            action(self,"Copy citation",self.quick))
        split.addWidget(panel)
        split.setSizes([310,500])
        self.total4 = text_label("")
        v.addWidget(self.total4)
        self.board4 = W.QWidget()
        self.tabs4.addTab(self.board4,"Research board")
        v = W.QVBoxLayout(self.board4)
        self.project4,self.tags4 = W.QComboBox(),line("Filter cards and annotations")
        row(v,(self.project4,1),(self.tags4,1),action(self,"+ Card",lambda:self.card(),True))
        self.lanes = []
        columns = W.QHBoxLayout()
        for stage in STAGES:
            layout = W.QVBoxLayout()
            layout.addWidget(text_label(stage,"heavy3"))
            lane = EvidenceLane(self,stage)
            layout.addWidget(lane,1)
            columns.addLayout(layout,1)
            self.lanes.append(lane)
        v.addLayout(columns,1)
        row(v,(text_label("Drag cards between stages. Double-click to annotate.","caption3",True),1),
            action(self,"Copy in-text",self.from_card),action(self,"Export cards",self.export_cards))
        self.cites4 = W.QWidget()
        self.tabs4.addTab(self.cites4,"Citations")
        v = W.QVBoxLayout(self.cites4)
        self.style4 = combo(STYLES)
        self.scope4 = combo(["All sources","Filtered library","Board sources"])
        self.loc4 = line("Page or range for selected source")
        row(v,self.style4,self.scope4,(self.loc4,1))
        self.order4 = W.QListWidget()
        self.order4.setDragDropMode(W.QAbstractItemView.InternalMove)
        self.order4.setDefaultDropAction(C.Qt.MoveAction)
        self.preview4 = W.QTextBrowser()
        pair = W.QSplitter(C.Qt.Horizontal)
        pair.addWidget(self.order4)
        pair.addWidget(self.preview4)
        pair.setSizes([280,530])
        v.addWidget(pair,1)
        self.info4 = text_label("","caption3",True)
        v.addWidget(self.info4)
        row(v,action(self,"All",lambda:self.include(True)),action(self,"None",lambda:self.include(False)),
            action(self,"Copy in-text",self.copy_inline),action(self,"Copy list",self.copy_list),
            action(self,"Export…",self.export_refs,True))
        self.tabs4.addTab(classic,"Classic filters")
        self.positions = {}
        self.picked = None
        self.rr = []
        self.chosen = None
        self._busy4 = False
        self.sources4.currentRowChanged.connect(self.describe)
        self.search4.textChanged.connect(self.search_library)
        self.course4.currentIndexChanged.connect(self.search_library)
        self.cred4.currentIndexChanged.connect(self.search_library)
        self.sources4.itemActivated.connect(lambda *_:guarded(self,self.edit4))
        self.project4.currentIndexChanged.connect(self.draw_board)
        self.tags4.textChanged.connect(self.draw_board)
        self.order4.itemChanged.connect(self.render4)
        self.order4.model().rowsMoved.connect(lambda *_:C.QTimer.singleShot(0,self.render4))
        self.order4.currentItemChanged.connect(self.on_source)
        self.scope4.currentIndexChanged.connect(self.cite_list)
        self.style4.currentIndexChanged.connect(self.render4)
        self.loc4.textEdited.connect(self.locator_changed)
        self.tabs4.currentChanged.connect(self.show_tab)
        self.rebuild()

    def refresh(self,*_):
        super().refresh()
        if hasattr(self,"_busy4"):
            self.rebuild()

    def show_tab(self,index):
        if index==3:
            super().refresh()
        elif index<3:
            self.rebuild()

    def rebuild(self,select=None):
        self.library4 = self.store.list("sources")
        self.cards4 = evidence(self.store)
        fill_combo(self.course4,self.store.list("courses"),"All courses",course_label,self.course4.currentData())
        fill_combo(self.project4,A.projects(self.store),"All projects",lambda p:p["name"]+" · "+(p["course_name"] or "Independent"),self.project4.currentData())
        self.search_library(choose=select)
        self.draw_board()
        self.cite_list()

    def search_library(self,*_,choose=None):
        old = self.sources4.currentItem()
        previous = choose or (old.data(C.Qt.UserRole) if old else None)
        self.sources4.blockSignals(True)
        self.sources4.clear()
        self.visible4 = []
        word = self.search4.text().strip().casefold()
        f = self.cred4.currentText()
        course = self.course4.currentData()
        match = 0
        seen = set()
        if f=="Duplicates":
            for i,a in enumerate(self.library4):
                for b in self.library4[i+1:]:
                    if duplicate(a,b):
                        seen.update((a["id"],b["id"]))
        for r in self.library4:
            if course and course!=r["course_id"]:
                continue
            if word not in " ".join(str(v or "") for v in r.values()).casefold():
                continue
            rating = r["credibility"] or "Unreviewed"
            if f=="Duplicates" and r["id"] not in seen or f not in ("All ratings","Duplicates",rating):
                continue
            self.visible4.append(r)
            item = W.QListWidgetItem(r["title"]+"\n"+(r["year"] or "n.d.")+"   ·   "+r["source_type"]+"   ·   "+rating)
            item.setToolTip(r["title"])
            item.setData(C.Qt.UserRole,r["id"])
            if previous==r["id"]:
                match = self.sources4.count()
            self.sources4.addItem(item)
        self.sources4.setCurrentRow(match)
        self.sources4.blockSignals(False)
        self.total4.setText(f"{len(self.visible4)} of {len(self.library4)} sources   ·   Choose Duplicates in the ratings menu to review matches.")
        self.describe()

    def selected4(self):
        index = self.sources4.currentRow()
        if index<0 or index>=len(self.visible4):
            raise ValueError("Select a source first.")
        return self.visible4[index]

    def describe(self,*_):
        if self.sources4.currentRow()<0:
            self.head4.setText("Your source library")
            self.details4.setPlainText("Add a source or adjust the filters. Keep your evaluation, quotes and PDFs together.")
            return
        r = self.selected4()
        self.head4.setText(r["title"])
        attached = A.query(self.store,"SELECT name FROM source_pdfs WHERE source_id=?",(r["id"],))
        notes = [x for x in self.cards4 if x["source_id"]==r["id"]]
        similar = [x["title"] for x in self.library4 if x["id"]!=r["id"] and duplicate(x,r)]
        info = [r["author"],r["journal"] or r["site"] or r["publisher"],r["doi"] or r["url"],
                r.get("assignment_title"),r["tags"],"Credibility · "+(r["credibility"] or "Unreviewed"),
                r["rationale"],r["notes"]]
        if similar:
            info.append("Possible duplicate · "+", ".join(similar))
        if attached:
            info.append("PDFs · "+", ".join(x["name"] for x in attached))
        for n in notes:
            info.append(n["title"]+"  ·  "+n["stage"]+"\n"+n["body"]+"\n"+n["annotation"])
        self.details4.setPlainText("\n\n".join(i for i in info if i))

    def edit4(self):
        self.source_dialog(self.selected4())

    def add_source(self):
        self.source_dialog(None)

    def source_dialog(self,r):
        dlg = SourceSheet(self,r)
        if dlg.exec():
            self.search4.clear()
            self.course4.setCurrentIndex(0)
            self.cred4.setCurrentIndex(0)
            self.rebuild(dlg.key)

    def browse4(self):
        r = self.selected4()
        raw = r["url"] or r["doi"]
        if not raw:
            raise ValueError("Add a URL or DOI first.")
        if not r["url"] and not raw.startswith(("http:","https:")):
            raw = "https://doi.org/"+raw.removeprefix("doi:").strip()
        url = C.QUrl(raw)
        if url.scheme() not in ("http","https") or not url.host() or not G.QDesktopServices.openUrl(url):
            raise ValueError("Check the source URL.")

    def remove4(self):
        key = self.selected4()["id"]
        if A.query(self.store,"SELECT id FROM source_pdfs WHERE source_id=?",(key,)):
            raise ValueError("Save or remove attached PDFs before deleting this source.")
        if confirm(self,"Delete this source? Research cards stay available without the citation."):
            self.store.delete("sources",key)
            self.rebuild()

    def files4(self):
        key = self.selected4()["id"]
        dlg = Sheet(self,"Source PDFs",510,360)
        lst = W.QListWidget()
        dlg.box.addWidget(lst)
        def refresh():
            lst.clear()
            for r in A.query(self.store,"SELECT id,name,size FROM source_pdfs WHERE source_id=?",(key,)):
                item = W.QListWidgetItem(f"{r['name']}  ·  {r['size']/1024:.1f} KB")
                item.setData(C.Qt.UserRole,r["id"])
                lst.addItem(item)
        def add():
            path,_ = W.QFileDialog.getOpenFileName(dlg,"Attach PDF","","PDF (*.pdf)")
            if path:
                add_pdf(self.store,key,path)
                refresh()
        def select(remove):
            if not lst.currentItem():
                raise ValueError("Choose a PDF.")
            k = lst.currentItem().data(C.Qt.UserRole)
            if remove:
                if confirm(dlg,"Delete this stored PDF?"):
                    A.execute(self.store,"DELETE FROM source_pdfs WHERE id=?",(k,))
                    refresh()
                return
            data = A.query(self.store,"SELECT * FROM source_pdfs WHERE id=?",(k,))[0]
            out,_ = W.QFileDialog.getSaveFileName(dlg,"Save PDF",Path(data["name"]).name,"PDF (*.pdf)")
            if out:
                if Path(out).resolve()==self.store.path.resolve():
                    raise ValueError("Choose a different file.")
                if hashlib.sha256(data["content"]).hexdigest()!=data["sha256"]:
                    raise ValueError("The PDF failed its integrity check.")
                Path(out).write_bytes(data["content"])
        refresh()
        dlg.box.addWidget(text_label("PDFs are included in backups and Local Sync. File changes save immediately.","caption3",True))
        row(dlg.outer,action(dlg,"Attach",add),action(dlg,"Save as",lambda:select(False)),
            action(dlg,"Remove",lambda:select(True)),None,action(dlg,"Done",dlg.accept,True))
        dlg.exec()
        self.describe()

    def card(self,key=None,source=None):
        existing = next((r for r in self.cards4 if r["id"]==key),None)
        if EvidenceSheet(self,existing,source=source).exec():
            self.rebuild()

    def draw_board(self,*_):
        project,word = self.project4.currentData(),self.tags4.text().strip().casefold()
        self.chosen = None
        self.filtered_cards = [r for r in self.cards4 if (not project or r["project_id"]==project) and
                              word in " ".join(str(v or "") for v in r.values()).casefold()]
        for lane in self.lanes:
            lane.clear()
            for r in self.filtered_cards:
                if r["stage"]!=lane.stage:
                    continue
                title = r["kind"]+"  ·  "+(r["project"] or "Unassigned")
                body = r["body"].replace("\n"," ")[:145]
                txt = "\n".join(s for s in [title,r["title"],body,r["source"],r["tags"]] if s)
                item = W.QListWidgetItem(txt)
                item.setToolTip(r["annotation"][:300])
                item.setData(C.Qt.UserRole,r["id"])
                lane.addItem(item)

    def select_evidence(self,lane):
        if not lane.selectedItems():
            return
        self.chosen = lane.selectedItems()[0].data(C.Qt.UserRole)
        for other in self.lanes:
            if other!=lane:
                other.clearSelection()

    def from_card(self):
        found = next((r for r in self.filtered_cards if r["id"]==self.chosen),None)
        if not found or not found["source_id"]:
            raise ValueError("Choose a card with a linked source.")
        self.quick(found["source_id"],found["locator"])

    def quick(self,key=None,loc=None):
        key = key or self.selected4()["id"]
        self.scope4.setCurrentIndex(0)
        self.tabs4.setCurrentIndex(2)
        for i in range(self.order4.count()):
            item = self.order4.item(i)
            if item.data(C.Qt.UserRole)==key:
                item.setCheckState(C.Qt.Checked)
                self.order4.setCurrentRow(i)
                if loc is not None:
                    self.loc4.setText(loc)
                    self.locator_changed(loc)
                self.copy_inline()
                return

    def cite_list(self,*_):
        self._busy4 = True
        previous = [self.order4.item(i) for i in range(self.order4.count())]
        ordering = [it.data(C.Qt.UserRole) for it in previous]
        off = {it.data(C.Qt.UserRole) for it in previous if it.checkState()!=C.Qt.Checked}
        self.order4.clear()
        keys = {r["source_id"] for r in self.filtered_cards}
        rows = [self.library4,self.visible4,[r for r in self.library4 if r["id"] in keys]][self.scope4.currentIndex()]
        self.cite_sources = {r["id"]:r for r in rows}
        for k in ordering + [r["id"] for r in rows if r["id"] not in ordering]:
            if k not in self.cite_sources:
                continue
            item = W.QListWidgetItem(self.cite_sources[k]["title"])
            item.setData(C.Qt.UserRole,k)
            item.setFlags((item.flags() | C.Qt.ItemIsUserCheckable | C.Qt.ItemIsDragEnabled) & ~C.Qt.ItemIsDropEnabled)
            item.setCheckState(C.Qt.Unchecked if k in off else C.Qt.Checked)
            self.order4.addItem(item)
        self.order4.setCurrentRow(0)
        self._busy4 = False
        self.render4()

    def include(self,checked):
        self._busy4 = True
        for i in range(self.order4.count()):
            self.order4.item(i).setCheckState(C.Qt.Checked if checked else C.Qt.Unchecked)
        self._busy4 = False
        self.render4()

    def on_source(self,item,*_):
        self.loc4.setText(self.positions.get(item.data(C.Qt.UserRole),"") if item else "")
        self.render4()

    def locator_changed(self,text):
        if self.order4.currentItem():
            self.positions[self.order4.currentItem().data(C.Qt.UserRole)] = text
            self.render4()

    def render4(self,*_):
        if self._busy4:
            return
        self.rr = []
        self.picked = None
        values = [self.order4.item(i) for i in range(self.order4.count())]
        rows = [self.cite_sources[it.data(C.Qt.UserRole)] for it in values if it.checkState()==C.Qt.Checked]
        if not rows:
            self.info4.setText("Check at least one source to generate a bibliography.")
            self.preview4.clear()
            return
        try:
            self.rr = references(rows,self.style4.currentText(),self.positions)
        except Exception as exc:
            self.info4.setText(str(exc))
            self.preview4.clear()
            return
        current = self.order4.currentItem()
        if current:
            self.picked = next((r for r in self.rr if r["id"]==current.data(C.Qt.UserRole)),None)
        lead = "<b>In-text citation</b>   "+self.picked["citation"] if self.picked else "Choose a checked source."
        if self.picked and self.picked["missing"]:
            lead += "<br>Check "+", ".join(self.picked["missing"])+"."
        self.heading4 = "Works Cited" if self.style4.currentText()=="MLA 9" else "References"
        self.preview4.setHtml(lead+"<h3>"+self.heading4+"</h3>"+bibliography(self.rr))
        self.info4.setText(f"{len(rows)} sources  ·  Drag into first-use order for IEEE. Review formatting and missing fields before submission.")

    def copy_inline(self):
        if not self.picked:
            raise ValueError("Select a checked source.")
        copy_rich(self.picked["citation"])
        self.main.statusBar().showMessage("In-text citation copied.",3500)

    def copy_list(self):
        if not self.rr:
            raise ValueError("Check a source first.")
        copy_rich(bibliography(self.rr))
        self.main.statusBar().showMessage("Bibliography copied.",3500)

    def save_text4(self,title,path,body):
        dest,_ = W.QFileDialog.getSaveFileName(self,title,path)
        if dest:
            p = Path(dest)
            if p.resolve()==self.store.path.resolve():
                raise ValueError("Choose a different file.")
            p.write_text(body,encoding="utf8")
            self.main.statusBar().showMessage("Saved "+p.name,4000)

    def export_refs(self):
        if not self.rr:
            raise ValueError("Check a source first.")
        fmt,ok = W.QInputDialog.getItem(self,"Export research","Format",["HTML","Text","JSON with notes and cards"],0,False)
        if not ok:
            return
        listing = bibliography(self.rr)
        if fmt=="HTML":
            body = '<!doctype html><meta charset="utf-8"><title>'+self.heading4+'</title><style>body{max-width:44em;margin:3em auto;line-height:2}p{padding-left:2em;text-indent:-2em;margin:0}</style><h1>'+self.heading4+"</h1>"+listing
            self.save_text4("Export bibliography","References.html",body)
        elif fmt=="Text":
            self.save_text4("Export bibliography","References.txt",self.heading4+"\n\n"+plain_cite(listing))
        else:
            items = [dict(reference=r,source=self.cite_sources[r["id"]],
                          cards=[c for c in self.cards4 if c["source_id"]==r["id"]]) for r in self.rr]
            self.save_text4("Export research","Research.json",json.dumps(dict(style=self.style4.currentText(),items=items),indent=2,ensure_ascii=False))

    def export_cards(self):
        lines = ["# Research cards"]
        for r in self.filtered_cards:
            lines.extend(["","## "+r["title"],r["stage"]+" · "+(r["project"] or "Independent"),"",
                          r["body"],"",r["annotation"],"",r["source"] or "",r["locator"],r["tags"]])
        self.save_text4("Export visible cards","Research-cards.md","\n".join(lines))
