from datetime import date
import uuid
from . import insights as I
from .qt import QtCore as C, QtWidgets as W
from .ui import Page, fill_combo, table, populate, guarded, selected_id, confirm
from .flashcards import Flashcards, picker
from .board import action, row, text_label, number, Sheet, form, day_box, day_iso, set_key


def subject_box(store):
    w = picker()
    w.setEditable(True)
    w.lineEdit().setMaxLength(100)
    w.lineEdit().setPlaceholderText("Subject, e.g. IP addressing")
    fill_subjects(store,w)
    return w


def fill_subjects(store,w):
    previous = w.currentText()
    w.clear()
    w.addItem("")
    with store.connection() as db:
        w.addItems([r[0] for r in db.execute("""SELECT DISTINCT subject FROM study_sessions
                   WHERE subject<>'' ORDER BY subject COLLATE NOCASE""")])
    w.setEditText(previous)


def work_choices(store,course,work):
    records = [a for a in store.list("assignments") if a["course_id"]==course.currentData() and not a["archived"]]
    fill_combo(work,records,"No assignment",lambda r:r["title"],work.currentData())


class LogTime(Sheet):
    def __init__(self,parent,course_id=None,assignment_id=None):
        super().__init__(parent,"Log study time",510,390)
        self.store = parent.store
        self.uid = str(uuid.uuid4())
        self.course,self.work = picker(),picker()
        fill_combo(self.course,self.store.list("courses"),"No course",lambda r:r["name"],course_id)
        self.course.currentIndexChanged.connect(lambda *_:work_choices(self.store,self.course,self.work))
        work_choices(self.store,self.course,self.work)
        set_key(self.work,assignment_id)
        self.subject = subject_box(self.store)
        self.day = day_box()
        self.day.setMaximumDate(C.QDate.currentDate())
        self.minutes = number(25,1440," min")
        self.minutes.setMinimum(1)
        body,f = form()
        for title,w in (("Date",self.day),("Course",self.course),("Assignment",self.work),
                        ("Subject",self.subject),("Duration",self.minutes)):
            f.addRow(title,w)
        self.box.addWidget(body)
        self.box.addWidget(text_label("Only log time you haven’t already counted in Focus or StudyBoard.","muted",True))
        self.box.addStretch()
        self.buttons(self.save,"Log session")

    def save(self):
        I.log_session(self.store,date.fromisoformat(day_iso(self.day)),self.minutes.value()*60,
                      self.course.currentData(),self.work.currentData(),self.subject.currentText(),uid=self.uid)


class Focus(Page):
    def __init__(self,main):
        super().__init__(main)
        self.course,self.work = picker(),picker()
        self.course.currentIndexChanged.connect(self.fill_work)
        self.minutes = number(25,180," minutes")
        self.minutes.setMinimum(1)
        row(self.layout,(self.course,1),(self.work,1),self.minutes)
        self.subject = subject_box(self.store)
        row(self.layout,text_label("Subject"),(self.subject,1),action(self,"Insights",lambda:main.navigate("Insights")))
        self.clock = text_label("25:00","pageTitle")
        self.clock.setAlignment(C.Qt.AlignCenter)
        self.layout.addWidget(self.clock)
        self.minutes.valueChanged.connect(lambda v:self.clock.setText(f"{v:02}:00"))
        self.timer = C.QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(lambda:guarded(self,self.tick))
        self.elapsed = C.QElapsedTimer()
        self.duration = self.accum = 0
        self.course_id = self.assignment_id = None
        row(self.layout,action(self,"Start / resume",self.start,True),action(self,"Pause",self.pause),
            action(self,"Finish and log",self.finish),action(self,"Reset",self.reset))
        row(self.layout,text_label("Session history","sectionTitle"),None,action(self,"Set subject",self.label_session),
            action(self,"Remove",self.remove),action(self,"Log time",self.add,True))
        self.log = table(["Date","Course","Assignment","Subject","Time","Source"],2)
        self.log.horizontalHeader().setSectionResizeMode(1,W.QHeaderView.Interactive)
        self.log.horizontalHeader().setSectionResizeMode(3,W.QHeaderView.Interactive)
        self.log.setColumnWidth(1,135)
        self.log.setColumnWidth(3,130)
        self.log.itemDoubleClicked.connect(lambda *_:guarded(self,self.label_session))
        self.layout.addWidget(self.log,1)
        self.rows = []

    def fill_work(self,*_):
        work_choices(self.store,self.course,self.work)

    def refresh(self):
        if not self.duration:
            fill_combo(self.course,self.store.list("courses"),"No course",lambda r:r["name"],self.course.currentData())
            self.fill_work()
            fill_subjects(self.store,self.subject)
        self.rows = I.sessions(self.store)
        populate(self.log,self.rows,lambda r:[r["day"],r["course"] or "—",r["assignment"] or "—",
                r["subject"] or "—",I.duration(r["seconds"]),r["origin"]])

    def add(self):
        if LogTime(self,self.course.currentData(),self.work.currentData()).exec():
            self.refresh()

    def chosen(self):
        key = selected_id(self.log)
        r = next((r for r in self.rows if r["id"]==key),None)
        if not r:
            raise ValueError("Select a session first.")
        return r

    def label_session(self):
        r = self.chosen()
        name,ok = W.QInputDialog.getText(self,"Session subject","Subject",W.QLineEdit.Normal,r["subject"])
        if ok:
            I.annotate(self.store,r["uid"],name)
            self.refresh()

    def remove(self):
        r = self.chosen()
        if confirm(self,f"Remove the {I.duration(r['seconds'])} session on {r['day']}? Reports and milestones will update."):
            I.remove_session(self.store,r["uid"])
            self.refresh()

    def start(self):
        if self.timer.isActive():
            return
        if not self.duration:
            self.duration = self.minutes.value()*60
            self.course_id,self.assignment_id = self.course.currentData(),self.work.currentData()
            self.session_uid = str(uuid.uuid4())
            for w in (self.course,self.work,self.minutes,self.subject):
                w.setEnabled(False)
        self.elapsed.start()
        self.timer.start()
        self.tick()

    def spent(self):
        return min(self.duration,self.accum+(self.elapsed.elapsed()//1000 if self.timer.isActive() else 0))

    def tick(self):
        remaining = self.duration-self.spent()
        self.clock.setText(f"{remaining//60:02}:{remaining%60:02}")
        if remaining<=0:
            seconds=self.duration
            self.finish()
            self.main.alerts.alert("focus",f"Focus complete. Logged {I.duration(seconds)} of study.","Insights")

    def pause(self):
        self.accum = self.spent()
        self.timer.stop()

    def finish(self):
        self.pause()
        if self.accum:
            # A user may have deleted the linked coursework while this timer ran.
            assignment = self.store.get("assignments",self.assignment_id) if self.assignment_id else None
            course = self.store.get("courses",self.course_id) if self.course_id else None
            I.log_session(self.store,date.today(),self.accum,assignment["course_id"] if assignment else
                          (course["id"] if course else None),assignment["id"] if assignment else None,
                          self.subject.currentText(),"Focus",self.session_uid)
        self.reset()
        self.refresh()
        if self.main.current=="Insights":
            self.main.pages["Insights"].refresh()

    def reset(self):
        self.timer.stop()
        self.duration = self.accum = 0
        for w in (self.course,self.work,self.minutes,self.subject):
            w.setEnabled(True)
        self.clock.setText(f"{self.minutes.value():02}:00")
