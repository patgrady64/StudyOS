from datetime import date, timedelta
from .qt import QtCore as C, QtWidgets as W
from .ui import Page, label, button, line, plain, fill_combo, table, populate, selected_id, guarded, confirm

class Flashcards(Page):
    def __init__(self, main):
        super().__init__(main)
        self.course=W.QComboBox(); self.layout.addWidget(self.course)
        self.front=line('Question'); self.back=plain('', 'Answer'); self.back.setMaximumHeight(100)
        self.layout.addWidget(self.front); self.layout.addWidget(self.back)
        self.layout.addWidget(button('Add flashcard', lambda: guarded(self,self.add),True))
        self.cards=table(['Question','Course','Next review']); self.layout.addWidget(self.cards)
        self.prompt=label('Select a card or start a due review.',wrap=True); self.layout.addWidget(self.prompt)
        self.answer=label('',wrap=True); self.layout.addWidget(self.answer)
        row=W.QHBoxLayout(); self.layout.addLayout(row)
        for title,fn in [('Review due',self.review),('Reveal',self.reveal),('Again',lambda:self.rate(False)),('Remembered',lambda:self.rate(True)),('Delete selected',self.remove)]:
            row.addWidget(button(title,lambda _=False,f=fn:guarded(self,f)))
        self.active=None; self.revealed=False; self.cards.itemSelectionChanged.connect(self.select)
    def refresh(self):
        fill_combo(self.course,self.store.list('courses'),'No course',lambda r:r['name'],self.course.currentData())
        with self.store.connection() as con:
            rows=[dict(r) for r in con.execute('SELECT f.*,c.name AS course FROM flashcards f LEFT JOIN courses c ON c.id=f.course_id ORDER BY due,id')]
        self.rows=rows; populate(self.cards,rows,lambda r:[r['front'],r['course'],r['due']]); self.active=None; self.revealed=False; self.answer.clear(); self.prompt.setText('Select a card or start a due review.')
    def add(self):
        front,back=self.front.text().strip(),self.back.toPlainText().strip()
        if not front or not back: raise ValueError('Enter a question and answer.')
        with self.store.connection() as con: con.execute('INSERT INTO flashcards(course_id,front,back,due) VALUES(?,?,?,?)',(self.course.currentData(),front,back,date.today().isoformat()))
        self.front.clear(); self.back.clear(); self.refresh()
    def show_card(self,r):
        self.active=r; self.revealed=False; self.answer.clear(); self.prompt.setText(r['front'] if r else 'No cards due.')
    def select(self):
        rid=selected_id(self.cards); self.show_card(next((r for r in self.rows if r['id']==rid),None))
    def review(self): self.show_card(next((r for r in self.rows if r['due']<=date.today().isoformat()),None))
    def reveal(self):
        if self.active: self.answer.setText(self.active['back']); self.revealed=True
    def rate(self,remembered):
        if not self.active or not self.revealed: return
        interval=min(365,max(1,self.active['interval']*2)) if remembered else 0
        with self.store.connection() as con: con.execute('UPDATE flashcards SET interval=?,due=? WHERE id=?',(interval,(date.today()+timedelta(days=interval)).isoformat(),self.active['id']))
        self.refresh(); self.review()
    def remove(self):
        rid=selected_id(self.cards)
        if rid is not None and confirm(self,'Delete this flashcard?'):
            with self.store.connection() as con: con.execute('DELETE FROM flashcards WHERE id=?',(rid,))
            self.refresh()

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
