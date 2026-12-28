"""Learning records, practice scoring and planning. No UI or network dependencies."""
from __future__ import annotations

import csv
from datetime import date, datetime, timedelta, timezone
from itertools import groupby
import json
from pathlib import Path
import random
import uuid

from .academic import query
from .exchange import adopt_uid, encode, valid_id

MODES = ("Multiple choice", "Written", "Mixed")
UNFILED = -1
MAX_QUESTIONS = 100


def utc_stamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def norm(value):
    return " ".join(value.split()).casefold()


def clean(v, name, limit, optional=False):
    if not isinstance(v, str) or "\0" in v or (not optional and not v.strip()) or len(v) > limit:
        raise ValueError(f"Check {name}. Use {'0' if optional else '1'} to {limit:,} characters.")
    return v.strip()


def integer(v, low, high):
    if type(v) is not int or not low <= v <= high:
        raise ValueError(f"Expected a whole number from {low} to {high}.")


def validate_record(table, r):
    """Validate both new records and untrusted wire/restore data."""
    if table == "decks":
        clean(r["name"], "deck name", 120)
        return
    if table == "flashcards":
        date.fromisoformat(r["due"])
        integer(r["interval"], 0, 365)
        clean(r["front"], "question", 4194304)
        clean(r["back"], "answer", 4194304)
        clean(r["topic"], "topic", 120, True)
        return
    stamp = datetime.fromisoformat(r["stamp"])
    if stamp.utcoffset() != timedelta(0):
        raise ValueError("Study history needs a UTC timestamp.")
    if table == "review_events":
        if not valid_id(r["card_uid"]):
            raise ValueError("Missing flashcard identity.")
        day = date.fromisoformat(r["day"])
        if abs((day - stamp.date()).days) > 1 or day.year > 9998:
            raise ValueError("Invalid local review date.")
        integer(r["confidence"], 1, 5)
        integer(r["remembered"], 0, 1)
        return
    if r["mode"] not in MODES or any(u != "" and not valid_id(u) for u in (r["exam_uid"], r["deck_uid"])):
        raise ValueError("Invalid practice type or link.")
    clean(r["title"], "practice name", 500)
    integer(r["limit_s"], 0, 86400)
    integer(r["elapsed_s"], 0, r["limit_s"] or 2**53)
    integer(r["timed_out"], 0, 1)
    if bool(r["timed_out"]) != bool(r["limit_s"] and r["elapsed_s"] == r["limit_s"]):
        raise ValueError("Inconsistent timer result.")
    items = json.loads(clean(r["items"], "attempt size", 4*1024*1024))
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_QUESTIONS:
        raise ValueError("Invalid question count.")
    seen = set()
    for q in items:
        if not isinstance(q, dict) or set(q) != {"uid","front","back","topic","kind","response","confidence"}:
            raise ValueError("Invalid answer record.")
        if not valid_id(q["uid"]) or q["uid"] in seen:
            raise ValueError("A practice attempt must have distinct questions.")
        seen.add(q["uid"])
        if q["kind"] not in MODES[:2] or r["mode"] not in (MODES[2], q["kind"]):
            raise ValueError("Invalid question type.")
        clean(q["front"], "question", 4194304)
        clean(q["back"], "answer", 4194304)
        clean(q["response"], "response", 4194304, True)
        clean(q["topic"], "topic", 120, True)
        integer(q["confidence"], 0, 5)


def verify_history(db):
    for table in ("review_events", "attempts"):
        cursor = db.execute("SELECT * FROM " + table)
        fields = [x[0] for x in cursor.description]
        for values in cursor:
            validate_record(table, dict(zip(fields, values)))


def decks(store):
    return query(store, """SELECT d.*, i.uid, c.name AS course, count(f.id) AS total
        FROM decks d JOIN identities i ON i.entity='decks' AND i.local_id=d.id
        LEFT JOIN courses c ON c.id=d.course_id LEFT JOIN flashcards f ON f.deck_id=d.id
        GROUP BY d.id ORDER BY d.name COLLATE NOCASE,d.id""")


def save_deck(store, name, course_id=None, key=None):
    name = clean(name, "deck name", 120)
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        for rid, title in db.execute("SELECT id,name FROM decks WHERE course_id IS ?", (course_id,)):
            if key != rid and norm(title) == norm(name):
                raise ValueError("That course already has a deck with this name.")
        if key is None:
            return db.execute("INSERT INTO decks(name,course_id) VALUES(?,?)", (name, course_id)).lastrowid
        if not db.execute("UPDATE decks SET name=?,course_id=? WHERE id=?", (name,course_id,key)).rowcount:
            raise ValueError("Deck no longer exists.")
        db.execute("UPDATE flashcards SET course_id=? WHERE deck_id=? AND course_id IS NOT ?",
                   (course_id,key,course_id))
        return key


def remove(store, table, key):
    if table not in ("decks", "flashcards"):
        raise ValueError("Invalid collection.")
    with store.connection() as db:
        db.execute(f"DELETE FROM {table} WHERE id=?", (key,))


def _course(db, deck_id, fallback):
    if deck_id is None:
        return fallback
    row = db.execute("SELECT course_id FROM decks WHERE id=?", (deck_id,)).fetchone()
    if not row:
        raise ValueError("Select an existing deck.")
    return row[0]


def _fields(front, back, topic):
    return (clean(front,"question",8000), clean(back,"answer",16000), clean(topic,"topic",120,True))


def save_card(store, front, back, topic="", deck_id=None, course_id=None, key=None):
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        course = _course(db, deck_id, course_id)
        data = (*_fields(front, back, topic), deck_id, course)
        if key is None:
            return db.execute("""INSERT INTO flashcards(front,back,topic,deck_id,course_id,due)
                VALUES(?,?,?,?,?,?)""", (*data,date.today().isoformat())).lastrowid
        if not db.execute("""UPDATE flashcards SET front=?,back=?,topic=?,deck_id=?,course_id=?
                WHERE id=?""", (*data,key)).rowcount:
            raise ValueError("Card no longer exists.")
        return key


def read_csv(path):
    if Path(path).stat().st_size > 8*1024*1024:
        raise ValueError("Split the CSV into files of 8 MiB or less.")
    cards = []
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        layout = None
        try:
            for row in reader:
                if not row or not any(x.strip() for x in row):
                    continue
                if layout is None:
                    header = [{"question":"front","answer":"back"}.get(norm(x),norm(x)) for x in row]
                    if "front" in header or "back" in header:
                        if sorted(header) not in (["back","front"], ["back","front","topic"]):
                            raise ValueError("Use front,back or front,back,topic as the CSV headings.")
                        layout = header
                        continue
                    layout = ["front","back","topic"][:len(row)]
                if len(row) not in (2,3) or len(row) != len(layout):
                    raise ValueError("Each row needs a question, an answer and optionally a topic.")
                values = dict(zip(layout, (value.replace("\r\n", "\n").replace("\r", "\n") for value in row)))
                cards.append(_fields(values["front"], values["back"], values.get("topic","")))
                if len(cards) > 5000:
                    raise ValueError("Import at most 5,000 cards per file.")
        except (ValueError,csv.Error) as exc:
            raise ValueError(f"CSV line {reader.line_num} — {exc}") from exc
    if not cards:
        raise ValueError("The CSV contains no flashcards.")
    return cards


def import_cards(store, cards, deck_id=None, course_id=None):
    """All rows commit together. A normalized front/back pair identifies a repeat in this deck."""
    added = skipped = 0
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        course = _course(db,deck_id,course_id)
        seen = {(norm(f),norm(b)) for f,b in db.execute(
            "SELECT front,back FROM flashcards WHERE deck_id IS ? AND course_id IS ?", (deck_id,course))}
        for row in cards:
            f,b,topic = _fields(*row)
            pair = norm(f),norm(b)
            if pair in seen:
                skipped += 1
                continue
            db.execute("""INSERT INTO flashcards(deck_id,course_id,front,back,topic,due)
                          VALUES(?,?,?,?,?,?)""", (deck_id,course,f,b,topic,date.today().isoformat()))
            seen.add(pair)
            added += 1
    return added,skipped


def _append(store, table, data, uid):
    """Adopt the ID allocated for this action before the transaction. A retry is a no-op."""
    if not valid_id(uid) or table not in ("review_events","attempts"):
        raise ValueError("Invalid study event.")
    validate_record(table, data)
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT entity,local_id FROM identities WHERE uid=?", (uid,)).fetchone()
        if old:
            if old[0] == table and old[1] is not None:
                prior = db.execute(f"SELECT * FROM {table} WHERE id=?", (old[1],)).fetchone()
                if all(prior[k] == v for k,v in data.items()):
                    return old[1]
            raise ValueError("A different study event already uses this ID.")
        if table == "review_events" and not db.execute(
                "SELECT 1 FROM identities WHERE uid=? AND entity='flashcards' AND deleted IS NULL",
                (data["card_uid"],)).fetchone():
            raise ValueError("This card has been removed. Refresh the deck.")
        fields = ",".join(data)
        key = db.execute(f"INSERT INTO {table}({fields}) VALUES({','.join('?' for _ in data)})",
                         tuple(data.values())).lastrowid
        adopt_uid(db,table,key,uid)
        return key


def review(store, card_uid, remembered, confidence, event_uid=None, when=None):
    when = when or datetime.now().astimezone()
    data = dict(card_uid=card_uid,day=when.date().isoformat(),
                stamp=when.astimezone(timezone.utc).isoformat(timespec="microseconds"),
                remembered=int(remembered), confidence=confidence)
    return _append(store,"review_events",data,event_uid or str(uuid.uuid4()))


def correct(item):
    if item["kind"] == MODES[0]:
        return item["response"] == item["back"]
    return norm(item["response"]) == norm(item["back"])


def history(store, deck_uid=None):
    rows = query(store, """SELECT a.*,i.uid FROM attempts a JOIN identities i
          ON i.entity='attempts' AND i.local_id=a.id
          WHERE ? IS NULL OR a.deck_uid=? ORDER BY a.stamp DESC,i.uid DESC""",(deck_uid,deck_uid))
    for r in rows:
        r["questions"] = json.loads(r.pop("items"))
        r["score"] = sum(map(correct,r["questions"]))
        r["total"] = len(r["questions"])
        r["percent"] = round(100*r["score"]/r["total"])
    return rows


def cards(store, deck_id=None, course_id=None):
    """Derive spacing and weaknesses from facts so concurrent offline reviews never edit a card."""
    rows = query(store, """SELECT f.*, i.uid, d.name AS deck, c.name AS course
        FROM flashcards f JOIN identities i ON i.entity='flashcards' AND i.local_id=f.id
        LEFT JOIN decks d ON d.id=f.deck_id LEFT JOIN courses c ON c.id=f.course_id
        WHERE (? IS NULL OR coalesce(f.deck_id,-1)=?) AND (? IS NULL OR f.course_id=?)""",
        (deck_id,deck_id,course_id,course_id))
    by_card = {r["uid"]:r for r in rows}
    facts = {uid:[] for uid in by_card}
    if not rows:
        return []
    events = query(store, """SELECT e.*,i.uid FROM review_events e JOIN identities i
          ON i.entity='review_events' AND i.local_id=e.id ORDER BY e.stamp,i.uid""")
    for e in events:
        uid = e["card_uid"]
        if uid not in by_card:
            continue
        row = by_card[uid]
        interval = min(365,max(1,row["interval"]*2)) if e["remembered"] else 0
        row["interval"] = interval
        row["due"] = (date.fromisoformat(e["day"])+timedelta(days=interval)).isoformat()
        facts[uid].append((e["stamp"],e["uid"],e["remembered"],e["confidence"]))
    for a in history(store):
        for q in a["questions"]:
            if q["uid"] in facts:
                facts[q["uid"]].append((a["stamp"],a["uid"],correct(q),q["confidence"]))
    for r in rows:
        evidence = sorted(facts[r["uid"]])
        last = evidence[-5:]
        misses = sum(not e[2] for e in last)
        confidence = last[-1][3] if last else 0
        r.update(seen=len(evidence), misses=misses, recent=len(last), confidence=confidence,
                 weak=bool(misses or 0 < confidence <= 2))
    return sorted(rows,key=lambda r:(r["due"],r["uid"]))


def priority(r):
    return (not r["weak"], -r["misses"], r["confidence"], r["due"], r["uid"])


def questions(pool, mode, count, weak_only=False, rng=None):
    if mode not in MODES:
        raise ValueError("Choose a quiz format.")
    integer(count,1,MAX_QUESTIONS)
    rng = rng or random.SystemRandom()
    eligible = [r for r in pool if not weak_only or r["weak"]]
    if not eligible:
        raise ValueError("No weak cards yet. Try all cards first." if weak_only else "Add or import cards first.")
    # Use distinct distractors and never offer an alternate answer to the same prompt.
    answers = {}
    equivalents = {}
    for r in pool:
        answers.setdefault(norm(r["back"]),r["back"])
        equivalents.setdefault(norm(r["front"]),set()).add(norm(r["back"]))
    selected = rng.sample(eligible,min(count,len(eligible)))
    result = []
    for n,r in enumerate(selected):
        q = {k:r[k] for k in ("uid","front","back","topic")}
        kind = MODES[n % 2] if mode == MODES[2] else mode
        options = []
        if kind == MODES[0]:
            others = [v for k,v in answers.items() if k not in equivalents[norm(r["front"])]]
            if not others:
                if mode == MODES[0]:
                    raise ValueError("Multiple choice needs at least two different questions and answers. Try Written.")
                kind = MODES[1]
            else:
                options = [q["back"], *rng.sample(others,min(3,len(others)))]
                rng.shuffle(options)
        q.update(kind=kind,options=options,response="",confidence=0)
        result.append(q)
    if len(encode(result).encode()) > 2800000:
        raise ValueError("These questions are too long for one attempt. Choose fewer cards.")
    return result


def finish(store, uid, title, mode, rows, limit_s, elapsed_s, deck_uid="", exam_uid="", stamp=None):
    items = [{k:v for k,v in q.items() if k != "options"} for q in rows]
    elapsed_s = min(limit_s,elapsed_s) if limit_s else elapsed_s
    data = dict(title=title,mode=mode,stamp=stamp or utc_stamp(),limit_s=limit_s,elapsed_s=elapsed_s,
                timed_out=int(bool(limit_s and elapsed_s >= limit_s)),deck_uid=deck_uid,
                exam_uid=exam_uid,items=encode(items))
    return _append(store,"attempts",data,uid)


def exams(store, course_id=None):
    return query(store, """SELECT a.*,i.uid,c.name AS course FROM assignments a
            JOIN identities i ON i.entity='assignments' AND i.local_id=a.id
            LEFT JOIN courses c ON c.id=a.course_id
            WHERE a.kind='Exam' AND (? IS NULL OR a.course_id=?)
            ORDER BY a.due_date IS NULL,a.due_date,a.id""",(course_id,course_id))


def countdown(exam, today=None):
    if not exam or not exam["due_date"]:
        return "No exam date"
    days = (date.fromisoformat(exam["due_date"])-(today or date.today())).days
    if days == 0:
        return "Today"
    amount = f"{abs(days)} day" + ("s" if abs(days)!=1 else "")
    return amount + (" left" if days > 0 else " ago")


def active_exams(store, course_id=None, today=None):
    today = (today or date.today()).isoformat()
    return [r for r in exams(store,course_id) if r["due_date"] and r["due_date"] >= today
            and not r["archived"] and r["status"] not in ("Completed","Submitted")]


def guide(title, pool):
    parts = [title, "="*len(title)]
    if not pool:
        return "Add cards or choose a different deck to prepare a guide."
    weak = sorted((q for q in pool if q["weak"]),key=priority)
    if weak:
        parts += ["", "REVIEW FIRST"] + ["• "+q["front"] for q in weak]
    def topic(q):
        return q["topic"] or "General"
    for name,group in groupby(sorted(pool,key=lambda r:(topic(r),priority(r))),key=topic):
        parts += ["",name, "-"*len(name)]
        for n,q in enumerate(group,1):
            parts.extend([f"{n}. {q['front']}",q["back"],""])
    return "\n".join(parts).strip()


def make_plan(exam, pool, sessions, today=None):
    integer(sessions,1,60)
    today = today or date.today()
    if not exam or not exam["due_date"] or not pool:
        return []
    left = (date.fromisoformat(exam["due_date"])-today).days
    if left < 0:
        return []
    count = min(sessions,max(1,left))
    ranked = sorted(pool,key=priority)
    # Revisit missed or low-confidence items in later sessions.
    groups = [ranked[i::count] for i in range(count)]
    for index, card in enumerate(ranked):
        first = index % count
        if card["weak"] and first < count-1:
            groups[min(count-1,first+max(1,count//2))].append(card)
    result = []
    for i in range(count):
        day = today + timedelta(days=round(i*(left-1)/(count-1)) if count > 1 else 0)
        group = groups[i] or [ranked[i%len(ranked)]]
        topics = list(dict.fromkeys(q["topic"] or "General" for q in group))
        task = ("Practice exam" if i == count-1 and count>1 else
                "Active recall" if i%2 == 0 else "Written quiz")
        result.append(dict(id=i+1,day=day.isoformat(),task=task,
                           topics=", ".join(topics),count=len(group),
                           notes="\n".join("• "+q["front"] for q in group)))
    return result


def publish_plan(store, exam, plan, start, minutes, scope):
    integer(minutes,1,720)
    datetime.strptime(start,"%H:%M")
    added = 0
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        for item in plan:
            marker = "studyos-plan-"+str(uuid.uuid5(uuid.NAMESPACE_URL,
                    "|".join((exam["uid"], scope, item["day"]))))
            if db.execute("SELECT 1 FROM blocks WHERE calendar_uid=?", (marker,)).fetchone():
                continue
            notes = item["topics"]+"\n"+item["notes"]
            if len(notes) > 4000000:
                raise ValueError("Plan a smaller deck or more sessions.")
            key = db.execute("""INSERT INTO blocks(course_id,assignment_id,title,day,start,minutes,notes,calendar_uid)
                VALUES(?,?,?,?,?,?,?,?)""",(exam["course_id"],exam["id"],item["task"]+" · "+exam["title"],
                item["day"],start,minutes,notes,marker)).lastrowid
            adopt_uid(db,"blocks",key,marker[13:])
            added += 1
    return added

