"""Academic Intelligence. Reports read the current workspace and never store counters."""
from __future__ import annotations
from datetime import date,timedelta
from pathlib import Path

from .appearance import local_style, ink, tokens
from .qt import QtCore as C, QtWidgets as W, QtGui as G
from . import insights as I, academic as A
from .board import (action, row, text_label, number, form, Sheet, set_key, day_box, day_iso, edit_card)
from .ui import Page, confirm, fill_combo, populate, table, selected_id, plain, combo, guarded
from .flashcards import picker
from .study import LogTime


class WeekChart(W.QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(138)
        self.days = []

    def display(self,week,today):
        self.days,self.today = week["days"],today
        summary = "\n".join(f"{d['date']}   {I.goal_text(d['seconds'],d['goal'])}" for d in self.days)
        self.setAccessibleName("Daily study time\n"+summary)
        self.setToolTip(summary)
        self.update()

    def paintEvent(self,event):
        if not self.days:
            return
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        top,base = 28,self.height()-33
        width = self.width()/7
        scale = (base-top)/max(60,max(max(r["seconds"],r["goal"]) for r in self.days))
        font = self.font()
        font.setPixelSize(round(12*tokens()["scale"]))
        for i,r in enumerate(self.days):
            x = (i+.5)*width
            bar = min(54,width*.58)
            amount,goal = r["seconds"],r["goal"]
            future = r["date"]>self.today
            now = r["date"]==self.today
            painter.setPen(C.Qt.NoPen)
            painter.setBrush(G.QColor(tokens()["alt"]))
            painter.drawRoundedRect(C.QRectF(x-bar/2,top,bar,base-top),5,5)
            if amount:
                h = max(3,amount*scale)
                painter.setBrush(G.QColor(tokens()["link"] if not goal or amount>=goal else "#6593b8"))
                painter.drawRoundedRect(C.QRectF(x-bar/2,base-h,bar,h),4,4)
            if goal:
                y = base-goal*scale
                painter.setPen(G.QPen(G.QColor("#c97624"),2))
                painter.drawLine(C.QPointF(x-bar/2-3,y),C.QPointF(x+bar/2+3,y))
            font.setBold(now)
            painter.setFont(font)
            painter.setPen(G.QColor(tokens()["muted"] if future else tokens()["link"] if now else tokens()["text"]))
            label = "—" if future else I.duration(amount) if amount<3600 or not amount%60 else I.duration(amount//60*60)
            painter.drawText(C.QRectF(i*width,0,width,22),C.Qt.AlignCenter,label)
            painter.drawText(C.QRectF(i*width,base+4,width,23),C.Qt.AlignCenter,r["date"].strftime("%a %d"))
        painter.end()


class Metric(W.QFrame):
    def __init__(self,title,goal=False):
        super().__init__()
        self.setObjectName("tile3")
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(14,12,14,12)
        layout.setSpacing(5)
        layout.addWidget(text_label(title,"smallCap"))
        self.value = text_label("—","metric")
        self.detail = text_label("","caption3",True)
        layout.addWidget(self.value)
        layout.addWidget(self.detail)
        self.progress = W.QProgressBar()
        self.progress.setFixedHeight(6)
        self.progress.setTextVisible(False)
        local_style(self.progress,"QProgressBar{border:0;background:#e5edf2;border-radius:3px} "
                                    "QProgressBar::chunk{background:#0a8074;border-radius:3px}")
        if goal:
            layout.addWidget(self.progress)
        layout.addStretch()

    def show_goal(self,value,goal):
        self.value.setText(I.duration(value))
        self.detail.setText(f"{value*100//goal}% of {I.duration(goal)}" if goal else "No goal set")
        self.progress.setValue(min(100,value*100//goal) if goal else 0)


class Insights(Page):
    def __init__(self,main):
        super().__init__(main)
        self.layout.setSpacing(9)
        self.offset = 0
        self.activity = None
        self.tasks = []
        self.budget_default = None
        self.range_label = text_label("","heavy3",True)
        row(self.layout,(self.range_label,1),action(self,"Log time",self.log),
            action(self,"Edit goals",self.goals),action(self,"Focus",lambda:self.focus(),True))
        self.tabs = W.QTabWidget()
        self.tabs.setUsesScrollButtons(True)
        self.tabs.tabBar().setElideMode(C.Qt.ElideRight)
        self.tabs.currentChanged.connect(lambda *_:self.update_title() if self.activity else None)
        self.layout.addWidget(self.tabs,1)
        home = self.tab("Overview")
        self.daily,self.weekly,self.streak = Metric("TODAY",True),Metric("THIS WEEK",True),Metric("STUDY STREAK")
        row(home,(self.daily,1),(self.weekly,1),(self.streak,1))
        self.stats = text_label("","heavy3",True)
        home.addWidget(self.stats)
        self.chart = WeekChart()
        home.addWidget(self.chart,1)
        self.legend = text_label("Orange marks your daily goal. Blue shows time below goal and teal shows a goal reached.","muted",True)
        home.addWidget(self.legend)
        panel = W.QFrame()
        panel.setObjectName("tile3")
        rec = W.QVBoxLayout(panel)
        rec.setContentsMargins(14,11,14,11)
        self.next_title = text_label("","sectionTitle",True)
        self.next_reason = text_label("","caption3",True)
        self.next_btn = action(self,"Open in Focus",lambda:self.focus(self.tasks[0]),True)
        rec.addWidget(text_label("SUGGESTED NEXT","smallCap"))
        row(rec,None,action(self,"View workload",lambda:self.tabs.setCurrentIndex(2)),self.next_btn)
        rec.addWidget(self.next_title)
        rec.addWidget(self.next_reason)
        home.addWidget(panel)

        report = self.tab("Weekly report")
        self.dates = text_label("","heavy3",True)
        self.later = action(self,"Next",lambda:self.shift(1))
        row(report,action(self,"Previous",lambda:self.shift(-1)),self.later,
            action(self,"This week",lambda:self.shift(0)),None)
        report.addWidget(self.dates)
        self.report_stats = text_label("","heavy3",True)
        report.addWidget(self.report_stats)
        self.by_course = table(["Course","Time","Sessions"])
        self.by_subject = table(["Subject","Time","Sessions"])
        for grid in (self.by_course,self.by_subject):
            grid.setMinimumHeight(115)
        row(report,(self.by_course,1),(self.by_subject,1))
        self.report = plain()
        self.report.setReadOnly(True)
        self.report.setMinimumHeight(118)
        report.addWidget(self.report,1)
        row(report,action(self,"Add reflection",lambda:self.journal("Reflection")),None,
            action(self,"Copy report",self.copy_report),action(self,"Export text",self.export,True))

        work = self.tab("Workload")
        self.horizon = combo(["7 days","14 days","28 days"],"14 days")
        self.budget = number(60,1440," min")
        self.fallback = number(30,1440," min")
        for w in (self.budget,self.fallback):
            w.setMinimum(1)
        row(work,self.horizon,None)
        row(work,text_label("Per day"),self.budget,text_label("If unestimated"),self.fallback,None)
        self.load_summary = text_label("","heavy3",True)
        work.addWidget(self.load_summary)
        self.work = table(["Recommended order","Due","Time left","Priority"])
        self.work.setMinimumHeight(125)
        self.work.itemSelectionChanged.connect(self.describe)
        self.work.itemDoubleClicked.connect(lambda *_:guarded(self,self.edit_task))
        work.addWidget(self.work,2)
        self.reason = text_label("","caption3",True)
        row(work,(self.reason,1),action(self,"Edit task",self.edit_task),
            action(self,"Open in Focus",lambda:self.focus(self.selected_task()),True))
        self.pressure = table(["Due by","Items","Due that day","Total due","Available","Shortfall"])
        self.pressure.setMinimumHeight(115)
        for grid in (self.work,self.pressure):
            grid.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Ignored)
        work.addWidget(self.pressure,1)
        self.load_note = text_label("","muted",True)
        work.addWidget(self.load_note)

        semester = self.tab("Semester && grades")
        self.term = picker()
        self.score = number(85,100," %")
        row(semester,(self.term,1),text_label("Assume ungraded scores of"),self.score)
        self.term_info = text_label("","heavy3",True)
        semester.addWidget(self.term_info)
        self.term_bar = W.QProgressBar()
        self.term_bar.setFixedHeight(8)
        self.term_bar.setTextVisible(False)
        local_style(self.term_bar,"QProgressBar{border:0;background:#e5edf2} QProgressBar::chunk{background:#0a8074}")
        semester.addWidget(self.term_bar)
        self.marks = table(["Course","Done","Study time","Current","Forecast","Target","Needed"])
        self.marks.itemSelectionChanged.connect(self.grade_details)
        self.marks.itemDoubleClicked.connect(lambda *_:guarded(self,self.open_grades))
        semester.addWidget(self.marks,1)
        self.grade_info = text_label("","heavy3",True)
        semester.addWidget(self.grade_info)
        semester.addWidget(text_label("Needed is the average on remaining work to reach your target. "
            "The forecast uses existing points and category weights. Changing this scenario leaves grades untouched.","muted",True))
        row(semester,None,action(self,"Open Grades",self.open_grades,True))

        history = self.tab("History")
        self.kind = combo(["All history","Achievements","Goal changes","Journal"])
        self.history_summary = text_label("","heavy3",True)
        row(history,self.kind,(self.history_summary,1),action(self,"Add milestone",lambda:self.journal("Milestone"),True))
        self.timeline = table(["Date","Type","Details"],2)
        self.timeline.itemSelectionChanged.connect(self.detail)
        history.addWidget(self.timeline,1)
        self.entry = plain()
        self.entry.setReadOnly(True)
        self.entry.setMaximumHeight(94)
        history.addWidget(self.entry)
        self.delete_entry = action(self,"Remove entry",self.remove_entry)
        row(history,(text_label("A study day has at least one logged session. A streak can continue through yesterday. "
            "Automatic achievements follow session and goal corrections.","muted",True),1),self.delete_entry)
        self.kind.currentIndexChanged.connect(self.history)
        self.term.currentIndexChanged.connect(self.grades)
        self.score.valueChanged.connect(self.grades)
        self.budget.valueChanged.connect(self.forecast)
        self.fallback.valueChanged.connect(self.forecast)
        self.horizon.currentIndexChanged.connect(self.forecast)
        self.midnight = C.QTimer(self)
        self.midnight.setInterval(30000)
        self.midnight.timeout.connect(self.roll_day)
        self.midnight.start()

    def tab(self,title):
        w = W.QWidget()
        layout = W.QVBoxLayout(w)
        layout.setContentsMargins(12,12,12,12)
        layout.setSpacing(9)
        self.tabs.addTab(w,title)
        return layout

    def roll_day(self):
        if self.isVisible() and self.activity and self.activity.today!=date.today():
            self.offset = 0
            self.refresh()

    def refresh(self):
        a = self.activity = I.Activity(self.store)
        w = a.week()
        self.daily.show_goal(a.by_day.get(a.today,0),a.daily*60)
        self.weekly.show_goal(w["seconds"],w["goal"])
        self.streak.value.setText(str(a.current)+(" day" if a.current==1 else " days"))
        self.streak.detail.setText(f"Best   {a.longest}   ·   Active this week   {w['active']}/7")
        self.stats.setText(f"This week    ·    {w['count']} sessions    ·    {I.duration(w['average'])} average"
                           f"    ·    {w['met']} daily goals met")
        self.chart.display(w,a.today)
        self.legend.setText("Orange marks your daily target. Blue is below goal and teal is at or above it."
                           if a.daily else "Log time or use Focus to record a session. Set a daily target in Edit goals.")
        self.update_title()
        self.show_report()
        self.history()
        if self.budget_default is None or self.budget.value()==self.budget_default:
            self.budget.blockSignals(True)
            self.budget.setValue(a.daily or 60)
            self.budget.blockSignals(False)
        self.budget_default = a.daily or 60
        self.forecast()
        terms = A.query(self.store,"SELECT * FROM terms ORDER BY begins DESC,name")
        prior = self.term.currentData()
        if not self.term.count():
            prior = next((r["id"] for r in terms if r["begins"] and r["begins"]<=a.today.isoformat()<=r["ends"]),None)
        fill_combo(self.term,terms,"All terms",lambda r:r["name"],prior)
        self.grades()

    def goals(self):
        d = Sheet(self,"Study goals",480,305)
        body,f = form()
        daily = number(self.activity.daily,1440," min")
        weekly = number(self.activity.weekly,10080," min")
        f.addRow("Daily target",daily)
        f.addRow("Weekly target",weekly)
        d.box.addWidget(body)
        d.box.addWidget(text_label("Daily changes start today. Weekly changes apply to the current week. "
                       "Use zero to turn off a target. Earlier weeks keep their goals.","caption3",True))
        d.box.addStretch()
        d.buttons(lambda:I.set_goals(self.store,daily.value(),weekly.value()),"Save goals")
        if d.exec():
            self.budget_default = None
            self.refresh()

    def log(self):
        if LogTime(self).exec():
            self.refresh()

    def focus(self,r=None):
        page = self.main.pages["Focus"]
        if r and page.duration:
            raise ValueError("Finish or reset the current Focus timer before switching assignments.")
        self.main.navigate("Focus")
        if r and self.main.current=="Focus":
            set_key(page.course,r["course_id"])
            set_key(page.work,r["id"])
            page.subject.setEditText("")
            if r["remaining"]:
                page.minutes.setValue(min(25,r["remaining"]))

    def shift(self,step):
        self.offset = min(0,self.offset+step) if step else 0
        self.show_report()

    def update_title(self):
        self.range_label.setText([f"Week of {self.activity.start:%b %d, %Y}", "Study time and practice",
            "Upcoming work", "Course progress", "Achievements and journal"][self.tabs.currentIndex()])

    def show_report(self):
        w = self.week = self.activity.week(self.activity.start+timedelta(weeks=self.offset))
        self.later.setEnabled(self.offset<0)
        self.dates.setText(f"{w['start']:%b %d} – {w['end']:%b %d, %Y}")
        self.report_stats.setText(I.goal_text(w["seconds"],w["goal"])+
            f"    ·    {w['active']} active days    ·    {w['count']} sessions    ·    {I.duration(w['average'])} average")
        for grid,rows in ((self.by_subject,w["subjects"]),(self.by_course,w["courses"])):
            populate(grid,[dict(r,id=i) for i,r in enumerate(rows,1)],
                     lambda r:[r["name"],I.duration(r["seconds"]),str(r["count"])])
        self.report.setPlainText(I.report(w))

    def copy_report(self):
        W.QApplication.clipboard().setText(self.report.toPlainText())
        self.main.statusBar().showMessage("Copied the weekly report.",3500)

    def export(self):
        path = W.QFileDialog.getSaveFileName(self,"Save weekly report",
                  f"StudyOS-week-{self.week['start']}.txt","Text (*.txt)")[0]
        if path:
            target = Path(path)
            if target.resolve()==self.store.path.resolve():
                raise ValueError("Choose a different destination.")
            target.write_text(self.report.toPlainText()+"\n",encoding="utf-8")
            self.main.statusBar().showMessage("Weekly report saved.",3500)

    def forecast(self,*_):
        if not self.activity:
            return
        days = (7,14,28)[self.horizon.currentIndex()]
        load = I.workload(self.store,self.activity.today,days,self.budget.value(),self.fallback.value())
        self.tasks = load["tasks"]
        self.next_btn.setEnabled(bool(self.tasks))
        if self.tasks:
            r = self.tasks[0]
            self.next_title.setText((r["course_code"] or r["course_name"] or "Independent")+"  ·  "+r["title"])
            self.next_reason.setText(r["reason"])
        else:
            self.next_title.setText("No open assignments")
            self.next_reason.setText("Add an assignment with a deadline and planned minutes in StudyBoard.")
        self.load_summary.setText(f"{I.duration(load['total']*60)} due   ·   {I.duration(load['available']*60)} available   ·   "
            +("Peak shortfall   "+I.duration(load["peak"]*60) if load["peak"] else "Within daily capacity"))
        key = selected_id(self.work)
        if not any(r["id"]==key for r in self.tasks):
            key = self.tasks[0]["id"] if self.tasks else None
        self.work.blockSignals(True)
        populate(self.work,self.tasks,lambda r:[(r["course_code"] or r["course_name"] or "Independent")+"  ·  "+r["title"],r["due_date"] or "Undated",
             I.duration(r["remaining"]*60)+("" if r["known"] else " *"),r["priority"]],selected=key)
        self.work.blockSignals(False)
        self.describe()
        populate(self.pressure,load["days"],lambda r:[r["day"].strftime("%a %b %d"),str(r["count"]),
             I.duration(r["minutes"]*60),I.duration(r["total"]*60),I.duration(r["available"]*60),
             I.duration(r["gap"]*60) if r["gap"] else "—"],
             color=lambda r,j:"#a23a16" if j==5 and r["gap"] else None)
        for i,r in enumerate(load["days"]):
            for j in range(self.pressure.columnCount()):
                self.pressure.item(i,j).setToolTip("\n".join(r["titles"]) or "No deadlines")
        self.load_note.setText(f"Overdue work counts today. Available time subtracts today’s logged sessions. "
                               f"* {load['assumed']} estimates assumed in this window. {load['undated']} undated tasks excluded.")

    def selected_task(self):
        key = selected_id(self.work)
        r = next((r for r in self.tasks if r["id"]==key),None)
        if not r:
            raise ValueError("Select an assignment first.")
        return r

    def describe(self):
        if selected_id(self.work) is None:
            self.reason.setText("Select an open assignment to see what to do next.")
            return
        r = self.selected_task()
        self.reason.setText((r["course_name"] or "Independent")+"   ·   "+r["reason"])

    def edit_task(self):
        edit_card(self.main,self.selected_task()["id"])

    def grades(self,*_):
        if not self.activity:
            return
        data = I.semester(self.store,self.term.currentData(),self.activity.today,self.score.value())
        self.courses = data["courses"]
        done,total = data["done"],data["total"]
        time = data["elapsed"]
        portion = f"{done}/{total} submitted or completed"+(f" ({100*done//total}%)" if total else "")
        dates = (f"{time:.0f}% of term elapsed" if time is not None else
                 "Set term dates in Courses" if data["term"] else "All terms")
        self.term_info.setText(f"{dates}    ·    {portion}    ·    {data['overdue']} overdue")
        self.term_bar.setValue(100*done//total if total else 0)
        self.term_bar.setToolTip("Share of assignments submitted or completed")
        key = selected_id(self.marks)
        if not any(r["id"]==key for r in self.courses):
            key = self.courses[0]["id"] if self.courses else None
        self.marks.blockSignals(True)
        populate(self.marks,self.courses,lambda r:[r["name"],f"{r['done']}/{r['total']}",I.duration(r["seconds"]),
             I.pct(r["current"]),I.pct(r["projected"]),I.pct(r["target"]),
             ">100%" if r["needed"] is not None and r["needed"]>100.0000001 else I.pct(r["needed"])],selected=key)
        self.marks.blockSignals(False)
        self.grade_details()

    def grade_details(self):
        key = selected_id(self.marks)
        r = next((x for x in self.courses if x["id"]==key),None)
        if not r:
            self.grade_info.setText("Choose a course to explore its forecast.")
            return
        summary = f"{r['name']}   ·   {r['remaining']} ungraded items modeled   ·   {r['overdue']} overdue"
        if r["excluded"]:
            summary += f"\n{r['excluded']} excluded. Set possible points and any required categories in Grades."
        elif not r["remaining"]:
            summary += "\nNo ungraded work with known points remains."
        if r["needed"] is not None and r["needed"]>100.0000001:
            summary += f"\nEven with full marks, projected grade is {I.pct(r['best'])}."
        self.grade_info.setText(summary)

    def open_grades(self):
        key = selected_id(self.marks)
        if key is None:
            raise ValueError("Select a course first.")
        self.main.navigate("Grades")
        set_key(self.main.pages["Grades"].course,key)

    def journal(self,kind):
        d = Sheet(self,"Add "+kind.lower(),530,360)
        day = day_box((self.week["through"] if kind=="Reflection" else date.today()).isoformat())
        day.setMaximumDate(C.QDate.currentDate())
        if kind=="Reflection":
            day.setDateRange(C.QDate.fromString(self.week["start"].isoformat(),"yyyy-MM-dd"),
                             C.QDate.fromString(self.week["through"].isoformat(),"yyyy-MM-dd"))
        body = plain("","What went well? What will you change?" if kind=="Reflection" else "What did you achieve?")
        row(d.box,text_label("Date"),day,None)
        d.box.addWidget(body,1)
        d.box.addWidget(text_label("Saved in History and the weekly report. Shared with paired workspaces on sync.","caption3",True))
        d.buttons(lambda:I.add_entry(self.store,kind,date.fromisoformat(day_iso(day)),body.toPlainText()),"Save entry")
        if d.exec():
            self.kind.setCurrentIndex(0)
            self.refresh()

    def history(self,*_):
        a = self.activity
        if not a:
            return
        items = []
        choice = self.kind.currentIndex()
        if choice in (0,1):
            items.extend((d.isoformat(),"","Achievement",label,"") for d,label in a.awards)
        if choice in (0,2):
            items.extend((r["day"],r["stamp"],"Goal change",r["period"]+"   ·   "+
                         (I.duration(r["minutes"]*60) if r["minutes"] else "Off"),"") for r in a.goals.rows)
        if choice in (0,3):
            items.extend((r["day"],r["stamp"],r["kind"],r["body"],r["uid"]) for r in a.journal)
        self.lines = [dict(id=n,day=d,kind=k,body=body,uid=uid) for n,(d,_,k,body,uid) in enumerate(sorted(items,reverse=True),1)]
        self.history_summary.setText(f"{len(a.awards)} achievements   ·   Best streak   {a.longest} days")
        self.timeline.blockSignals(True)
        populate(self.timeline,self.lines,lambda r:[r["day"],r["kind"]," ".join(r["body"].split())],selected=1)
        self.timeline.blockSignals(False)
        self.detail()

    def detail(self):
        key = selected_id(self.timeline)
        self.delete_entry.setEnabled(any(r["uid"] for r in self.lines if r["id"]==key))
        self.entry.setPlainText(next((r["body"] for r in self.lines if r["id"]==key),
                                     "Your milestones, goal changes and reflections will appear here."))

    def remove_entry(self):
        key = selected_id(self.timeline)
        uid = next((r["uid"] for r in self.lines if r["id"]==key),None)
        if uid and confirm(self,"Remove this journal entry from History and future reports? This change will sync."):
            I.remove_entry(self.store,uid)
            self.refresh()
