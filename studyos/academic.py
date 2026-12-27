"""Transactional academic operations and grade arithmetic shared by desktop views."""
from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta
import json
import math
from urllib.parse import urlparse

from .store import STATUS, PRIORITY, KINDS

BASE = ("course_id","title","kind","due_date","status","priority","detail")
EXTRA = ("project_id","lane_id","checklist","labels","links","card_notes","estimate","manual_minutes")
SCALE = "93 A 4\n90 A- 3.7\n87 B+ 3.3\n83 B 3\n80 B- 2.7\n77 C+ 2.3\n73 C 2\n70 C- 1.7\n67 D+ 1.3\n63 D 1\n60 D- 0.7\n0 F 0"


def query(store,sql,args=()):
    with store.connection() as db:
        return [dict(row) for row in db.execute(sql,args)]


def execute(store,sql,args=()):
    with store.connection() as db:
        return db.execute(sql,args).lastrowid


def lanes(store):
    return query(store,"SELECT * FROM lanes ORDER BY position,id")


def projects(store):
    return query(store,"""SELECT p.*, c.name AS course_name, a.title AS anchor
        FROM projects p LEFT JOIN courses c ON c.id=p.course_id
        LEFT JOIN assignments a ON a.id=p.anchor_id ORDER BY p.name COLLATE NOCASE""")


def cards(store):
    return query(store,"""SELECT a.*,c.code AS course_code,c.name AS course_name,
       c.color AS color,p.name AS project,l.id AS column_id,
       coalesce(s.seconds,0) AS seconds,coalesce(f.files,0) AS files
       FROM assignments a LEFT JOIN courses c ON c.id=a.course_id
       LEFT JOIN projects p ON p.id=a.project_id
       JOIN lanes l ON l.status=a.status AND (l.id=a.lane_id OR
          (l.builtin=1 AND NOT EXISTS(SELECT 1 FROM lanes x WHERE x.id=a.lane_id AND x.status=a.status)))
       LEFT JOIN (SELECT assignment_id,sum(seconds) seconds FROM study_sessions GROUP BY assignment_id) s
         ON s.assignment_id=a.id
       LEFT JOIN (SELECT assignment_id,count(*) files FROM attachments GROUP BY assignment_id) f
         ON f.assignment_id=a.id ORDER BY a.position,a.id""")


def move(store,key,lane,before=None):
    """Insert before a visible neighbour, preserving relative order of hidden cards."""
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        target = db.execute("SELECT * FROM lanes WHERE id=?",(lane,)).fetchone()
        if not target:
            raise ValueError("Column no longer exists.")
        record = db.execute("SELECT * FROM assignments WHERE id=? AND archived=0",(key,)).fetchone()
        if not record:
            raise ValueError("Card no longer available.")
        if before == key:
            return
        ids = [r[0] for r in db.execute("""SELECT id FROM assignments WHERE id<>? AND archived=0
               AND status=? AND (lane_id=? OR (lane_id IS NULL AND ?=1)) ORDER BY position,id""",
               (key,target["status"],lane,target["builtin"]))]
        ids.insert(ids.index(before) if before in ids else len(ids),key)
        db.execute("UPDATE assignments SET lane_id=?,status=? WHERE id=?",
                   (None if target["builtin"] else lane,target["status"],key))
        db.executemany("UPDATE assignments SET position=? WHERE id=? AND position<>?",
                       [(i,k,i) for i,k in enumerate(ids)])


def shift_column(store, key, step):
    with store.connection() as db:
        order = [r[0] for r in db.execute("SELECT id FROM lanes ORDER BY position,id")]
        i = order.index(key)
        j = i + step
        if 0 <= j < len(order):
            order[i],order[j] = order[j],order[i]
            db.executemany("UPDATE lanes SET position=? WHERE id=? AND position<>?",
                           [(i,k,i) for i,k in enumerate(order)])


def occurrence(first, cadence, index):
    if cadence == "Monthly":
        y,m = divmod(first.year*12+first.month-1+index,12)
        return date(y,m+1,min(first.day,monthrange(y,m+1)[1]))
    return first + timedelta(days=index*{"Once":0,"Daily":1,"Weekly":7,"Every 2 weeks":14}[cadence])


def save_card(store, values, key=None, cadence="Once", count=1):
    data = dict(values)
    data["title"] = data["title"].strip()
    if not data["title"]:
        raise ValueError("Enter a card title.")
    if data["priority"] not in PRIORITY or data["kind"] not in KINDS:
        raise ValueError("Unknown priority or assignment type.")
    for link in data["links"].splitlines():
        if link.strip():
            url = urlparse(link.strip())
            if url.scheme not in ("https","http") or not url.hostname or any(c.isspace() for c in link.strip()):
                raise ValueError("Enter one complete http or https link per line.")
    if cadence == "Once":
        count = 1
    if not 1 <= count <= 104 or (count > 1 and (key is not None or not data["due_date"])):
        raise ValueError("Repeating cards need a first due date. Choose up to 104 occurrences.")
    first = date.fromisoformat(data["due_date"]) if data["due_date"] else None
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        col = db.execute("SELECT * FROM lanes WHERE id=?", (data["lane_id"],)).fetchone()
        if not col:
            raise ValueError("Choose a column.")
        data["status"] = col["status"]
        if col["builtin"]:
            data["lane_id"] = None
        if data["project_id"] is not None:
            project = db.execute("SELECT * FROM projects WHERE id=?",(data["project_id"],)).fetchone()
            if not project or project["course_id"] != data["course_id"]:
                raise ValueError("Choose a project from this course.")
            if key and key == project["anchor_id"]:
                raise ValueError("The main assignment already appears on this board.")
        fields = BASE + EXTRA + (("rubric",) if "rubric" in data else ())
        if key is not None:
            result = db.execute("UPDATE assignments SET " + ",".join(f+"=?" for f in fields) + " WHERE id=?",
                                [data[f] for f in fields]+[key])
            if result.rowcount != 1:
                raise ValueError("Card no longer exists.")
            return [key]
        series = None
        if count > 1:
            series = db.execute("INSERT INTO series(cadence,total) VALUES(?,?)",(cadence,count)).lastrowid
        last = db.execute("SELECT coalesce(max(position),0) FROM assignments").fetchone()[0]
        keys = []
        fields += ("position","series_id")
        for n in range(count):
            data["position"],data["series_id"] = last+n+1,series
            data["due_date"] = occurrence(first,cadence,n).isoformat() if first else None
            if n:
                data["manual_minutes"] = 0
                data["checklist"] = json.dumps([[False,t] for _,t in json.loads(data["checklist"])])
            sql = f"INSERT INTO assignments({','.join(fields)}) VALUES({','.join('?' for _ in fields)})"
            keys.append(db.execute(sql,[data[f] for f in fields]).lastrowid)
        return keys


def parse_scale(text):
    rows = []
    for item in (text.strip() or SCALE).splitlines():
        if not item.strip():
            continue
        try:
            pct,letter,points = item.split()
            pct,points = float(pct),float(points)
            if not (0<=pct<=100 and 0<=points<=10):
                raise ValueError
        except ValueError:
            raise ValueError("Use one minimum %, letter and GPA value per line, such as 90 A 4.")
        rows.append((pct,letter,points))
    if not rows or min(r[0] for r in rows)!=0 or len(set(r[0] for r in rows))!=len(rows):
        raise ValueError("Use distinct minimum scores, including 0.")
    return sorted(rows,reverse=True)


def grade_name(course, pct):
    if pct is None:
        return ("—",None)
    return next((letter,points) for lower,letter,points in parse_scale(course["scale"]) if pct>=lower)


def grade(course, categories, rows):
    """Group by points inside each bucket, then normalize active weights."""
    weighted = course["weighted"]
    weights = {c["id"]:c["weight"] for c in categories} if weighted else {None:100}
    buckets = {k:[0.0,0.0] for k in weights}
    missing = 0
    for row in rows:
        if row["earned"] is None:
            continue
        k = row["category_id"] if weighted else None
        if k not in buckets:
            missing += 1
            continue
        buckets[k][0] += row["earned"] + row["bonus"]
        buckets[k][1] += row["possible"]
    active = {k:100*e/p for k,(e,p) in buckets.items() if p>0}
    total = sum(weights[k] for k in active)
    result = sum(weights[k]*v for k,v in active.items())/total if total else None
    return result,active,missing


def scenario(course,categories,rows,key,possible,score,bonus,category,target):
    if possible <= 0 or min(score,bonus)<0:
        raise ValueError("Use positive points possible and nonnegative scores.")
    others = [r for r in rows if r["id"]!=key]
    def projected(value):
        return grade(course,categories,others+[dict(category_id=category,earned=value,
                                                   possible=possible,bonus=bonus)])[0]
    if course["weighted"] and category not in [x["id"] for x in categories]:
        raise ValueError("Choose a weighted category first.")
    low,high = projected(0),projected(possible)
    needed = max(0,(target-low)*possible/(high-low)) if high>low else None
    return projected(score),needed


def gpa(store,term=None):
    total = credits = 0
    for course in store.list("courses"):
        if term is not None and course["term"]!=term:
            continue
        cats = query(store,"SELECT * FROM categories WHERE course_id=?",(course["id"],))
        value,_,missing = grade(course,cats,store.list("assignments",course["id"]))
        if value is None or missing or course["credits"]<=0:
            continue
        credits += course["credits"]
        total += grade_name(course,value)[1]*course["credits"]
    return total/credits if credits else None


def record_mark(store, key, course, category, earned, possible, bonus):
    if (earned is not None and (not math.isfinite(earned) or earned<0 or not possible)) or (
        possible is not None and (not math.isfinite(possible) or possible<=0)) or (
        not math.isfinite(bonus) or bonus<0 or (bonus and earned is None)):
        raise ValueError("Use positive points possible and nonnegative scores. Leave earned blank for ungraded work.")
    with store.connection() as db:
        if category is not None and not db.execute(
                "SELECT 1 FROM categories WHERE course_id=? AND id=?",(course,category)).fetchone():
            raise ValueError("That category is for a different course.")
        if db.execute("SELECT weighted FROM courses WHERE id=?",(course,)).fetchone()[0] and earned is not None and category is None:
            raise ValueError("Choose a category for this grade.")
        if not db.execute("""UPDATE assignments SET category_id=?,earned=?,possible=?,bonus=?
                         WHERE id=? AND course_id=?""",(category,earned,possible,bonus,key,course)).rowcount:
            raise ValueError("Choose an assignment from this course.")
