"""Academic Intelligence. Temporary workspaces, real migrations, loopback sync and Qt."""
from datetime import date,timedelta
import sqlite3
from contextlib import closing
import time
from unittest.mock import patch
from uuid import uuid4

from test_v4 import Workspace
from studyos import academic as A, exam as E, insights as I, schema
from studyos.exchange import Session, digest
from studyos.store import SCHEMA, Store
from studyos.lan import Endpoint

TODAY = date(2027,1,2)
DAY = timedelta(days=1)


def seed(s):
    c = s.create("courses",dict(name="Networks",code="NET"))
    k = s.create("assignments",dict(title="Addressing lab",course_id=c,due_date=TODAY.isoformat(),priority="High"))
    A.execute(s,"UPDATE assignments SET estimate=120,manual_minutes=20 WHERE id=?",(k,))
    return c,k


def current(s,today=TODAY):
    a = I.Activity(s,today)
    return (a.daily,a.weekly,a.current,a.longest,a.awards,I.report(a.week()))


class TestIntelligence(Workspace):
    def test_v7_preserves_session_and_backup(self):
        path = self.base/"old.sqlite3"
        with closing(sqlite3.connect(path)) as db, db:
            schema.configure(db)
            schema.upgrade_v7(db,SCHEMA,True)
            db.execute("INSERT INTO study_sessions(day,seconds) VALUES('2027-01-02',119)")
            uid = db.execute("SELECT uid FROM identities WHERE entity='study_sessions'").fetchone()[0]
        db.close()
        s = Store(path)
        r, = I.sessions(s)
        self.assertEqual((r["uid"],r["seconds"],r["origin"],r["subject"]),(uid,119,"Focus",""))
        self.assertEqual(I.Activity(s,TODAY).week()["subjects"][0]["name"],"Unlabeled")
        backup, = self.base.glob("before-v8-*")
        with closing(sqlite3.connect(backup)) as db, db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],7)
        db.close()
        self.assertEqual(len(I.sessions(Store(path))),1)

    def test_idempotent_submission_and_edit(self):
        c,k = seed(self.a)
        uid = str(uuid4())
        key = I.log_session(self.a,TODAY,50,c,k,"Routing","Focus",uid)
        self.assertEqual(key,I.log_session(self.a,TODAY,50,c,k,"Routing","Focus",uid))
        with self.assertRaises(ValueError):
            I.log_session(self.a,TODAY,51,c,k,"Routing","Focus",uid)
        with self.assertRaises(ValueError):
            I.log_session(self.a,TODAY,50,None,k)
        I.annotate(self.a,uid," CIDR ")
        self.assertEqual(I.sessions(self.a)[0]["subject"],"CIDR")
        self.assertEqual(I.Activity(self.a,TODAY).week()["seconds"],50)
        I.remove_session(self.a,uid)
        self.assertFalse(I.Activity(self.a,TODAY).awards)
        with self.assertRaises(ValueError):
            I.log_session(self.a,TODAY,50,c,k,"Routing","Focus",uid)

    def test_goal_history_and_disabled_target(self):
        I.set_goals(self.a,20,60,TODAY-9*DAY)
        I.set_goals(self.a,20,60,TODAY-8*DAY)
        I.set_goals(self.a,40,120,TODAY)
        self.assertEqual(len(I.entries(self.a,"study_goals")),4)
        I.log_session(self.a,TODAY-7*DAY,3600)
        I.log_session(self.a,TODAY-DAY,1200)
        I.log_session(self.a,TODAY,1200)
        a = I.Activity(self.a,TODAY)
        self.assertEqual(a.week(TODAY-7*DAY)["goal"],3600)
        self.assertEqual(a.week()["goal"],7200)
        self.assertEqual(a.week()["met"],1)
        self.assertEqual(len([d for d,title in a.awards if title.startswith("Weekly")]),1)
        I.set_goals(self.a,0,0,TODAY+DAY)
        a = I.Activity(self.a,TODAY+DAY)
        self.assertEqual((a.daily,a.weekly),(0,0))
        self.assertEqual(a.week(TODAY)["goal"],7200)
        for daily,weekly in ((1441,1),(0,10081),(-1,0)):
            with self.assertRaises(ValueError):
                I.set_goals(self.a,daily,weekly)

    def test_sunday_monday_new_year_and_prior_week_to_date(self):
        # Saturday Jan 2, moving back to the preceding Monday.
        monday = TODAY-5*DAY
        for i in (0,1,2,7,8,9):
            I.log_session(self.a,monday-i*DAY,60)
        a = I.Activity(self.a,monday)
        self.assertEqual(a.start,date(2026,12,27))
        self.assertEqual((a.week()["seconds"],a.week()["previous"]),(120,120))
        self.a.set_setting("first_day_of_week","Monday")
        w = I.Activity(self.a,monday).week()
        self.assertEqual(w["start"],monday)
        self.assertEqual((w["seconds"],w["previous"]),(60,60))
        self.assertEqual(w["end"],date(2027,1,3))

    def test_daily_streak_and_milestones_across_gaps(self):
        for i in (12,11,10,9,1,2,3):
            I.log_session(self.a,TODAY-DAY*i,1200)
        I.log_session(self.a,TODAY-DAY,1)
        a = I.Activity(self.a,TODAY)
        self.assertEqual((a.current,a.longest),(3,4))
        self.assertEqual(sum(t=="3-day study streak" for d,t in a.awards),1)
        self.assertIn((TODAY-10*DAY,"1 hour of study"),a.awards)
        self.assertEqual(I.Activity(self.a,TODAY+DAY).current,0)
        self.assertEqual(I.streaks([],TODAY),(0,0))

    def test_productivity_and_exam_time_kept_separate(self):
        c,k = seed(self.a)
        I.log_session(self.a,date.today(),600,c,k,"IP  Addresses")
        I.log_session(self.a,date.today(),300,c,None,"ip addresses")
        E.save_card(self.a,"IPv4 bits","32")
        q = E.questions(E.cards(self.a),"Written",1)
        q[0]["response"] = "32"
        E.finish(self.a,str(uuid4()),"Quiz","Written",q,600,200)
        E.review(self.a,q[0]["uid"],True,4)
        I.add_entry(self.a,"Reflection",date.today(),"Practice subnetting next.")
        w = I.Activity(self.a).week()
        self.assertEqual((w["count"],w["seconds"],w["average"],w["active"]),(2,900,450,1))
        self.assertEqual((w["attempts"],w["correct"],w["remembered"]),(1,1,1))
        self.assertEqual(w["subjects"][0]["seconds"],900)
        self.assertEqual(w["courses"][0]["seconds"],900)
        self.assertIn("Practice subnetting next.",I.report(w))

    def test_workload_peak_excludes_done_counts_logged_time(self):
        c,k = seed(self.a)
        I.log_session(self.a,TODAY,1800,c,k)
        self.a.create("assignments",dict(title="Tomorrow",due_date=(TODAY+DAY).isoformat()))
        self.a.create("assignments",dict(title="Someday"))
        self.a.create("assignments",dict(title="Finished",status="Submitted",due_date=TODAY.isoformat()))
        w = I.workload(self.a,TODAY,7,60,30)
        self.assertEqual((len(w["tasks"]),w["tasks"][0]["id"]),(3,k))
        self.assertEqual((w["tasks"][0]["remaining"],w["days"][0]["available"]),(70,30))
        self.assertEqual((w["peak"],w["total"],w["available"]),(40,100,390))
        self.assertEqual((w["assumed"],w["undated"]),(1,1))
        self.assertEqual(w["days"][-1]["gap"],0)

    def test_overdue_recommended_and_unknown_minutes_visible(self):
        seed(self.a)
        key = self.a.create("assignments",dict(title="Late",due_date=(TODAY-DAY).isoformat()))
        w = I.workload(self.a,TODAY,7,60,45)
        r = w["tasks"][0]
        self.assertEqual((r["id"],r["remaining"]),(key,45))
        self.assertIn("overdue",r["reason"])
        self.assertIn("assumed",r["reason"])
        self.assertEqual(w["days"][0]["count"],2)

    def test_weighted_grade_projection_and_exclusions(self):
        course = dict(weighted=1,target=90)
        cats = [dict(id=1,weight=40),dict(id=2,weight=60)]
        def mark(group,points,earned=None,bonus=0):
            return dict(category_id=group,possible=points,earned=earned,bonus=bonus,archived=0)
        rows = [mark(1,50,38,2),mark(2,200),mark(2,None),mark(None,50)]
        result = I.forecast(course,cats,rows,75)
        self.assertEqual((result["current"],result["projected"]),(80,77))
        self.assertAlmostEqual(result["needed"],100*58/60)
        self.assertEqual((result["remaining"],result["excluded"]),(1,2))
        self.assertIsNone(rows[1]["earned"])
        self.assertIsNone(I.forecast(course,cats,rows[:1])["projected"])

    def test_semester_bounds_grade_and_real_zero(self):
        c,k = seed(self.a)
        term = A.execute(self.a,"INSERT INTO terms(name,begins,ends) VALUES('T','2027-01-01','2027-01-10')")
        A.execute(self.a,"UPDATE courses SET term_id=? WHERE id=?",(term,c))
        A.execute(self.a,"UPDATE assignments SET possible=100 WHERE id=?",(k,))
        passed = self.a.create("assignments",dict(title="Zero",course_id=c,status="Completed"))
        A.execute(self.a,"UPDATE assignments SET possible=100,earned=0 WHERE id=?",(passed,))
        self.a.create("courses",{"name":"Other"})
        I.log_session(self.a,TODAY,600,c)
        I.log_session(self.a,TODAY-2*DAY,600,c)
        semester = I.semester(self.a,term,TODAY,80)
        self.assertEqual((semester["elapsed"],semester["total"],semester["done"]),(20,2,1))
        r, = semester["courses"]
        self.assertEqual((r["seconds"],r["current"],r["projected"],r["needed"]),(600,0,40,180))
        self.assertIsNone(self.a.get("assignments",k)["earned"])
        self.assertEqual(I.semester(self.a,term,TODAY-4*DAY)["elapsed"],0)
        self.assertEqual(I.semester(self.a,term,TODAY+12*DAY)["elapsed"],100)

    def test_backup_restore_and_invalid_history(self):
        I.log_session(self.a,TODAY,60)
        I.set_goals(self.a,1,1,TODAY)
        I.add_entry(self.a,"Milestone",TODAY,"Finished the unit")
        path = self.base/"saved.sqlite3"
        self.a.backup(path)
        self.b.restore(path)
        self.assertEqual(current(self.a),current(self.b))
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE study_history SET body=''")
        db.close()
        with self.assertRaises(ValueError):
            self.b.restore(path)
        self.assertEqual(current(self.a),current(self.b))


class TestIntelligenceSync(Workspace):
    def test_tls_merge_same_day_identical_times_and_repeat(self):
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
        c,k = seed(self.a)
        self.b.create("courses",dict(name="Separate"))
        self.b.create("assignments",dict(title="Independent"))
        I.set_goals(self.a,60,60,TODAY)
        sync(right,left)
        row = next(r for r in self.b.list("assignments") if r["title"]=="Addressing lab")
        self.assertNotEqual((c,k),(row["course_id"],row["id"]))
        I.log_session(self.a,TODAY,1800,c,k,"Routing")
        I.log_session(self.b,TODAY,1800,row["course_id"],row["id"],"Routing")
        I.add_entry(self.a,"Milestone",TODAY,"Lab passed")
        I.add_entry(self.b,"Reflection",TODAY,"Repeat with IPv6")
        self.assertNotIn((TODAY,"1 hour of study"),I.Activity(self.a,TODAY).awards)
        self.assertEqual(sync(left,right),dict(sent=2,received=2,conflicts=0))
        for x,y in ((right,left),(left,right)):
            self.assertEqual(sync(x,y),dict(sent=0,received=0,conflicts=0))
        self.assertEqual(current(self.a),current(self.b))
        for s in (self.a,self.b):
            a = I.Activity(s,TODAY)
            self.assertEqual((a.week()["seconds"],a.week()["count"]),(3600,2))
            self.assertEqual(len(a.journal),2)
            self.assertIn((TODAY,"1 hour of study"),a.awards)
            self.assertEqual(sum("Daily goal met" in t for d,t in a.awards),1)
            self.assertEqual(sum("Weekly goal met" in t for d,t in a.awards),1)
            self.assertEqual({(r["course"],r["assignment"]) for r in a.sessions},{("Networks","Addressing lab")})

    def test_concurrent_targets_replay_with_identical_timestamp(self):
        I.set_goals(self.a,30,90,TODAY,"2027-01-02T11:00:00+00:00")
        I.set_goals(self.b,40,120,TODAY,"2027-01-02T11:00:00+00:00")
        self.exchange()
        self.assertEqual(current(self.a),current(self.b))
        self.assertEqual(len(I.entries(self.b,"study_goals")),4)
        I.set_goals(self.b,50,300,TODAY,"2027-01-02T13:40:00+00:00")
        self.exchange()
        self.assertEqual(current(self.a)[:2],(50,300))
        self.assertEqual(self.exchange(),dict(sent=0,received=0,conflicts=0))

    def test_lost_confirmation_retry_merges_streak(self):
        I.log_session(self.a,TODAY-2*DAY,1200)
        self.exchange()
        I.log_session(self.a,TODAY,1200)
        I.log_session(self.b,TODAY-DAY,1200)
        x,y = Session(self.a,"B"),Session(self.b,"A")
        left,right = x.offer(y.meta),y.offer(x.meta)
        x.process(right,False)
        y.process(left,True)
        self.assertEqual(len(I.sessions(self.a)),2)
        self.assertEqual(self.exchange(),dict(sent=0,received=1,conflicts=0))
        self.assertEqual(self.exchange(),dict(sent=0,received=0,conflicts=0))
        self.assertEqual(current(self.a),current(self.b))
        self.assertEqual(I.Activity(self.a,TODAY).current,3)
        self.assertEqual(I.Activity(self.b,TODAY).week()["seconds"],3600)

    def test_correction_and_deletion_recompute_both_ends(self):
        I.log_session(self.a,TODAY,3600)
        self.exchange()
        uid = I.sessions(self.b)[0]["uid"]
        I.annotate(self.b,uid,"Python")
        self.exchange()
        self.assertIn("Python",I.report(I.Activity(self.a,TODAY).week()))
        I.remove_session(self.a,uid)
        self.exchange()
        self.assertEqual(current(self.a),current(self.b))
        self.assertEqual(I.Activity(self.b,TODAY).awards,[])

    def test_merged_session_preserves_course_removal(self):
        c,k = seed(self.a)
        I.log_session(self.a,TODAY,60,c,k)
        self.exchange()
        self.a.delete("assignments",k)
        self.a.delete("courses",c)
        self.exchange()
        record, = I.sessions(self.b)
        self.assertIsNone(record["assignment_id"])
        self.assertIsNone(record["course_id"])
        self.assertEqual(record["seconds"],60)

    def test_reject_invalid_duration_transactionally(self):
        seed(self.a)
        I.log_session(self.a,TODAY,60)
        x,y = Session(self.a,"B"),Session(self.b,"A")
        left = x.offer(y.meta)
        y.offer(x.meta)
        uid = I.sessions(self.a)[0]["uid"]
        left[uid][1]["seconds"] = 0
        y.remote["hashes"][uid] = digest(left[uid])
        with self.assertRaises(ValueError):
            y.process(left,True)
        self.assertEqual(I.sessions(self.b),[])
        self.assertFalse(self.b.list("courses"))


class TestInsightsUI(Workspace):
    @classmethod
    def setUpClass(cls):
        from studyos.app import make_application
        cls.app = make_application([])

    def setUp(self):
        super().setUp()
        from studyos.app import MainWindow
        self.c,self.k = seed(self.a)
        self.w = MainWindow(self.a)
        self.addCleanup(self.w.close)
        self.w.resize(1152,770)
        self.w.show()
        self.w.navigate("Insights")
        self.p = self.w.pages["Insights"]
        self.app.processEvents()

    def test_focus_recommendation_and_timer(self):
        self.p.next_btn.click()
        f = self.w.pages["Focus"]
        self.assertEqual((f.course.currentData(),f.work.currentData()),(self.c,self.k))
        f.subject.setEditText("Routing")
        f.start()
        f.pause()
        f.accum = 80
        self.w.navigate("Insights")
        with self.assertRaises(ValueError):
            self.p.focus(self.p.tasks[0])
        f.finish()
        f.finish()
        self.assertEqual(self.p.week["seconds"],80)
        self.assertEqual(self.p.week["subjects"][0]["name"],"Routing")
        self.assertEqual(self.p.tasks[0]["remaining"],99)

    def test_manual_log_report_export_and_history(self):
        from studyos.study import LogTime
        from studyos.qt import QtWidgets as W
        d = LogTime(self.p,self.c,self.k)
        d.minutes.setValue(35)
        d.subject.setEditText("Addressing")
        d.save()
        d.save()
        I.add_entry(self.a,"Reflection",date.today(),"Nice work")
        self.p.refresh()
        self.p.tabs.setCurrentIndex(1)
        self.assertEqual(self.p.week["seconds"],2100)
        self.p.shift(-1)
        self.assertEqual(self.p.week["seconds"],0)
        self.p.shift(1)
        path = self.base/"report.txt"
        with patch.object(W.QFileDialog,"getSaveFileName",return_value=(str(path),"Text")):
            self.p.export()
        self.assertIn("Addressing",path.read_text(encoding="utf8"))
        self.assertIn("Nice work",path.read_text(encoding="utf8"))
        self.p.kind.setCurrentIndex(3)
        self.assertEqual(self.p.entry.toPlainText(),"Nice work")

    def test_open_grades_and_read_only_scenario(self):
        A.execute(self.a,"UPDATE assignments SET possible=100 WHERE id=?",(self.k,))
        self.p.tabs.setCurrentIndex(3)
        self.p.score.setValue(72)
        self.assertEqual(self.p.courses[0]["projected"],72)
        self.assertIsNone(self.a.get("assignments",self.k)["earned"])
        self.p.open_grades()
        self.assertEqual(self.w.current,"Grades")
        self.assertEqual(self.w.pages["Grades"].course.currentData(),self.c)

    def test_empty_and_compact_layout(self):
        self.a.delete("assignments",self.k)
        self.a.delete("courses",self.c)
        self.p.refresh()
        self.assertFalse(self.p.next_btn.isEnabled())
        self.w.resize(900,650)
        for i in range(self.p.tabs.count()):
            self.p.tabs.setCurrentIndex(i)
            self.app.processEvents()
            self.assertEqual(self.w.views["Insights"].horizontalScrollBar().maximum(),0)
        self.assertEqual(self.p.marks.rowCount(),0)

    def test_history_only_manual_entries_can_be_removed(self):
        I.log_session(self.a,date.today(),130)
        I.add_entry(self.a,"Milestone",date.today(),"Finished a project")
        self.exchange()
        self.p.refresh()
        self.p.kind.setCurrentIndex(1)
        self.assertFalse(self.p.delete_entry.isEnabled())
        self.p.kind.setCurrentIndex(3)
        self.assertTrue(self.p.delete_entry.isEnabled())
        with patch("studyos.insights_ui.confirm",return_value=True):
            self.p.remove_entry()
        self.exchange()
        self.assertEqual(I.entries(self.b,"study_history"),[])
        self.assertEqual(len(I.Activity(self.b).awards),1)

    def test_possible_points_without_grade(self):
        from studyos.board import Sheet
        from studyos.qt import QtWidgets as W
        self.w.navigate("Grades")
        page = self.w.pages["Grades"]
        page.grid.selectRow(0)
        labels = []
        def submit(dialog):
            buttons = dialog.findChildren(W.QPushButton)
            labels.extend(b.text() for b in buttons)
            next(b for b in buttons if b.text()=="Save points only").click()
            return True
        with patch.object(Sheet,"exec",submit):
            page.edit(False)
        self.assertIn("Save points only",labels)
        self.assertIsNone(self.a.get("assignments",self.k)["earned"])
        self.assertEqual(self.a.get("assignments",self.k)["possible"],100)
        self.w.navigate("Insights")
        self.assertEqual(self.p.courses[0]["projected"],85)
