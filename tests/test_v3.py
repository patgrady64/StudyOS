"""Regression checks for v0.3. All data is temporary."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import uuid

from studyos import academic as A, schema
from studyos.store import Store, SCHEMA

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")


def sample(store,course,**kw):
    data = dict(course_id=course,title="Chapter notes",kind="Reading",status="Not started",
                due_date="2027-01-31",priority="Normal",detail="",project_id=None,
                lane_id=A.lanes(store)[0]["id"],checklist='[[true, "Outline"]]',
                labels="Unit 1",links="",card_notes="",estimate=25,manual_minutes=5)
    data.update(kw)
    return data


class AcademicTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.db = Store(self.folder/"db.sqlite3")
        self.course = self.db.create("courses",{"name":"History"})

    def legacy(self,version=2):
        path = self.folder/f"old{version}.sqlite3"
        db = sqlite3.connect(path)
        db.executescript(SCHEMA)
        db.execute("INSERT INTO courses(id,name) VALUES(22,'English')")
        db.execute("INSERT INTO assignments(id,course_id,title) VALUES(4,22,'Paper')")
        db.execute("INSERT INTO notes(title,body,assignment_id) VALUES('Evidence','Keep this',4)")
        db.execute("INSERT INTO attachments(assignment_id,name,size,content) VALUES(4,'sample',3,?)",(b'abc',))
        if version==1:
            db.executescript("DROP TABLE study_sessions; DROP TABLE flashcards;")
        else:
            db.execute("INSERT INTO flashcards(course_id,front,back,due) VALUES(22,'q','a','2027-01-01')")
            db.execute("INSERT INTO study_sessions(course_id,day,seconds) VALUES(22,'2027-01-01',60)")
        db.execute(f"PRAGMA user_version={version}")
        db.commit()
        db.close()
        return path

    def test_legacy_migration(self):
        for v in (1,2):
            path = self.legacy(v)
            store = Store(path)
            self.assertEqual(store.get("assignments",4)["course_id"],22)
            self.assertEqual(store.list("notes")[0]["body"],"Keep this")
            self.assertEqual(len(A.query(store,"SELECT * FROM flashcards")),v-1)
            self.assertEqual(len(A.query(store,"SELECT * FROM study_sessions")),v-1)
            self.assertEqual(A.query(store,"SELECT sha256 FROM attachments")[0]["sha256"],hashlib.sha256(b"abc").hexdigest())
            before = schema.changes(store)
            self.assertEqual(before,schema.changes(Store(path)))
            self.assertEqual(len(list(self.folder.glob("before-v9-*"))),v)
            for rec in before["records"]:
                self.assertEqual(uuid.UUID(rec["current"]["uid"]).version,4)

    def test_legacy_restore(self):
        path = self.legacy()
        safety = self.db.restore(path)
        self.assertEqual(self.db.get("courses",22)["name"],"English")
        self.db.restore(safety)
        self.assertEqual(self.db.get("courses",self.course)["name"],"History")

    def test_malformed_restore_keeps_data(self):
        path = self.legacy()
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DROP TABLE attachments")
        with self.assertRaises(ValueError):
            self.db.restore(path)
        self.assertEqual(self.db.get("courses",self.course)["name"],"History")

    def test_rollback_on_migration_error(self):
        path = self.legacy()
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE categories(id INTEGER)")
        with self.assertRaises(sqlite3.DatabaseError):
            Store(path)
        with closing(sqlite3.connect(path)) as db, db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],2)
            self.assertFalse(db.execute("SELECT name FROM sqlite_master WHERE name='lanes'").fetchone())

    def test_journal_and_reused_key(self):
        store = self.db
        key = store.create("notes",dict(title="One"))
        store.update("notes",key,dict(body="Two"))
        store.delete("notes",key)
        store.create("notes",dict(title="Three"))
        rows = [x for x in schema.changes(store)["records"] if x["event"]["entity"]=="notes"]
        self.assertEqual([x["event"]["revision"] for x in rows],[1,2,3,1])
        self.assertTrue(rows[2]["current"]["deleted"])
        self.assertNotEqual(rows[2]["current"]["uid"],rows[3]["current"]["uid"])
        self.assertFalse(schema.changes(store,rows[-1]["event"]["seq"])["records"])

    def test_attachment_reference_and_cascade(self):
        path = self.folder/"attachment"
        path.write_bytes(b"note")
        key = self.db.create("assignments",dict(title="One"))
        self.db.attach(key,path)
        payload = schema.changes(self.db)
        json.dumps(payload)
        row = next(r for r in payload["records"] if r["event"]["entity"]=="attachments")
        self.assertNotIn("content",row["data"])
        self.assertIn("assignment_uuid",row["data"])
        self.assertEqual(row["data"]["sha256"],hashlib.sha256(b"note").hexdigest())
        self.db.delete("assignments",key)
        self.assertTrue(any(r["event"]["entity"]=="attachments" and r["current"]["deleted"]
                            for r in schema.changes(self.db,payload["cursor"])["records"]))

    def test_recurrence_and_drag(self):
        store = self.db
        keys = A.save_card(store,sample(store,self.course),cadence="Monthly",count=3)
        dates = [a["due_date"] for a in A.cards(store)]
        self.assertEqual(dates,["2027-01-31","2027-02-28","2027-03-31"])
        self.assertEqual(A.cards(store)[1]["manual_minutes"],0)
        A.move(store,keys[2],A.lanes(store)[0]["id"],keys[0])
        self.assertEqual([a["id"] for a in A.cards(store)],[keys[2],keys[0],keys[1]])
        A.move(store,keys[0],A.lanes(store)[3]["id"])
        self.assertEqual(store.get("assignments",keys[0])["status"],"Completed")
        self.assertEqual(len(store.due()),2)

    def test_custom_column_sync(self):
        s = self.db
        c = A.execute(s,"INSERT INTO lanes(name,status,position) VALUES('Edit','In progress',5)")
        a = s.create("assignments",dict(title="Essay"))
        A.move(s,a,c)
        self.assertEqual(A.cards(s)[0]["column_id"],c)
        s.update("assignments",a,{"status":"Completed"})
        self.assertEqual(A.cards(s)[0]["column_id"],A.lanes(s)[3]["id"])
        A.execute(s,"UPDATE assignments SET archived=1 WHERE id=?",(a,))
        s.update("assignments",a,{"status":"Not started"})
        self.assertFalse(A.cards(s)[0]["archived"])

    def test_project_and_planner(self):
        s = self.db
        p = A.execute(s,"INSERT INTO projects(name,course_id) VALUES('Paper',?)",(self.course,))
        k = A.save_card(s,sample(s,self.course,project_id=p))[0]
        A.execute(s,"INSERT INTO blocks(title,day,start,minutes,assignment_id,course_id) VALUES('Review','2027-01-01','11:30',30,?,?)",(k,self.course))
        s.update("assignments",k,{"course_id":None})
        self.assertIsNone(A.cards(s)[0]["project_id"])
        self.assertIsNone(A.query(s,"SELECT course_id FROM blocks")[0]["course_id"])

    def test_grades(self):
        s = self.db
        first,second = A.save_card(s,sample(s,self.course),cadence="Weekly",count=2)
        A.record_mark(s,first,self.course,None,17,20,1)
        course = s.get("courses",self.course)
        rows = s.list("assignments")
        self.assertAlmostEqual(A.grade(course,[],rows)[0],90)
        self.assertAlmostEqual(A.gpa(s),3.7)
        value,needed = A.scenario(course,[],rows,second,80,70,0,None,90)
        self.assertAlmostEqual(value,88)
        self.assertAlmostEqual(needed,72)
        self.assertIsNone(s.get("assignments",second)["earned"])
        self.assertRaises(ValueError,A.record_mark,s,second,self.course,None,10,0,0)
        self.assertRaises(ValueError,A.parse_scale,"90 A 4")

    def test_weights_and_credit_hours(self):
        s = self.db
        first,second = A.save_card(s,sample(s,self.course),cadence="Weekly",count=2)
        cats = [A.execute(s,"INSERT INTO categories(course_id,name,weight) VALUES(?,?,?)",(self.course,str(w),w)) for w in [25,75]]
        A.execute(s,"UPDATE courses SET weighted=1,credits=4,scale='80 A 4\n0 F 0'")
        A.record_mark(s,first,self.course,cats[0],8,10,0)
        self.assertAlmostEqual(A.gpa(s),4)
        A.record_mark(s,second,self.course,cats[1],90,100,0)
        self.assertAlmostEqual(A.grade(s.get("courses",self.course),A.query(s,"SELECT * FROM categories"),s.list("assignments"))[0],87.5)
        other = s.create("courses",dict(name="Art"))
        k = s.create("assignments",dict(course_id=other,title="Piece"))
        A.record_mark(s,k,other,None,0,10,0)
        self.assertAlmostEqual(A.gpa(s),16/7)


class DesktopTest(unittest.TestCase):
    def test_new_pages(self):
        from studyos.app import MainWindow, make_application
        from studyos.board import CardEditor
        app = make_application([])
        with TemporaryDirectory() as tmp:
            s = Store(Path(tmp)/"preview.sqlite3")
            c = s.create("courses",dict(name="Math"))
            w = MainWindow(s)
            w.navigate("StudyBoard")
            board = w.pages["StudyBoard"]
            editor = CardEditor(w,course=c,when=date.today().isoformat())
            editor.name.setText("Sample")
            editor.add_check("Read")
            editor.save()
            board.refresh()
            self.assertEqual(board.decks[0].count(),1)
            board.scope.setCurrentIndex(1)
            self.assertEqual(board.decks[0].count(),1)
            board.search.setText("missing")
            self.assertEqual(board.decks[0].count(),0)
            board.search.clear()
            w.navigate("Planner")
            p = w.pages["Planner"]
            for i,n in [(2,7),(0,3),(1,7)]:
                p.mode.setCurrentIndex(i)
                self.assertEqual(p.grid.columnCount(),n)
            w.navigate("Grades")
            self.assertEqual(w.pages["Grades"].grid.rowCount(),1)
            w.navigate("Focus")
            f = w.pages["Focus"]
            f.course.setCurrentIndex(1)
            f.work.setCurrentIndex(1)
            f.start()
            f.pause()
            f.accum = 60
            f.finish()
            self.assertEqual(A.cards(s)[0]["seconds"],60)
            w.close()
            app.processEvents()
