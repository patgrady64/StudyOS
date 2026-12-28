"""Gradebook and non-destructive assignment projections."""
from __future__ import annotations
from .qt import QtWidgets as W
from .ui import Page, line, plain, course_label, fill_combo, table, populate, selected_id, confirm, guarded
from . import academic as A
from .board import Sheet, row, action, text_label, form, number, set_key


def pct(value):
    return "—" if value is None else f"{value:.2f}%"


def mark_text(r):
    if r["earned"] is None:
        return "Ungraded"
    return f"{r['earned']:g} / {r['possible']:g}"+(f"  +{r['bonus']:g}" if r["bonus"] else "")


class Grades(Page):
    def __init__(self,main):
        super().__init__(main)
        self.course = W.QComboBox()
        self.course.setMinimumContentsLength(15)
        self.course.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.course.currentIndexChanged.connect(self.draw)
        self.options = action(self,"Course settings",self.configure)
        self.groups = action(self,"Categories",self.categories)
        row(self.layout,(self.course,1),self.groups,self.options)
        self.stats = []
        top = W.QHBoxLayout()
        self.layout.addLayout(top)
        for title in ("COURSE GRADE","TARGET","TERM GPA","OVERALL GPA"):
            panel = W.QFrame()
            panel.setObjectName("tile3")
            box = W.QVBoxLayout(panel)
            box.addWidget(text_label(title,"smallCap"))
            value = text_label("—","metric")
            self.stats.append(value)
            box.addWidget(value)
            top.addWidget(panel,1)
        self.summary = text_label("","caption3",True)
        self.layout.addWidget(self.summary)
        self.grid = table(["Assignment","Category","Points","Grade"])
        self.grid.itemDoubleClicked.connect(lambda *_:guarded(self,lambda:self.edit(False)))
        self.layout.addWidget(self.grid,1)
        self.what = action(self,"What if…",lambda:self.edit(True))
        self.mark = action(self,"Enter grade",lambda:self.edit(False),True)
        row(self.layout,(text_label("Select an assignment to record a score or test a scenario.","caption3",True),1),self.what,self.mark)
        self.layout.addWidget(text_label("GPA is an estimate using graded courses and course credits. Blank scores are ungraded. A zero counts.","caption3",True))

    def refresh(self):
        courses = self.store.list("courses")
        prior = self.course.currentData()
        fill_combo(self.course,courses,"Choose a course",course_label,prior)
        if not self.course.currentData() and courses:
            self.course.setCurrentIndex(1)
        else:
            self.draw()

    def draw(self,*_):
        k = self.course.currentData()
        self.current = self.store.get("courses",k) if k else None
        for w in (self.options,self.groups,self.mark,self.what):
            w.setEnabled(bool(self.current))
        if not self.current:
            self.grid.setRowCount(0)
            self.summary.setText("Create or select a course to start grading.")
            for x in self.stats:
                x.setText("—")
            return
        course = self.current
        self.cats = A.query(self.store,"SELECT * FROM categories WHERE course_id=? ORDER BY name",(k,))
        self.rows = self.store.list("assignments",k)
        grade,active,missing = A.grade(course,self.cats,self.rows)
        letter,_ = A.grade_name(course,grade)
        self.stats[0].setText((pct(grade)+"  "+letter) if grade is not None else "—")
        self.stats[1].setText(pct(course["target"]))
        for w,term in zip(self.stats[2:],[course["term"],None]):
            g = A.gpa(self.store,term)
            w.setText(f"{g:.2f}" if g is not None else "—")
        names = {c["id"]:c["name"] for c in self.cats}
        self.stats[2].setToolTip(course["term"] or "Courses with no term set")
        if course["weighted"]:
            total = sum(c["weight"] for c in self.cats)
            details = [f"{c['name']} ({c['weight']:g}%)  {pct(active.get(c['id']))}" for c in self.cats]
            summary = "   •   ".join(details) or "Add a category to begin."
            summary += f"\nWeights total {total:g}%. Only categories with scores count, in proportion to their weights."
            if missing:
                summary += f"\n{missing} uncategorized grade(s) excluded. Assign them a category to include this course in GPA."
        else:
            summary = "Points grading   ·   Total earned plus extra credit, divided by total possible."
        self.summary.setText(summary)
        populate(self.grid,self.rows,lambda r:[r["title"],names.get(r["category_id"],"—"),mark_text(r),
                 pct(100*(r["earned"]+r["bonus"])/r["possible"] if r["earned"] is not None else None)],
                 selected=selected_id(self.grid))

    def configure(self):
        course = self.current
        dlg = Sheet(self,"Course grading",510,555)
        page,f = form()
        dlg.box.addWidget(page)
        weighted = W.QCheckBox("Use weighted categories")
        weighted.setChecked(bool(course["weighted"]))
        credits = number(course["credits"],100,"",True)
        target = number(course["target"],150," %",True)
        scale = plain(course["scale"] or A.SCALE)
        scale.setMinimumHeight(200)
        f.addRow("Credits",credits)
        f.addRow("Target grade",target)
        f.addRow(weighted)
        f.addRow(text_label("Use one row per grade. Enter the minimum percentage, letter and GPA points. Include a minimum of zero.","caption3",True))
        f.addRow("Grading scale",scale)
        f.addRow(action(dlg,"Use example scale",lambda:scale.setPlainText(A.SCALE)))
        def save():
            A.parse_scale(scale.toPlainText())
            A.execute(self.store,"UPDATE courses SET credits=?,target=?,scale=?,weighted=? WHERE id=?",
                      (credits.value(),target.value(),scale.toPlainText().strip(),int(weighted.isChecked()),course["id"]))
        dlg.buttons(save)
        if dlg.exec():
            self.draw()

    def categories(self):
        dlg = Sheet(self,"Categories and weights",490,400)
        grid = table(["Category","Weight"])
        dlg.box.addWidget(grid)
        course = self.current["id"]
        def reload():
            populate(grid,A.query(self.store,"SELECT * FROM categories WHERE course_id=? ORDER BY name",(course,)),
                     lambda c:[c["name"],f"{c['weight']:g}%"])
        def change(add=False,delete=False):
            key = None if add else selected_id(grid)
            if not key and not add:
                raise ValueError("Choose a category.")
            existing = A.query(self.store,"SELECT * FROM categories WHERE id=?",(key,))
            c = existing[0] if existing else {}
            if delete:
                if confirm(dlg,"Remove this category? Scores stay saved and will be uncategorized."):
                    A.execute(self.store,"DELETE FROM categories WHERE id=?",(key,))
            else:
                name,ok = W.QInputDialog.getText(dlg,"Category","Name",W.QLineEdit.Normal,c.get("name",""))
                if not ok or not name.strip():
                    return
                weight,ok = W.QInputDialog.getDouble(dlg,"Weight","Weight (%)",c.get("weight",25),0.01,100,2)
                if not ok:
                    return
                if add:
                    A.execute(self.store,"INSERT INTO categories(course_id,name,weight) VALUES(?,?,?)",(course,name.strip(),weight))
                else:
                    A.execute(self.store,"UPDATE categories SET name=?,weight=? WHERE id=?",(name.strip(),weight,key))
            reload()
        reload()
        row(dlg.box,action(dlg,"Add",lambda:change(True)),action(dlg,"Edit",change),
            action(dlg,"Remove",lambda:change(delete=True)))
        dlg.box.addWidget(text_label("Changes save immediately. Turn on category weighting in Course settings.","caption3",True))
        row(dlg.outer,None,action(dlg,"Done",dlg.accept,True))
        dlg.exec()
        self.draw()

    def edit(self,trial):
        key = selected_id(self.grid)
        r = next((r for r in self.rows if r["id"]==key),None)
        if not r:
            raise ValueError("Select a graded or upcoming assignment first.")
        dlg = Sheet(self,"What-if calculator" if trial else "Assignment score",535,490)
        dlg.box.addWidget(text_label(r["title"],"heavy3",True))
        page,f = form()
        dlg.box.addWidget(page)
        cat = W.QComboBox()
        fill_combo(cat,self.cats,"Uncategorized",lambda c:c["name"],r["category_id"])
        earned = number(r["earned"] if r["earned"] is not None else 0,100000,"",True)
        possible = number(r["possible"] or 100,100000,"",True)
        possible.setMinimum(0.01)
        bonus = number(r["bonus"],100000,"",True)
        target = number(self.current["target"],150," %",True)
        for title,w in [("Category",cat),("Points earned",earned),("Points possible",possible),("Extra credit",bonus)]:
            f.addRow(title,w)
        if trial:
            f.addRow("Target course grade",target)
            result = text_label("","heavy3",True)
            f.addRow(result)
            def calculate(*_):
                try:
                    value,need = A.scenario(self.current,self.cats,self.rows,key,possible.value(),earned.value(),
                                            bonus.value(),cat.currentData(),target.value())
                    note = "No effect" if need is None else f"{need:.2f} / {possible.value():g} points needed"
                    if need is not None and need>possible.value()+1e-7:
                        note += " (above full credit)"
                    result.setText(f"Projected course grade  {pct(value)}\n{note}")
                except ValueError as exc:
                    result.setText(str(exc))
            for box in (earned,possible,bonus,target):
                box.valueChanged.connect(calculate)
            cat.currentIndexChanged.connect(calculate)
            calculate()
            f.addRow(text_label("This replaces only the selected score in the calculation. Other ungraded assignments are ignored. Nothing is saved.","caption3",True))
            row(dlg.outer,None,action(dlg,"Close",dlg.reject,True))
        else:
            def save(clear=False):
                A.record_mark(self.store,key,self.current["id"],cat.currentData(),None if clear else earned.value(),
                              possible.value(),0 if clear else bonus.value())
            def clear_score():
                if confirm(dlg,"Mark this assignment ungraded and remove its extra credit?"):
                    save(True)
                    dlg.accept()
            def save_points():
                save(True)
                dlg.accept()
            if r["earned"] is None:
                f.addRow(text_label("Use Save points only to include this item in Insights without entering a score.","caption3",True))
                extra = action(dlg,"Save points only",save_points)
            else:
                extra = action(dlg,"Mark ungraded",clear_score)
            dlg.buttons(save,"Save grade",[extra])
        if dlg.exec():
            self.draw()
