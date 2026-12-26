import csv
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest

from studyos.store import Store, apa_reference


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = Store(self.root / "studyos.sqlite3")
        self.course = self.db.create("courses", {"name": "Networking", "code": "NETW"})
        self.assignment = self.db.create("assignments", {"title": "Week 1", "course_id": self.course})

    def tearDown(self):
        self.temp.cleanup()

    def test_persistence(self):
        self.db.update("courses", self.course, {"instructor": "Instructor"})
        self.assertEqual(Store(self.db.path).get("courses",self.course)["instructor"], "Instructor")

    def test_crud(self):
        self.db.update("assignments",self.assignment,{"status":"Completed"})
        self.assertEqual(self.db.get("assignments",self.assignment)["status"],"Completed")
        self.db.delete("assignments",self.assignment)
        self.assertIsNone(self.db.get("assignments",self.assignment))

    def test_filters_and_search(self):
        second = self.db.create("courses", {"name":"English"})
        self.db.create("assignments", {"title":"Essay", "course_id": second})
        self.assertEqual([x["title"] for x in self.db.list("assignments", course_id=second)],["Essay"])
        self.assertEqual(len(self.db.list("assignments",search="wEeK")),1)
        self.assertEqual(len(self.db.list("assignments",search="no match")),0)

    def test_due_boundaries(self):
        today=date.today()
        self.db.update("assignments", self.assignment, {"due_date":today.isoformat()})
        old=self.db.create("assignments",{"title":"Old","due_date":(today-timedelta(days=1)).isoformat()})
        done=self.db.create("assignments",{"title":"Done","due_date":today.isoformat(),"status":"Completed"})
        self.assertEqual([r["id"] for r in self.db.due(today.isoformat(),today.isoformat())],[self.assignment])
        self.assertEqual(set(r["id"] for r in self.db.due(end=today.isoformat(),include_done=True)),{old,self.assignment,done})
        self.assertEqual([r["id"] for r in self.db.due(end=(today-timedelta(days=1)).isoformat())],[old])

    def test_invalid_fields(self):
        for values in ({"title":" "},{"due_date":"2027-02-30"},{"priority":"invalid"},{"status":"invalid"},{"kind":"invalid"},{"unknown":1}):
            with self.assertRaises(ValueError):
                self.db.update("assignments",self.assignment,values)
        self.assertEqual(self.db.get("assignments",self.assignment)["title"],"Week 1")

    def test_course_deletion_preserves_linked_work(self):
        note=self.db.create("notes",{"title":"Lecture","course_id":self.course,"assignment_id":self.assignment})
        source=self.db.create("sources",{"title":"Book","course_id":self.course,"assignment_id":self.assignment})
        paper=self.db.create("papers",{"title":"Draft","course_id":self.course,"assignment_id":self.assignment})
        self.db.delete("courses",self.course)
        for table,rid in (("notes",note),("sources",source),("papers",paper),("assignments",self.assignment)):
            self.assertIsNone(self.db.get(table,rid)["course_id"])
        self.db.delete("assignments",self.assignment)
        for table,rid in (("notes",note),("sources",source),("papers",paper)):
            self.assertIsNone(self.db.get(table,rid)["assignment_id"])

    def test_source_filter_and_reference(self):
        sid=self.db.create("sources",{"title":"Example Study","author":"Smith, A.","year":"2025","source_type":"Journal article",
                                     "journal":"Example Journal","volume_issue":"12(1)","pages":"1–9","doi":"10.1234/example",
                                     "assignment_id":self.assignment,"course_id":self.course})
        s=self.db.get("sources",sid)
        self.assertEqual(apa_reference(s),"Smith, A. (2025). Example Study. Example Journal, 12(1), 1–9. https://doi.org/10.1234/example")
        self.assertEqual(len(self.db.list("sources",assignment_id=self.assignment)),1)
        self.assertEqual(apa_reference({"title":"Unknown title"}),"Unknown title. (n.d.).")

    def test_attachments(self):
        file=self.root/"rubric.txt"
        file.write_bytes(b"rubric\x00content")
        aid=self.db.attach(self.assignment,file)
        self.assertEqual(self.db.attachments(self.assignment)[0]["name"],"rubric.txt")
        saved=self.root/"saved.txt"
        self.db.export_attachment(aid,saved)
        self.assertEqual(saved.read_bytes(),file.read_bytes())
        self.db.delete("assignments",self.assignment)
        self.assertEqual(self.db.attachments(self.assignment),[])

    def test_backup_restore_and_safety_copy(self):
        file=self.root/"resource.txt";file.write_text("test")
        attachment=self.db.attach(self.assignment,file)
        backup=self.root/"backup.sqlite3"
        self.db.backup(backup)
        self.db.update("assignments",self.assignment,{"title":"Changed"})
        safety=self.db.restore(backup)
        self.assertEqual(self.db.get("assignments",self.assignment)["title"],"Week 1")
        self.assertEqual(Store(safety).get("assignments",self.assignment)["title"],"Changed")
        restored=self.root/"restored.txt"
        self.db.export_attachment(attachment,restored)
        self.assertEqual(restored.read_text(),"test")

    def test_bad_restore(self):
        bad=self.root/"bad.sqlite3"
        bad.write_text("not a database")
        with self.assertRaises(Exception):
            self.db.restore(bad)
        self.assertEqual(self.db.get("assignments",self.assignment)["title"],"Week 1")

    def test_export_csv(self):
        self.db.update("assignments",self.assignment,{"title":"=1+1"})
        out=self.root/"assignments.csv"
        self.db.export_assignments(out)
        with out.open(encoding="utf-8-sig") as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(rows[0]["title"],"'=1+1")
        self.assertEqual(rows[0]["course_name"],"Networking")

    def test_settings(self):
        self.db.set_setting("example",1)
        self.assertEqual(self.db.get_setting("example"),"1")
        self.db.set_setting("example",2)
        self.assertEqual(self.db.get_setting("example"),"2")


if __name__=="__main__":
    unittest.main()
