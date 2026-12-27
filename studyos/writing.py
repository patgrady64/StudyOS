"""Portable paper snapshots and optimistic, transactional draft saves."""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
import re
import uuid
import zlib

TEMPLATES = {
    "Blank": [],
    "Essay": [
        ("Introduction", "Introduce the question, give context and state your thesis."),
        ("Main argument", "Develop each claim with evidence and explain how it supports your thesis."),
        ("Counterargument", "Address an alternative interpretation or objection."),
        ("Conclusion", "Synthesize the argument and explain its significance.")],
    "Research paper": [
        ("Abstract", "Summarize the question, approach, findings and implications."),
        ("Introduction", "Define the question, scope and contribution."),
        ("Literature review", "Compare sources and identify a gap."),
        ("Methods", "Explain how you selected and analyzed evidence."),
        ("Results", "Report the findings that answer the question."),
        ("Discussion", "Interpret the findings, limitations and implications."),
        ("Conclusion", "State what the evidence supports and what remains open.")],
    "Lab report": [
        ("Objective", "State the question and hypothesis."),
        ("Materials", "List equipment, configurations and inputs."),
        ("Procedure", "Describe the steps and controls."),
        ("Results", "Record observations, measurements and calculations."),
        ("Analysis", "Interpret results and possible sources of error."),
        ("Conclusion", "Relate the results back to the hypothesis.")],
}
STYLES = ["APA 7", "MLA 9", "IEEE"]
COLUMNS = {
    "rich":"TEXT NOT NULL DEFAULT '[]'", "citations":"TEXT NOT NULL DEFAULT '{}'",
    "style":"TEXT NOT NULL DEFAULT 'APA 7'", "template":"TEXT NOT NULL DEFAULT 'Blank'",
    "instructions":"TEXT NOT NULL DEFAULT ''", "rubric":"TEXT NOT NULL DEFAULT ''",
    "goal":"INTEGER NOT NULL DEFAULT 0", "archived":"INTEGER NOT NULL DEFAULT 0",
}
CONTENT = ("title", "outline", "draft", *COLUMNS)
KINDS = ("Body", "Heading 1", "Heading 2", "Bullet", "Number")
MAX_HISTORY = 64 * 1024 * 1024


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def compact(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def word_count(text):
    return len(re.findall(r"[^\W_]+(?:[’'\-][^\W_]+)*", text, re.UNICODE))


def template(name):
    sections = TEMPLATES[name]
    blocks = []
    for heading, _ in sections:
        blocks.extend([["Heading 1", [[heading,0,""]]], ["Body", []]])
    return dict(template=name, outline="\n\n".join(f"{i}. {h}\n{hint}" for i,(h,hint) in enumerate(sections,1)),
                rich=compact(blocks), draft=plain_text(blocks))


def plain_text(blocks):
    return "\n".join("".join(r[0] for r in runs) for _,runs in blocks)


def blocks_of(record):
    blocks = json.loads(record["rich"])
    if not blocks:
        return [["Body", [[line,0,""]] if line else []] for line in record["draft"].split("\n")]
    return blocks


def validate_content(data):
    if data["style"] not in STYLES or data["template"] not in TEMPLATES:
        raise ValueError("Unknown paper template or reference style.")
    if type(data["goal"]) is not int or not 0 <= data["goal"] <= 1000000 or data["archived"] not in (0,1):
        raise ValueError("Invalid word goal or archive flag.")
    if any(type(data[k]) is not str for k in CONTENT if k not in ("goal","archived")):
        raise ValueError("Invalid paper text.")
    citations = json.loads(data["citations"])
    if not isinstance(citations,dict):
        raise ValueError("Invalid citations.")
    for tag,item in citations.items():
        src = item["source"]
        if (str(uuid.UUID(tag)) != tag or str(uuid.UUID(src["id"])) != src["id"] or
                not all(isinstance(v,str) for v in src.values()) or not isinstance(item["page"],str)):
            raise ValueError("Invalid source snapshot.")
    blocks = json.loads(data["rich"])
    if not isinstance(blocks,list):
        raise ValueError("Invalid draft.")
    for kind,runs in blocks:
        if kind not in KINDS or not isinstance(runs,list):
            raise ValueError("Invalid paragraph style.")
        for text,flags,tag in runs:
            if (not isinstance(text,str) or type(flags) is not int or not 0<=flags<=7 or
                    not isinstance(tag,str) or (tag and tag not in citations)):
                raise ValueError("Invalid formatted text or citation link.")
    if blocks and plain_text(blocks) != data["draft"]:
        raise ValueError("Draft and formatted text disagree.")


def pack(data):
    raw = compact({k:data[k] for k in CONTENT}).encode()
    if len(raw)>MAX_HISTORY:
        raise ValueError("This draft exceeds the revision size limit. Split it into smaller papers.")
    return base64.b64encode(zlib.compress(raw)).decode("ascii")


def unpack(payload):
    dec = zlib.decompressobj()
    raw = dec.decompress(base64.b64decode(payload,validate=True), MAX_HISTORY+1)
    if len(raw)>MAX_HISTORY or not dec.eof or dec.unused_data:
        raise ValueError("Invalid revision size.")
    data = json.loads(raw)
    if not isinstance(data,dict) or set(data)!=set(CONTENT):
        raise ValueError("Invalid revision.")
    validate_content(data)
    return data


def read(db,key):
    cur = db.execute("""SELECT p.*,i.uid,i.revision FROM papers p JOIN identities i
        ON i.entity='papers' AND i.local_id=p.id WHERE p.id=?""",(key,))
    record = cur.fetchone()
    if record:
        return dict(zip([col[0] for col in cur.description],record))
    return None


def checkpoint(db,record,label):
    db.execute("INSERT INTO paper_revisions(paper_id,stamp,label,payload) VALUES(?,?,?,?)",
               (record["id"],stamp(),label,pack(record)))


def save(db,values,key=None,expected=None,label="Autosave"):
    """Save content and history in the same transaction, including the first edit."""
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    if set(values) - set(CONTENT) - {"course_id","assignment_id","updated_at"}:
        raise ValueError("Unknown paper fields.")
    data = dict(values)
    if "title" in data:
        data["title"] = data["title"].strip()
        if not data["title"]:
            raise ValueError("Enter a paper title to save.")
    if "draft" in data and "rich" not in data:
        data.update(rich="[]",citations="{}")
    if key is not None:
        current = read(db,key)
        if not current or (expected and expected!=(current["uid"],current["revision"])):
            raise StalePaper("Another window changed this draft.")
        if all(current[k]==v for k,v in data.items() if k!="updated_at") and label=="Autosave":
            return current
        data["updated_at"] = stamp()
        db.execute("UPDATE papers SET "+",".join(k+"=?" for k in data)+" WHERE id=?",[*data.values(),key])
    else:
        data["updated_at"] = stamp()
        key = db.execute("INSERT INTO papers("+",".join(data)+") VALUES("+",".join("?" for _ in data)+")",
                         list(data.values())).lastrowid
    record = read(db,key)
    validate_content(record)
    checkpoint(db,record,label)
    return record


class StalePaper(ValueError):
    pass


def history(db,key):
    return [dict(r) for r in db.execute(
        "SELECT id,stamp,label FROM paper_revisions WHERE paper_id=? ORDER BY stamp DESC,id DESC",(key,))]


def version(db,key,revision):
    row = db.execute("SELECT payload FROM paper_revisions WHERE id=? AND paper_id=?",(revision,key)).fetchone()
    if row is None:
        raise ValueError("This revision is no longer available.")
    return unpack(row[0])


def duplicate(db,record,title):
    data = {k:record[k] for k in CONTENT}
    for kind in ("course","assignment"):
        key = kind+"_id"
        if key in record:
            local = record[key]
            if local is not None and db.execute(f"SELECT 1 FROM {kind}s WHERE id=?",(local,)).fetchone():
                data[key] = local
        elif record.get(kind+"_uuid"):
            target = db.execute("SELECT local_id FROM identities WHERE entity=? AND uid=?",
                                (kind+"s",record[kind+"_uuid"])).fetchone()
            data[key] = target[0] if target else None
    return save(db, dict(data,title=title,archived=0),label="Independent copy")


def preview(data):
    return (data["title"]+"  ·  "+data["template"]+"  ·  "+data["style"]+
            ("  ·  Archived" if data["archived"] else "")+
            f"\n{word_count(data['draft']):,} words   /   Goal {data['goal']:,}\n\n"+
            data["draft"]+"\n\nOUTLINE\n"+data["outline"]+"\n\nINSTRUCTIONS\n"+
            data["instructions"]+"\n\nRUBRIC\n"+data["rubric"])


def keep_both(db,conflict):
    """Make an independent copy and pin the choice to the two reviewed hashes."""
    current = db.execute("""SELECT remote_data FROM sync_conflicts
        WHERE peer=? AND uid=? AND mine=? AND theirs=? AND choice IS NULL""",
        tuple(conflict[k] for k in ("peer","uid","mine","theirs"))).fetchone()
    if not current:
        raise ValueError("This choice has changed. Review the current conflict.")
    kind,other = json.loads(current[0])
    if kind!="papers" or not other:
        raise ValueError("Select a paper with two live drafts.")
    validate_content(other)
    copy = duplicate(db,other,other["title"]+" — other device")
    db.execute("UPDATE sync_conflicts SET choice='mine' WHERE peer=? AND uid=?",
               (conflict["peer"],conflict["uid"]))
    return copy
