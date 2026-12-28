"""Review iCalendar files locally, then import only selected entries."""
from __future__ import annotations
from datetime import date, datetime, time, timezone, timedelta
from hashlib import sha256
from pathlib import Path
from icalendar import Calendar, Event


def payload(store,course=None):
    calendar = Calendar()
    calendar.add("prodid","-//PGDevHouse//StudyOS 0.9.0//EN")
    calendar.add("version","2.0")
    count = 0
    with store.connection() as db:
        for kind in ("assignments","blocks"):
            sql = f"""SELECT t.*,i.uid FROM {kind} t JOIN identities i ON i.entity=? AND t.id=i.local_id
                     WHERE (? IS NULL OR t.course_id=?)"""
            for row in db.execute(sql,(kind,course,course)):
                event = Event()
                if kind=="assignments":
                    if not row["due_date"] or row["archived"]:
                        continue
                    start = date.fromisoformat(row["due_date"])
                    end = start+timedelta(days=1)
                    text = row["detail"]
                else:
                    start = datetime.combine(date.fromisoformat(row["day"]),time.fromisoformat(row["start"]))
                    end = start+timedelta(minutes=row["minutes"])
                    text = row["notes"]
                event.add("uid",row["calendar_uid"] or row["uid"]+"@studyos.local")
                event.add("dtstamp",datetime.now(timezone.utc))
                event.add("dtstart",start)
                event.add("dtend",end)
                event.add("summary",row["title"])
                if text:
                    event.add("description",text)
                calendar.add_component(event)
                count+=1
    return calendar.to_ical(),count


def local_date(value):
    return value.astimezone().replace(tzinfo=None) if isinstance(value,datetime) and value.tzinfo else value


def parse(data):
    if len(data)>10*1024*1024:
        raise ValueError("Choose a calendar under 10 MiB.")
    calendar = Calendar.from_ical(data)
    if calendar.name!="VCALENDAR":
        raise ValueError("Select an iCalendar file.")
    rows = []
    skipped = 0
    for item in calendar.walk():
        if item.name not in ("VEVENT","VTODO"):
            continue
        if any(key in item for key in ("RRULE","RECURRENCE-ID","RDATE")) or str(item.get("STATUS",""))=="CANCELLED":
            skipped+=1
            continue
        try:
            field = "DUE" if item.name=="VTODO" and "DUE" in item else "DTSTART"
            raw = item.decoded(field)
            start = local_date(raw)
            timed = isinstance(start,datetime) and item.name=="VEVENT"
            day = start.date() if isinstance(start,datetime) else start
            if not isinstance(day,date):
                raise ValueError()
            title = str(item.get("SUMMARY","")).strip() or "Calendar item"
            notes = "\n".join(str(item[k]) for k in ("LOCATION","DESCRIPTION") if k in item)
            minutes = 60
            if timed:
                duration = (item.decoded("DTEND")-raw if "DTEND" in item else
                            item.decoded("DURATION") if "DURATION" in item else timedelta(hours=1))
                minutes = round(duration.total_seconds()/60)
                if not 1<=minutes<=1440:
                    raise ValueError()
            uid = str(item.get("UID","")).strip() or sha256(item.to_ical()).hexdigest()+"@studyos.import"
            rows.append(dict(uid=uid,title=title,day=day.isoformat(),start=start.strftime("%H:%M") if timed else "",
                             minutes=minutes,notes=notes))
        except (KeyError,TypeError,ValueError,OverflowError,AttributeError):
            skipped+=1
    return rows,skipped


def import_selected(store,course,rows):
    added = 0
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        seen = set()
        for table in ("assignments","blocks"):
            for uid,original in db.execute(f"""SELECT i.uid,t.calendar_uid FROM {table} t JOIN identities i
                          ON t.id=i.local_id AND i.entity=?""",(table,)):
                seen.add(uid+"@studyos.local")
                if original:
                    seen.add(original)
        for r in rows:
            if r["uid"] in seen:
                continue
            if r["start"]:
                db.execute("""INSERT INTO blocks(course_id,title,day,start,minutes,notes,calendar_uid)
                              VALUES(?,?,?,?,?,?,?)""",(course,r["title"],r["day"],r["start"],r["minutes"],r["notes"],r["uid"]))
            else:
                db.execute("INSERT INTO assignments(course_id,title,due_date,detail,calendar_uid) VALUES(?,?,?,?,?)",
                           (course,r["title"],r["day"],r["notes"],r["uid"]))
            added += 1
            seen.add(r["uid"])
    return added


def open_calendar(planner):
    from .qt import QtWidgets as W,QtCore as C
    from .ui import fill_combo,course_label,message
    from .board import Sheet,action,row,text_label
    dlg = Sheet(planner,"Calendar exchange",660,490)
    courses = W.QComboBox()
    fill_combo(courses,planner.store.list("courses"),"All courses on export · Unassigned on import",course_label,planner.course.currentData())
    dlg.box.addWidget(courses)
    dlg.box.addWidget(text_label("All-day events and tasks become assignments. Timed events become study sessions in local time. Existing calendar IDs are skipped.","caption3",True))
    status = text_label("Open an .ics file, then check the events you want to import.","caption3",True)
    events = W.QListWidget()
    items = []
    def load():
        name,_ = W.QFileDialog.getOpenFileName(dlg,"Open calendar","","iCalendar (*.ics)")
        if not name:
            return
        data,skipped = parse(Path(name).read_bytes())
        items[:] = data
        events.clear()
        for r in items:
            item = W.QListWidgetItem(r["day"]+"  ·  "+(r["start"] or "Deadline")+"  ·  "+r["title"])
            item.setCheckState(C.Qt.Checked)
            item.setToolTip(r["notes"])
            events.addItem(item)
        status.setText(f"{len(items)} available. Skipped {skipped} recurring, cancelled, invalid or over-24-hour events.")
    def save():
        data,count = payload(planner.store,courses.currentData())
        name,_ = W.QFileDialog.getSaveFileName(dlg,"Export deadlines and study sessions","StudyOS.ics","iCalendar (*.ics)")
        if name:
            if Path(name).resolve()==planner.store.path.resolve():
                raise ValueError("Choose a different destination.")
            Path(name).write_bytes(data)
            status.setText(f"Exported {count} calendar events.")
    def apply():
        chosen = [r for i,r in enumerate(items) if events.item(i).checkState()==C.Qt.Checked]
        if not chosen:
            raise ValueError("Choose a calendar and at least one event.")
        added = import_selected(planner.store,courses.currentData(),chosen)
        message(dlg,f"Imported {added}. Skipped {len(chosen)-added} existing entries.")
        planner.course.setCurrentIndex(max(0,planner.course.findData(courses.currentData())))
        planner.refresh()
        if added:
            planner.day.setDate(C.QDate.fromString(chosen[0]["day"],"yyyy-MM-dd"))
    def check(state):
        for i in range(events.count()):
            events.item(i).setCheckState(state)
    row(dlg.box,action(dlg,"Open .ics",load),action(dlg,"Select all",lambda:check(C.Qt.Checked)),
        action(dlg,"Clear",lambda:check(C.Qt.Unchecked)),None,action(dlg,"Export .ics",save))
    dlg.box.addWidget(status)
    dlg.box.addWidget(events)
    row(dlg.outer,None,action(dlg,"Close",dlg.reject),action(dlg,"Import selected",lambda:finish(),True))
    def finish():
        apply()
        dlg.accept()
    dlg.exec()
