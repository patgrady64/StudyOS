import os
from pathlib import Path
import tempfile
import unittest
from datetime import date, timedelta

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

try:
    from studyos.app import make_application, MainWindow
    from studyos.ui import CourseDialog, AssignmentDialog, SourceDialog, AttachmentsDialog
    from studyos.qt import QtCore, QtWidgets
    from studyos.store import Store
    AVAILABLE=True
except ImportError:
    AVAILABLE=False


@unittest.skipUnless(AVAILABLE,"Qt bindings are not installed")
class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=make_application()

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/"workspace.sqlite3")
        self.c=self.store.create("courses",{"name":"Networking","code":"NETW"})
        self.a=self.store.create("assignments",{"title":"Lab","course_id":self.c,"due_date":date.today().isoformat()})
        self.n=self.store.create("notes",{"title":"Notes","course_id":self.c})
        self.p=self.store.create("papers",{"title":"Paper","course_id":self.c})
        self.s=self.store.create("sources",{"title":"Research","course_id":self.c,"assignment_id":self.a})
        self.window=MainWindow(self.store)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self.temp.cleanup()

    def test_all_pages(self):
        for name in self.window.pages:
            self.window.navigate(name)
            self.app.processEvents()
            self.assertEqual(self.window.current,name)

    def test_dashboard_metrics(self):
        d=self.window.pages["Dashboard"]
        self.assertEqual(d.metrics["Courses"].text(),"1")
        self.assertEqual(d.metrics["Open assignments"].text(),"1")
        self.assertEqual(d.metrics["Due in 7 days"].text(),"1")
        self.assertEqual(d.metrics["Overdue"].text(),"0")

    def test_assignment_form(self):
        d=AssignmentDialog(self.window,self.store,preset_course=self.c)
        d.title.setText("Lab 2")
        d.has_due.setChecked(True)
        d.due.setDate(QtCore.QDate(2027,1,6))
        d.status.setCurrentText("In progress")
        v=d.values()
        self.assertEqual(v["course_id"],self.c)
        self.assertEqual(v["due_date"],"2027-01-06")
        self.assertEqual(v["status"],"In progress")

    def test_note_and_paper_autosave(self):
        self.window.navigate("Notes")
        pg=self.window.pages["Notes"]
        pg.list.setCurrentRow(0)
        pg.fields["body"].setPlainText("New notes")
        # Navigating away must synchronously save pending changes.
        self.window.navigate("Writing")
        self.assertEqual(self.store.get("notes",self.n)["body"],"New notes")
        pw=self.window.pages["Writing"]
        pw.list.setCurrentRow(0)
        pw.fields["outline"].setPlainText("Outline")
        pw.fields["draft"].setPlainText("Draft")
        self.assertTrue(pw.flush())
        record=self.store.get("papers",self.p)
        self.assertEqual((record["outline"],record["draft"]),("Outline","Draft"))

    def test_debounced_autosave(self):
        self.window.navigate("Notes")
        page=self.window.pages["Notes"]
        page.list.setCurrentRow(0)
        page.fields["body"].setPlainText("Timer save")
        loop=QtCore.QEventLoop()
        QtCore.QTimer.singleShot(1000,loop.quit)
        loop.exec_()
        self.assertEqual(self.store.get("notes",self.n)["body"],"Timer save")
        self.assertFalse(page.dirty)

    def test_course_and_assignment_links(self):
        d=SourceDialog(self.window,self.store)
        index=d.links.assignment.findData(self.a)
        d.links.assignment.setCurrentIndex(index)
        self.assertEqual(d.links.course.currentData(),self.c)
        self.assertEqual(d.links.assignment.currentData(),self.a)

    def test_research_filter(self):
        other=self.store.create("assignments",{"title":"Other","course_id":self.c})
        self.store.create("sources",{"title":"Other source","assignment_id":other,"course_id":self.c})
        self.window.navigate("Research")
        page=self.window.pages["Research"]
        page.assignment_filter.setCurrentIndex(page.assignment_filter.findData(self.a))
        self.assertEqual(page.t.rowCount(),1)
        self.assertEqual(page.t.item(0,0).text(),"Research")

    def test_calendar_day(self):
        self.window.navigate("Calendar")
        page=self.window.pages["Calendar"]
        page.calendar.setSelectedDate(QtCore.QDate.currentDate())
        page.day()
        self.assertEqual(page.t.rowCount(),1)
        self.assertEqual(page.t.item(0,0).text(),"Lab")


if __name__=="__main__":
    unittest.main()
