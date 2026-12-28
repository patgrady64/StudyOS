"""Study activity and projections. Only source records are exchanged between workspaces."""
from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from datetime import date, datetime, timedelta
from math import ceil
from uuid import uuid4

from . import academic as A, exam as E
from .exchange import adopt_uid, valid_id
from .week import first_day, week_start

DAY = timedelta(days=1)
CLOSED = {"Completed", "Submitted"}


def duration(seconds):
    h, rest = divmod(int(abs(seconds)),3600)
    m,s = divmod(rest,60)
    result = " ".join(x for x in (f"{h}h" if h else "", f"{m}m" if m else "", f"{s}s" if s else "") if x)
    return ("−" if seconds < 0 else "") + (result or "0m")


def pct(number):
    return "—" if number is None else f"{number:.1f}%"


def weekday(store):
    return first_day(store.get_setting("first_day_of_week","Sunday"))


def validate_record(table,r):
    day = date.fromisoformat(r["day"])
    if day.isoformat() != r["day"]:
        raise ValueError("Use YYYY-MM-DD for the activity date.")
    if table=="study_sessions":
        E.integer(r["seconds"],1,86400)
        E.clean(r["subject"],"subject",100,True)
        if r["origin"] not in ("Focus","Manual"):
            raise ValueError("Unknown session type.")
        return
    stamp = datetime.fromisoformat(r["stamp"])
    if stamp.utcoffset()!=timedelta(0):
        raise ValueError("Activity timestamps must use UTC.")
    if table=="study_goals":
        if r["period"] not in ("Daily","Weekly"):
            raise ValueError("Choose a daily or weekly target.")
        E.integer(r["minutes"],0,1440 if r["period"]=="Daily" else 10080)
    elif table=="study_history":
        if r["kind"] not in ("Reflection","Milestone"):
            raise ValueError("Unknown journal entry.")
        E.clean(r["body"],"entry",2000)
    else:
        raise ValueError("Unknown activity type.")


def verify_activity(db):
    for table in ("study_sessions","study_goals","study_history"):
        rows = db.execute("SELECT * FROM "+table)
        names = [r[0] for r in rows.description]
        for values in rows:
            validate_record(table,dict(zip(names,values)))


def _insert(db,table,data,uid=None):
    validate_record(table,data)
    uid = uid or str(uuid4())
    if not valid_id(uid):
        raise ValueError("Invalid activity ID.")
    previous = db.execute("SELECT entity,local_id FROM identities WHERE uid=?",(uid,)).fetchone()
    if previous:
        if previous[0]==table and previous[1] is not None:
            current = db.execute(f"SELECT * FROM {table} WHERE id=?",(previous[1],)).fetchone()
            if current and all(current[k]==v for k,v in data.items()):
                return previous[1]
        raise ValueError("This activity ID has already been used.")
    params = ",".join("?" for _ in data)
    key = db.execute(f"INSERT INTO {table}({','.join(data)}) VALUES({params})",tuple(data.values())).lastrowid
    adopt_uid(db,table,key,uid)
    return key


def log_session(store,day,seconds,course_id=None,assignment_id=None,subject="",origin="Manual",uid=None):
    data = dict(day=day.isoformat(),seconds=seconds,course_id=course_id,assignment_id=assignment_id,
                subject=E.clean(subject,"subject",100,True),origin=origin)
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if assignment_id is not None and not db.execute(
                "SELECT 1 FROM assignments WHERE id=? AND course_id IS ?",(assignment_id,course_id)).fetchone():
            raise ValueError("Choose an assignment from this course.")
        return _insert(db,"study_sessions",data,uid)


def annotate(store,uid,subject):
    with store.connection() as db:
        changed = db.execute("""UPDATE study_sessions SET subject=? WHERE id=(
            SELECT local_id FROM identities WHERE entity='study_sessions' AND uid=?)""",
            (E.clean(subject,"subject",100,True),uid))
        if not changed.rowcount:
            raise ValueError("This session no longer exists.")


def remove_session(store,uid):
    with store.connection() as db:
        db.execute("""DELETE FROM study_sessions WHERE id=(
            SELECT local_id FROM identities WHERE entity='study_sessions' AND uid=?)""",(uid,))


def sessions(store):
    return A.query(store,"""SELECT s.*,i.uid,c.name AS course,c.code,a.title AS assignment
        FROM study_sessions s JOIN identities i ON i.entity='study_sessions' AND i.local_id=s.id
        LEFT JOIN courses c ON c.id=s.course_id LEFT JOIN assignments a ON a.id=s.assignment_id
        ORDER BY s.day DESC,i.created DESC,i.uid""")


def entries(store,table):
    if table not in ("study_history","study_goals"):
        raise ValueError("Unknown activity table.")
    return A.query(store,f"""SELECT t.*,i.uid FROM {table} t
        JOIN identities i ON i.entity=? AND i.local_id=t.id ORDER BY t.day,t.stamp,i.uid""",(table,))


class Targets:
    """Each goal revision applies until the next one. Break same-day ties by UTC time and ID."""
    def __init__(self,rows):
        self.rows = sorted(rows,key=lambda r:(r["day"],r["stamp"],r["uid"]))
        self.groups = {p:[r for r in self.rows if r["period"]==p] for p in ("Daily","Weekly")}
        self.days = {p:[r["day"] for r in group] for p,group in self.groups.items()}

    def at(self,day,period):
        i = bisect_right(self.days[period],day.isoformat())
        return self.groups[period][i-1]["minutes"] if i else 0


def set_goals(store,daily,weekly,today=None,stamp=None):
    day = today or date.today()
    stamp = stamp or E.utc_stamp()
    E.integer(daily,0,1440)
    E.integer(weekly,0,10080)
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        for period,value in (("Daily",daily),("Weekly",weekly)):
            old = db.execute("""SELECT g.minutes FROM study_goals g JOIN identities i
                ON i.entity='study_goals' AND i.local_id=g.id WHERE g.period=? AND g.day<=?
                ORDER BY g.day DESC,g.stamp DESC,i.uid DESC LIMIT 1""",(period,day.isoformat())).fetchone()
            if value != (old[0] if old else 0):
                _insert(db,"study_goals",dict(period=period,day=day.isoformat(),minutes=value,stamp=stamp))


def add_entry(store,kind,day,body):
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        return _insert(db,"study_history",dict(kind=kind,day=day.isoformat(),stamp=E.utc_stamp(),
                       body=E.clean(body,"entry",2000)))


def remove_entry(store,uid):
    with store.connection() as db:
        db.execute("""DELETE FROM study_history WHERE id=(
            SELECT local_id FROM identities WHERE entity='study_history' AND uid=?)""",(uid,))


def streaks(days,today):
    current = longest = 0
    last = None
    for d in sorted(set(days)):
        if d>today:
            break
        current = current+1 if last and d-last==DAY else 1
        longest = max(longest,current)
        last = d
    return (current if last and today-last<=DAY else 0),longest


def milestones(by_day,targets,today,first=6):
    """Replay recorded days, including awards only unlocked when offline work is combined."""
    result = []
    last = None
    run = total = 0
    reached = set()
    weeks = defaultdict(int)
    for day,seconds in sorted(by_day.items()):
        if day>today or seconds<=0:
            continue
        if not last:
            result.append((day,"First study session"))
        run = run+1 if last and day-last==DAY else 1
        last = day
        for h in (1,5,10,25,50,100,250,500,1000):
            if total < h*3600 <= total+seconds:
                result.append((day,f"{h} hour"+("s" if h!=1 else "")+" of study"))
        total += seconds
        if run in (3,7,14,30,60,90,180,365) and run not in reached:
            result.append((day,f"{run}-day study streak"))
            reached.add(run)
        goal = targets.at(day,"Daily")
        if goal and seconds >= goal*60:
            result.append((day,"Daily goal met · "+duration(goal*60)))
        weeks[week_start(day,first)] += seconds
    for start,seconds in weeks.items():
        end = min(start+6*DAY,today)
        goal = targets.at(end,"Weekly")
        if not goal or seconds < goal*60:
            continue
        cumulative = 0
        for i in range(7):
            day = start+i*DAY
            cumulative += by_day.get(day,0)
            if cumulative >= goal*60:
                result.append((day,"Weekly goal met · "+duration(goal*60)))
                break
    return sorted(result,reverse=True)


def breakdown(rows,field):
    groups = {}
    for r in rows:
        name = r[field].strip() if r[field] else ""
        name = name or ("No course" if field=="course" else "Unlabeled")
        if field=="course":
            key = r["course_id"]
            if r["code"]:
                name = r["code"]+" · "+name
        else:
            key = E.norm(name)
        item = groups.setdefault(key,dict(name=name,count=0,seconds=0))
        item["seconds"] += r["seconds"]
        item["count"] += 1
        item["name"] = min(name,item["name"])
    return sorted(groups.values(),key=lambda r:(-r["seconds"],r["name"]))


class Activity:
    def __init__(self,store,today=None):
        self.today = today or date.today()
        self.first = weekday(store)
        self.start = week_start(self.today,self.first)
        self.goals = Targets(entries(store,"study_goals"))
        self.journal = entries(store,"study_history")
        self.sessions = sessions(store)
        self.by_day = defaultdict(int)
        self.counts = defaultdict(int)
        for r in self.sessions:
            day = date.fromisoformat(r["day"])
            if day <= self.today:
                self.by_day[day] += r["seconds"]
                self.counts[day] += 1
        self.current,self.longest = streaks(self.by_day,self.today)
        self.awards = milestones(self.by_day,self.goals,self.today,self.first)
        self.daily = self.goals.at(self.today,"Daily")
        self.weekly = self.goals.at(self.today,"Weekly")
        self.reviews = A.query(store,"SELECT day,remembered FROM review_events")
        self.attempts = E.history(store)

    def week(self,day=None):
        start = week_start(day or self.today,self.first)
        end = start+6*DAY
        through = min(end,self.today)
        rows = [r for r in self.sessions if start.isoformat()<=r["day"]<=through.isoformat()]
        days = []
        for i in range(7):
            d = start+i*DAY
            days.append(dict(date=d,seconds=self.by_day.get(d,0),sessions=self.counts.get(d,0),
                             goal=self.goals.at(min(d,self.today),"Daily")*60))
        total = sum(d["seconds"] for d in days)
        prior = sum(self.by_day.get(d["date"]-7*DAY,0) for d in days if d["date"]<=through)
        met = sum(0<d["goal"]<=d["seconds"] for d in days)
        active = sum(d["sessions"]>0 for d in days)
        reviews = [r for r in self.reviews if start.isoformat()<=r["day"]<=through.isoformat()]
        attempts = [r for r in self.attempts
                    if start<=datetime.fromisoformat(r["stamp"]).astimezone().date()<=through]
        notes = [r for r in self.journal if start.isoformat()<=r["day"]<=through.isoformat()]
        return dict(start=start,end=end,through=through,days=days,seconds=total,previous=prior,active=active,
                    count=len(rows),average=round(total/len(rows)) if rows else 0,met=met,
                    goal=self.goals.at(through,"Weekly")*60,courses=breakdown(rows,"course"),
                    subjects=breakdown(rows,"subject"),reviews=len(reviews),remembered=sum(r["remembered"] for r in reviews),
                    attempts=len(attempts),correct=sum(r["score"] for r in attempts),
                    questions=sum(r["total"] for r in attempts),notes=notes,
                    awards=[(d,label) for d,label in self.awards if start<=d<=through])


def goal_text(value,goal):
    if not goal:
        return duration(value)+"  ·  No goal set"
    return f"{duration(value)} / {duration(goal)}  ·  {value*100//goal}%"


def report(w):
    delta = w["seconds"]-w["previous"]
    comparison = ("+" if delta>0 else "")+duration(delta)
    lines = ["StudyOS   /   Weekly progress",f"{w['start']} to {w['end']}   ·   through {w['through']}",
        "",goal_text(w["seconds"],w["goal"]),
        f"Previous week through the same weekday   {duration(w['previous'])}   ({comparison})",
        f"{w['active']} active days   ·   {w['count']} sessions   ·   {duration(w['average'])} average",
        f"Daily goal met on {w['met']} days", "", "DAILY ACTIVITY"]
    for d in w["days"]:
        if d["date"]<=w["through"]:
            lines.append(d["date"].strftime("%a %b %d")+"    "+goal_text(d["seconds"],d["goal"]))
    for title,items in (("COURSES",w["courses"]),("SUBJECTS",w["subjects"])):
        lines += ["",title]+([f"{r['name']}    {duration(r['seconds'])}   ·   {r['count']} sessions" for r in items]
                            or ["No sessions recorded."])
    lines += ["","PRACTICE",f"{w['remembered']} remembered in {w['reviews']} flashcard reviews",
              f"{w['attempts']} quizzes and practice exams   ·   {w['correct']} of {w['questions']} answers correct",
              "","ACHIEVEMENTS"]
    lines += [f"{d}    {label}" for d,label in w["awards"]] or ["No new milestones."]
    lines += ["","JOURNAL"]+[f"{r['day']}    {r['body']}" for r in w["notes"]]
    lines += ["","Study time includes Focus and manually logged sessions. Practice counts are separate."]
    return "\n".join(lines)


def workload(store,today=None,days=14,capacity=60,fallback=30):
    """Forecast cumulative work due vs available minutes. Rank by latest start and priority."""
    today = today or date.today()
    E.integer(capacity,1,1440)
    E.integer(fallback,1,1440)
    E.integer(days,1,90)
    spent = A.query(store,"SELECT coalesce(sum(seconds),0) AS n FROM study_sessions WHERE day=?",
                    (today.isoformat(),))[0]["n"]
    free = max(0,capacity-ceil(spent/60))
    rows = []
    ids = {r["local_id"]:r["uid"] for r in A.query(store,
           "SELECT local_id,uid FROM identities WHERE entity='assignments' AND deleted IS NULL")}
    for a in A.cards(store):
        if a["archived"] or a["status"] in CLOSED:
            continue
        due = date.fromisoformat(a["due_date"]) if a["due_date"] else None
        delta = (due-today).days if due else None
        known = bool(a["estimate"])
        used = a["seconds"]+a["manual_minutes"]*60
        left = max(0,ceil((a["estimate"]*60-used)/60)) if known else fallback
        priority = ("Low","Normal","High","Urgent").index(a["priority"])
        # Days remaining after allowing enough time for this task. Keep overdue work first.
        slack = delta*capacity+free-left if due else None
        bucket = 0 if due and delta<0 else 1 if due and (delta==0 or slack<=0) else 2 if due else 3
        rank = (bucket,(slack or 0)-priority*capacity/2,-priority,a["status"]!="In progress",
                a["title"].casefold(),a["course_name"] or "",ids[a["id"]])
        when = ("No deadline" if due is None else f"{-delta}d overdue" if delta<0 else
                "Due today" if delta==0 else "Due tomorrow" if delta==1 else f"Due in {delta}d")
        reason = [when,a["priority"]+" priority"]
        if not known:
            reason.append(f"assumed {fallback}m left")
        elif not left:
            reason.append("estimate used up · check remaining work")
        else:
            reason.append(duration(left*60)+" left")
        if due and delta>0 and slack<=0:
            reason.append("start now to cover the estimate")
        rows.append(dict(a,remaining=left,known=known,offset=delta,rank=rank,reason=" · ".join(reason)))
    rows.sort(key=lambda r:r["rank"])
    schedule = []
    total = available = peak = 0
    for i in range(days):
        items = [r for r in rows if r["offset"] is not None and max(0,r["offset"])==i]
        minutes = sum(r["remaining"] for r in items)
        total += minutes
        available += capacity if i else free
        gap = max(0,total-available)
        peak = max(peak,gap)
        schedule.append(dict(id=i+1,day=today+DAY*i,minutes=minutes,total=total,available=available,
                             gap=gap,count=len(items),titles=[r["title"] for r in items]))
    return dict(tasks=rows,days=schedule,peak=peak,total=total,available=available,
                undated=sum(r["offset"] is None for r in rows),
                assumed=sum(not r["known"] and r["offset"] is not None and r["offset"]<days for r in rows))


def forecast(course,categories,assignments,scenario=85):
    """Project all ungraded items with known point values, keeping gradebook weighting and bonus."""
    if not 0<=scenario<=100:
        raise ValueError("Choose a percentage from 0 to 100.")
    current,_,missing = A.grade(course,categories,assignments)
    valid = {r["id"] for r in categories}
    graded = [r for r in assignments if r["earned"] is not None]
    pending = [r for r in assignments if r["earned"] is None and not r["archived"]]
    remaining = [r for r in pending if r["possible"] and (not course["weighted"] or r["category_id"] in valid)]
    def project(percent):
        trials = [dict(r,earned=percent*r["possible"]/100,bonus=0) for r in remaining]
        return A.grade(course,categories,graded+trials)[0]
    low,high = project(0),project(100)
    needed = None
    if remaining and high is not None and high>low:
        needed = max(0,100*(course["target"]-low)/(high-low))
    return dict(current=current,projected=project(scenario) if remaining else None,
                remaining=len(remaining),excluded=len(pending)-len(remaining)+missing,needed=needed,
                target=course["target"],best=high)


def semester(store,term_id=None,today=None,scenario=85):
    today = today or date.today()
    terms = A.query(store,"SELECT * FROM terms ORDER BY begins DESC,name")
    term = next((r for r in terms if r["id"]==term_id),None)
    beginning = date.fromisoformat(term["begins"]) if term and term["begins"] else None
    end = date.fromisoformat(term["ends"]) if term and term["ends"] else None
    elapsed = None
    if beginning and end and end>=beginning:
        elapsed = min(100,max(0,100*((today-beginning).days+1)/((end-beginning).days+1)))
    by_course = defaultdict(list)
    categories = defaultdict(list)
    for row in store.list("assignments"):
        by_course[row["course_id"]].append(row)
    for row in A.query(store,"SELECT * FROM categories"):
        categories[row["course_id"]].append(row)
    times = defaultdict(int)
    for r in sessions(store):
        day = date.fromisoformat(r["day"])
        if day<=today and (not beginning or beginning<=day) and (not end or day<=end):
            times[r["course_id"]] += r["seconds"]
    courses = []
    for c in store.list("courses"):
        if term_id is not None and c["term_id"]!=term_id:
            continue
        assignments = by_course[c["id"]]
        grade = forecast(c,categories[c["id"]],assignments,scenario)
        courses.append(dict(id=c["id"],name=c["name"],code=c["code"],seconds=times[c["id"]],
                       total=len(assignments),done=sum(a["status"] in CLOSED for a in assignments),
                       overdue=sum(1 for a in assignments if a["status"] not in CLOSED and a["due_date"]
                                   and a["due_date"]<today.isoformat()),**grade))
    return dict(term=term,elapsed=elapsed,courses=courses,total=sum(r["total"] for r in courses),
                done=sum(r["done"] for r in courses),overdue=sum(r["overdue"] for r in courses))
