"""Exercise learning features with isolated workspaces, real SQLite, Qt and loopback TLS."""
from datetime import date, datetime, timedelta, timezone
import random
import sqlite3
from contextlib import closing
import time
import uuid

from test_v4 import Workspace
from studyos import exam as E, schema
from studyos.academic import query
from studyos.exchange import Session, digest
from studyos.lan import Endpoint
from studyos.store import Store, SCHEMA


def unique():
    return str(uuid.uuid4())


def seed(s):
    c = s.create("courses",dict(name="Networks",code="NET"))
    d = E.save_deck(s,"Unit 1",c)
    rows = [("Resolve names","DNS","Names"),("Lease addresses","DHCP","Services"),
            ("Transfer mail","SMTP","Mail"),("IPv4 bits","32","Addresses")]
    E.import_cards(s,rows,d)
    a = s.create("assignments",dict(title="Midterm",kind="Exam",course_id=c,
        due_date=(date.today()+timedelta(days=10)).isoformat()))
    return c,d,a


def run_quiz(s,seconds=0,uid=None,stamp=None):
    questions = E.questions(E.cards(s),E.MODES[1],4,rng=random.Random(43))
    for i, q in enumerate(questions):
        q["response"] = "  "+q["back"].lower()+"   " if i else "wrong"
        q["confidence"] = 4
    return E.finish(s,uid or unique(),"Practice",E.MODES[1],questions,seconds,65,
                    E.decks(s)[0]["uid"],E.exams(s)[0]["uid"],stamp)


class TestStudyData(Workspace):
    def test_upgrade_v6_card_schedule_and_identity(self):
        source = self.base/"previous.sqlite3"
        with closing(sqlite3.connect(source)) as db, db:
            schema.configure(db)
            schema.upgrade_v6(db,SCHEMA,True)
            db.execute("INSERT INTO flashcards(front,back,interval,due) VALUES('Q','A',8,'2026-08-04')")
            uid = db.execute("SELECT uid FROM identities WHERE entity='flashcards'").fetchone()[0]
        db.close()
        s = Store(source)
        old, = E.cards(s,E.UNFILED)
        self.assertEqual((old["uid"],old["due"],old["interval"],old["seen"]),(uid,"2026-08-04",8,0))
        backup, = self.base.glob("before-v8-*")
        with closing(sqlite3.connect(backup)) as db, db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],6)
        db.close()
        E.review(s,uid,True,5)
        self.assertEqual(E.cards(s)[0]["interval"],16)
        self.assertEqual(len(E.cards(Store(source))),1)

    def test_csv_utf8_quoted_multiline_repeat_and_rollback(self):
        path = self.base/"input.csv"
        path.write_text('\ufeffQuestion,Answer,Topic\r\n"IP, v4",32,Adrés\r\n"two\r\nlines","say ""hi""",Names\r\nIP,4,Abc\r\nip,4,X\r\n',encoding="utf8", newline="")
        rows = E.read_csv(path)
        self.assertEqual(rows[1],("two\nlines",'say "hi"',"Names"))
        d = E.save_deck(self.a,"My cards")
        self.assertEqual(E.import_cards(self.a,rows,d),(3,1))
        self.assertEqual(E.import_cards(self.a,rows,d),(0,4))
        with self.assertRaises(ValueError):
            E.import_cards(self.a,[("new","card",""),("incomplete","","")],d)
        self.assertEqual(len(E.cards(self.a,d)),3)
        path.write_text("first,x\nbroken,\n",encoding="utf8")
        with self.assertRaisesRegex(ValueError,"line 2"):
            E.read_csv(path)
        path.write_text("foo,bar\n",encoding="utf8")
        self.assertEqual(E.read_csv(path),[("foo","bar","")])

    def test_deck_course_and_unfiled(self):
        c,d,_ = seed(self.a)
        another = self.a.create("courses",{"name":"Security"})
        with self.assertRaises(ValueError):
            E.save_deck(self.a," unit   1 ",c)
        E.save_deck(self.a,"Renamed",another,d)
        self.assertEqual(len(E.cards(self.a,d,another)),4)
        self.assertEqual(len(E.cards(self.a,d,c)),0)
        E.remove(self.a,"decks",d)
        self.assertEqual(len(E.cards(self.a,E.UNFILED,another)),4)
        self.assertEqual(E.decks(self.a),[])

    def test_review_replay_and_weakness_window(self):
        E.save_card(self.a,"Question","Expected reply","Basics")
        one, = E.cards(self.a)
        stamp = datetime(2027,1,1,12,tzinfo=timezone.utc)
        uid = unique()
        first = E.review(self.a,one["uid"],False,1,uid,stamp)
        self.assertEqual(first,E.review(self.a,one["uid"],False,1,uid,stamp))
        with self.assertRaises(ValueError):
            E.review(self.a,one["uid"],True,1,uid,stamp)
        self.assertTrue(E.cards(self.a)[0]["weak"])
        for i in (5,4,2,3,1):
            E.review(self.a,one["uid"],True,5,when=stamp+timedelta(days=i))
        one, = E.cards(self.a)
        self.assertEqual((one["interval"],one["due"],one["seen"],one["weak"]),(16,"2027-01-22",6,False))
        E.review(self.a,one["uid"],True,2,when=stamp+timedelta(days=6))
        self.assertTrue(E.cards(self.a)[0]["weak"])
        E.remove(self.a,"flashcards",one["id"])
        with self.assertRaises(ValueError):
            E.review(self.a,one["uid"],False,1)

    def test_varied_questions_and_distinct_choices(self):
        E.save_card(self.a,"What is one?","First")
        pool = E.cards(self.a)
        self.assertEqual(E.questions(pool,"Mixed",10)[0]["kind"],"Written")
        with self.assertRaises(ValueError):
            E.questions(pool,"Multiple choice",1)
        with self.assertRaises(ValueError):
            E.questions(pool,"Written",1,True)
        E.save_card(self.a,"What is one?","1")
        E.save_card(self.a,"What is two?","Second")
        E.save_card(self.a,"What is three?","Third")
        pool = E.cards(self.a)
        rows = E.questions(pool,"Multiple choice",100)
        self.assertEqual(len({r["uid"] for r in rows}),4)
        for q in rows:
            self.assertIn(q["back"],q["options"])
            self.assertEqual(len(q["options"]),len(set(q["options"])))
            if q["front"] == "What is one?":
                self.assertFalse({"First","1"} <= set(q["options"]))
        self.assertEqual([q["kind"] for q in E.questions(pool,"Mixed",2)],list(E.MODES[:2]))

    def test_attempt_retry_scoring_and_persistent_snapshot(self):
        _,d,a = seed(self.a)
        uid,stamp = unique(),E.utc_stamp()
        key = run_quiz(self.a,60,uid,stamp)
        self.assertEqual(run_quiz(self.a,60,uid,stamp),key)
        result, = E.history(self.a)
        self.assertEqual((result["score"],result["percent"],result["timed_out"],result["elapsed_s"]),(3,75,1,60))
        self.assertEqual(len(E.questions(E.cards(self.a),"Written",10,True)),1)
        for r in E.cards(self.a):
            self.assertEqual(r["seen"],1)
            E.remove(self.a,"flashcards",r["id"])
        E.remove(self.a,"decks",d)
        self.a.delete("assignments",a)
        self.assertEqual(E.history(self.a),[result])

    def test_countdown_plans_guide_and_planner(self):
        c,d,a = seed(self.a)
        exam, = E.active_exams(self.a,c)
        due = date.fromisoformat(exam["due_date"])
        self.assertEqual(E.countdown(exam,due),"Today")
        self.assertEqual(E.countdown(exam,due-timedelta(days=1)),"1 day left")
        self.assertEqual(E.countdown(exam,due+timedelta(days=1)),"1 day ago")
        card = E.cards(self.a)[0]
        E.review(self.a,card["uid"],False,2)
        pool = E.cards(self.a)
        today, = E.make_plan(exam,pool,5,due)
        self.assertEqual(today["count"],len(pool))
        self.assertEqual(E.make_plan(exam,pool,5,due+timedelta(days=1)),[])
        rows = E.make_plan(exam,pool,5)
        self.assertEqual(len({r["day"] for r in rows}),5)
        self.assertEqual(rows[-1]["day"],(due-timedelta(days=1)).isoformat())
        self.assertIn(card["front"],rows[0]["notes"])
        self.assertIn(card["front"],E.guide("Unit 1",pool).split("REVIEW FIRST")[1].split("\n\n")[0])
        scope = E.decks(self.a)[0]["uid"]
        self.assertEqual(E.publish_plan(self.a,exam,rows,"17:30",30,scope),5)
        self.assertEqual(E.publish_plan(self.a,exam,rows,"18:30",40,scope),0)
        self.assertEqual(len(query(self.a,"SELECT id FROM blocks WHERE assignment_id=? AND start='17:30'",(a,))),5)
        self.a.update("assignments",a,dict(status="Completed"))
        self.assertEqual(E.active_exams(self.a),[])
        self.assertEqual(len(E.exams(self.a)),1)

    def test_backup_restore_history_and_bad_snapshot(self):
        seed(self.a)
        E.review(self.a,E.cards(self.a)[0]["uid"],True,4)
        run_quiz(self.a)
        path = self.base/"full.sqlite3"
        self.a.backup(path)
        self.b.restore(path)
        self.assertEqual(E.history(self.b),E.history(self.a))
        self.assertEqual(E.cards(self.b),E.cards(self.a))
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE attempts SET items='[]'")
        db.close()
        with self.assertRaises(ValueError):
            self.b.restore(path)
        self.assertEqual(E.history(self.b),E.history(self.a))


class TestStudySync(Workspace):
    def test_dropped_acknowledgement_retry_does_not_recount(self):
        seed(self.a)
        self.exchange()
        card = E.cards(self.a)[0]
        E.review(self.a,card["uid"],True,4)
        run_quiz(self.a)
        run_quiz(self.b,90)
        x,y = Session(self.a,"B"),Session(self.b,"A")
        left,right = x.offer(y.meta),y.offer(x.meta)
        x.process(right,False)
        y.process(left,True)
        # Simulate losing the successful response before A can commit.
        self.assertEqual(len(E.history(self.a)),1)
        self.assertEqual(len(E.history(self.b)),2)
        self.assertEqual(self.exchange(),dict(sent=0,received=1,conflicts=0))
        self.assertEqual(self.exchange(),dict(sent=0,received=0,conflicts=0))
        for s in (self.a,self.b):
            self.assertEqual(len(E.history(s)),2)
            self.assertEqual(len(query(s,"SELECT id FROM review_events")),1)
            self.assertEqual(next(r["seen"] for r in E.cards(s) if r["uid"]==card["uid"]),3)

    def test_card_and_deck_edits_do_not_erase_history(self):
        _,d,_ = seed(self.a)
        self.exchange()
        card = E.cards(self.a)[0]
        E.save_card(self.a,"Reworded","New answer",deck_id=d,key=card["id"])
        E.save_deck(self.a,"Edited deck",card["course_id"],d)
        run_quiz(self.b)
        E.review(self.b,card["uid"],True,4)
        self.assertEqual(self.exchange()["conflicts"],0)
        for s in (self.a,self.b):
            current = next(r for r in E.cards(s) if r["uid"]==card["uid"])
            self.assertEqual((current["seen"],current["front"],current["deck"]),(2,"Reworded","Edited deck"))
            old = next(q for q in E.history(s)[0]["questions"] if q["uid"]==card["uid"])
            self.assertEqual((old["front"],old["back"]),(card["front"],card["back"]))

    def test_loopback_two_offline_reviews_and_attempts(self):
        left,right = Endpoint(self.a),Endpoint(self.b)
        for e in (left,right):
            self.addCleanup(e.stop)
            e.start("127.0.0.1",False)
        self.assertEqual(right.pair(left.invite(),left.location),left.id)
        def sync(src,dst):
            for _ in range(100):
                if not src.gate.locked() and not dst.gate.locked():
                    break
                time.sleep(.02)
            return src.sync(dst.id,dst.location)
        seed(self.a)
        # Force local primary keys to differ across the two installations.
        self.b.create("courses",{"name":"Local"})
        E.save_deck(self.b,"Z other")
        E.save_card(self.b,"Other","Other")
        self.assertEqual(sync(right,left)["conflicts"],0)
        a,b = [E.decks(s)[0] for s in (self.a,self.b)]
        self.assertNotEqual(a["id"],b["id"])
        self.assertEqual(a["uid"],b["uid"])
        self.assertEqual(b["course"],"Networks")
        card = E.cards(self.a,a["id"])[0]
        base = datetime.now(timezone.utc)-timedelta(days=2)
        for n,s in enumerate((self.a,self.b)):
            E.review(s,card["uid"],True,3+n,when=base+timedelta(days=n))
            deck = E.decks(s)[0]
            questions = E.questions(E.cards(s,deck["id"]),"Written",4)
            for q in questions:
                q["response"] = q["back"]
            E.finish(s,unique(),"Networks","Written",questions,n*120,40,deck["uid"],E.exams(s)[0]["uid"])
        self.assertEqual(sync(left,right),dict(sent=2,received=2,conflicts=0))
        for x,y in ((right,left),(left,right)):
            self.assertEqual(sync(x,y),dict(sent=0,received=0,conflicts=0))
        for s in (self.a,self.b):
            result = next(r for r in E.cards(s) if r["uid"]==card["uid"])
            self.assertEqual((result["seen"],result["interval"]),(4,2))
            self.assertEqual(result["due"],(base.date()+timedelta(days=3)).isoformat())
            self.assertEqual(len(query(s,"SELECT id FROM review_events")),2)
            self.assertEqual(sorted(r["limit_s"] for r in E.history(s,a["uid"])),[0,120])
            self.assertEqual({r["exam_uid"] for r in E.history(s)},{E.exams(s)[0]["uid"]})

    def test_equal_timestamps_and_concurrent_plan(self):
        seed(self.a)
        self.exchange()
        card = E.cards(self.a)[0]
        stamp = datetime(2027,1,1,tzinfo=timezone.utc)
        for s,remembered in ((self.a,True),(self.b,False)):
            exam = E.exams(s)[0]
            E.publish_plan(s,exam,E.make_plan(exam,E.cards(s),3),"18:00",30,E.decks(s)[0]["uid"])
            E.review(s,card["uid"],remembered,3,when=stamp)
        self.assertEqual(self.exchange(),dict(sent=1,received=1,conflicts=0))
        for s in (self.a,self.b):
            self.assertEqual(len(query(s,"SELECT id FROM blocks")),3)
        get = lambda s: next(r for r in E.cards(s) if r["uid"]==card["uid"])
        self.assertEqual(get(self.a)["interval"],get(self.b)["interval"])
        self.assertEqual(get(self.b)["seen"],2)
        self.assertEqual(self.exchange(),dict(sent=0,received=0,conflicts=0))

    def test_delete_on_one_device_history_on_other(self):
        _,d,_ = seed(self.a)
        self.exchange()
        for card in E.cards(self.a):
            E.remove(self.a,"flashcards",card["id"])
        E.remove(self.a,"decks",d)
        run_quiz(self.b,60)
        E.review(self.b,E.cards(self.b)[0]["uid"],True,5)
        self.assertEqual(self.exchange()["conflicts"],0)
        self.assertEqual(E.cards(self.b),[])
        self.assertEqual(E.history(self.a)[0]["score"],3)
        self.assertEqual(self.exchange(),dict(sent=0,received=0,conflicts=0))

    def test_invalid_attempt_rejected_before_writing(self):
        seed(self.a)
        run_quiz(self.a)
        x,y = Session(self.a,"B"),Session(self.b,"A")
        left = x.offer(y.meta)
        y.offer(x.meta)
        uid = E.history(self.a)[0]["uid"]
        left[uid][1]["items"] = "[]"
        y.remote["hashes"][uid] = digest(left[uid])
        with self.assertRaises(ValueError):
            y.process(left,True)
        self.assertFalse(E.history(self.b))
        self.assertFalse(E.decks(self.b))


class TestStudyUI(Workspace):
    @classmethod
    def setUpClass(cls):
        from studyos.app import make_application
        cls.app = make_application([])

    def setUp(self):
        super().setUp()
        from studyos.app import MainWindow
        from studyos.board import set_key
        self.c,self.d,self.aid = seed(self.a)
        self.w = MainWindow(self.a)
        self.addCleanup(self.w.close)
        self.w.navigate("Exam Prep")
        self.p = self.w.pages["Exam Prep"]
        set_key(self.p.deck,self.d)
        self.app.processEvents()

    def test_deadline_locks_answers_and_submits_once(self):
        from studyos.exam_ui import Practice
        q = E.questions(self.p.pool,"Written",2)
        dlg = Practice(self.p,q,"Midterm","Written",60)
        dlg.show()
        self.app.processEvents()
        dlg.written.setPlainText(q[0]["back"])
        dlg.conf.setCurrentIndex(1)
        dlg.started -= 61
        dlg.written.setPlainText("after deadline")
        dlg.conf.setCurrentIndex(5)
        dlg.tick()
        dlg.complete()
        self.assertFalse(dlg.timer.isActive())
        result, = E.history(self.a)
        self.assertEqual((result["elapsed_s"],result["timed_out"],result["score"]),(60,1,1))
        self.assertEqual(result["questions"][0]["confidence"],1)
        self.assertEqual(result["questions"][1]["response"],"")

    def test_mixed_navigation_and_report(self):
        from studyos.exam_ui import Practice
        q = E.questions(self.p.pool,"Mixed",2)
        dlg = Practice(self.p,q,"Quiz","Mixed")
        dlg.show()
        self.app.processEvents()
        choice = q[0]["options"].index(q[0]["back"])
        dlg.radios[choice].click()
        dlg.conf.setCurrentIndex(5)
        dlg.move(1)
        dlg.written.setPlainText("   "+q[1]["back"].lower())
        dlg.move(-1)
        self.assertTrue(dlg.radios[choice].isChecked())
        self.assertEqual(dlg.conf.currentData(),5)
        dlg.move(1)
        self.assertEqual(dlg.written.toPlainText().strip(),q[1]["back"].lower())
        dlg.complete()
        self.p.deck.setCurrentIndex(0)
        self.p.load()
        self.assertIn("2 of 2 correct",self.p.details.toPlainText())
        self.p.kind.setCurrentIndex(2)
        self.assertEqual(len(self.p.results),0)
        self.p.kind.setCurrentIndex(3)
        self.assertEqual(self.p.results[0]["id"],self.aid)

    def test_guide_planner_review_and_weak_filter(self):
        self.assertEqual(self.p.target()["id"],self.aid)
        self.p.save_guide()
        note, = self.a.list("notes")
        self.assertEqual(note["assignment_id"],self.aid)
        self.assertIn("DNS",note["body"])
        self.p.publish()
        self.p.publish()
        self.assertEqual(len(query(self.a,"SELECT id FROM blocks")),5)
        self.p.manage()
        f = self.w.pages["Flashcards"]
        f.review()
        self.assertFalse(f.good.isEnabled())
        first = f.active["uid"]
        f.reveal()
        f.confidence.setCurrentIndex(0)
        f.rate(False)
        self.assertNotEqual(first,f.active["uid"])
        f.practice()
        self.assertEqual([r["uid"] for r in self.p.weak_cards],[first])
        self.p.weak.setChecked(True)
        self.assertEqual(self.p.count.value(),1)
        self.p.only_weak.setChecked(True)
        self.assertIn(self.p.weak_cards[0]["front"],self.p.guide.toPlainText())

    def test_shortcuts_find_deck_card_and_dashboard_exam(self):
        from studyos.library6 import FindAll
        from studyos.board import set_key
        self.w.navigate("Dashboard")
        self.w.pages["Dashboard"].exam_button.click()
        self.assertEqual(self.p.course.currentData(),self.c)
        self.assertEqual(self.p.target()["id"],self.aid)
        self.assertIsNone(self.p.deck.currentData())
        set_key(self.p.course,None)
        self.assertIsNone(self.p.target())
        for term,kind in (("Unit 1","decks"),("Services","flashcards")):
            dlg = FindAll(self.w)
            dlg.query.setText(term)
            dlg.run()
            self.assertEqual(dlg.matches[0][0],kind)
            dlg.open()
            page = self.w.pages["Flashcards"]
            if kind=="decks":
                self.assertEqual(page.deck.currentData(),self.d)
            else:
                self.assertEqual(page.active["back"],"DHCP")

    def test_schedule_exam_in_assignments(self):
        from unittest.mock import patch
        from studyos.exam_ui import AssignmentDialog
        def enter(d):
            self.assertEqual(d.kind.currentText(),"Exam")
            self.assertTrue(d.has_due.isChecked())
            d.title.setText("Final")
            return True
        with patch.object(AssignmentDialog,"exec",enter):
            self.p.new_exam()
        self.assertEqual(self.p.target()["title"],"Final")
        self.assertEqual(self.p.target()["course_id"],self.c)
        self.assertEqual(self.p.remaining.text(),"7 days left")
        self.assertEqual(len(E.exams(self.a)),2)
