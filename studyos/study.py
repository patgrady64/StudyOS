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
        self.course=W.QComboBox(); self.layout.addWidget(self.course)
        self.minutes=W.QSpinBox(); self.minutes.setRange(1,180); self.minutes.setValue(25); self.minutes.setSuffix(' minutes'); self.layout.addWidget(self.minutes)
        self.clock=label('25:00','pageTitle'); self.layout.addWidget(self.clock)
        self.minutes.valueChanged.connect(lambda v:self.clock.setText(f"{v:02}:00"))
        self.timer=C.QTimer(self); self.timer.setInterval(1000); self.timer.timeout.connect(self.tick)
        self.elapsed=C.QElapsedTimer(); self.duration=0; self.accum=0; self.course_id=None
        row=W.QHBoxLayout(); self.layout.addLayout(row)
        for title,fn in [('Start / resume',self.start),('Pause',self.pause),('Finish and log',self.finish),('Reset',self.reset)]: row.addWidget(button(title,lambda _=False,f=fn:guarded(self,f)))
        self.log=table(['Date','Course','Minutes']); self.layout.addWidget(self.log)
    def refresh(self):
        if not self.duration: fill_combo(self.course,self.store.list('courses'),'No course',lambda r:r['name'],self.course.currentData())
        with self.store.connection() as con: rows=[dict(r) for r in con.execute('SELECT s.*,c.name AS course FROM study_sessions s LEFT JOIN courses c ON c.id=s.course_id ORDER BY s.id DESC')]
        populate(self.log,rows,lambda r:[r['day'],r['course'],f"{r['seconds']/60:.1f}"])
    def start(self):
        if self.timer.isActive(): return
        if not self.duration: self.duration=self.minutes.value()*60; self.course_id=self.course.currentData(); self.course.setEnabled(False); self.minutes.setEnabled(False)
        self.elapsed.start(); self.timer.start(); self.tick()
    def spent(self): return min(self.duration,self.accum+(self.elapsed.elapsed()//1000 if self.timer.isActive() else 0))
    def tick(self):
        remaining=self.duration-self.spent(); self.clock.setText(f'{remaining//60:02}:{remaining%60:02}')
        if remaining<=0: self.finish()
    def pause(self):
        self.accum=self.spent(); self.timer.stop()
    def finish(self):
        self.pause()
        if self.accum:
            with self.store.connection() as con: con.execute('INSERT INTO study_sessions(course_id,day,seconds) VALUES(?,?,?)',(self.course_id,date.today().isoformat(),self.accum))
        self.reset(); self.refresh()
    def reset(self):
        self.timer.stop(); self.duration=self.accum=0; self.course.setEnabled(True); self.minutes.setEnabled(True); self.clock.setText(f'{self.minutes.value():02}:00')
