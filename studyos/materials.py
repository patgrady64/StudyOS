"""Course materials, deadline review, text extraction and cross-workspace search."""
from __future__ import annotations
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path
import re
import unicodedata
import zipfile
from . import academic as A, schema

LIMIT = 50*1024*1024
TEXT_LIMIT = 500_000
CATEGORIES = ["Document","Syllabus","Lecture","Textbook","Reading","Handout","Other"]
IMAGES = (".jpg",".jpeg",".png",".webp",".bmp",".gif")
TEXT = (".txt",".md",".csv",".tsv",".json",".py",".log",".tex",".rst",".ics")


def data_from(path):
    path = Path(path)
    if path.stat().st_size>LIMIT:
        raise ValueError("Choose a file no larger than 50 MiB.")
    data = path.read_bytes()
    if len(data)>LIMIT or "\\" in path.name:
        raise ValueError("Choose a smaller file or rename it without backslashes.")
    return data


def pdf_page(data,index):
    import pypdfium2 as pdf
    with pdf.PdfDocument(data) as doc:
        page = doc[index]
        try:
            w,h = page.get_size()
            bitmap = page.render(scale=min(2.0,1600/max(w,h)))
            try:
                return bitmap.to_pil().convert("RGB").copy(), len(doc)
            finally:
                bitmap.close()
        finally:
            page.close()


def extract(name,data):
    """Never open external links. Only the local text layer is searchable."""
    import io
    suffix = Path(name).suffix.lower()
    if suffix in TEXT:
        return data[:TEXT_LIMIT*4].decode("utf-8-sig",errors="replace")[:TEXT_LIMIT]
    if suffix==".pdf":
        import pypdfium2 as pdf
        pages = []
        used = 0
        with pdf.PdfDocument(data) as doc:
            for i in range(len(doc)):
                page = doc[i]
                text = page.get_textpage()
                try:
                    content = text.get_text_bounded()[:TEXT_LIMIT-used]
                finally:
                    text.close()
                    page.close()
                pages.append(content)
                used += len(content)+1
                if used>=TEXT_LIMIT:
                    break
        return "\n".join(pages)[:TEXT_LIMIT]
    if suffix==".docx":
        from docx import Document
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist())>150*1024*1024:
                raise ValueError("This DOCX is too large for a text preview.")
        doc = Document(io.BytesIO(data))
        blocks = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            blocks.extend("  ".join(c.text for c in r.cells) for r in table.rows)
        return "\n".join(blocks)[:TEXT_LIMIT]
    return ""


def all_files(store):
    rows = A.query(store,"""SELECT 'library_files' AS origin,f.id,f.name,f.category,f.tags,f.description,
        f.course_id,c.name AS course,m.title AS parent,f.module_id,f.sha256,f.size
        FROM library_files f LEFT JOIN courses c ON f.course_id=c.id LEFT JOIN modules m ON m.id=f.module_id
        UNION ALL SELECT 'attachments',f.id,f.name,'Assignment','','',a.course_id,c.name,a.title,NULL,f.sha256,f.size
        FROM attachments f JOIN assignments a ON f.assignment_id=a.id LEFT JOIN courses c ON c.id=a.course_id
        UNION ALL SELECT 'source_pdfs',f.id,f.name,'Research PDF','','',s.course_id,c.name,s.title,NULL,f.sha256,f.size
        FROM source_pdfs f JOIN sources s ON f.source_id=s.id LEFT JOIN courses c ON c.id=s.course_id
        ORDER BY 3 COLLATE NOCASE""")
    for r in rows:
        r["key"] = (r["origin"],r["id"])
    return rows


def file_bytes(store,row):
    table,key = row["key"]
    if table not in schema.FILES:
        raise ValueError("Unknown file type.")
    with store.connection() as db:
        r = db.execute(f"SELECT content FROM {table} WHERE id=?",(key,)).fetchone()
    if not r or len(r[0])!=row["size"] or sha256(r[0]).hexdigest()!=row["sha256"]:
        raise ValueError("File changed or failed verification. Reopen Documents or restore a backup.")
    return r[0]


def search_text(store,row):
    cache = store.__dict__.setdefault("_file_text",{})
    key = (row["sha256"],Path(row["name"]).suffix.lower())
    if key not in cache:
        if len(cache)>=96:
            del cache[next(iter(cache))]
        try:
            cache[key] = extract(row["name"],file_bytes(store,row))
        except Exception:
            cache[key] = ""
    return cache[key]


def save_document(store,values,key=None,data=None,deadlines=()):
    fields = ("course_id","module_id","category","tags","description")
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        course = values.get("course_id")
        if values.get("module_id") and not db.execute("SELECT 1 FROM modules WHERE id=? AND course_id IS ?",
                                                     (values["module_id"],course)).fetchone():
            raise ValueError("Select a module from the chosen course.")
        args = [values.get(k,None if k.endswith("_id") else "") for k in fields]
        if key is None:
            if not data or len(data)>LIMIT:
                raise ValueError("Choose a nonempty file up to 50 MiB.")
            digest = sha256(data).hexdigest()
            if not values["name"] or Path(values["name"]).name!=values["name"] or "\\" in values["name"]:
                raise ValueError("Invalid filename.")
            if db.execute("SELECT 1 FROM library_files WHERE sha256=? AND course_id IS ? AND module_id IS ?",
                          (digest,course,values.get("module_id"))).fetchone():
                raise ValueError("This file is already saved here. Select it and use Review dates for a syllabus.")
            key = db.execute("""INSERT INTO library_files(course_id,module_id,category,tags,description,name,size,sha256,content)
                                VALUES(?,?,?,?,?,?,?,?,?)""",args+[values["name"],len(data),digest,data]).lastrowid
        else:
            if not db.execute("UPDATE library_files SET course_id=?,module_id=?,category=?,tags=?,description=? WHERE id=?",
                              args+[key]).rowcount:
                raise ValueError("That document no longer exists.")
        count = 0
        for title,day in deadlines:
            title = title.strip()
            if not title:
                raise ValueError("Enter a title for each selected deadline.")
            day = date.fromisoformat(day.strip()).isoformat()
            if db.execute("SELECT 1 FROM assignments WHERE course_id IS ? AND title=? COLLATE NOCASE AND due_date=?",
                          (course,title,day)).fetchone():
                continue
            db.execute("INSERT INTO assignments(course_id,title,due_date,detail) VALUES(?,?,?,?)",
                       (course,title,day,"Syllabus · "+values["name"]))
            count+=1
        return key,count


MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
DATES = re.compile(r"\b(?:(\d{4})-(\d{1,2})-(\d{1,2})|(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?|"
                   r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[A-Za-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?)\b",re.I)


def suggest_deadlines(text,year):
    choices = []
    text = unicodedata.normalize("NFKC", text).translate(str.maketrans({"\u2010":"-", "\u2011":"-", "\u2212":"-", "\u00ad":"", "\u200b":""}))
    for line in text.splitlines():
        found = DATES.search(line)
        if not found:
            continue
        y,m,d,m2,d2,y2,m3,d3,y3 = found.groups()
        try:
            y = int(y or y2 or y3 or year)
            when = date(y+2000 if y<100 else y,int(m or m2 or MONTHS.index(m3.lower())+1),int(d or d2 or d3))
        except (ValueError,TypeError):
            continue
        title = (line[:found.start()]+" "+line[found.end():]).strip(" •\t,:–—-|")
        title = re.sub(r"\s*\bdue(?:\s+date|\s+on)?\s*[:\-]?\s*$","",title,flags=re.I).strip()
        entry = (title[:240] or "Assignment",when.isoformat())
        if entry not in choices:
            choices.append(entry)
        if len(choices)>=300:
            break
    return choices


def save_term(store,name,begins,ends,key=None):
    name = name.strip()
    if not name or date.fromisoformat(begins)>date.fromisoformat(ends):
        raise ValueError("Enter a term name and put the start before the end.")
    with store.connection() as db:
        if db.execute("SELECT 1 FROM terms WHERE name=? COLLATE NOCASE AND id IS NOT ?",(name,key)).fetchone():
            raise ValueError("Use a distinct name for this term.")
        if key:
            db.execute("UPDATE terms SET name=?,begins=?,ends=? WHERE id=?",(name,begins,ends,key))
            db.execute("UPDATE courses SET term=? WHERE term_id=?",(name,key))
            return key
        return db.execute("INSERT INTO terms(name,begins,ends) VALUES(?,?,?)",(name,begins,ends)).lastrowid


def save_item(store,kind,values,key=None):
    fields = {"modules":("course_id","week","title","detail"),
              "readings":("course_id","module_id","title","author","section","due_date","completed","total","finished")}[kind]
    if not values["title"].strip():
        raise ValueError("Enter a title.")
    with store.connection() as db:
        if kind=="readings":
            if values["total"] and values["completed"]>values["total"]:
                raise ValueError("Pages read cannot exceed the total pages.")
            if values["module_id"] and not db.execute("SELECT 1 FROM modules WHERE course_id IS ? AND id=?",
                         (values["course_id"],values["module_id"])).fetchone():
                raise ValueError("Select a module from this course.")
            if values["total"] and values["total"]==values["completed"]:
                values["finished"]=1
            if values["finished"] and values["total"]:
                values["completed"]=values["total"]
        args = [values[f] for f in fields]
        if key:
            db.execute(f"UPDATE {kind} SET "+",".join(f+"=?" for f in fields)+" WHERE id=?",args+[key])
            if kind=="modules":
                for table in ("notes","library_files","readings"):
                    db.execute(f"UPDATE {table} SET course_id=? WHERE module_id=? AND course_id IS NOT ?",
                               (values["course_id"],key,values["course_id"]))
            return key
        return db.execute(f"INSERT INTO {kind}("+",".join(fields)+") VALUES("+",".join("?" for f in fields)+")",args).lastrowid


def lecture(store,module):
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("SELECT id FROM notes WHERE module_id=? ORDER BY id LIMIT 1",(module["id"],)).fetchone()
        if existing:
            return existing[0]
        return db.execute("INSERT INTO notes(course_id,module_id,title,tags) VALUES(?,?,?,?)",
                  (module["course_id"],module["id"],f"Week {module['week']} · {module['title']}","lecture, week "+str(module["week"]))).lastrowid


INDEX = {
    "courses":"name code term instructor email office phone hours detail",
    "terms":"name begins ends",
    "modules":"title detail week",
    "readings":"title author section due_date",
    "assignments":"title kind detail rubric due_date status labels checklist card_notes links",
    "projects":"name", "blocks":"title notes day start",
    "notes":"title body tags", "papers":"title draft outline instructions rubric",
    "sources":"title author journal publisher year doi url tags notes credibility rationale",
    "research_cards":"title body annotation tags locator stage", "decks":"name", "flashcards":"front back topic"
}


def search(store,query):
    words = query.strip().casefold().split()
    if not words:
        return []
    results=[]
    def match(kind,key,title,body):
        flat = " ".join(body.split())
        folded = flat.casefold()
        if all(w in folded for w in words):
            start = max(0,folded.index(words[0])-45)
            results.append((kind,key,title,flat[start:start+200]))
    with store.connection() as db:
        for table,names in INDEX.items():
            columns = names.split()
            for r in db.execute(f"SELECT id,{','.join(columns)} FROM {table}"):
                match(table,r[0],r[1]," ".join(str(x or "") for x in r[1:]))
    for r in all_files(store):
        body = " ".join(str(r[k] or "") for k in ("name","course","category","description","tags","parent"))
        match("files",r["key"],r["name"],body+" "+search_text(store,r))
    return results
