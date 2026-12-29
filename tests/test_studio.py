"""Release tests. All databases, pairing keys and documents are temporary."""
from __future__ import annotations

from pathlib import Path
import os
import sqlite3
from contextlib import closing
import time
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

from docx import Document
from PySide6.QtTest import QTest
from studyos import writing as m, documents, schema, academic as A
from studyos.store import Store, SCHEMA
from studyos.lan import Endpoint, interfaces
from studyos.app import make_application, MainWindow
from studyos.studio import RevisionHistory, PaperSetup, DraftLibrary
from studyos.sync_ui import SyncWindow
from studyos.qt import QtCore as C, QtGui as G
from studyos.research4 import save_source
from test_v4 import Workspace


def drafts(store,key):
    with store.connection() as db:
        return [m.version(db,key,r["id"])["draft"] for r in m.history(db,key)]


class PaperTests(Workspace):
    def test_upgrade4_preserves_draft_and_recovery(self):
        path = self.base/"previous.sqlite3"
        db = sqlite3.connect(path)
        schema.configure(db)
        text = "A <literal> and an ampersand &\n\nDo not interpret as HTML."
        with db:
            schema.upgrade_v4(db,SCHEMA,True)
            db.execute("INSERT INTO courses(name) VALUES('Biology')")
            db.execute("INSERT INTO papers(title,outline,draft,course_id) VALUES('Old','Original',?,1)",(text,))
        uid = db.execute("SELECT uid FROM identities WHERE entity='papers'").fetchone()[0]
        db.close()
        upgraded = Store(path)
        with upgraded.connection() as db:
            p = m.read(db,1)
            self.assertEqual(p["uid"],uid)
            self.assertEqual(p["draft"],text)
            self.assertEqual(p["outline"],"Original")
            self.assertEqual(p["course_id"],1)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],9)
        self.assertEqual(drafts(Store(path),1),[text])
        backup, = self.base.glob("before-v9-*")
        with closing(sqlite3.connect(backup)) as db, db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],4)
        db.close()
        self.b.restore(backup)
        self.assertEqual(drafts(self.b,1),[text])

    def test_invalid_write_rolls_back_both(self):
        p = self.a.create("papers",dict(title="Keep",draft="Original"))
        with self.assertRaises(ValueError):
            self.a.update("papers",p,dict(rich='[["Body",[["Wrong",0,""]]]]'))
        self.assertEqual(drafts(self.a,p),["Original"])
        self.assertEqual(self.a.get("papers",p)["rich"],"[]")
        self.assertRaises(ValueError,m.unpack,"not-a-revision!!")

    def test_independent_workspace_ids_and_no_repeat(self):
        self.b.create("papers",dict(title="Local"))
        c,t,_,_ = self.seed()
        p = self.a.create("papers",dict(title="Shared",assignment_id=t,course_id=c,draft="Original"))
        self.exchange()
        other, = self.b.list("papers",search="Shared")
        self.assertNotEqual(p,other["id"])
        self.assertEqual(other["assignment_title"],"Essay")
        self.assertEqual(drafts(self.b,other["id"]),["Original"])
        self.b.update("papers",other["id"],dict(draft="Another",goal=42))
        self.assertEqual(self.exchange()["received"],2)
        self.assertEqual(self.a.get("papers",p)["goal"],42)
        self.assertEqual(drafts(self.a,p),["Another","Original"])
        self.assertEqual(self.exchange(),dict(sent=0,received=0,conflicts=0))

    def test_choose_winner_retains_both_histories(self):
        key = self.a.create("papers",dict(title="Draft",draft="Start"))
        self.exchange()
        self.a.update("papers",key,dict(draft="First"))
        self.b.update("papers",key,dict(draft="Second"))
        self.assertEqual(self.exchange()["conflicts"],1)
        A.execute(self.a,"UPDATE sync_conflicts SET choice='theirs'")
        self.assertEqual(self.exchange()["conflicts"],0)
        for s in (self.a,self.b):
            self.assertEqual(s.get("papers",key)["draft"],"Second")
            self.assertCountEqual(drafts(s,key),["Start","First","Second"])

    def test_choice_invalidated_after_edit(self):
        key = self.a.create("papers",dict(title="Draft",draft="Start"))
        self.exchange()
        self.a.update("papers",key,dict(draft="First"))
        self.b.update("papers",key,dict(draft="Second"))
        self.exchange()
        A.execute(self.a,"UPDATE sync_conflicts SET choice='mine'")
        self.b.update("papers",key,dict(draft="Further changes"))
        self.assertEqual(self.exchange()["conflicts"],1)
        self.assertEqual(self.b.get("papers",key)["draft"],"Further changes")

    def test_restricted_interfaces(self):
        with patch("ifaddr.get_adapters",side_effect=PermissionError()):
            self.assertEqual(interfaces(),["127.0.0.1"])

    def test_word_count(self):
        self.assertEqual(m.word_count("  word-count  don’t \n hello,   ...  世界  "),4)


class StudioTests(Workspace):
    @classmethod
    def setUpClass(cls):
        cls.app = make_application([])

    def setUp(self):
        super().setUp()
        self.c,self.t,_,self.source = self.seed()
        A.execute(self.a,"UPDATE assignments SET detail='Write a comparison' WHERE id=?",(self.t,))
        self.win = MainWindow(self.a)
        self.win.show()
        self.win.navigate("Writing")
        self.pg = self.win.pages["Writing"]
        self.app.processEvents()
        self.addCleanup(self.cleanup_window)

    def cleanup_window(self):
        self.pg.timer.stop()
        self.pg.dirty = False
        self.win.close()
        self.win.deleteLater()
        self.app.processEvents()

    def create(self,kind="Blank"):
        self.pg.create_paper(kind,dict(title="Test paper",course_id=self.c,assignment_id=self.t,goal=1000))
        return self.pg.record_id

    def test_setup_and_templates(self):
        for name,sections in m.TEMPLATES.items():
            form = PaperSetup(self.pg)
            form.name.setText(name)
            form.kind.setCurrentText(name)
            form.links.assignment.setCurrentIndex(form.links.assignment.findData(self.t))
            form.apply()
            self.assertIn("Write a comparison",self.pg.brief.toPlainText())
            self.assertEqual(self.pg.record["course_id"],self.c)
            for heading,_ in sections:
                self.assertIn(heading,self.pg.draft.toPlainText())
                self.assertIn(heading,self.pg.outline.toPlainText())
            form.close()
        self.assertEqual(len(self.a.list("papers")),4)

    def test_timer_navigation_restore_and_duplicate(self):
        key = self.create()
        p = self.pg
        p.instructions.setPlainText("Do this first")
        p.rubric.setPlainText("Evidence 40 points")
        p.draft.insertPlainText("First two")
        QTest.qWait(1250)
        self.assertFalse(p.dirty)
        self.assertEqual(self.a.get("papers",key)["draft"],"First two")
        self.assertEqual(p.progress.value(),2)
        p.draft.insertPlainText(" more")
        self.win.navigate("Notes")
        self.win.navigate("Writing")
        self.assertEqual(p.draft.toPlainText(),"First two more")
        dialog = RevisionHistory(p)
        dialog.items.setCurrentRow(1)
        self.assertEqual(dialog.view.toPlainText(),"First two")
        p.restore(dialog.data)
        self.assertEqual(p.draft.toPlainText(),"First two")
        self.assertEqual(p.rubric.toPlainText(),"Evidence 40 points")
        self.assertIn("First two more",drafts(self.a,key))
        p.make_copy()
        self.assertNotEqual(p.record_id,key)
        self.assertEqual(p.instructions.toPlainText(),"Do this first")
        dialog.close()

    def test_archive_reopen(self):
        key = self.create()
        with patch("studyos.studio.confirm",return_value=True):
            self.pg.archive()
        self.assertTrue(self.a.get("papers",key)["archived"])
        browser = DraftLibrary(self.pg)
        browser.archive.setChecked(True)
        browser.open_selected()
        self.assertEqual(self.pg.record_id,key)
        self.assertFalse(self.pg.record["archived"])

    def test_two_local_writers(self):
        key = self.create()
        self.pg.draft.insertPlainText("Still typing")
        self.a.update("papers",key,dict(draft="Other window"))
        self.assertTrue(self.pg.flush())
        self.assertCountEqual([d["draft"] for d in self.a.list("papers")],["Still typing","Other window"])

    def test_rich_text_survives_sync(self):
        key = self.create()
        d = self.pg.draft
        d.setPlainText("Title\nList one\nList two\nBold body")
        d.moveCursor(G.QTextCursor.Start)
        d.paragraph_style("Heading 2")
        cur = d.textCursor()
        cur.setPosition(6)
        cur.setPosition(23,G.QTextCursor.KeepAnchor)
        d.setTextCursor(cur)
        d.paragraph_style("Number")
        d.moveCursor(G.QTextCursor.End)
        d.moveCursor(G.QTextCursor.StartOfBlock,G.QTextCursor.KeepAnchor)
        for f in (1,2,4):
            d.toggle(f)
        self.assertTrue(self.pg.flush())
        self.exchange()
        blocks = m.blocks_of(self.b.get("papers",key))
        self.assertEqual([b[0] for b in blocks],["Heading 2","Number","Number","Body"])
        self.assertEqual(blocks[-1][1][0][1],7)
        self.pg.refresh()
        self.assertEqual(d.data(),blocks)

    def test_citations_order_typing_and_removed_source(self):
        save_source(self.a,dict(title="Second",author="Fox, Rae",year="2023",source_type="Book"))
        key = self.create()
        p = self.pg
        p.draft.insertPlainText("Evidence")
        p.page.setText("9")
        p.cite()
        self.assertIn("(Chen, 2026, p. 9)",p.draft.toPlainText())
        QTest.keyClicks(p.draft," and more")
        p.results.setCurrentRow(1)
        p.cite()
        p.draft.insertPlainText(" after.")
        p.style.setCurrentText("IEEE")
        self.assertEqual(p.draft.toPlainText(),"Evidence [1, p. 9] and more [2] after.")
        p.draft.moveCursor(G.QTextCursor.Start)
        p.cite()
        self.assertEqual(p.draft.toPlainText(),"[1]Evidence [2, p. 9] and more [1] after.")
        self.assertEqual(p.refs.toPlainText().count("Second"),1)
        self.assertTrue(p.flush())
        self.a.delete("sources",self.source)
        p.refresh()
        p.style.setCurrentText("MLA 9")
        self.assertIn("Works Cited",p.refs.toPlainText())
        self.assertIn("(Chen 9)",p.draft.toPlainText())
        p.draft.clear()
        self.assertTrue(p.flush())
        self.assertEqual(self.a.get("papers",key)["citations"],"{}")

    def test_all_export_formats(self):
        self.create()
        p = self.pg
        p.scope.setCurrentText("Research cards")
        self.assertIn("Supports claim",p.detail.toPlainText())
        p.draft.insertPlainText("Résumé and text")
        p.draft.selectAll()
        p.draft.toggle(1)
        p.draft.moveCursor(G.QTextCursor.End)
        p.page.setText("42")
        p.cite()
        p.rubric.setPlainText("DO NOT EXPORT")
        p.outline.setPlainText("Private outline")
        self.assertTrue(p.flush())
        for ext in documents.EXPORTS:
            path = self.base/("Paper"+ext)
            documents.export(p.record,path)
            if ext==".pdf":
                self.assertTrue(path.read_bytes().startswith(b"%PDF-"))
                self.assertGreater(path.stat().st_size,1500)
                continue
            if ext==".docx":
                d = Document(path)
                text = "\n".join(para.text for para in d.paragraphs)
                self.assertTrue(d.paragraphs[1].runs[0].bold)
                self.assertTrue(d.paragraphs[-2].paragraph_format.page_break_before)
            else:
                text = path.read_text(encoding="utf-8")
                if ext==".md":
                    self.assertIn("**Résumé and text**",text)
            for x in ["Test paper","Résumé and text","(Chen, 2026, p. 42)","References","An article"]:
                self.assertIn(x,text)
            self.assertNotIn("DO NOT EXPORT",text)
            self.assertNotIn("Private outline",text)

    def test_encrypted_sync_review_and_keep_both(self):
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
        key = self.create()
        self.pg.draft.insertPlainText("First version")
        self.pg.cite()
        self.pg.flush()
        sync()
        self.assertEqual(self.b.get("papers",key)["citations"],self.pg.record["citations"])
        self.a.update("papers",key,dict(draft="Left version"))
        self.b.update("papers",key,dict(draft="Right version"))
        self.assertEqual(sync()["conflicts"],1)
        dialog = SyncWindow(self.win)
        dialog.endpoint = left
        dialog.refresh_devices(right.id)
        self.assertIn("Left version",dialog.left.toPlainText())
        self.assertIn("Right version",dialog.right.toPlainText())
        self.assertFalse(dialog.both.isHidden())
        for _ in range(100):
            if not left.gate.locked():
                break
            time.sleep(.02)
        dialog.keep_both()
        self.assertEqual(sync()["conflicts"],0)
        for store in (self.a,self.b):
            self.assertCountEqual([r["draft"] for r in store.list("papers")],["Left version","Right version"])
            self.assertIn("Right version",drafts(store,key))
            self.assertIn("Left version",drafts(store,key))
        self.assertEqual(sync(),dict(sent=0,received=0,conflicts=0))
        dialog.reject()

    def test_undo_and_replace_citation(self):
        self.create()
        p = self.pg
        d = p.draft
        d.insertPlainText("Lead")
        p.cite()
        d.undo()
        self.assertTrue(p.flush())
        self.assertEqual(d.toPlainText(),"Lead")
        p.cite()
        cur = d.textCursor()
        cur.setPosition(6)
        cur.setPosition(9,G.QTextCursor.KeepAnchor)
        d.setTextCursor(cur)
        QTest.keyClicks(d,"replacement")
        self.assertTrue(p.flush())
        self.assertEqual(p.record["draft"],"Lead replacement")
        self.assertEqual(p.record["citations"],"{}")

    def test_deleted_citation_and_paste_after_field(self):
        self.create()
        p = self.pg
        d = p.draft
        p.cite()
        mime = C.QMimeData()
        mime.setText(" After the field")
        d.insertFromMimeData(mime)
        self.assertTrue(p.flush())
        self.assertEqual(p.record["draft"],"(Chen, 2026) After the field")
        d.moveCursor(G.QTextCursor.Start)
        QTest.keyClick(d,C.Qt.Key_Delete)
        self.assertTrue(p.flush())
        self.assertEqual(p.record["draft"]," After the field")
        self.assertNotIn("An article",p.refs.toPlainText())
