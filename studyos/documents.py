"""One portable document model for editing, citations and export."""
from __future__ import annotations
from html import escape, unescape
import json
import os
from pathlib import Path
import re
import tempfile

from .qt import QtCore as C, QtGui as G, QtWidgets as W
from .research4 import references, plain_cite
from .writing import blocks_of, KINDS

BOLD, ITALIC, UNDERLINE = 1, 2, 4
TAG = int(G.QTextFormat.Property.UserProperty) + 5
SOURCE_FIELDS = ("title","source_type","author","year","publisher","journal","volume_issue",
                 "pages","url","doi","accessed","site","published")
EXPORTS = {".docx":"Word document", ".pdf":"PDF", ".md":"Markdown", ".txt":"Plain text"}


def source_copy(source):
    return dict({name:source.get(name,"") or "" for name in SOURCE_FIELDS}, id=source["uid"])


def bibliography(tags,library,style):
    """First occurrence order for IEEE and stable source identifiers for all styles."""
    sources,groups = {},{}
    for tag in dict.fromkeys(tags):
        item = library[tag]
        key = item["source"]["id"]
        sources.setdefault(key,item["source"])
        groups.setdefault(key,[]).append(tag)
    rendered,rows = {},[]
    for i in range(max(map(len,groups.values()),default=0)):
        batch = {k:t[i] for k,t in groups.items() if i<len(t)}
        locators = {k:library[t]["page"] for k,t in batch.items()}
        results = references(list(sources.values()),style,locators)
        if i==0:
            rows = results
        for row in results:
            if row["id"] in batch:
                rendered[batch[row["id"]]] = plain_cite(row["citation"])
    return rendered,rows


def reference_title(style):
    return "Works Cited" if style=="MLA 9" else "References"


def fragments(block):
    it = block.begin()
    while not it.atEnd():
        fragment = it.fragment()
        if fragment.isValid():
            yield fragment
        it += 1


def paragraphs(document):
    block = document.begin()
    while block.isValid():
        yield block
        block = block.next()


def kind_of(block):
    group = block.textList()
    if group:
        return "Number" if group.format().style()==G.QTextListFormat.ListDecimal else "Bullet"
    return KINDS[min(2,max(0,block.blockFormat().headingLevel()))]


def flags_of(fmt):
    return (int(fmt.fontWeight()>=G.QFont.Bold) | (ITALIC if fmt.fontItalic() else 0) |
            (UNDERLINE if fmt.fontUnderline() else 0))


def char_style(kind,flags=0,tag=""):
    fmt = G.QTextCharFormat()
    fmt.setFontPointSize({"Heading 1":17,"Heading 2":14}.get(kind,12))
    fmt.setFontWeight(G.QFont.Bold if flags&BOLD or kind.startswith("Heading") else G.QFont.Normal)
    fmt.setFontItalic(bool(flags&ITALIC))
    fmt.setFontUnderline(bool(flags&UNDERLINE))
    if tag:
        fmt.setProperty(TAG,tag)
        fmt.setForeground(G.QColor("#096960"))
    return fmt


def set_paragraph(cur,kind,previous=None):
    block = cur.block()
    group = block.textList()
    if group:
        group.remove(block)
    fmt = G.QTextBlockFormat()
    heading = kind.startswith("Heading")
    fmt.setHeadingLevel(int(kind[-1]) if heading else 0)
    fmt.setTopMargin(11 if heading else 0)
    fmt.setBottomMargin(7)
    fmt.setLineHeight(132,G.QTextBlockFormat.ProportionalHeight.value)
    cur.setBlockFormat(fmt)
    if kind in ("Bullet","Number"):
        if previous and previous.isValid() and kind_of(previous)==kind:
            previous.textList().add(cur.block())
        else:
            cur.createList(G.QTextListFormat.ListDisc if kind=="Bullet" else G.QTextListFormat.ListDecimal)
    cur.setBlockCharFormat(char_style(kind))


class Manuscript(W.QTextEdit):
    """Paste plain text. Store semantic blocks and internal citation tokens."""
    def __init__(self):
        super().__init__()
        self.setObjectName("manuscript")
        self.setAcceptRichText(False)
        self.setPlaceholderText("Begin writing…")
        self.document().setDocumentMargin(19)
        self.setTabStopDistance(36)

    def load(self,record):
        self.setUndoRedoEnabled(False)
        self.clear()
        cur = self.textCursor()
        for i,(kind,runs) in enumerate(blocks_of(record)):
            if i:
                cur.insertBlock()
            set_paragraph(cur,kind,cur.block().previous())
            cur.setCharFormat(char_style(kind))
            for text,flags,tag in runs:
                cur.insertText(text,char_style(kind,flags,tag))
        cur.movePosition(G.QTextCursor.Start)
        self.setTextCursor(cur)
        self.setUndoRedoEnabled(True)
        self.document().setModified(False)

    def data(self):
        blocks = []
        for block in paragraphs(self.document()):
            runs = []
            for f in fragments(block):
                fmt = f.charFormat()
                runs.append([f.text(),flags_of(fmt),fmt.property(TAG) or ""])
            blocks.append([kind_of(block),runs])
        return blocks

    def tokens(self):
        tokens = []
        for block in paragraphs(self.document()):
            for f in fragments(block):
                tag = f.charFormat().property(TAG)
                if tag:
                    if tokens and tokens[-1][0]==tag and tokens[-1][2]==f.position():
                        tokens[-1][2]+=f.length()
                        tokens[-1][3]+=f.text()
                    else:
                        tokens.append([tag,f.position(),f.position()+f.length(),f.text()])
        return tokens

    def update_tokens(self,tokens,rendered,joined=False):
        changes = [t for t in tokens if rendered[t[0]]!=t[3]]
        if changes:
            cur = G.QTextCursor(self.document())
            if joined:
                cur.joinPreviousEditBlock()
            else:
                cur.beginEditBlock()
            for tag,start,end,_ in reversed(changes):
                cur.setPosition(start)
                cur.setPosition(end,G.QTextCursor.KeepAnchor)
                cur.insertText(rendered[tag],char_style(kind_of(cur.block()),0,tag))
            cur.endEditBlock()
            self.leave_token()

    def leave_token(self):
        cur = self.textCursor()
        if cur.hasSelection() or not cur.charFormat().property(TAG):
            return
        for _,start,end,_ in self.tokens():
            if start<cur.position()<=end:
                cur.setPosition(end)
                cur.setCharFormat(char_style(kind_of(cur.block())))
                self.setTextCursor(cur)
                return

    def replace_citation_selection(self):
        # A citation is a field. Replacing even part of one removes that field
        # first, so new prose cannot inherit a tag and get re-rendered as a cite.
        cur = self.textCursor()
        if not cur.hasSelection():
            return
        start,end = cur.selectionStart(),cur.selectionEnd()
        affected = [(a,b) for _,a,b,_ in self.tokens() if end>a and start<b]
        if not affected:
            return
        cur.setPosition(min(start,affected[0][0]))
        cur.setPosition(max(end,affected[-1][1]),G.QTextCursor.KeepAnchor)
        cur.removeSelectedText()
        cur.setCharFormat(char_style(kind_of(cur.block())))
        self.setTextCursor(cur)

    def insertPlainText(self,text):
        self.replace_citation_selection()
        self.leave_token()
        super().insertPlainText(text)

    def insertFromMimeData(self,source):
        if source.hasText():
            self.insertPlainText(source.text())

    def insert_token(self,tag):
        self.leave_token()
        cur = self.textCursor()
        cur.beginEditBlock()
        kind = kind_of(cur.block())
        clean = char_style(kind)
        before = self.document().characterAt(max(0,cur.selectionStart()-1))
        if cur.selectionStart()>0 and not before.isspace() and before not in "([{":
            cur.insertText(" ",clean)
        cur.insertText("[…]",char_style(kind,0,tag))
        cur.setCharFormat(clean)
        cur.endEditBlock()
        self.setTextCursor(cur)

    def keyPressEvent(self,event):
        if self.textCursor().hasSelection():
            if event.key() in (C.Qt.Key_Delete,C.Qt.Key_Backspace):
                self.replace_citation_selection()
                if not self.textCursor().hasSelection():
                    return
            elif (event.text() and event.text().isprintable() and
                    not event.modifiers() & (C.Qt.ControlModifier | C.Qt.MetaModifier)):
                self.replace_citation_selection()
        cur = self.textCursor()
        if event.key() in (C.Qt.Key_Return,C.Qt.Key_Enter) and not event.modifiers() and kind_of(cur.block()).startswith("Heading"):
            cur.beginEditBlock()
            cur.insertBlock()
            set_paragraph(cur,"Body")
            cur.setCharFormat(char_style("Body"))
            cur.endEditBlock()
            self.setTextCursor(cur)
            return
        if not cur.hasSelection() and (event.text() or event.key() in (C.Qt.Key_Backspace,C.Qt.Key_Delete)):
            pos = cur.position()
            if cur.charFormat().property(TAG) or event.key() in (C.Qt.Key_Delete,C.Qt.Key_Backspace):
                for _,start,end,_ in self.tokens():
                    if ((event.key()==C.Qt.Key_Backspace and start<pos<=end) or
                            (event.key()==C.Qt.Key_Delete and start<=pos<end)):
                        cur.setPosition(start)
                        cur.setPosition(end,G.QTextCursor.KeepAnchor)
                        cur.removeSelectedText()
                        self.setTextCursor(cur)
                        return
                    if start<pos<=end:
                        cur.setPosition(end)
                        cur.setCharFormat(char_style(kind_of(cur.block())))
                        self.setTextCursor(cur)
                        break
        super().keyPressEvent(event)

    def toggle(self,flag):
        fmt = G.QTextCharFormat()
        enabled = not (flags_of(self.currentCharFormat()) & flag)
        if flag==BOLD:
            fmt.setFontWeight(G.QFont.Bold if enabled else G.QFont.Normal)
        elif flag==ITALIC:
            fmt.setFontItalic(enabled)
        else:
            fmt.setFontUnderline(enabled)
        self.mergeCurrentCharFormat(fmt)
        self.setFocus()

    def paragraph_style(self,kind):
        cur = self.textCursor()
        start,end = cur.selectionStart(),cur.selectionEnd()
        cur.beginEditBlock()
        cur.setPosition(start)
        while True:
            block = cur.block()
            was_heading = kind_of(block).startswith("Heading")
            set_paragraph(cur,kind,block.previous())
            cur.movePosition(G.QTextCursor.StartOfBlock)
            cur.movePosition(G.QTextCursor.EndOfBlock,G.QTextCursor.KeepAnchor)
            fmt = G.QTextCharFormat()
            fmt.setFontPointSize({"Heading 1":17,"Heading 2":14}.get(kind,12))
            if was_heading or kind.startswith("Heading"):
                fmt.setFontWeight(G.QFont.Bold if kind.startswith("Heading") else G.QFont.Normal)
            cur.mergeCharFormat(fmt)
            if not block.next().isValid() or block.next().position()>=end:
                break
            cur.setPosition(block.next().position())
        cur.endEditBlock()
        if not self.textCursor().hasSelection():
            self.setCurrentCharFormat(char_style(kind))
        self.setFocus()


def reference_runs(html):
    parts = re.split(r"</?i>",html)
    return [[unescape(s),ITALIC if i%2 else 0,""] for i,s in enumerate(parts) if s]


def export_model(record):
    blocks = blocks_of(record)
    tags = [tag for _,runs in blocks for _,_,tag in runs if tag]
    _,rows = bibliography(tags,json.loads(record["citations"]),record["style"])
    lines = [["Title",[[record["title"],0,""]]],*blocks]
    if rows:
        lines.append(["Page",[[reference_title(record["style"]),0,""]]])
        lines.extend(["Reference",reference_runs(row["reference"])] for row in rows)
    return lines


def rich_run(text,flags,markdown=False):
    if markdown:
        if not text.strip():
            return text
        pre,body,post = re.match(r"^(\s*)(.*?)(\s*)$",text,re.S).groups()
        body = re.sub(r"([\\*_\x60])",r"\\\1",escape(body,quote=False))
        if flags&BOLD:
            body = "**"+body+"**"
        if flags&ITALIC:
            body = "*"+body+"*"
        if flags&UNDERLINE:
            body = "<u>"+body+"</u>"
        return pre+body+post
    body = escape(text,quote=False)
    for bit,tag in ((BOLD,"b"),(ITALIC,"i"),(UNDERLINE,"u")):
        if flags&bit:
            body = f"<{tag}>{body}</{tag}>"
    return body


def prefixed(lines):
    n = 0
    for kind,runs in lines:
        n = n+1 if kind=="Number" else 0
        yield kind, runs, f"{n}. " if n else "- " if kind=="Bullet" else ""


def as_text(lines,md):
    result = []
    previous = ""
    for kind,runs,prefix in prefixed(lines):
        if md:
            prefix += {"Title":"# ","Heading 1":"## ","Heading 2":"### ","Page":"## "}.get(kind,"")
        body = "".join(rich_run(t,f,True) if md else t for t,f,_ in runs)
        if result:
            result.append("\n" if previous==kind and kind in ("Bullet","Number") else "\n\n")
        result.append(prefix+body)
        previous = kind
    return "".join(result).rstrip()+"\n"


def word_document(path,lines):
    from docx import Document
    from docx.shared import Inches, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    doc = Document()
    doc.core_properties.title = lines[0][1][0][0][:250]
    doc.core_properties.author = ""
    section = doc.sections[0]
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Inches(1)
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    style.paragraph_format.line_spacing = 2.0
    style.paragraph_format.space_after = Pt(0)
    for kind,runs,prefix in prefixed(lines):
        p = doc.add_paragraph(style=kind if kind.startswith("Heading") else "Normal")
        if kind=="Page":
            p.paragraph_format.page_break_before = True
        if kind in ("Title","Page"):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if kind=="Reference":
            p.paragraph_format.left_indent = Inches(.5)
            p.paragraph_format.first_line_indent = Inches(-.5)
        if prefix:
            p.add_run(prefix)
        for text,flags,_ in runs:
            r = p.add_run(text)
            r.bold = bool(flags&BOLD) or kind in ("Title","Page","Heading 1","Heading 2")
            r.italic = bool(flags&ITALIC)
            r.underline = bool(flags&UNDERLINE)
            r.font.color.rgb = RGBColor.from_string("151D2A")
    doc.save(str(path))


def pdf_document(path,lines):
    writer = G.QPdfWriter(str(path))
    writer.setResolution(96)
    writer.setPageSize(G.QPageSize(G.QPageSize.Letter))
    writer.setPageMargins(C.QMarginsF(25.4,25.4,25.4,25.4))
    writer.setTitle(lines[0][1][0][0])
    doc = G.QTextDocument()
    doc.setDefaultFont(G.QFont("Times New Roman",12))
    spans = []
    for kind,runs,prefix in prefixed(lines):
        css = "line-height:180%; margin-top:0; margin-bottom:5pt;white-space:pre-wrap;"
        if kind in ("Title","Page"):
            css += "text-align:center;font-weight:bold;font-size:15pt;"
        if kind=="Page":
            css += "page-break-before:always;"
        if kind=="Reference":
            css += "margin-left:36pt;text-indent:-36pt;"
        if kind.startswith("Heading"):
            css += "font-weight:bold;font-size:14pt;"
        content = prefix+"".join(rich_run(t,f) for t,f,_ in runs)
        spans.append(f'<p style="{css}">{content or "&nbsp;"}</p>')
    doc.setHtml("".join(spans))
    doc.setPageSize(C.QSizeF(writer.width(),writer.height()))
    doc.print_(writer)
    del writer
    with open(path,"rb") as f:
        if f.read(5)!=b"%PDF-":
            raise OSError("PDF creation failed.")


def export(record,path):
    """Replace the destination only after the writer succeeds."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in EXPORTS:
        raise ValueError("Choose DOCX, PDF, Markdown or plain text.")
    lines = export_model(record)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,suffix=ext) as f:
        tmp = Path(f.name)
    try:
        if ext==".docx":
            word_document(tmp,lines)
        elif ext==".pdf":
            pdf_document(tmp,lines)
        else:
            tmp.write_text(as_text(lines,ext==".md"),encoding="utf-8")
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)
