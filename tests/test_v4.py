"""Offline release tests. Two temporary workspaces and IPv4 loopback only."""
from __future__ import annotations
import hashlib
import json
import os
import sqlite3
import ssl
import tempfile
import time
from pathlib import Path
import unittest

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from studyos.store import Store,SCHEMA
from studyos import academic as A, schema
from studyos.research4 import (save_source,duplicate,add_pdf,references,STYLES,
                                plain_cite,EvidenceSheet,SourceSheet)
from studyos.exchange import Session,plan,snapshot
from studyos.lan import Endpoint,unpack_invite,address


class Workspace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.a = Store(self.base/"A"/"studyos.sqlite3")
        self.b = Store(self.base/"B"/"studyos.sqlite3")

    def exchange(self):
        x,y = Session(self.a,"B"),Session(self.b,"A")
        left,right = x.offer(y.meta),y.offer(x.meta)
        x.process(right,False)
        y.process(left,True)
        return x.process(right,True)

    def seed(self):
        a = self.a
        c = a.create("courses",{"name":"Digital history"})
        t = a.create("assignments",dict(title="Essay",course_id=c,due_date="2027-01-05"))
        p = A.execute(a,"INSERT INTO projects(course_id,anchor_id,name) VALUES(?,?,?)",(c,t,"Essay board"))
        lane = A.execute(a,"INSERT INTO lanes(name,status,position) VALUES('Edit','In progress',4)")
        task = a.create("assignments",dict(title="Read",course_id=c))
        A.execute(a,"UPDATE assignments SET project_id=? WHERE id=?",(p,task))
        A.move(a,task,lane)
        s = save_source(a,dict(title="An article",source_type="Journal article",author="Chen, Rae",
            course_id=c,assignment_id=t,site="Magazine",year="2026",credibility="High",doi="10.1/sample"))
        A.execute(a,"INSERT INTO research_cards(source_id,project_id,title,annotation) VALUES(?,?,?,?)",(s,p,"Finding","Supports claim"))
        return c,t,p,s


class TestResearch(Workspace):
    def test_upgrade_three_keeps_uids(self):
        path = self.base/"legacy.sqlite3"
        db = sqlite3.connect(path)
        schema.configure(db)
        with db:
            schema.upgrade_legacy(db,SCHEMA,True)
            db.execute("INSERT INTO sources(title,tags,notes) VALUES('Older','local','Keep')")
        uid = db.execute("SELECT uid FROM identities WHERE entity='sources'").fetchone()[0]
        db.close()
        store = Store(path)
        self.assertEqual(A.query(store,"SELECT uid FROM identities WHERE entity='sources'")[0]["uid"],uid)
        self.assertEqual(store.list("sources")[0]["notes"],"Keep")
        self.assertEqual(len(list(self.base.glob("before-v9-*"))),1)
        self.assertEqual(A.query(store,"PRAGMA user_version")[0]["user_version"],9)

    def test_matching(self):
        self.assertTrue(duplicate({"doi":"https://doi.org/10.4/A"},{"doi":"DOI: 10.4/a"}))
        self.assertTrue(duplicate({"url":"http://www.example.org/doc/#intro"},{"url":"https://example.org/doc"}))
        self.assertTrue(duplicate({"title":"The cat!"},{"title":"THE CAT"}))
        self.assertFalse(duplicate({"title":"A","year":"2020"},{"title":"A","year":"2022"}))

    def test_pdf_storage_and_guard(self):
        s = save_source(self.a,{"title":"Text","source_type":"Book"})
        pdf = self.base/"test.pdf"
        pdf.write_bytes(b"not a PDF")
        self.assertRaises(ValueError,add_pdf,self.a,s,pdf)
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
        add_pdf(self.a,s,pdf)
        self.assertRaises(ValueError,add_pdf,self.a,s,pdf)
        self.assertRaises(sqlite3.IntegrityError,self.a.delete,"sources",s)
        backup = self.base/"backup.sqlite3"
        self.a.backup(backup)
        self.b.restore(backup)
        self.assertEqual(A.query(self.b,"SELECT content FROM source_pdfs")[0]["content"],pdf.read_bytes())


class TestExchange(Workspace):
    def test_related_records_and_repeat(self):
        self.seed()
        self.b.create("courses",dict(name="Second course"))
        self.b.create("notes",dict(title="Local",body="A local edit"))
        stats = self.exchange()
        self.assertGreater(stats["sent"],4)
        self.assertEqual(stats["received"],2)
        self.assertEqual(self.a.list("notes")[0]["body"],"A local edit")
        s = self.b.list("sources")[0]
        self.assertEqual(s["course_name"],"Digital history")
        self.assertEqual(s["assignment_title"],"Essay")
        self.assertEqual(A.query(self.b,"SELECT annotation FROM research_cards")[0]["annotation"],"Supports claim")
        self.assertEqual(self.exchange(),dict(sent=0,received=0,conflicts=0))
        self.b.update("sources",s["id"],dict(notes="Revised"))
        self.assertEqual(self.exchange()["received"],1)
        self.assertEqual(self.a.list("sources")[0]["notes"],"Revised")
        self.assertTrue(list(self.b.path.parent.glob("before-sync-*")))

    def test_pause_and_resolve(self):
        k = self.a.create("notes",dict(title="Shared",body="Initial"))
        self.exchange()
        b = self.b.list("notes")[0]["id"]
        self.a.update("notes",k,dict(body="Left"))
        self.b.update("notes",b,dict(body="Right"))
        self.assertEqual(self.exchange()["conflicts"],1)
        self.assertEqual(self.a.list("notes")[0]["body"],"Left")
        self.assertEqual(self.b.list("notes")[0]["body"],"Right")
        A.execute(self.a,"UPDATE sync_conflicts SET choice='theirs'")
        self.assertEqual(self.exchange()["received"],1)
        self.assertEqual(self.a.list("notes")[0]["body"],"Right")
        self.assertEqual(A.query(self.b,"SELECT * FROM sync_conflicts"),[])

    def test_deleted_and_resurrected(self):
        k = self.a.create("notes",dict(title="X"))
        self.exchange()
        self.a.delete("notes",k)
        self.b.update("notes",self.b.list("notes")[0]["id"],dict(title="Keep"))
        self.assertEqual(self.exchange()["conflicts"],1)
        A.execute(self.a,"UPDATE sync_conflicts SET choice='theirs'")
        self.exchange()
        self.assertEqual(self.a.list("notes")[0]["title"],"Keep")
        self.a.delete("notes",self.a.list("notes")[0]["id"])
        self.exchange()
        self.assertEqual(self.b.list("notes"),[])
        self.assertEqual(self.exchange()["sent"],0)

    def test_local_attachment_cannot_disappear(self):
        k = self.a.create("assignments",dict(title="Lab"))
        self.exchange()
        path = self.base/"lab.txt"
        path.write_text("Preserve")
        self.b.attach(self.b.list("assignments")[0]["id"],path)
        self.a.delete("assignments",k)
        self.assertRaises(ValueError,self.exchange)
        self.assertEqual(A.query(self.b,"SELECT content FROM attachments")[0]["content"],b"Preserve")

    def test_reject_missing_or_modified_record(self):
        self.seed()
        x,y = Session(self.a,"B"),Session(self.b,"A")
        offer = x.offer(y.meta)
        y.offer(x.meta)
        self.assertRaises(ValueError,y.process,{},True)
        key = next(iter(offer))
        offer[key] = [offer[key][0],None]
        self.assertRaises(ValueError,y.process,offer,True)
        self.assertFalse(self.b.list("courses"))

    def test_manual_address_and_expiry(self):
        self.assertRaises(ValueError,address,"example.org:443")
        self.assertRaises(ValueError,address,"192.168.1.3:99999")
        server = Endpoint(self.a)
        self.addCleanup(server.stop)
        server.start("127.0.0.1",False)
        code = server.invite()
        dest,token = unpack_invite("studyos://pair?at="+server.location+"&code="+code,"")
        self.assertEqual(dest[1],server.port)
        server.deadline = time.monotonic()-1
        self.assertFalse(server.valid_code(token))

    def test_tls_pair_both_directions_and_revoke(self):
        left,right = Endpoint(self.a),Endpoint(self.b)
        for e in (left,right):
            self.addCleanup(e.stop)
            e.start("127.0.0.1",False)
        token = left.invite()
        wrong = ("A" if token[0]!="A" else "B")+token[1:]
        self.assertRaises(ValueError,right.pair,wrong,left.location)
        self.assertFalse(left.known())
        self.assertEqual(right.pair(token,left.location),left.id)
        self.assertFalse(left.valid_code(token.replace("-","")))
        self.assertIn(right.id,left.known())
        self.assertIn(left.id,Endpoint(self.b).known())
        self.seed()
        self.b.create("notes",dict(title="Remote note"))
        self.assertEqual(right.sync(left.id,left.location)["sent"],1)
        self.assertEqual(self.a.list("notes")[0]["title"],"Remote note")
        self.assertEqual(self.b.list("sources")[0]["title"],"An article")
        for _ in range(100):
            if not left.gate.locked():
                break
            time.sleep(.02)
        self.assertEqual(left.sync(right.id,right.location)["sent"],0)
        left.forget(right.id)
        self.assertNotIn(right.id,left.known())
        self.assertRaises(ValueError,left.sync,right.id,right.location)


class TestInterface(Workspace):
    @classmethod
    def setUpClass(cls):
        from studyos.app import make_application
        cls.app = make_application([])

    def test_citations(self):
        data = [dict(id=1,title="Networks",source_type="Book",year="2024",author="Park, Lane",publisher="Books"),
                dict(id=2,title="<Demo>",source_type="Journal article",year="2023",author="Allen, Marie",journal="Test",doi="10.1/demo")]
        apa,mla,ieee = [references(data,style,{"1":"9"}) for style in STYLES]
        self.assertEqual(apa[0]["id"],2)
        self.assertIn("&lt;Demo&gt;",apa[0]["reference"])
        self.assertEqual(apa[1]["citation"],"(Park, 2024, p. 9)")
        self.assertEqual(mla[1]["citation"],"(Park 9)")
        self.assertEqual(ieee[0]["citation"],"[1, p. 9]")
        self.assertEqual(ieee[1]["citation"],"[2]")
        self.assertIn("doi: 10.1/demo",ieee[1]["reference"])

    def test_dialog_contrast(self):
        from studyos.app import MainWindow
        from studyos.board import CardEditor
        from studyos.ui import AssignmentDialog
        from studyos.qt import QtWidgets as W,QtGui as G
        def luminance(color):
            def lum(c):
                return c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4
            return sum(k*lum(v) for k,v in zip((.2126,.7152,.0722),color.getRgbF()[:3]))
        win = MainWindow(self.a)
        for dlg in (AssignmentDialog(win,self.a),CardEditor(win)):
            dlg.show()
            self.app.processEvents()
            for widget,a,b in [(dlg,G.QPalette.Window,G.QPalette.WindowText)]+[
                 (w,G.QPalette.Base,G.QPalette.Text) for w in dlg.findChildren(W.QLineEdit) if w.isEnabled() and w.isVisible()]:
                bg,fg = [luminance(widget.palette().color(c)) for c in (a,b)]
                self.assertGreater(bg,.72)
                self.assertGreaterEqual((bg+.05)/(fg+.05),4.5)
            dlg.reject()
        win.close()

    def test_research_and_sync_panels(self):
        from studyos.app import MainWindow
        from studyos.sync_ui import SyncWindow,qr_pixmap
        self.seed()
        win = MainWindow(self.a)
        win.navigate("Research")
        desk = win.pages["Research"]
        for index in (0,1,2,3,0):
            desk.tabs4.setCurrentIndex(index)
        self.assertEqual(desk.sources4.count(),1)
        self.assertEqual(desk.lanes[0].count(),1)
        self.assertEqual(len(desk.rr),1)
        self.assertFalse(qr_pixmap("studyos://pair?at=127.0.0.1:6000").isNull())
        for dlg in (SourceSheet(desk,desk.library4[0]),EvidenceSheet(desk,desk.cards4[0]),SyncWindow(win)):
            dlg.reject()
        win.close()
