"""Version 8. Keep the original v3 migration intact for older databases."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import sqlite3

from . import writing

VERSION = 9
OLD = {
    "courses": "id code name instructor term color detail created_at",
    "assignments": "id course_id title kind due_date status priority detail created_at",
    "notes": "id course_id assignment_id title body tags updated_at",
    "sources": "id course_id assignment_id title source_type author year publisher journal volume_issue pages url doi tags notes updated_at",
    "papers": "id course_id assignment_id title outline draft updated_at",
    "attachments": "id assignment_id name content size created_at",
    "settings": "key value",
}
V2 = {"flashcards": "id course_id front back due interval",
      "study_sessions": "id course_id day seconds"}
NEW = {
    "lanes": "id name status position builtin",
    "projects": "id course_id name anchor_id",
    "blocks": "id course_id assignment_id title day start minutes notes",
    "categories": "id course_id name weight",
    "series": "id cadence total",
    "identities": "entity local_id uid revision created modified deleted",
    "journal": "seq entity uid revision operation stamp",
}
CHANGES = {
    "courses": [
        "credits REAL NOT NULL DEFAULT 3", "target REAL NOT NULL DEFAULT 90",
        "scale TEXT NOT NULL DEFAULT ''", "weighted INTEGER NOT NULL DEFAULT 0"],
    "assignments": [
        "project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL",
        "lane_id INTEGER REFERENCES lanes(id) ON DELETE SET NULL",
        "position INTEGER NOT NULL DEFAULT 0",
        "checklist TEXT NOT NULL DEFAULT '[]'", "labels TEXT NOT NULL DEFAULT ''",
        "links TEXT NOT NULL DEFAULT ''", "card_notes TEXT NOT NULL DEFAULT ''",
        "estimate INTEGER NOT NULL DEFAULT 0", "manual_minutes INTEGER NOT NULL DEFAULT 0",
        "archived INTEGER NOT NULL DEFAULT 0",
        "category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL",
        "earned REAL", "possible REAL", "bonus REAL NOT NULL DEFAULT 0",
        "series_id INTEGER REFERENCES series(id) ON DELETE SET NULL"],
    "study_sessions": ["assignment_id INTEGER REFERENCES assignments(id) ON DELETE SET NULL"],
    "attachments": ["sha256 TEXT NOT NULL DEFAULT ''"],
}
V3_TABLES = tuple(t for t in {**OLD, **V2, **NEW} if t not in ("settings","identities","journal"))
V4_TABLES = V3_TABLES + ("research_cards",)
V5_TABLES = V4_TABLES + ("paper_revisions",)
FILES = ("attachments","source_pdfs","library_files")
V6 = {
    "terms":"id name begins ends",
    "modules":"id course_id week title detail",
    "readings":"id course_id module_id title author section due_date completed total finished",
    "library_files":"id course_id module_id name category tags description created_at sha256 size content",
}
V6_TABLES = V5_TABLES + ("source_pdfs",*V6)
V7 = {
    "decks": "id name course_id",
    "review_events": "id card_uid stamp day remembered confidence",
    "attempts": "id title deck_uid exam_uid stamp mode limit_s elapsed_s timed_out items",
}
CARD_FIELDS = ("deck_id INTEGER REFERENCES decks(id) ON DELETE SET NULL",
               "topic TEXT NOT NULL DEFAULT ''")
V7_TABLES = V6_TABLES + tuple(V7)
V8 = {
    "study_goals": "id period day minutes stamp",
    "study_history": "id kind day body stamp",
}
SESSION_FIELDS = ("subject TEXT NOT NULL DEFAULT ''", "origin TEXT NOT NULL DEFAULT 'Focus'")
V8_TABLES = V7_TABLES + tuple(V8)
V9 = {"live_lectures": "id course_id title day start zone url"}
TABLES = V8_TABLES + tuple(V9)
EXTRAS = {
    "courses":["term_id INTEGER REFERENCES terms(id) ON DELETE SET NULL"]+
              [k+" TEXT NOT NULL DEFAULT ''" for k in ("email","phone","office","hours")],
    "notes":["module_id INTEGER REFERENCES modules(id) ON DELETE SET NULL"],
    "assignments":["rubric TEXT NOT NULL DEFAULT ''","calendar_uid TEXT NOT NULL DEFAULT ''"],
    "blocks":["calendar_uid TEXT NOT NULL DEFAULT ''"],
}
V5 = {"paper_revisions":"id paper_id stamp label payload"}
DETAILS = ("credibility","rationale","accessed","site","published")
V4 = {
    "research_cards":"id source_id project_id title body annotation locator tags stage kind position",
    "source_pdfs":"id source_id name sha256 content size",
    "sync_base":"peer uid digest",
    "sync_conflicts":"peer uid mine theirs local_data remote_data choice",
}
SCHEMA = """
CREATE TABLE lanes(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
 status TEXT NOT NULL, position INTEGER NOT NULL, builtin INTEGER NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX builtin_lane ON lanes(status) WHERE builtin=1;
CREATE TABLE projects(
 id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
 name TEXT NOT NULL, anchor_id INTEGER UNIQUE REFERENCES assignments(id) ON DELETE SET NULL);
CREATE TABLE blocks(
 id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
 assignment_id INTEGER REFERENCES assignments(id) ON DELETE SET NULL,
 title TEXT NOT NULL, day TEXT NOT NULL, start TEXT NOT NULL,
 minutes INTEGER NOT NULL CHECK(minutes>0), notes TEXT NOT NULL DEFAULT '');
CREATE INDEX by_block_date ON blocks(day,start);
CREATE TABLE categories(
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
 name TEXT NOT NULL COLLATE NOCASE, weight REAL NOT NULL CHECK(weight>0),
 UNIQUE(course_id,name));
CREATE TABLE series(id INTEGER PRIMARY KEY, cadence TEXT NOT NULL, total INTEGER NOT NULL);
CREATE TABLE identities(
 entity TEXT NOT NULL, local_id INTEGER, uid TEXT PRIMARY KEY NOT NULL,
 revision INTEGER NOT NULL, created TEXT NOT NULL, modified TEXT NOT NULL, deleted TEXT,
 UNIQUE(entity,local_id));
CREATE TABLE journal(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, entity TEXT NOT NULL, uid TEXT NOT NULL,
 revision INTEGER NOT NULL, operation TEXT NOT NULL, stamp TEXT NOT NULL,
 UNIQUE(uid,revision));
"""
LANES = [("To do","Not started"), ("In progress","In progress"),
         ("Submitted","Submitted"), ("Completed","Completed")]
TIME = "strftime('%Y-%m-%dT%H:%M:%fZ','now')"
IDENT = """lower(hex(randomblob(4))||'-'||hex(randomblob(2))||'-4'||
 substr(hex(randomblob(2)),2)||'-'||substr('89ab',1+(random() & 3),1)||
 substr(hex(randomblob(2)),2)||'-'||hex(randomblob(6)))"""


def configure(db):
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    db.create_function("study_digest", 1, lambda b: hashlib.sha256(b).hexdigest())


def validate(db, version):
    if version not in (1, 2, 3, 4, 5, 6, 7, 8, 9):
        raise ValueError("Unknown database version. Check for a newer release of StudyOS.")
    expected = dict(OLD)
    if version >= 2:
        expected.update(V2)
    if version >= 3:
        expected.update(NEW)
        for name, cols in CHANGES.items():
            expected[name] += " " + " ".join(c.split()[0] for c in cols)
    if version >= 4:
        expected.update(V4)
        expected["sources"] += " " + " ".join(DETAILS)
    if version >= 5:
        expected.update(V5)
        expected["papers"] += " " + " ".join(writing.COLUMNS)
    if version>=6:
        expected.update(V6)
        for name,cols in EXTRAS.items():
            expected[name] += " " + " ".join(c.split()[0] for c in cols)
    if version >= 7:
        expected.update(V7)
        expected["flashcards"] += " deck_id topic"
    if version >= 8:
        expected.update(V8)
        expected["study_sessions"] += " subject origin"
    if version >= 9:
        expected.update(V9)
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for name, fields in expected.items():
        if name not in tables or not set(fields.split()) <= {r[1] for r in db.execute(f"PRAGMA table_info({name})")}:
            raise ValueError(f"Incompatible StudyOS database. Check table {name}.")
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Database integrity check failed. The original has been kept.")
    if version >= 3:
        triggers = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        for table in (TABLES if version==9 else V8_TABLES if version==8 else V7_TABLES if version==7 else V6_TABLES if version==6 else V5_TABLES if version==5 else V4_TABLES if version==4 else V3_TABLES):
            if any(f"track_{table}_{op}" not in triggers for op in ("insert","update","delete")):
                raise ValueError(f"Missing change tracking for {table}.")
            if db.execute(f"""SELECT 1 FROM {table} t LEFT JOIN identities m
                       ON m.entity=? AND m.local_id=t.id WHERE m.uid IS NULL LIMIT 1""",(table,)).fetchone():
                raise ValueError(f"Missing record identity in {table}.")
        if db.execute("SELECT count(*) FROM lanes WHERE builtin=1").fetchone()[0] != 4:
            raise ValueError("Incomplete StudyBoard columns.")


def track(db, table):
    # Keep deleted identifiers even when SQLite reuses a local integer key.
    db.execute(f"""INSERT INTO identities SELECT '{table}',id,{IDENT},1,{TIME},{TIME},NULL FROM {table}""")
    db.execute("""INSERT INTO journal(entity,uid,revision,operation,stamp)
        SELECT entity,uid,revision,'create',modified FROM identities WHERE entity=?""", (table,))
    for action in ("insert","update","delete"):
        key = "OLD" if action == "delete" else "NEW"
        match = f"entity='{table}' AND local_id={key}.id"
        op = "create" if action == "insert" else action
        sql = (f"INSERT INTO identities VALUES('{table}',NEW.id,{IDENT},1,{TIME},{TIME},NULL);"
               if action == "insert" else
               f"UPDATE identities SET revision=revision+1,modified={TIME} WHERE {match};")
        sql += f"""INSERT INTO journal(entity,uid,revision,operation,stamp)
                   SELECT entity,uid,revision,'{op}',modified FROM identities WHERE {match};"""
        if action == "delete":
            sql += f"UPDATE identities SET local_id=NULL,deleted=modified WHERE {match};"
        db.execute(f"CREATE TRIGGER track_{table}_{action} AFTER {action} ON {table} BEGIN {sql} END")


def upgrade_legacy(db, base, allow_empty=False):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version >= 3:
        validate(db, version)
        return
    if version or not allow_empty or db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
        validate(db, version)
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger'").fetchone():
        raise ValueError("Unexpected triggers in a legacy database. Check the backup.")
    # executescript may implicitly commit. Begin inside the script and use
    # individual statements until the caller commits the validated migration.
    db.executescript("BEGIN IMMEDIATE;\n" + base + "\n" + SCHEMA)
    for table, fields in CHANGES.items():
        for field in fields:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {field}")
    db.executemany("INSERT INTO lanes(name,status,position,builtin) VALUES(?,?,?,1)",
                   [(n,s,i) for i,(n,s) in enumerate(LANES)])
    db.execute("UPDATE assignments SET position=id")
    db.execute("CREATE INDEX idx_missing_digest ON attachments(id) WHERE sha256=''")
    db.execute("CREATE INDEX idx_sessions_card ON study_sessions(assignment_id)")
    db.execute("CREATE INDEX idx_project ON assignments(project_id)")
    db.execute("""CREATE TRIGGER assignment_rules AFTER UPDATE OF status,course_id ON assignments
        BEGIN
            UPDATE assignments SET lane_id=NULL WHERE id=NEW.id AND lane_id IS NOT NULL
              AND NOT EXISTS(SELECT 1 FROM lanes WHERE id=NEW.lane_id AND status=NEW.status);
            UPDATE assignments SET archived=0 WHERE id=NEW.id AND archived<>0 AND NEW.status<>'Completed';
            UPDATE assignments SET category_id=NULL WHERE id=NEW.id AND category_id IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM categories WHERE id=NEW.category_id AND course_id IS NEW.course_id);
            UPDATE assignments SET project_id=NULL WHERE id=NEW.id AND project_id IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM projects WHERE id=NEW.project_id AND course_id IS NEW.course_id);
            UPDATE projects SET anchor_id=NULL WHERE anchor_id=NEW.id AND course_id IS NOT NEW.course_id;
            UPDATE blocks SET course_id=NEW.course_id WHERE assignment_id=NEW.id AND course_id IS NOT NEW.course_id;
        END""")
    db.execute("UPDATE attachments SET sha256=study_digest(content)")
    for t in V3_TABLES:
        track(db,t)
    db.execute("PRAGMA user_version=3")
    validate(db,3)


def upgrade_v4(db,base,allow_empty=False):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version==4:
        validate(db,4)
        return
    upgrade_legacy(db,base,allow_empty)
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for name in DETAILS:
        db.execute(f"ALTER TABLE sources ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
    db.execute("""CREATE TABLE research_cards(
        id INTEGER PRIMARY KEY, source_id INTEGER REFERENCES sources(id) ON DELETE SET NULL,
        project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
        title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', annotation TEXT NOT NULL DEFAULT '',
        locator TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '',
        stage TEXT NOT NULL DEFAULT 'Collect', kind TEXT NOT NULL DEFAULT 'Idea', position INTEGER NOT NULL DEFAULT 0)""")
    db.execute("CREATE INDEX card_project ON research_cards(project_id,stage,position)")
    db.execute("""CREATE TABLE source_pdfs(
        id INTEGER PRIMARY KEY, source_id INTEGER REFERENCES sources(id) ON DELETE RESTRICT,
        name TEXT NOT NULL,sha256 TEXT NOT NULL,content BLOB NOT NULL,size INTEGER NOT NULL,
        UNIQUE(source_id,sha256))""")
    db.execute("CREATE TABLE sync_base(peer TEXT,uid TEXT,digest TEXT NOT NULL,PRIMARY KEY(peer,uid))")
    db.execute("""CREATE TABLE sync_conflicts(peer TEXT,uid TEXT,mine TEXT,theirs TEXT,
        local_data TEXT,remote_data TEXT,choice TEXT,PRIMARY KEY(peer,uid))""")
    track(db,"research_cards")
    db.execute("PRAGMA user_version=4")
    validate(db,4)


def upgrade_v5(db,base,allow_empty=False):
    if db.execute("PRAGMA user_version").fetchone()[0]==5:
        validate(db,5)
        return
    upgrade_v4(db,base,allow_empty)
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for field,spec in writing.COLUMNS.items():
        db.execute(f"ALTER TABLE papers ADD COLUMN {field} {spec}")
    db.execute("""CREATE TABLE paper_revisions(
        id INTEGER PRIMARY KEY, paper_id INTEGER NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
        stamp TEXT NOT NULL, label TEXT NOT NULL, payload TEXT NOT NULL)""")
    db.execute("CREATE INDEX revision_date ON paper_revisions(paper_id,stamp)")
    for (key,) in db.execute("SELECT id FROM papers").fetchall():
        writing.checkpoint(db,writing.read(db,key),"Imported from earlier StudyOS")
    track(db,"paper_revisions")
    db.execute("PRAGMA user_version=5")
    validate(db,5)


def upgrade_v6(db,base,allow_empty=False):
    if db.execute("PRAGMA user_version").fetchone()[0]==6:
        validate(db,6)
        return
    upgrade_v5(db,base,allow_empty)
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    db.execute("""CREATE TABLE terms(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
        begins TEXT NOT NULL DEFAULT '', ends TEXT NOT NULL DEFAULT '')""")
    db.execute("""CREATE TABLE modules(id INTEGER PRIMARY KEY,
        course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
        week INTEGER NOT NULL CHECK(week>0),title TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '')""")
    db.execute("""CREATE TABLE readings(id INTEGER PRIMARY KEY,
        course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
        module_id INTEGER REFERENCES modules(id) ON DELETE SET NULL,
        title TEXT NOT NULL,author TEXT NOT NULL DEFAULT '',section TEXT NOT NULL DEFAULT '',due_date TEXT,
        completed INTEGER NOT NULL DEFAULT 0,total INTEGER NOT NULL DEFAULT 0,finished INTEGER NOT NULL DEFAULT 0,
        CHECK(completed>=0 AND total>=0 AND (completed<=total OR total=0)))""")
    db.execute("""CREATE TABLE library_files(id INTEGER PRIMARY KEY,
        course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
        module_id INTEGER REFERENCES modules(id) ON DELETE SET NULL,name TEXT NOT NULL,
        category TEXT NOT NULL,tags TEXT NOT NULL DEFAULT '',description TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,sha256 TEXT NOT NULL,
        size INTEGER NOT NULL,content BLOB NOT NULL)""")
    for name,cols in EXTRAS.items():
        for col in cols:
            db.execute(f"ALTER TABLE {name} ADD COLUMN {col}")
    db.execute("CREATE INDEX modules_week ON modules(course_id,week)")
    db.execute("CREATE INDEX documents_course ON library_files(course_id,category)")
    db.execute("CREATE INDEX reading_module ON readings(module_id)")
    db.execute("CREATE INDEX lecture_module ON notes(module_id)")
    db.execute("INSERT INTO terms(name) SELECT DISTINCT term FROM courses WHERE trim(term)<>''")
    db.execute("UPDATE courses SET term_id=(SELECT id FROM terms WHERE name=courses.term) WHERE trim(term)<>''")
    for name in (*V6,"source_pdfs"):
        track(db,name)
    # The same pre-upgrade term on two previously synced workspaces should converge.
    import uuid
    for term_id,name in db.execute("SELECT id,name FROM terms").fetchall():
        old = db.execute("SELECT uid FROM identities WHERE entity='terms' AND local_id=?",(term_id,)).fetchone()[0]
        stable = str(uuid.uuid5(uuid.NAMESPACE_URL,"studyos:legacy-term:"+name))
        db.execute("UPDATE identities SET uid=? WHERE uid=?",(stable,old))
        db.execute("UPDATE journal SET uid=? WHERE uid=?",(stable,old))
    for key, in db.execute("SELECT id FROM source_pdfs").fetchall():
        identify_pdf(db,key)
    db.execute("PRAGMA user_version=6")
    validate(db,6)


def upgrade_v7(db, base, allow_empty=False):
    if db.execute("PRAGMA user_version").fetchone()[0] == 7:
        validate(db, 7)
        return
    upgrade_v6(db, base, allow_empty)
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    db.execute("""CREATE TABLE decks(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL,
        course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL)""")
    for spec in CARD_FIELDS:
        db.execute("ALTER TABLE flashcards ADD COLUMN " + spec)
    db.execute("CREATE INDEX cards_by_deck ON flashcards(deck_id,course_id)")
    # Snapshot UUIDs deliberately survive deleting cards, decks or assignments.
    db.execute("""CREATE TABLE review_events(
        id INTEGER PRIMARY KEY, card_uid TEXT NOT NULL, stamp TEXT NOT NULL, day TEXT NOT NULL,
        remembered INTEGER NOT NULL CHECK(remembered IN (0,1)),
        confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 5))""")
    db.execute("CREATE INDEX review_order ON review_events(card_uid,stamp)")
    db.execute("""CREATE TABLE attempts(
        id INTEGER PRIMARY KEY, title TEXT NOT NULL, deck_uid TEXT NOT NULL, exam_uid TEXT NOT NULL,
        stamp TEXT NOT NULL, mode TEXT NOT NULL, limit_s INTEGER NOT NULL,
        elapsed_s INTEGER NOT NULL, timed_out INTEGER NOT NULL CHECK(timed_out IN (0,1)),
        items TEXT NOT NULL)""")
    db.execute("CREATE INDEX practice_history ON attempts(stamp)")
    for name in V7:
        track(db, name)
    db.execute("PRAGMA user_version=7")
    validate(db, 7)


def upgrade_v8(db, base, allow_empty=False):
    if db.execute("PRAGMA user_version").fetchone()[0] == 8:
        validate(db, 8)
        return
    upgrade_v7(db, base, allow_empty)
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for spec in SESSION_FIELDS:
        db.execute("ALTER TABLE study_sessions ADD COLUMN " + spec)
    db.execute("CREATE INDEX sessions_by_day ON study_sessions(day,course_id)")
    db.execute("""CREATE TABLE study_goals(
        id INTEGER PRIMARY KEY, period TEXT NOT NULL CHECK(period IN ('Daily','Weekly')),
        day TEXT NOT NULL, minutes INTEGER NOT NULL CHECK(minutes BETWEEN 0 AND 10080),
        stamp TEXT NOT NULL)""")
    db.execute("CREATE INDEX targets_by_day ON study_goals(period,day,stamp)")
    db.execute("""CREATE TABLE study_history(
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('Milestone','Reflection')),
        day TEXT NOT NULL, body TEXT NOT NULL, stamp TEXT NOT NULL)""")
    for name in V8:
        track(db,name)
    db.execute("PRAGMA user_version=8")
    validate(db,8)


def upgrade(db, base, allow_empty=False):
    if db.execute("PRAGMA user_version").fetchone()[0] == VERSION:
        validate(db, VERSION)
        return
    upgrade_v8(db, base, allow_empty)
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    db.execute("""CREATE TABLE live_lectures(
        id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
        title TEXT NOT NULL, day TEXT NOT NULL, start TEXT NOT NULL,
        zone TEXT NOT NULL, url TEXT NOT NULL DEFAULT '')""")
    track(db, "live_lectures")
    db.execute("PRAGMA user_version=9")
    validate(db,9)


def identify_pdf(db,key):
    # A source can only have one copy of a given PDF. Use the same ID if two
    # devices attached it independently, or both upgraded a shared v5 backup.
    import uuid
    from .exchange import adopt_uid
    source,digest = db.execute("""SELECT i.uid,p.sha256 FROM source_pdfs p JOIN identities i
        ON i.entity='sources' AND i.local_id=p.source_id WHERE p.id=?""",(key,)).fetchone()
    stable = str(uuid.uuid5(uuid.NAMESPACE_URL,"studyos:pdf:"+source+":"+digest))
    adopt_uid(db,"source_pdfs",key,stable)


def verify_files(db):
    for name in FILES:
        if db.execute(f"SELECT 1 FROM {name} WHERE size!=length(content) OR sha256!=study_digest(content) LIMIT 1").fetchone():
            raise ValueError(f"A stored file in {name} failed its integrity check. Restore a known good backup.")


def initialize(store, base):
    with store.connection() as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version in (1,2,3,4,5,6,7,8):
            validate(db,version)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
            store.backup(store.path.with_name(f"before-v9-{stamp}.sqlite3"))
        upgrade(db, base, allow_empty=True)


def prepare_restore(path, base):
    db = sqlite3.connect(path)
    try:
        configure(db)
        with db:
            upgrade(db, base)
            db.execute("DELETE FROM sync_base")
            db.execute("DELETE FROM sync_conflicts")
            verify_files(db)
            from .exam import verify_history
            verify_history(db)
            from .insights import verify_activity
            verify_activity(db)
            for (payload,) in db.execute("SELECT payload FROM paper_revisions"):
                writing.unpack(payload)
    finally:
        db.close()


def changes(store, after=0, limit=200):
    """Read local journal entries at a consistent snapshot, with portable keys."""
    with store.connection() as db:
        db.execute("BEGIN")
        events = db.execute("""SELECT * FROM journal WHERE seq>? ORDER BY seq LIMIT ?""",
                            (after,max(1,min(1000,limit)))).fetchall()
        records = []
        for event in events:
            entity = event["entity"]
            if entity not in TABLES:
                raise ValueError("Unknown journal entity")
            meta = dict(db.execute("SELECT * FROM identities WHERE uid=?", (event["uid"],)).fetchone())
            key = meta.pop("local_id")
            payload = None
            if key is not None:
                fields = [r[1] for r in db.execute(f"PRAGMA table_info({entity})") if r[1] not in ("id","content")]
                cols = ",".join('"' + f.replace('"','""') + '"' for f in fields)
                payload = dict(db.execute(f"SELECT {cols} FROM {entity} WHERE id=?", (key,)).fetchone())
                for fk in db.execute(f"PRAGMA foreign_key_list({entity})"):
                    field = fk[3]
                    local = payload.pop(field)
                    value = db.execute("SELECT uid FROM identities WHERE entity=? AND local_id=?",
                                       (fk[2],local)).fetchone() if local is not None else None
                    payload[field.removesuffix("_id") + "_uuid"] = value[0] if value else None
                if entity in FILES:
                    payload["ref"] = "studyos://attachment/" + meta["uid"]
            records.append({"event":dict(event), "current":meta, "data":payload})
        return {"schema":VERSION, "cursor":events[-1]["seq"] if events else after, "records":records}
