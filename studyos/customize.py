"""Local workspace preferences, keyboard commands and reminders."""
from __future__ import annotations
import json
import sys
from pathlib import Path
from datetime import date,datetime,timedelta

from .qt import QtCore as C, QtGui as G, QtWidgets as W
from . import appearance as T
from .ui import Settings,wrap_scroll,combo,plain,guarded,message,card,confirm
from .board import action,row,number,Sheet,form,text_label

SECTIONS = ("Next exam and date","Course and task counts","Deadlines","Courses and quick actions")
KEYS = {"Dashboard":"Ctrl+1","Planner":"Ctrl+2","StudyBoard":"Ctrl+3","Focus":"Ctrl+4",
        "Insights":"Ctrl+5","New assignment":"Ctrl+Shift+A","New note":"Ctrl+Shift+N",
        "Settings":"Ctrl+,","Toggle theme":"Ctrl+Shift+L","Show shortcuts":"Ctrl+/"}
FIXED = {"Search":"Ctrl+K","Save":"Ctrl+S"}
SCALES = (100,110,125,140)
DEFAULTS = dict(theme="Light",accent="Teal",contrast=False,scale=100,sections=list(SECTIONS),
                limit=12,keys=KEYS.copy(),deadlines=True,overdue=True,lead=1,focus=True,
                synced=False,issues=True,sound=False,quiet=False,start=22,end=8)


def read_prefs(store):
    p = dict(DEFAULTS)
    try:
        values = json.loads(store.get_setting("preferences9","{}"))
        if not isinstance(values,dict):
            return p
        for k,v in values.items():
            if k in p and type(v)==type(p[k]):
                if k=="keys":
                    try:
                        if set(v)!=set(KEYS):
                            continue
                        v = check_keys(v)
                    except (ValueError,TypeError):
                        continue
                if k=="sections" and (not v or not all(s in SECTIONS for s in v) or len(set(v))!=len(v)):
                    continue
                bounds = {"theme":("Light","Dark"),"accent":T.ACCENTS,"scale":SCALES,
                          "start":range(24),"end":range(24),"lead":range(15),"limit":range(1,51)}
                if k not in bounds or v in bounds[k]:
                    p[k] = v
    except (ValueError,TypeError,RecursionError):
        pass
    return p


def check_keys(values):
    reserved = {x.casefold() for x in (*FIXED.values(),"Ctrl+A","Ctrl+X","Ctrl+C","Ctrl+V",
                 "Ctrl+Z","Ctrl+Shift+Z","Ctrl+Y","Ctrl+F","Ctrl+P","Ctrl+Q","Ctrl+W","Ctrl+B","Ctrl+U","Ctrl+I",
                 "Alt+F4","Ctrl+Tab","Ctrl+Shift+Tab")}
    result = {}
    for name in KEYS:
        value = values.get(name,"")
        if not isinstance(value,str):
            raise ValueError("Choose a valid keyboard shortcut.")
        if not value:
            result[name] = ""
            continue
        seq = G.QKeySequence(value)
        text = seq.toString(G.QKeySequence.PortableText)
        if (seq.count()!=1 or not text or not ("Ctrl+" in text or "Alt+" in text or
                text in [f"F{i}" for i in range(1,13)]) or text.endswith("+Tab")):
            raise ValueError(f"Use a single shortcut with Command, Ctrl, Alt or a function key for {name}.")
        if text.casefold() in reserved:
            raise ValueError(f"{text} is already in use. Choose another shortcut for {name}.")
        reserved.add(text.casefold())
        result[name]=text
    return result


def shown(key):
    return G.QKeySequence(key).toString(G.QKeySequence.NativeText) if key else "Off"


def quiet(p,hour):
    a,b = p["start"],p["end"]
    return p["quiet"] and (a<=hour<b if a<b else hour>=a or hour<b)


def reminders(store,p,today=None):
    today = today or date.today()
    top = (today+timedelta(days=p["lead"])).isoformat()
    rows = store.due(end=top)
    return [r for r in rows if r["due_date"] and r["status"] not in ("Completed","Submitted")
            and not r["archived"] and (p["overdue"] if r["due_date"]<today.isoformat() else p["deadlines"])]


class Alerts(W.QFrame):
    def __init__(self,main):
        super().__init__()
        self.setObjectName("notice9")
        self.main=main
        flex = W.QHBoxLayout(self)
        flex.setContentsMargins(12,5,7,5)
        self.text=text_label("","heavy3",True)
        flex.addWidget(self.text,1)
        self.open = action(self,"Review",self.review)
        flex.addWidget(self.open)
        flex.addWidget(action(self,"Dismiss",self.hide))
        self.hide()
        self.today=date.today()
        self.clock=C.QTimer(self)
        self.clock.setInterval(60000)
        self.clock.timeout.connect(lambda:guarded(self,self.tick))
        self.clock.start()

    def review(self):
        self.hide()
        if self.where=="Sync":
            self.main.sync4.click()
        else:
            self.main.navigate(self.where)

    def alert(self,kind,text,where):
        p=self.main.prefs
        if (kind and not p[kind]) or quiet(p,datetime.now().hour):
            return False
        self.where=where
        self.text.setText(text)
        self.setAccessibleName(text)
        self.show()
        if p["sound"]:
            W.QApplication.beep()
        return True

    def tick(self):
        m = self.main
        if not m.isVisible() or W.QApplication.activeModalWidget() or not m.isEnabled():
            return
        if self.today!=date.today():
            self.today=date.today()
            m.today.setText(C.QDate.currentDate().toString("MMM d, yyyy"))
            if m.current in ("Dashboard","Planner","Assignments","Insights","Exam Prep"):
                m.pages[m.current].refresh()
        if getattr(self,"last_check",None)==self.today or quiet(m.prefs,datetime.now().hour):
            return
        if m.store.get_setting("last_alert_day")==self.today.isoformat():
            self.last_check=self.today
            return
        items = reminders(m.store,m.prefs,self.today)
        self.last_check=self.today
        if items:
            late=sum(r["due_date"]<self.today.isoformat() for r in items)
            count=len(items)-late
            if self.alert(None,f"Deadlines   ·   {late} overdue   ·   {count} due today or soon   ·   {items[0]['title'][:65]}","Assignments"):
                m.store.set_setting("last_alert_day",self.today.isoformat())


class Preferences(Settings):
    def __init__(self,main):
        super().__init__(main)
        self.tabs=W.QTabWidget()
        workspace=W.QWidget()
        data=W.QVBoxLayout(workspace)
        data.addWidget(text_label("Workspace tools","sectionTitle"))
        sample=action(self,"Open sample",main.open_sample)
        sync=action(self,"Local Sync",main.sync4.click,True)
        for b in (sync,sample):
            b.setEnabled(not main.sample)
        row(data,action(self,"Welcome tour",main.tour),sample,sync,None)
        while self.layout.count():
            data.addItem(self.layout.takeAt(0))
        self.layout.addWidget(self.tabs)
        updates=self.tab("Software Updates")
        from . import __version__
        from .updates import show as show_updates
        updates.addWidget(text_label("Installed version: " + __version__, "sectionTitle"))
        updates.addWidget(text_label("Check GitHub for a stable release. Download the installer from the release page, back up your workspace, and quit before replacing the app.", "caption3", True))
        updates.addWidget(action(self,"Check for updates",lambda:show_updates(main),True))
        updates.addStretch(1)
        appearance=self.tab("Appearance")
        appearance.addWidget(text_label("Display","sectionTitle"))
        grid,f=form()
        self.mode=combo(["Light","Dark"])
        self.accent=combo(list(T.ACCENTS))
        self.scale=combo([f"{n}%" for n in SCALES])
        self.high=W.QCheckBox("Increase text and border contrast")
        for title,w in (("Theme",self.mode),("Accent",self.accent),("Text size",self.scale),("Accessibility",self.high)):
            w.setAccessibleName(title)
            f.addRow(title,w)
        appearance.addWidget(grid)
        self.swatches=[]
        colors = row(appearance)
        for name,values in T.ACCENTS.items():
            b=action(self,name,lambda name=name:self.accent.setCurrentText(name))
            b.setAccessibleName("Choose "+name+" accent")
            b.setStyleSheet("QPushButton{background:"+values[0]+";color:white;padding:6px 8px;border:2px solid transparent;}"
                            "QPushButton:focus {border-color:#ffca57;}")
            colors.addWidget(b)
            self.swatches.append(b)
        colors.addStretch()
        appearance.addWidget(text_label("Tab and Shift+Tab move between controls. A visible outline marks keyboard focus. "
                            "Use the Shortcuts tab to change your keys.","caption3",True))
        row(appearance,action(self,"Restore display defaults",self.defaults),None,
            action(self,"Apply appearance",self.apply_look,True))
        appearance.addStretch()
        home=self.tab("Dashboard")
        home.addWidget(text_label("Choose sections and arrange them in reading order.","heavy3",True))
        self.sections=W.QListWidget()
        self.sections.setAccessibleName("Visible dashboard sections")
        home.addWidget(self.sections,1)
        self.limit=number(12,50)
        self.limit.setMinimum(1)
        self.limit.setAccessibleName("Number of deadlines")
        row(home,action(self,"Move up",lambda:self.move_section(-1)),action(self,"Move down",lambda:self.move_section(1)),
            None,text_label("Deadline rows"),self.limit)
        row(home,action(self,"Restore layout",lambda:self.load_sections(DEFAULTS)),None,
            action(self,"Save dashboard",self.save_home,True))
        keys=self.tab("Shortcuts")
        keys.addWidget(text_label("Select a field and press a shortcut. Clear a field to turn it off. "
                       "Search and Save stay available everywhere.","caption3",True))
        grid=W.QGridLayout()
        self.keys={}
        for i,name in enumerate(KEYS):
            w=W.QKeySequenceEdit()
            if hasattr(w,"setMaximumSequenceLength"):
                w.setMaximumSequenceLength(1)
            if hasattr(w,"setClearButtonEnabled"):
                w.setClearButtonEnabled(True)
            w.setAccessibleName(name+" shortcut")
            self.keys[name]=w
            col=i//5*2
            grid.addWidget(text_label(name),i%5,col)
            grid.addWidget(w,i%5,col+1)
        keys.addLayout(grid)
        keys.addWidget(text_label("      ".join(n+"    "+shown(k) for n,k in FIXED.items()),"heavy3",True))
        row(keys,action(self,"Restore shortcuts",lambda:self.load_keys(KEYS)),None,
            action(self,"Save shortcuts",self.save_keys,True))
        keys.addStretch()
        alerts=self.tab("Alerts")
        alerts.addWidget(text_label("In-app notifications","sectionTitle"))
        alerts.addWidget(text_label("Reminders appear in StudyOS while it is open. Deadline summaries appear once per day.","caption3",True))
        self.flags={}
        for key,caption in (("deadlines","Deadlines and exams coming up"),("overdue","Overdue work"),
                    ("focus","Focus timer finished"),("synced","Successful automatic sync"),("issues","Sync errors and conflicts"),
                    ("sound","Play a system beep with alerts"),("quiet","Quiet hours")):
            self.flags[key]=W.QCheckBox(caption)
            alerts.addWidget(self.flags[key])
        self.lead=number(1,14,"")
        self.start=number(22,23,":00")
        self.end=number(8,23,":00")
        for w,label in ((self.lead,"Days ahead"),(self.start,"Quiet hours start"),(self.end,"Quiet hours end")):
            w.setAccessibleName(label)
        row(alerts,text_label("Days ahead"),self.lead,None,text_label("Quiet from"),self.start,text_label("to"),self.end)
        row(alerts,action(self,"Preview deadlines",self.preview),None,action(self,"Save alerts",self.save_alerts,True))
        alerts.addStretch()
        self.tabs.addTab(wrap_scroll(workspace),"Workspace")
        self.tabs.setUsesScrollButtons(True)
        self.load()

    def tab(self,title):
        w=W.QWidget()
        box=W.QVBoxLayout(w)
        box.setContentsMargins(16,16,16,16)
        box.setSpacing(12)
        self.tabs.addTab(wrap_scroll(w),title)
        return box

    def load_sections(self,p):
        self.sections.clear()
        for name in p["sections"]+[n for n in SECTIONS if n not in p["sections"]]:
            item=W.QListWidgetItem(name)
            item.setFlags(item.flags()|C.Qt.ItemIsUserCheckable)
            item.setCheckState(C.Qt.Checked if name in p["sections"] else C.Qt.Unchecked)
            self.sections.addItem(item)
        self.sections.setCurrentRow(0)
        self.limit.setValue(p["limit"])

    def load_keys(self,keys):
        for name,w in self.keys.items():
            w.setKeySequence(G.QKeySequence(keys[name]))

    def load(self):
        p=self.main.prefs
        self.load_look(p)
        self.load_keys(p["keys"])
        self.load_sections(p)
        for k,v in self.flags.items():
            v.setChecked(p[k])
        for k in ("start","end","lead"):
            getattr(self,k).setValue(p[k])

    def load_look(self,p):
        self.mode.setCurrentText(p["theme"])
        self.scale.setCurrentText(str(p["scale"])+"%")
        self.accent.setCurrentText(p["accent"])
        self.high.setChecked(p["contrast"])

    def defaults(self):
        self.load_look(DEFAULTS)

    def apply_look(self):
        self.main.preferences(theme=self.mode.currentText(),scale=SCALES[self.scale.currentIndex()],
                              contrast=self.high.isChecked(),accent=self.accent.currentText())

    def move_section(self,step):
        i=self.sections.currentRow()
        if 0<=i+step<self.sections.count():
            self.sections.insertItem(i+step,self.sections.takeItem(i))
            self.sections.setCurrentRow(i+step)

    def save_home(self):
        values=[self.sections.item(i) for i in range(self.sections.count())]
        names=[item.text() for item in values if item.checkState()==C.Qt.Checked]
        if not names:
            raise ValueError("Keep at least one dashboard section visible.")
        self.main.preferences(sections=names,limit=self.limit.value())
        self.main.navigate("Dashboard")

    def save_keys(self):
        values={name:w.keySequence().toString(G.QKeySequence.PortableText) for name,w in self.keys.items()}
        self.main.preferences(keys=check_keys(values))

    def alert_values(self):
        values={k:w.isChecked() for k,w in self.flags.items()}
        values.update({k:getattr(self,k).value() for k in ("start","end","lead")})
        if values["quiet"] and values["start"]==values["end"]:
            raise ValueError("Choose different times for the start and end of quiet hours.")
        return values

    def preview(self):
        rows=reminders(self.store,self.alert_values())
        message(self,"\n".join(r["due_date"]+"   "+r["title"][:70] for r in rows[:10]) or "No deadlines match these preferences.")

    def save_alerts(self):
        self.main.preferences(**self.alert_values())
        self.main.alerts.last_check=None
        self.main.alerts.hide()


def seed_sample(store):
    """Called only for a new, temporary workspace in the sample process."""
    from . import academic as A, exam as E, insights as I, materials as M
    if store.list("courses") or store.list("assignments"):
        raise ValueError("Sample data needs an empty practice workspace.")
    today=date.today()
    when=lambda days:(today+timedelta(days=days)).isoformat()
    term=M.save_term(store,"Spring semester",when(-27),when(65))
    courses=[]
    for n,(name,code,color,task) in enumerate((("Networking","NET 101","Teal","Packet capture lab"),
                  ("Python Programming","CS 110","Blue","CSV reader exercise"),
                  ("Discrete Math","MTH 120","Purple","Logic worksheet"))):
        c=store.create("courses",dict(name=name,code=code,color=color))
        courses.append(c)
        A.execute(store,"UPDATE courses SET term_id=?,term=? WHERE id=?",(term,"Spring semester",c))
        for i,title in enumerate((task,"Unit quiz","Midterm exam")):
            k=store.create("assignments",dict(title=title,course_id=c,due_date=when((n+1,-3,n+6)[i]),
                status=("In progress","Completed","Not started")[i],kind=("Assignment","Quiz","Exam")[i],
                priority="High" if not i else "Normal",detail="Practice workspace. Try editing this assignment."))
            A.execute(store,"UPDATE assignments SET estimate=?,possible=100,earned=? WHERE id=?",
                      ((65,20,120)[i],85+4*n if i==1 else None,k))
    deck=E.save_deck(store,"Networking basics",courses[0])
    E.import_cards(store,E.read_csv(Path(__file__).resolve().parent.parent/"examples"/"exam-cards.csv"),deck)
    store.create("notes",dict(title="Network layers",course_id=courses[0],
                 body="A switch forwards frames within a network. A router forwards packets between networks."))
    I.set_goals(store,45,240,today-timedelta(days=12))
    for i,minutes in enumerate((25,55,36,64,30,48,55,69)):
        I.log_session(store,today-timedelta(days=i),minutes*60,courses[i%3],None,("Routing","Loops","Logic")[i%3])


def tour(main):
    d=Sheet(main,"Welcome to StudyOS",565,448)
    stages=[
        ("Make StudyOS yours","Add your first course or try a separate sample workspace. Your work stays on this computer.",
         "In Settings you can change the theme, accent, text size, dashboard and keyboard shortcuts."),
        ("Plan your semester","Create a term in Courses. Add an assignment with a due date and planned minutes in StudyBoard.",
         "Planner puts deadlines beside your study sessions. Weeks start on Sunday unless you choose Monday."),
        ("Start a study session","Choose a course in Focus and start the timer. Finish and log records your time. Set targets and track progress in Insights.",
         "Exam Prep uses your flashcards for practice tests. Settings → Workspace includes the guide, backups and optional local sync.")]
    step=text_label("","smallCap")
    title=text_label("","pageTitle",True)
    body=text_label("","sectionTitle",True)
    note=text_label("","caption3",True)
    for w in (step,title,body,note):
        d.box.addWidget(w)
    d.box.addStretch()
    def advance(n):
        d.index=n
        step.setText(f"GETTING STARTED     {n+1} / 3")
        title.setText(stages[n][0])
        body.setText(stages[n][1])
        note.setText(stages[n][2])
        prev.setEnabled(n>0)
        nxt.setText("Finish" if n==2 else "Next")
    def sample():
        main.open_sample()
        d.accept()
    prev=action(d,"Back",lambda:advance(d.index-1))
    nxt=action(d,"Next",lambda:d.accept() if d.index==2 else advance(d.index+1),True)
    demo=action(d,"Try sample",sample)
    demo.setVisible(not main.sample)
    row(d.outer,action(d,"Skip",d.reject),demo,None,prev,nxt)
    advance(0)
    d.exec()
    d.deleteLater()
    main.store.set_setting("welcome9","done")
