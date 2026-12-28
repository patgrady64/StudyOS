from datetime import date
from .qt import QtCore as C, QtWidgets as W
from .ui import Page, fill_combo, table, populate, guarded
from .flashcards import Flashcards


class Focus(Page):
    def __init__(self,main):
        super().__init__(main)
        from .board import action, row, text_label
        self.course = W.QComboBox()
        self.work = W.QComboBox()
        self.course.currentIndexChanged.connect(self.fill_work)
        self.minutes = W.QSpinBox()
        self.minutes.setRange(1,180)
        self.minutes.setValue(25)
        self.minutes.setSuffix(" minutes")
        row(self.layout,(self.course,1),(self.work,1),self.minutes)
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
        self.log = table(["Date","Course","Assignment","Minutes"],2)
        self.layout.addWidget(self.log,1)

    def fill_work(self,*_):
        records = [a for a in self.store.list("assignments") if a["course_id"]==self.course.currentData() and not a["archived"]]
        fill_combo(self.work,records,"No assignment",lambda r:r["title"],self.work.currentData())

    def refresh(self):
        if not self.duration:
            fill_combo(self.course,self.store.list("courses"),"No course",lambda r:r["name"],self.course.currentData())
            self.fill_work()
        with self.store.connection() as con:
            rows = [dict(r) for r in con.execute("""SELECT s.*,c.name AS course,a.title AS assignment FROM study_sessions s
                LEFT JOIN courses c ON c.id=s.course_id LEFT JOIN assignments a ON a.id=s.assignment_id ORDER BY s.id DESC""")]
        populate(self.log,rows,lambda r:[r["day"],r["course"],r["assignment"],f"{r['seconds']/60:.1f}"])

    def start(self):
        if self.timer.isActive():
            return
        if not self.duration:
            self.duration = self.minutes.value()*60
            self.course_id,self.assignment_id = self.course.currentData(),self.work.currentData()
            for w in (self.course,self.work,self.minutes):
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
            self.finish()

    def pause(self):
        self.accum = self.spent()
        self.timer.stop()

    def finish(self):
        self.pause()
        if self.accum:
            with self.store.connection() as con:
                con.execute("""INSERT INTO study_sessions(course_id,assignment_id,day,seconds)
                    VALUES((SELECT id FROM courses WHERE id=?),(SELECT id FROM assignments WHERE id=?),?,?)""",
                    (self.course_id,self.assignment_id,date.today().isoformat(),self.accum))
        self.reset()
        self.refresh()

    def reset(self):
        self.timer.stop()
        self.duration = self.accum = 0
        for w in (self.course,self.work,self.minutes):
            w.setEnabled(True)
        self.clock.setText(f"{self.minutes.value():02}:00")
