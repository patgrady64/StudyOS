from datetime import datetime, timedelta
from .qt import QtCore as C, QtGui as G, QtWidgets as W
from .ui import line, table, populate, selected_id, confirm
from .board import Sheet, action, form, row, day_box, day_iso, text_label
from . import lectures

TIME_ZONES = {'ET': 'America/New_York', 'CT': 'America/Chicago',
              'MT': 'America/Denver', 'PT': 'America/Los_Angeles'}

def zone_label(value):
    return next((label for label, name in TIME_ZONES.items() if name == value), value)

class LecturePanel:
    def __init__(self, hub, layout, overview):
        self.hub = hub
        self.records = []
        self.summary = text_label('No upcoming live lectures','heavy3',True)
        overview.addWidget(self.summary)
        self.next = text_label('No upcoming live lectures','heavy3',True)
        layout.addWidget(self.next)
        self.table = table(['Lecture','Day / date','Time','Time zone','Status'])
        layout.addWidget(self.table,1)
        row(layout,action(hub,'+ Lecture',self.edit,True),action(hub,'Edit',lambda:self.edit(True)),action(hub,'Remove',self.remove),None,action(hub,'Join lecture',self.join,True))
        self.table.cellDoubleClicked.connect(lambda *_: self.join())
        self.timer = C.QTimer(hub)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)

    def reload(self):
        key = (self.hub.course or {}).get('id')
        with self.hub.store.connection() as db:
            self.records = [dict(r) for r in db.execute('SELECT * FROM live_lectures WHERE course_id=?',(key,))] if key else []
        self.records.sort(key=lectures.instant)
        self.render()
        self.tick()

    def render(self):
        future = {r['id'] for r in lectures.upcoming(self.records)}
        self.future = future
        populate(self.table,self.records,lambda r:(r['title'],datetime.fromisoformat(r['day']).strftime('%a, %b %d, %Y'),datetime.fromisoformat(r['day']+'T'+r['start']).strftime('%I:%M %p'),zone_label(r['zone']),'Upcoming' if r['id'] in future else 'Started / past'),selected=selected_id(self.table))

    def tick(self):
        future = lectures.upcoming(self.records)
        if {r['id'] for r in future} != getattr(self,'future',set()):
            self.render()
        msg = 'No upcoming live lectures'
        if future:
            r = future[0]
            msg = f"Next lecture: {r['title']} · {r['day']} {r['start']} ({zone_label(r['zone'])}) · {lectures.countdown(r)}"
        self.summary.setText(msg)
        self.next.setText(msg)

    def chosen(self):
        return next((r for r in self.records if r['id']==selected_id(self.table)),None)

    def edit(self, editing=False):
        key = (self.hub.course or {}).get('id')
        if not key:
            raise ValueError('Select a course first.')
        r = self.chosen() if editing else {}
        if r is None:
            raise ValueError('Select a lecture first.')
        dlg = Sheet(self.hub,'Edit live lecture' if editing else 'New live lecture',550,520)
        body,f = form(); dlg.box.addWidget(body)
        title = line('Lecture title',r.get('title','Live lecture'))
        day = day_box(r.get('day'))
        time = W.QTimeEdit(C.QTime.fromString(r.get('start','19:00'),'HH:mm')); time.setDisplayFormat('h:mm AP')
        zone = W.QComboBox()
        for label, name in TIME_ZONES.items():
            zone.addItem(label, name)
        original_zone = r.get('zone','America/New_York')
        index = zone.findData(original_zone)
        if index < 0:
            zone.addItem(original_zone, original_zone)
            index = zone.count() - 1
        zone.setCurrentIndex(index)
        url = line('https://…',r.get('url',''))
        for label,w in [('Title',title),('Date',day),('Time',time),('Time zone',zone),('Lecture link',url)]: f.addRow(label,w)
        repeat = W.QComboBox(); repeat.addItems(['Does not repeat','Weekly','Every two weeks'])
        end = day_box((datetime.fromisoformat(day_iso(day))+timedelta(weeks=8)).date().isoformat())
        weekdays = W.QWidget(); week_layout = W.QHBoxLayout(weekdays); week_layout.setContentsMargins(0,0,0,0)
        checks = []
        for i,name in enumerate(['Mon','Tue','Wed','Thu','Fri','Sat','Sun']):
            check = W.QCheckBox(name); check.setChecked(i==day.date().dayOfWeek()-1)
            week_layout.addWidget(check); checks.append(check)
        if not editing:
            f.addRow('Repeat',repeat); f.addRow('Repeat on',weekdays); f.addRow('Repeat until',end)
            def toggle():
                weekdays.setEnabled(repeat.currentIndex()>0); end.setEnabled(repeat.currentIndex()>0)
            repeat.currentIndexChanged.connect(lambda *_:toggle()); toggle()
            def date_changed(value):
                if repeat.currentIndex()==0:
                    for i,check in enumerate(checks): check.setChecked(i==value.dayOfWeek()-1)
                if end.date()<value: end.setDate(value.addDays(56))
            day.dateChanged.connect(date_changed)
        def save():
            data = dict(title=title.text().strip(),day=day_iso(day),start=time.time().toString('HH:mm'),zone=zone.currentData(),url=url.text().strip())
            lectures.validate(data)
            records = [data]
            if not editing and repeat.currentIndex():
                records = lectures.occurrences(data,day_iso(end),repeat.currentIndex(),[i for i,c in enumerate(checks) if c.isChecked()])
            with self.hub.store.connection() as db:
                if editing:
                    db.execute('UPDATE live_lectures SET title=?,day=?,start=?,zone=?,url=? WHERE id=? AND course_id=?',(*data.values(),r['id'],key))
                else:
                    db.executemany('INSERT INTO live_lectures(title,day,start,zone,url,course_id) VALUES(?,?,?,?,?,?)',[(*item.values(),key) for item in records])
        dlg.buttons(save,'Save lecture')
        if dlg.exec(): self.reload()

    def remove(self):
        r = self.chosen()
        if r and confirm(self.hub,'Remove this lecture?'):
            with self.hub.store.connection() as db: db.execute('DELETE FROM live_lectures WHERE id=?',(r['id'],))
            self.reload()

    def join(self):
        r = self.chosen()
        if not r or not r['url']:
            W.QMessageBox.information(self.hub,'Lecture link','Select a lecture with a meeting link.')
            return
        lectures.validate(r)
        if not G.QDesktopServices.openUrl(C.QUrl(r['url'])):
            W.QMessageBox.warning(self.hub,'Lecture link','Could not open the browser.')
