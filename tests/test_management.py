"""v0.6.0 tests. All data and certificates are temporary."""
from __future__ import annotations
from datetime import date,datetime
import io
import json
import os
from pathlib import Path
import sqlite3
from contextlib import closing
import tempfile
import time
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PIL import Image
from docx import Document
from studyos import academic as A, materials as M, calendar6 as cal, schema, writing, documents
from studyos.app import make_application,MainWindow
from studyos.store import Store,SCHEMA
from studyos.lan import Endpoint,send_batch,receive_batch
from studyos.exchange import Session
from studyos.research4 import add_pdf,save_source
from studyos.courses6 import CourseForm
from studyos.library6 import FileForm,FindAll
from studyos.ui import AssignmentDialog
from studyos.board import CardEditor
from studyos.qt import QtCore as C
from test_v4 import Workspace


def module(s,c):
    return M.save_item(s,"modules",dict(course_id=c,title="Packet routing",week=3,detail="Lab"))


def reading(s,c,m,done=10):
    return M.save_item(s,"readings",dict(course_id=c,module_id=m,title="Internet protocols",author="Jones",
                section="Chapter 2",completed=done,total=60,finished=0,due_date="2027-03-14"))


def document(s,c,data=b"sample",m=None):
    return M.save_document(s,dict(course_id=c,module_id=m,name="Lecture.txt",category="Lecture",tags="quizzes"),data=data)[0]


class Bytes:
    def __init__(self):
        self.data = io.BytesIO()

    def sendall(self,data):
        self.data.write(data)

    def recv(self,length):
        return self.data.read(min(4096,length))


class Management(Workspace):
    def test_real_v5_upgrade(self):
        path = self.base/"db5.sqlite3"
        db = sqlite3.connect(path)
        schema.configure(db)
        with db:
            schema.upgrade_v5(db,SCHEMA,True)
            db.execute("INSERT INTO courses(name,term) VALUES('History','Spring 2027')")
            db.execute("INSERT INTO sources(title,course_id) VALUES('Source',1)")
            db.execute("""INSERT INTO source_pdfs(source_id,name,sha256,size,content)
                        VALUES(1,'prior.pdf',study_digest(?),4,?)""",(b"file",b"file"))
            writing.save(db,dict(title="Earlier paper",draft="Keep this"))
        db.close()
        s = Store(path)
        self.assertEqual(A.query(s,"SELECT name FROM terms")[0]["name"],"Spring 2027")
        self.assertIsNotNone(s.get("courses",1)["term_id"])
        self.assertEqual(M.file_bytes(s,M.all_files(s)[0]),b"file")
        self.assertEqual(s.get("papers",1)["draft"],"Keep this")
        self.assertEqual(len(A.query(s,"SELECT * FROM paper_revisions")),1)
        with closing(sqlite3.connect(next(path.parent.glob("before-v9-*")))) as old, old:
            self.assertEqual(old.execute("PRAGMA user_version").fetchone()[0],5)
        old.close()
        self.assertEqual(schema.changes(Store(path))["schema"],8)

    def test_course_module_reading_and_term(self):
        s = self.a
        t = M.save_term(s,"Spring","2027-01-04","2027-04-10")
        c = s.create("courses",dict(name="Networks",term_id=t,term="Spring",email="staff@example.edu"))
        self.assertRaises(ValueError,M.save_term,s,"Bad","2027-04-10","2027-03-01")
        M.save_term(s,"Spring 2027","2027-01-04","2027-04-12",t)
        self.assertEqual(s.get("courses",c)["term"],"Spring 2027")
        m = module(s,c)
        r = A.query(s,"SELECT * FROM modules")[0]
        note = M.lecture(s,r)
        self.assertEqual(note,M.lecture(s,r))
        s.update("notes",note,dict(body="Lecture transcript"))
        self.assertRaises(ValueError,reading,s,c,m,61)
        reading(s,c,m,60)
        self.assertEqual(A.query(s,"SELECT finished FROM readings")[0]["finished"],1)
        document(s,c,m=m)
        other = s.create("courses",dict(name="Security"))
        M.save_item(s,"modules",dict(r,course_id=other),m)
        self.assertEqual(s.get("notes",note)["course_id"],other)
        self.assertEqual(M.all_files(s)[0]["course_id"],other)
        self.exchange()
        self.assertEqual(self.b.list("notes")[0]["body"],"Lecture transcript")
        self.assertEqual(self.b.list("courses")[0]["email"],"staff@example.edu")
        self.assertEqual(A.query(self.b,"SELECT completed FROM readings")[0]["completed"],60)
        self.assertEqual(self.exchange()["received"],0)

    def test_syllabus_and_duplicates(self):
        s = self.a
        c = s.create("courses",dict(name="Math"))
        text = "Feb 3, 2027 — Essay\nTest due 12/1\nBad 2027-02-30\n2027-01-04 Quiz\n"
        rows = M.suggest_deadlines(text,2027)
        self.assertEqual(rows,[("Essay","2027-02-03"),("Test","2027-12-01"),("Quiz","2027-01-04")])
        values = dict(name="Math.txt",course_id=c,category="Syllabus")
        self.assertRaises(ValueError,M.save_document,s,values,None,b"data",[("bad","not-a-date")])
        self.assertEqual(M.all_files(s),[])
        key,count = M.save_document(s,values,None,text.encode(),rows[:2])
        self.assertEqual(count,2)
        self.assertEqual(M.save_document(s,values,key,None,rows)[1],1)
        self.assertEqual(len(s.list("assignments")),3)

    def test_calendar_roundtrip(self):
        c = self.a.create("courses",{"name":"Math"})
        self.a.create("assignments",dict(title="Test, unit 2",course_id=c,due_date="2027-02-03"))
        A.execute(self.a,"INSERT INTO blocks(course_id,title,day,start,minutes) VALUES(?,'Practice','2027-02-05','21:15',75)",(c,))
        raw,count = cal.payload(self.a,c)
        self.assertEqual(count,2)
        rows,skips = cal.parse(raw)
        self.assertFalse(skips)
        self.assertEqual(cal.import_selected(self.a,c,rows),0)
        self.assertEqual(cal.import_selected(self.b,None,rows),2)
        self.assertEqual(cal.import_selected(self.b,None,rows),0)
        self.assertEqual(self.b.list("assignments")[0]["title"],"Test, unit 2")
        b = A.query(self.b,"SELECT * FROM blocks")[0]
        self.assertEqual((b["start"],b["minutes"]),("21:15",75))

    def test_recurring_and_timed_calendar(self):
        data = b"""BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:one
SUMMARY:Lessons
DTSTART:20270101T120000Z
RRULE:FREQ=WEEKLY
END:VEVENT
BEGIN:VEVENT
UID:two
SUMMARY:Seminar
DTSTART:20270101T150000Z
DTEND:20270101T161500Z
END:VEVENT
BEGIN:VTODO
UID:three
SUMMARY:Submit paper
DUE;VALUE=DATE:20270102
END:VTODO
END:VCALENDAR"""
        rows,skipped = cal.parse(data)
        self.assertEqual(skipped,1)
        self.assertEqual(rows[0]["minutes"],75)
        self.assertEqual(rows[1]["day"],"2027-01-02")

    def test_all_files_and_verified_restore(self):
        c,a,_,src = self.seed()
        p = self.base/"file.txt"
        p.write_text("example")
        self.a.attach(a,p)
        pdf = self.base/"file.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%%EOF")
        add_pdf(self.a,src,pdf)
        document(self.a,c,b"nested")
        backup = self.base/"full.sqlite3"
        self.a.backup(backup)
        self.b.restore(backup)
        self.assertCountEqual([M.file_bytes(self.b,r) for r in M.all_files(self.b)],
                              [b"example",pdf.read_bytes(),b"nested"])
        with closing(sqlite3.connect(backup)) as db, db:
            db.execute("UPDATE library_files SET content=?",(b"broken",))
        db.close()
        self.b.create("notes",dict(title="Keep"))
        self.assertRaises(ValueError,self.b.restore,backup)
        self.assertEqual(self.b.list("notes")[0]["title"],"Keep")

    def test_tampered_transfer_and_retry(self):
        document(self.a,None,b"data"*180000)
        x,y = Session(self.a,"B"),Session(self.b,"A")
        offer = x.offer(y.meta)
        y.offer(x.meta)
        stream = Bytes()
        send_batch(stream,offer)
        raw = stream.data.getvalue()
        for broken,error in [(raw[:-100],ConnectionError),(raw[:-1]+b"!",ValueError)]:
            stream.data = io.BytesIO(broken)
            with tempfile.TemporaryDirectory() as folder:
                self.assertRaises(error,receive_batch,stream,y,folder)
            self.assertFalse(M.all_files(self.b))
        stream.data = io.BytesIO(raw)
        with tempfile.TemporaryDirectory() as folder:
            good = receive_batch(stream,y,folder)
            y.process(good,False)
            self.assertFalse(M.all_files(self.b))
            y.process(good,True)
        self.assertEqual(M.file_bytes(self.b,M.all_files(self.b)[0]),b"data"*180000)

    def test_corrupt_local_file_detected(self):
        document(self.a,None)
        A.execute(self.a,"UPDATE library_files SET content=?",(b"broken",))
        self.assertRaises(ValueError,Session,self.a,"B")
        self.assertRaises(ValueError,self.a.backup,self.base/"broken.sqlite3")

    def test_tls_files_both_ways_backups_and_deletion(self):
        c,a,_,source = self.seed()
        p = self.base/"file.dat"
        p.write_bytes(b"ab"*350000)
        key = self.a.attach(a,p)
        pdf = self.base/"research.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%%EOF")
        add_pdf(self.a,source,pdf)
        document(self.b,None,b"other side")
        left,right = Endpoint(self.a),Endpoint(self.b)
        for e in (left,right):
            self.addCleanup(e.stop)
            e.start("127.0.0.1",False)
        right.pair(left.invite(),left.location)
        def sync():
            for _ in range(100):
                if not left.gate.locked():
                    break
                time.sleep(.02)
            return right.sync(left.id,left.location)
        sync()
        for s in (self.a,self.b):
            self.assertCountEqual([M.file_bytes(s,r) for r in M.all_files(s)],
                                  [p.read_bytes(),pdf.read_bytes(),b"other side"])
            self.assertTrue(list(s.path.parent.glob("before-sync-*.sqlite3")))
        self.assertEqual(sync(),{"sent":0,"received":0,"conflicts":0})
        self.a.delete_attachment(key)
        sync()
        self.assertEqual(len(M.all_files(self.b)),2)
        self.assertEqual(len(list(self.b.path.parent.glob("before-sync-*.sqlite3"))),2)


class Interface(Workspace):
    @classmethod
    def setUpClass(cls):
        cls.app = make_application([])

    def setUp(self):
        super().setUp()
        self.c,self.aid,_,self.source = self.seed()
        self.key = module(self.a,self.c)
        self.w = MainWindow(self.a)
        self.w.show()
        self.addCleanup(self.w.close)
        self.app.processEvents()

    def test_courses_and_lecture(self):
        self.w.navigate("Courses")
        ui = self.w.pages["Courses"]
        ui.reveal(self.c)
        form = CourseForm(ui,ui.course)
        form.inputs["hours"].setText("Monday")
        form.save()
        self.assertEqual(self.a.get("courses",self.c)["hours"],"Monday")
        ui.lecture()
        note = self.w.pages["Notes"]
        self.assertIn("Week 3",note.title.text())
        note.fields["body"].setPlainText("Synchronous packet")
        self.w.navigate("Documents")
        dialog = FindAll(self.w)
        dialog.query.setText("synchronous")
        dialog.run()
        dialog.open()
        self.assertEqual(self.w.current,"Notes")
        self.assertEqual(note.fields["body"].toPlainText(),"Synchronous packet")

    def test_assignment_rubric_in_studio(self):
        dialog = AssignmentDialog(self.w,self.a,self.a.get("assignments",self.aid))
        dialog.rubric.setPlainText("Argument 80, grammar 20")
        self.a.update("assignments",self.aid,dialog.values())
        card = CardEditor(self.w,next(r for r in A.cards(self.a) if r["id"]==self.aid))
        self.assertIn("Argument",card.rubric.toPlainText())
        self.w.navigate("Writing")
        pg = self.w.pages["Writing"]
        pg.create_paper("Essay",dict(title="Draft",course_id=self.c,assignment_id=self.aid))
        self.assertIn("grammar 20",pg.brief.toPlainText())

    def test_pdf_docx_preview_and_search(self):
        self.w.navigate("Documents")
        lib = self.w.pages["Documents"]
        lib.show_for(self.c)
        path = self.base/"paper.pdf"
        documents.export(dict(title="Schedule",draft="2027-02-02 Orion project",rich="[]",citations="{}",style="APA 7"),path)
        d = FileForm(lib,path.name,path.read_bytes(),True)
        self.assertEqual(d.suggestions.rowCount(),1, repr(M.extract(path.name,path.read_bytes())))
        d.suggestions.item(0,0).setCheckState(C.Qt.Checked)
        d.save()
        lib.refresh()
        self.assertEqual(lib.viewer.currentIndex(),1)
        self.assertIsNotNone(lib.pix)
        self.assertEqual(len(self.a.list("assignments",search="Orion")),1)
        self.assertIn("files",[x[0] for x in M.search(self.a,"Orion")])
        doc = Document()
        doc.add_paragraph("Chapter on metamorphosis")
        target = self.base/"reading.docx"
        doc.save(target)
        d = FileForm(lib,target.name,target.read_bytes())
        d.save()
        lib.show_for(key=("library_files",d.key))
        self.assertIn("metamorphosis",lib.text.toPlainText())
        dialog = FindAll(self.w)
        dialog.query.setText("metamorphosis")
        dialog.run()
        dialog.open()
        self.assertEqual(lib.current["id"],d.key)

    def test_scanned_syllabus(self):
        self.w.navigate("Documents")
        lib = self.w.pages["Documents"]
        lib.show_for(self.c)
        raw = io.BytesIO()
        Image.new("RGB",(80,80),"white").save(raw,"PDF")
        d = FileForm(lib,"scanned.pdf",raw.getvalue(),True)
        self.assertEqual(d.suggestions.rowCount(),0)
        d.add_row("Oral exam","2027-01-18")
        d.suggestions.item(0,0).setCheckState(C.Qt.Checked)
        d.save()
        lib.refresh()
        self.assertEqual(len(self.a.list("assignments",search="Oral exam")),1)
        self.assertIsNotNone(lib.pix)


class DuplicatePdf(Workspace):
    def test_two_independent_copies_of_one_source_pdf(self):
        source = save_source(self.a,{"title":"Synchronized source"})
        self.exchange()
        pdf = self.base/"same.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%%EOF")
        add_pdf(self.a,source,pdf)
        add_pdf(self.b,self.b.list("sources")[0]["id"],pdf)
        self.assertEqual(self.exchange(),dict(sent=0,received=0,conflicts=0))
        self.assertEqual(len(M.all_files(self.a)),1)
        A.execute(self.b,"DELETE FROM source_pdfs")
        self.exchange()
        self.assertEqual(len(M.all_files(self.a)),0)
        add_pdf(self.a,source,pdf)
        self.exchange()
        self.assertEqual(len(M.all_files(self.b)),1)
