"""Record-level reconciliation. No file paths, credentials or SQL supplied by a peer."""
from __future__ import annotations
from datetime import datetime, date, timezone
import json
from hashlib import sha256
import math
import re
import uuid
from . import schema, writing
from .store import STATUS, PRIORITY, KINDS

PROTOCOL = "StudyOS-LAN-9/1"
ORDER = ("terms","courses","modules","readings","lanes","series","categories","projects","assignments","blocks","notes","sources","research_cards","papers","paper_revisions",*schema.FILES, "decks", "flashcards", "review_events", "attempts", "study_sessions", *schema.V8, *schema.V9)
BUILTINS = {s:str(uuid.uuid5(uuid.NAMESPACE_URL,"studyos:lane:"+s)) for _,s in schema.LANES}
MAX_ITEMS = 50000
HEX = re.compile(r"^[0-9a-f]{64}$")


def encode(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)


def digest(record):
    return sha256(encode(record).encode("utf8")).hexdigest()


def valid_id(value):
    try:
        return isinstance(value,str) and len(value)==36 and str(uuid.UUID(value))==value
    except ValueError:
        return False


def structure(db):
    cols,refs = {},{}
    allowed = {**schema.OLD,**schema.NEW,**schema.V4,**schema.V5,**schema.V6,**schema.V2,**schema.V7,**schema.V8,**schema.V9}
    for t in ORDER:
        cols[t] = allowed[t].split()[1:] + [v.split()[0] for v in schema.CHANGES.get(t,[])]
        cols[t] += [v.split()[0] for v in schema.EXTRAS.get(t,[])]
        if t == "study_sessions":
            cols[t].extend(spec.split()[0] for spec in schema.SESSION_FIELDS)
        if t == "flashcards":
            cols[t].extend(spec.split()[0] for spec in schema.CARD_FIELDS)
        if t in schema.FILES:
            cols[t].remove("content")
        if t=="papers":
            cols[t].extend(writing.COLUMNS)
        if t=="sources":
            cols[t].extend(schema.DETAILS)
        refs[t] = {r[3]:r[2] for r in db.execute(f"PRAGMA foreign_key_list({t})")}
        if not set(refs[t].values())<=set(ORDER):
            raise ValueError("Incompatible foreign keys.")
    return cols,refs


def wire_name(name,refs):
    return name[:-3]+"_uuid" if name in refs else name


def snapshot(db):
    cols,refs = structure(db)
    by_local,keys,records = {},{},{}
    for entry in db.execute("SELECT entity,local_id,uid FROM identities"):
        t,k,uid = entry
        if t not in ORDER:
            continue
        if k is None:
            records[uid] = [t,None]
        else:
            by_local[t,k] = uid
            keys[uid] = k
    # The four default lanes have semantic identities shared by independent installations.
    for k,s in db.execute("SELECT id,status FROM lanes WHERE builtin=1"):
        previous = by_local["lanes",k]
        keys.pop(previous)
        by_local["lanes",k] = BUILTINS[s]
        keys[BUILTINS[s]] = k
    for t in ORDER:
        for row in db.execute(f"SELECT id,{','.join(cols[t])} FROM {t}"):
            uid = by_local[t,row["id"]]
            data = {}
            for f in cols[t]:
                value = row[f]
                if f in refs[t] and value is not None:
                    value = by_local[refs[t][f],value]
                data[wire_name(f,refs[t])] = value
            records[uid] = [t,data]
    return records,keys


def manifest(db,peer,records):
    digests = {k:digest(r) for k,r in records.items()}
    known = dict(db.execute("SELECT uid,digest FROM sync_base WHERE peer=?",(peer,)).fetchall())
    decisions = {u:[mine,theirs,c] for u,mine,theirs,c in db.execute(
        "SELECT uid,mine,theirs,choice FROM sync_conflicts WHERE peer=? AND choice IS NOT NULL",(peer,))}
    return {"protocol":PROTOCOL,"hashes":digests,"base":known,"decisions":decisions}


def check_manifest(m):
    if not isinstance(m,dict) or m.get("protocol")!=PROTOCOL:
        raise ValueError("Incompatible Local Sync versions. Use StudyOS v0.8.0, v0.9.0 or v1.0.0 on both desktops.")
    for field in ("hashes","base"):
        data = m.get(field)
        if not isinstance(data,dict) or len(data)>MAX_ITEMS:
            raise ValueError("Invalid or oversized change manifest.")
        for uid,h in data.items():
            if not valid_id(uid) or not isinstance(h,str) or not HEX.fullmatch(h):
                raise ValueError("Invalid entry in manifest.")
    if not isinstance(m.get("decisions"),dict):
        raise ValueError("Invalid choices.")


def plan(local,remote):
    """A common baseline is advanced only for identical or accepted records."""
    check_manifest(local)
    check_manifest(remote)
    send,take,conflicts = set(),set(),set()
    mine,theirs = local["hashes"],remote["hashes"]
    for uid in set(mine)|set(theirs):
        a,b = mine.get(uid),theirs.get(uid)
        if a==b:
            continue
        if a is None:
            take.add(uid)
            continue
        if b is None:
            send.add(uid)
            continue
        f = local["decisions"].get(uid)
        g = remote["decisions"].get(uid)
        local_wins = f==[a,b,"mine"] or g==[b,a,"theirs"]
        remote_wins = f==[a,b,"theirs"] or g==[b,a,"mine"]
        if local_wins or remote_wins:
            if local_wins and remote_wins:
                conflicts.add(uid)
            elif local_wins:
                send.add(uid)
            else:
                take.add(uid)
            continue
        base = local["base"].get(uid)
        if base is None or base!=remote["base"].get(uid):
            conflicts.add(uid)
        elif a==base:
            take.add(uid)
        elif b==base:
            send.add(uid)
        else:
            conflicts.add(uid)
    return send,take,conflicts


def validate_value(t,name,v,ref):
    nullable = name in ("due_date","earned","possible") or ref
    if nullable and v is None:
        return
    if ref:
        if not valid_id(v):
            raise ValueError("Invalid record link.")
        return
    numbers = ("credits","target","earned","possible","weight","bonus")
    ints = ("position","archived","manual_minutes","estimate","builtin","total","minutes","weighted","goal","week","completed","finished","size",
            "seconds","interval","confidence","remembered","elapsed_s","limit_s","timed_out")
    if name in numbers:
        if type(v) not in (float,int) or not math.isfinite(v) or v<0 or v>1e12 or (name in ("possible","weight") and not v):
            raise ValueError("Invalid score or weight.")
    elif name in ints:
        if type(v)!=int or v<0 or v>2**53 or (name in ("archived","builtin","weighted") and v>1):
            raise ValueError("Invalid numeric value.")
    elif not isinstance(v,str) or len(v)>4*1024*1024 or "\x00" in v:
        raise ValueError("Invalid text field.")
    if name in ("due_date","day","begins","ends") and v:
        date.fromisoformat(v)
    if name=="status" and v not in STATUS:
        raise ValueError("Invalid assignment status.")
    if t=="assignments":
        if (name=="priority" and v not in PRIORITY) or (name=="kind" and v not in KINDS):
            raise ValueError("Unknown assignment option.")
        if name=="checklist":
            values = json.loads(v)
            if not isinstance(values,list) or not all(isinstance(x,list) and len(x)==2 and
                    type(x[0]) is bool and isinstance(x[1],str) for x in values):
                raise ValueError("Invalid checklist.")
    if t=="courses" and name=="scale" and v:
        from .academic import parse_scale
        parse_scale(v)
    if t=="research_cards" and name=="stage" and v not in ("Collect","Evaluate","Use in draft"):
        raise ValueError("Unknown research stage.")


def validate_batch(db,snap,remote,incoming,expected):
    if not isinstance(incoming,dict) or set(incoming)!=expected:
        raise ValueError("Incomplete transfer. Retry sync.")
    cols,refs = structure(db)
    for uid,r in incoming.items():
        if digest(r)!=remote["hashes"][uid] or not isinstance(r,list) or len(r)!=2:
            raise ValueError("Record failed verification.")
        t,data = r
        if t not in ORDER or (uid in snap and snap[uid][0]!=t):
            raise ValueError("Unknown record type.")
        if uid in BUILTINS.values():
            if t!="lanes" or not data or not data.get("builtin") or BUILTINS.get(data.get("status"))!=uid:
                raise ValueError("Invalid standard lane.")
        if t in ("review_events","attempts","study_goals") and (data is None or uid in snap and snap[uid] != r):
            raise ValueError("A completed study event cannot be changed or deleted.")
        if data is None:
            continue
        if t=="lanes" and data.get("builtin") and uid not in BUILTINS.values():
            raise ValueError("Extra standard column.")
        if t=="assignments" and data.get("earned") is not None and not data.get("possible"):
            raise ValueError("Missing grade denominator.")
        if not isinstance(data,dict) or set(data)!={wire_name(k,refs[t]) for k in cols[t]}:
            raise ValueError("Unexpected record fields. Check the versions on both devices.")
        for f in cols[t]:
            validate_value(t,f,data[wire_name(f,refs[t])],f in refs[t])
        if t in ("study_sessions",*schema.V8):
            from .insights import validate_record
            validate_record(t,data)
        if t in ("review_events", "attempts", "decks", "flashcards"):
            from .exam import validate_record
            validate_record(t, data)
        if t=="live_lectures":
            from .lectures import validate
            validate(data)
        if t=="papers":
            writing.validate_content(data)
        if t in schema.FILES:
            check_info(data)
        if t=="terms" and data["begins"] and data["ends"] and data["ends"]<data["begins"]:
            raise ValueError("Term dates are out of order.")
        if t=="paper_revisions":
            writing.unpack(data["payload"])
            datetime.fromisoformat(data["stamp"])


def links_ok(records,refs):
    for t,data in records.values():
        if data is None:
            continue
        for name,other in refs[t].items():
            uid = data[wire_name(name,refs[t])]
            if uid is None:
                continue
            target = records.get(uid)
            if not target or target[0]!=other or target[1] is None:
                return False
    return True


def remember_delete(db,t,uid):
    db.execute(f"INSERT INTO identities VALUES(?,NULL,?,1,{schema.TIME},{schema.TIME},{schema.TIME})",(t,uid))
    db.execute(f"INSERT INTO journal(entity,uid,revision,operation,stamp) VALUES(?,?,1,'delete',{schema.TIME})",(t,uid))


def adopt_uid(db,t,key,uid):
    # A normal insert already fired v3's local identity and journal triggers.
    temp = db.execute("SELECT uid FROM identities WHERE entity=? AND local_id=?",(t,key)).fetchone()[0]
    prev = db.execute("SELECT revision,created FROM identities WHERE uid=? AND deleted IS NOT NULL",(uid,)).fetchone()
    rev = prev[0]+1 if prev else 1
    if prev:
        db.execute("DELETE FROM identities WHERE uid=? AND deleted IS NOT NULL",(uid,))
    db.execute("UPDATE identities SET uid=?,revision=?,created=coalesce(?,created) WHERE uid=?",
               (uid,rev,prev[1] if prev else None,temp))
    db.execute("UPDATE journal SET uid=?,revision=? WHERE uid=?",(uid,rev,temp))


LIMIT = 50*1024*1024


def check_info(info):
    name = info["name"]
    if (not name or name in (".","..") or "/" in name or "\\" in name or
            not HEX.fullmatch(info["sha256"]) or not 0<=info["size"]<=LIMIT):
        raise ValueError("Invalid attachment metadata.")


class Batch(dict):
    """JSON holds only metadata. File content is read one verified object at a time."""
    def __init__(self,records,source=None,folder=None):
        super().__init__(records)
        self.source,self.folder = source,folder

    def files(self):
        for uid in sorted(self):
            kind,data = self[uid]
            if data is not None and kind in schema.FILES:
                yield uid,data

    def read_file(self,uid):
        kind,data = self[uid]
        if kind not in schema.FILES or not valid_id(uid):
            raise ValueError("Invalid transfer.")
        check_info(data)
        if self.source:
            with self.source.connection() as db:
                row = db.execute(f"""SELECT f.content FROM {kind} f JOIN identities i
                    ON i.entity=? AND i.local_id=f.id WHERE i.uid=?""",(kind,uid)).fetchone()
            if not row:
                raise ValueError("A file changed. Retry sync.")
            content = row[0]
        else:
            content = (self.folder/uid).read_bytes()
        if len(content)!=data["size"] or sha256(content).hexdigest()!=data["sha256"]:
            raise ValueError("File verification failed. Check the original and retry sync.")
        return content


def apply(db,local,keys,incoming,take):
    cols,refs = structure(db)
    merged = {**local,**{k:incoming[k] for k in take}}
    if not links_ok(merged,refs):
        raise ValueError("A deletion conflicts with linked work. Keep or unlink that work first.")
    db.execute("PRAGMA defer_foreign_keys=ON")
    new = set()
    for t in ORDER:
        last = db.execute(f"SELECT coalesce(max(id),0) FROM {t}").fetchone()[0]
        for uid in sorted(take):
            kind,data = incoming[uid]
            if kind==t and data is not None and uid not in keys:
                last+=1
                keys[uid] = last
                new.add(uid)
    for t in ORDER:
        for uid in sorted(take):
            kind,data = incoming[uid]
            if kind!=t or data is None:
                continue
            values = []
            for c in cols[t]:
                v = data[wire_name(c,refs[t])]
                values.append(keys[v] if c in refs[t] and v is not None else v)
            fields = list(cols[t])
            if t in schema.FILES:
                if not isinstance(incoming,Batch):
                    raise ValueError("Missing attachment transfer.")
                fields.append("content")
                values.append(incoming.read_file(uid))
            key = keys[uid]
            if uid in new:
                db.execute(f"INSERT INTO {t}(id,{','.join(fields)}) VALUES(?,"+
                           ",".join("?" for c in fields)+")",[key]+values)
                adopt_uid(db,t,key,uid)
            else:
                db.execute(f"UPDATE {t} SET "+",".join(c+"=?" for c in fields)+" WHERE id=?",values+[key])
    for t in reversed(ORDER):
        for uid in take:
            if incoming[uid]!=[t,None]:
                continue
            if uid not in keys:
                if uid not in local:
                    remember_delete(db,t,uid)
                continue
            key = keys[uid]
            if t=="assignments" and db.execute("SELECT 1 FROM attachments WHERE assignment_id=?",(key,)).fetchone():
                raise ValueError("An assignment pending deletion has local files. Save and remove the attachments first.")
            if t=="sources" and db.execute("SELECT 1 FROM source_pdfs WHERE source_id=?",(key,)).fetchone():
                raise ValueError("A source pending deletion has local PDFs. Save and remove those PDFs first.")
            db.execute(f"DELETE FROM {t} WHERE id=?",(key,))
    if any(incoming[u][0] in schema.FILES for u in take):
        schema.verify_files(db)
    actual,_ = snapshot(db)
    if actual!=merged or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Changes would affect related records. The merge was rolled back.")
    return actual


class Session:
    def __init__(self,store,peer):
        self.store,self.peer = store,peer
        with store.connection() as db:
            db.execute("BEGIN")
            schema.verify_files(db)
            self.data,_ = snapshot(db)
            self.meta = manifest(db,peer,self.data)
        check_manifest(self.meta)

    def offer(self,remote):
        self.remote = remote
        self.send,self.take,self.conflict = plan(self.meta,remote)
        return Batch({k:self.data[k] for k in self.send|self.conflict},source=self.store)

    def check_offer(self,records):
        with self.store.connection() as db:
            validate_batch(db,self.data,self.remote,records,self.take|self.conflict)

    def protect(self):
        if (self.take or self.send or self.conflict) and not getattr(self,"protected",False):
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
            self.store.backup(self.store.path.with_name(f"before-sync-{stamp}.sqlite3"))
            self.protected = True

    def process(self,incoming,commit):
        if commit:
            self.protect()
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                local,keys = snapshot(db)
                if manifest(db,self.peer,local)!=self.meta:
                    raise ValueError("The workspace changed during sync. Try again.")
                validate_batch(db,local,self.remote,incoming,self.take|self.conflict)
                # Preserve unresolved edits on both devices. Don't apply dependent
                # writes until both workspaces are ready to accept the whole graph.
                if self.conflict:
                    db.execute("DELETE FROM sync_conflicts WHERE peer=? AND choice IS NULL",(self.peer,))
                    for uid in self.conflict:
                        db.execute("INSERT OR REPLACE INTO sync_conflicts VALUES(?,?,?,?,?,?,NULL)",
                            (self.peer,uid,self.meta["hashes"][uid],self.remote["hashes"][uid],
                             encode(local[uid]),encode(incoming[uid])))
                else:
                    actual = apply(db,local,keys,incoming,self.take)
                    db.execute("DELETE FROM sync_conflicts WHERE peer=?",(self.peer,))
                    db.execute("DELETE FROM sync_base WHERE peer=?",(self.peer,))
                    db.executemany("INSERT INTO sync_base VALUES(?,?,?)",[(self.peer,k,digest(r)) for k,r in actual.items()])
            finally:
                if not commit:
                    db.rollback()
        return {"sent":0 if self.conflict else len(self.send),
                "received":0 if self.conflict else len(self.take),"conflicts":len(self.conflict)}
