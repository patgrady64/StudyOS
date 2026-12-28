"""Desktop exam preparation and practice sessions."""
from __future__ import annotations

from datetime import datetime, date, timedelta
from pathlib import Path
import textwrap
import time
import uuid

from . import exam as E
from .appearance import local_style, ink, tokens
from .qt import QtCore as C, QtWidgets as W
from .board import action, row, text_label, number, set_key
from .flashcards import picker, deck_picker, confidence_box
from .ui import (Page, fill_combo, course_label, table, populate, selected_id,
                 AssignmentDialog, combo, guarded, confirm, plain, card, wrap_scroll)


def length(seconds):
    return f"{seconds//60:02}:{seconds%60:02}"


def result_title(record):
    kind = "Practice exam" if record["limit_s"] else "Quiz"
    return f"{kind}   ·   {record['mode']}"


def local_time(record):
    return datetime.fromisoformat(record["stamp"]).astimezone().strftime("%b %d, %Y  %H:%M")


def answer_report(r):
    rows = [result_title(r), r["title"], local_time(r),
            f"{r['score']} of {r['total']} correct   ·   {r['percent']}%   ·   {length(r['elapsed_s'])}"
            + ("   ·   Time expired" if r["timed_out"] else "")]
    for n,q in enumerate(r["questions"],1):
        verdict = "Correct" if E.correct(q) else "Missed" if q["response"].strip() else "Unanswered"
        rating = str(q["confidence"])+"/5" if q["confidence"] else "Not rated"
        rows.extend(["",f"{n}. {q['front']}",f"{verdict}   ·   {q['kind']}   ·   Confidence {rating}",
                     "Your answer   "+(q["response"].strip() or "—"), "Answer key   "+q["back"]])
    return "\n".join(rows)


class AnswerChoice(W.QRadioButton):
    """Make the whole answer row selectable, including the space next to its text."""
    def hitButton(self, point):
        return self.rect().contains(point)


class Practice(W.QDialog):
    """One ID per run. Freeze answers at the deadline, even during a modal prompt."""
    def __init__(self, parent, questions, title, mode, seconds=0, deck_uid="", exam_uid=""):
        super().__init__(parent)
        self.store = parent.store
        self.items,self.title,self.mode = questions,title,mode
        self.limit,self.deck_uid,self.exam_uid = seconds,deck_uid,exam_uid
        self.uid = str(uuid.uuid4())
        self.frozen = self.result_key = None
        self.index = 0
        self.setWindowTitle(("Timed practice exam" if seconds else "Quiz")+" · "+title)
        self.resize(755,590)
        root = W.QVBoxLayout(self)
        root.setContentsMargins(22,20,22,20)
        root.setSpacing(12)
        self.position = text_label("","sectionTitle")
        self.clock = text_label("","metric")
        row(root,(self.position,1),self.clock)
        self.bar = W.QProgressBar()
        self.bar.setRange(0,len(questions))
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(7)
        local_style(self.bar,"QProgressBar{border:0;background:#dbe7ea}QProgressBar::chunk{background:#0e8375}")
        root.addWidget(self.bar)
        body = W.QWidget()
        self.surface = W.QVBoxLayout(body)
        self.surface.setSpacing(12)
        self.prompt = text_label("","sectionTitle",True)
        self.prompt.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
        self.surface.addWidget(self.prompt)
        self.written = plain("","Type the answer from the card")
        self.written.setMinimumHeight(116)
        self.written.textChanged.connect(self.typed)
        self.surface.addWidget(self.written,1)
        self.group = W.QButtonGroup(self)
        self.radios = []
        for n in range(4):
            radio = AnswerChoice()
            radio.setCursor(C.Qt.PointingHandCursor)
            local_style(radio,"""
                QRadioButton {padding:10px; spacing:10px; color:#162536; background:white;
                    border:1px solid #bfccd7; border-radius:7px;}
                QRadioButton::indicator {width:14px; height:14px; border-radius:8px;
                    background:#ffffff; border:1px solid #597186;}
                QRadioButton::indicator:checked {background:#096762; border-color:#096762;}
                QRadioButton:hover, QRadioButton:focus {border-color:#128276;}
                QRadioButton:checked {color:#065a53; background:#dff3ee; border-color:#096762;}
            """)
            self.group.addButton(radio,n)
            radio.clicked.connect(lambda checked=False,i=n:self.choose(i))
            self.radios.append(radio)
            self.surface.addWidget(radio)
        self.surface.addStretch()
        self.scroll = wrap_scroll(body)
        root.addWidget(self.scroll,1)
        self.conf = confidence_box(True)
        self.conf.currentIndexChanged.connect(self.rated)
        self.answered = text_label("")
        row(root,text_label("Confidence"),self.conf,None,self.answered)
        self.note = text_label("Blank answers score zero. Written answers ignore case and extra spaces.","muted",True)
        root.addWidget(self.note)
        self.prev = action(self,"Back",lambda:self.move(-1))
        self.next = action(self,"Next",lambda:self.move(1))
        self.submit = action(self,"Submit",self.complete,True)
        row(root,action(self,"Quit",self.reject),None,self.prev,self.next,self.submit)
        self.timer = C.QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(lambda:guarded(self,self.tick))
        self.started = time.monotonic()
        self.wall = time.time()
        self.paint_question()
        self.tick()
        self.timer.start()

    def elapsed(self):
        return int(max(time.monotonic()-self.started,time.time()-self.wall,0))

    def expired(self):
        return bool(self.limit and self.elapsed() >= self.limit)

    def can_write(self):
        return not self.frozen and not self.expired()

    def typed(self):
        if self.can_write():
            response = self.written.toPlainText()
            if len(response) > 16000:
                self.written.blockSignals(True)
                self.written.setPlainText(self.items[self.index]["response"])
                self.written.blockSignals(False)
                self.note.setText("Written answers can contain up to 16,000 characters. The last edit was undone.")
                return
            self.items[self.index]["response"] = response
            self.progress()

    def choose(self,n):
        if self.can_write():
            q = self.items[self.index]
            q["response"] = q["options"][n]
            self.progress()

    def rated(self,*_):
        if self.can_write():
            self.items[self.index]["confidence"] = self.conf.currentData()

    def progress(self):
        answered = sum(bool(q["response"].strip()) for q in self.items)
        self.bar.setValue(answered)
        self.answered.setText(f"{answered} of {len(self.items)} answered")

    def paint_question(self):
        q = self.items[self.index]
        self.position.setText(f"{self.index+1} / {len(self.items)}    {q['kind']}")
        self.prompt.setText(q["front"])
        self.written.blockSignals(True)
        self.written.setPlainText(q["response"] if not q["options"] else "")
        self.written.blockSignals(False)
        self.written.setVisible(not q["options"])
        self.conf.blockSignals(True)
        set_key(self.conf,q["confidence"])
        self.conf.blockSignals(False)
        self.group.setExclusive(False)
        for n,b in enumerate(self.radios):
            b.setChecked(False)
            b.setVisible(n < len(q["options"]))
            if n < len(q["options"]):
                answer = q["options"][n]
                b.setText("\n".join(textwrap.fill(x,width=62,replace_whitespace=False) for x in answer.splitlines()).replace("&","&&"))
                b.setChecked(answer == q["response"])
        self.group.setExclusive(True)
        self.prev.setEnabled(self.index>0)
        self.next.setEnabled(self.index<len(self.items)-1)
        self.progress()
        self.scroll.verticalScrollBar().setValue(0)
        if not q["options"]:
            self.written.setFocus()

    def move(self,step):
        if self.can_write() and 0 <= self.index+step < len(self.items):
            self.index += step
            self.paint_question()

    def tick(self):
        if self.frozen:
            return
        elapsed = self.elapsed()
        remaining = max(0,self.limit-elapsed) if self.limit else elapsed
        self.clock.setText(length(remaining)+(" left" if self.limit else " elapsed"))
        if self.limit and remaining <= 60 and not self.clock.styleSheet():
            local_style(self.clock,"color:#9d3c18;")
        if self.limit and elapsed>=self.limit:
            self.complete()

    def complete(self):
        if self.result_key is not None:
            return
        if not self.frozen:
            self.frozen = (self.elapsed(), E.utc_stamp())
            self.timer.stop()
            for widget in (self.prev,self.next,self.scroll,self.conf):
                widget.setEnabled(False)
            self.submit.setText("Retry save")
            self.note.setText("Answers are locked. If saving fails, choose Retry save.")
        elapsed,stamp = self.frozen
        self.result_key = E.finish(self.store,self.uid,self.title,self.mode,self.items,
                                   self.limit,elapsed,self.deck_uid,self.exam_uid,stamp)
        self.accept()

    def reject(self):
        if self.result_key is not None:
            return
        if self.expired() and not self.frozen:
            guarded(self,self.complete)
            return
        if confirm(self,"Discard this attempt? It won’t appear in History.") and self.result_key is None:
            if self.expired() and not self.frozen:
                guarded(self,self.complete)
                return
            self.timer.stop()
            super().reject()


class ExamPrep(Page):
    def __init__(self,main):
        super().__init__(main)
        self.layout.setSpacing(8)
        self.course,self.deck,self.exam = picker(),picker(),picker()
        self.pool,self.upcoming,self.results = [],[],[]
        row(self.layout,(self.course,2),(self.deck,3),action(self,"Manage cards",self.manage))
        bar,b = card()
        b.setContentsMargins(14,10,14,10)
        self.remaining = text_label("","metric")
        row(b,(self.exam,1),self.remaining,action(self,"+ Exam",self.new_exam))
        self.layout.addWidget(bar)
        self.exam_scope = object()
        self.tabs = W.QTabWidget()
        self.layout.addWidget(self.tabs,1)
        practice = self.tab("Practice")
        self.stats = text_label("","heavy3",True)
        practice.addWidget(self.stats)
        self.mode = combo(E.MODES,"Mixed")
        self.count = number(10,E.MAX_QUESTIONS)
        self.count.setMinimum(1)
        self.count.setSuffix(" questions")
        self.weak_cards = []
        self.weak = W.QCheckBox("Weak cards only")
        self.weak.toggled.connect(self.limit_questions)
        row(practice,self.mode,self.count,self.weak,None)
        self.minutes = number(20,240," min")
        self.minutes.setMinimum(1)
        row(practice,action(self,"Start quiz",lambda:self.start(False)),None,self.minutes,
            action(self,"Timed practice exam",lambda:self.start(True),True))
        practice.addWidget(text_label("What to practice","sectionTitle"))
        self.why = text_label("","muted",True)
        practice.addWidget(self.why)
        self.trouble = table(["Question","Topic","Recent misses","Confidence"])
        self.trouble.horizontalHeader().setSectionResizeMode(1,W.QHeaderView.Interactive)
        self.trouble.cellDoubleClicked.connect(lambda *_:guarded(self,self.open_card))
        practice.addWidget(self.trouble,1)
        plan = self.tab("Study plan")
        self.sessions = number(5,60," sessions")
        self.sessions.setMinimum(1)
        self.length = number(30,240," min")
        self.length.setMinimum(1)
        self.time = W.QTimeEdit(C.QTime(19,0))
        self.time.setDisplayFormat("h:mm AP")
        row(plan,self.sessions,self.length,self.time,None,action(self,"Add to Planner",self.publish,True))
        self.plan_info = text_label("","muted",True)
        plan.addWidget(self.plan_info)
        self.days = table(["Date","Activity","Topics","Cards"],2)
        self.days.itemSelectionChanged.connect(self.show_session)
        plan.addWidget(self.days,2)
        self.session_text = plain()
        self.session_text.setReadOnly(True)
        self.session_text.setMinimumHeight(70)
        plan.addWidget(self.session_text,1)
        guide = self.tab("Study guide")
        self.only_weak = W.QCheckBox("Weak cards only")
        row(guide,self.only_weak,None,action(self,"Save to Notes",self.save_guide),
            action(self,"Export text",self.export,True))
        self.guide = plain()
        self.guide.setReadOnly(True)
        guide.addWidget(self.guide,1)
        log = self.tab("History")
        self.kind = combo(["All attempts","Quizzes","Practice exams","Scheduled exams"])
        self.summary = text_label("","heavy3",True)
        row(log,self.kind,(self.summary,1))
        self.log = table(["When","Deck or exam","Type","Score","Time"],1)
        log.addWidget(self.log,1)
        self.details = plain()
        self.details.setReadOnly(True)
        self.details.setMinimumHeight(135)
        log.addWidget(self.details,1)
        self.course.currentIndexChanged.connect(self.refresh)
        self.deck.currentIndexChanged.connect(self.load)
        self.exam.currentIndexChanged.connect(self.plan)
        self.sessions.valueChanged.connect(self.plan)
        self.only_weak.toggled.connect(self.update_guide)
        self.kind.currentIndexChanged.connect(self.show_history)
        self.log.itemSelectionChanged.connect(self.show_report)
        self.rollover = C.QTimer(self)
        self.rollover.setInterval(30000)
        self.rollover.timeout.connect(self.roll_day)
        self.rollover.start()
        self.today = date.today()

    def roll_day(self):
        if self.isVisible() and date.today()!=self.today:
            self.refresh()

    def tab(self,name):
        w = W.QWidget()
        layout = W.QVBoxLayout(w)
        layout.setContentsMargins(12,10,12,10)
        layout.setSpacing(8)
        self.tabs.addTab(w,name)
        return layout

    def refresh(self,*_):
        self.today = date.today()
        fill_combo(self.course,self.store.list("courses"),"All courses",course_label,self.course.currentData())
        self.decks = deck_picker(self.deck,self.store,self.deck.currentData(),self.course.currentData())
        self.load()

    def load(self,*_):
        deck_id = self.deck.currentData()
        self.selected = next((r for r in self.decks if r["id"]==deck_id),None)
        self.course_id = self.selected["course_id"] if self.selected else self.course.currentData()
        self.pool = E.cards(self.store,deck_id,self.course_id)
        self.weak_cards = sorted([r for r in self.pool if r["weak"]],key=E.priority)
        due = sum(r["due"] <= date.today().isoformat() for r in self.pool)
        self.limit_questions()
        self.stats.setText(f"{len(self.pool)} cards     ·     {due} due     ·     {len(self.weak_cards)} need practice"
                           if self.pool else "Use Manage cards to create a deck or import a CSV.")
        self.frame_title = (self.selected["name"] if self.selected else
                            ("Unfiled cards" if deck_id == E.UNFILED else "All decks"))
        if self.course.currentData() and not self.selected:
            self.frame_title += " · "+self.course.currentText()
        self.why.setText("A miss in the last five tries or the latest confidence at 1–2 out of 5. Double-click to review."
                         if self.weak_cards else "No weak cards to show. Review cards or try a quiz to find gaps.")
        populate(self.trouble,self.weak_cards,lambda r:[r["front"],r["topic"] or "General",
            f"{r['misses']} of {r['recent']}",f"{r['confidence']}/5" if r["confidence"] else "—"])
        self.upcoming = E.active_exams(self.store,self.course_id)
        chosen = self.exam.currentData()
        # Never silently link an all-course quiz to an unrelated course's next exam.
        if self.exam_scope != self.course_id or (chosen and not any(r["id"] == chosen for r in self.upcoming)):
            chosen = self.upcoming[0]["id"] if self.course_id and self.upcoming else None
        self.exam_scope = self.course_id
        fill_combo(self.exam,self.upcoming,"No linked exam",lambda r:r["title"]+" · "+r["due_date"],chosen)
        self.plan()
        self.update_guide()
        self.show_history()

    def limit_questions(self):
        available = len(self.weak_cards if self.weak.isChecked() else self.pool)
        previous = self.count.value()
        self.count.setMaximum(max(1, min(available, E.MAX_QUESTIONS)))
        if available and previous == 1 and getattr(self,"last_available",0) <= 1:
            self.count.setValue(min(10,available))
        self.last_available = available

    def open_card(self):
        key = selected_id(self.trouble)
        if key is not None:
            self.main.navigate("Flashcards")
            self.main.pages["Flashcards"].locate(key)

    def manage(self):
        self.main.navigate("Flashcards")
        ui = self.main.pages["Flashcards"]
        ui.search.clear()
        set_key(ui.course,self.course.currentData())
        set_key(ui.deck,self.deck.currentData())

    def new_exam(self):
        d = AssignmentDialog(self,self.store,preset_course=self.course_id,
                             preset_date=(date.today()+timedelta(days=7)).isoformat())
        d.setWindowTitle("Schedule an exam")
        d.kind.setCurrentText("Exam")
        d.kind.setEnabled(False)
        d.has_due.setEnabled(False)
        if d.exec():
            values = d.values()
            key = self.store.create("assignments",values)
            if self.course_id and self.course_id!=values["course_id"]:
                self.deck.setCurrentIndex(0)
                self.course.setCurrentIndex(0)
            self.refresh()
            if self.exam.findData(key) >= 0:
                set_key(self.exam,key)
            else:
                self.kind.setCurrentIndex(3)
                self.tabs.setCurrentIndex(3)
                self.show_history()

    def target(self):
        return next((r for r in self.upcoming if r["id"]==self.exam.currentData()),None)

    def start(self,timed):
        mode = self.mode.currentText()
        questions = E.questions(self.pool,mode,self.count.value(),self.weak.isChecked())
        exam = self.target()
        title = self.frame_title+(" · "+exam["title"] if exam else "")
        d = Practice(self,questions,title[:500],mode,self.minutes.value()*60 if timed else 0,
                     self.selected["uid"] if self.selected else "",exam["uid"] if exam else "")
        if d.exec():
            self.kind.setCurrentIndex(0)
            self.load()
            self.tabs.setCurrentIndex(3)
            self.show_history(chosen=d.result_key)

    def plan(self,*_):
        exam = self.target()
        self.remaining.setText(E.countdown(exam) if exam else "No countdown")
        self.plan_rows = E.make_plan(exam,self.pool,self.sessions.value())
        self.plan_info.setText("Sessions run through the day before the exam. Choose a row to see its questions."
            if self.plan_rows and exam["due_date"]>date.today().isoformat() else
            "Your exam is today. Choose a time before it starts." if self.plan_rows else
            "Choose a dated exam and a deck with cards. You can also set the type to Exam in Assignments.")
        self.days.blockSignals(True)
        populate(self.days,self.plan_rows,lambda r:[r["day"],r["task"],r["topics"],str(r["count"])],selected=1)
        self.days.blockSignals(False)
        self.show_session()

    def show_session(self):
        key = selected_id(self.days)
        self.session_text.setPlainText(next((r["notes"] for r in self.plan_rows if r["id"]==key),""))

    def publish(self):
        if not self.plan_rows:
            raise ValueError("Choose a dated exam and add some cards first.")
        scope = self.selected["uid"] if self.selected else ("unfiled" if self.deck.currentData() else "all")
        count = E.publish_plan(self.store,self.target(),self.plan_rows,self.time.time().toString("HH:mm"),
                               self.length.value(),scope)
        self.plan_info.setText(f"Added {count} sessions to Planner. Existing days kept their original times.")

    def update_guide(self,*_):
        rows = self.weak_cards if self.only_weak.isChecked() else self.pool
        self.guide.setPlainText(E.guide(self.frame_title,rows) if rows else "No cards match this selection.")

    def require_guide(self):
        if not (self.weak_cards if self.only_weak.isChecked() else self.pool):
            raise ValueError("Select some cards first.")
        return self.guide.toPlainText()

    def save_guide(self):
        body = self.require_guide()
        exam = self.target()
        self.store.create("notes",dict(title="Study guide · "+self.frame_title,body=body,
                          course_id=exam["course_id"] if exam else self.course_id,
                          assignment_id=exam["id"] if exam else None,tags="study guide"))
        self.main.statusBar().showMessage("Saved an editable copy in Notes.",5000)

    def export(self):
        body = self.require_guide()
        path = W.QFileDialog.getSaveFileName(self,"Export study guide","Study guide.txt","Text (*.txt)")[0]
        if path:
            dest = Path(path)
            if dest.resolve()==self.store.path.resolve():
                raise ValueError("Choose a different destination.")
            dest.write_text(body+"\n",encoding="utf-8")
            self.main.statusBar().showMessage("Study guide exported.",4000)

    def show_history(self,*_,chosen=None):
        kind = self.kind.currentIndex()
        if kind==3:
            self.results = list(reversed(E.exams(self.store,self.course_id)))
            self.summary.setText("Exam assignments and recorded grades")
            def cells(r):
                score = f"{r['earned']:g}/{r['possible']:g}" if r["earned"] is not None and r["possible"] else "—"
                return [r["due_date"] or "Undated",r["title"],r["status"],score,"—"]
        else:
            uid = self.selected["uid"] if self.selected else None
            attempts = E.history(self.store,uid)
            if not self.selected and (self.course.currentData() or self.deck.currentData()==E.UNFILED):
                ids = {r["uid"] for r in self.pool}
                attempts = [a for a in attempts if any(q["uid"] in ids for q in a["questions"])]
            self.results = [a for a in attempts if not kind or bool(a["limit_s"])==(kind==2)]
            self.summary.setText(f"{len(self.results)} attempts   ·   Select one to check your answers.")
            def cells(r):
                return [local_time(r),r["title"],"Exam" if r["limit_s"] else "Quiz",
                        f"{r['score']}/{r['total']}  ·  {r['percent']}%",length(r["elapsed_s"])]
        self.log.blockSignals(True)
        populate(self.log,self.results,cells,selected=chosen or (self.results[0]["id"] if self.results else None))
        self.log.blockSignals(False)
        self.show_report()

    def show_report(self):
        r = next((r for r in self.results if r["id"]==selected_id(self.log)),None)
        if not r:
            text = "Completed quizzes and practice exams appear here. Choose All decks for the full history."
        elif self.kind.currentIndex()==3:
            text = "\n".join([r["title"],r["course"] or "No course",r["status"],r["detail"]])
        else:
            text = answer_report(r)
        self.details.setPlainText(text)

