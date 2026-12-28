"""Deck editor and reveal-before-rating review flow."""
from __future__ import annotations
from datetime import date

from . import exam as E
from .qt import QtWidgets as W, QtCore as C
from .board import action, row, text_label, Sheet, set_key
from .ui import (Page, line, plain, fill_combo, course_label, table, populate,
                 selected_id, confirm, guarded, card)


def picker():
    w = W.QComboBox()
    w.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    w.setMinimumContentsLength(12)
    return w


def deck_text(r):
    return f"{r['name']}  ·  {r['course'] or 'No course'}  ({r['total']})"


def deck_picker(w, store, selected, course_id=None):
    decks = [d for d in E.decks(store) if course_id is None or d["course_id"] == course_id]
    fill_combo(w, decks, "All decks", deck_text, selected)
    w.blockSignals(True)
    w.addItem("Unfiled cards", E.UNFILED)
    set_key(w,selected)
    w.blockSignals(False)
    return decks


def confidence_box(optional=False):
    w = W.QComboBox()
    if optional:
        w.addItem("Not rated",0)
    for n,title in enumerate(("Guessing","Unsure","Somewhat sure","Confident","Certain"),1):
        w.addItem(f"{n}  ·  {title}",n)
    if not optional:
        set_key(w,3)
    return w


class CardForm(Sheet):
    def __init__(self, owner, record=None):
        super().__init__(owner,"Edit flashcard" if record else "New flashcard",610,500)
        self.store = owner.store
        r = record or {}
        self.key = r.get("id")
        self.deck,self.course = picker(),picker()
        decks = E.decks(self.store)
        self.courses = {d["id"]:d["course_id"] for d in decks}
        fill_combo(self.deck,decks,"Unfiled cards",deck_text,r.get("deck_id",owner.deck.currentData()))
        fill_combo(self.course,self.store.list("courses"),"No course",course_label,
                   r.get("course_id",owner.course.currentData()))
        self.deck.currentIndexChanged.connect(self.match_course)
        self.match_course()
        self.topic = line("Optional topic, such as Routing",r.get("topic"))
        self.front = plain(r.get("front",""),"Write a question or term")
        self.back = plain(r.get("back",""),"Write the answer you want to recall")
        row(self.box,(self.deck,1),(self.course,1))
        self.box.addWidget(self.topic)
        for title,w in (("Question",self.front),("Answer",self.back)):
            self.box.addWidget(text_label(title,"heavy3"))
            w.setMinimumHeight(90)
            self.box.addWidget(w,1)
        self.buttons(self.save,"Save card")
        self.front.setFocus()

    def match_course(self,*_):
        selected = self.deck.currentData()
        self.course.setEnabled(selected is None)
        if selected is not None:
            set_key(self.course,self.courses[selected])

    def save(self):
        self.key = E.save_card(self.store,self.front.toPlainText(),self.back.toPlainText(),
                               self.topic.text(),self.deck.currentData(),self.course.currentData(),self.key)


class Flashcards(Page):
    def __init__(self,main):
        super().__init__(main)
        self.course,self.deck = picker(),picker()
        row(self.layout,(self.course,2),(self.deck,3),action(self,"+ Deck",self.new_deck),
            action(self,"Edit deck",self.edit_deck))
        self.search = line("Find a question, answer or topic")
        row(self.layout,(self.search,1),action(self,"Import CSV",self.load_csv),
            action(self,"+ Card",self.new_card,True))
        self.summary = text_label("","heavy3",True)
        self.layout.addWidget(self.summary)
        self.cards = table(["Question","Deck","Topic","Next review","Confidence"])
        self.cards.horizontalHeader().setSectionResizeMode(1,W.QHeaderView.Interactive)
        self.cards.horizontalHeader().setSectionResizeMode(2,W.QHeaderView.Interactive)
        self.cards.setColumnWidth(1,120)
        self.cards.setColumnWidth(2,110)
        self.layout.addWidget(self.cards,2)
        row(self.layout,action(self,"Edit card",self.edit_card),action(self,"Delete",self.remove),
            None,action(self,"Exam Prep",self.practice),action(self,"Review due",self.review,True))
        box,layout = card()
        self.layout.addWidget(box,1)
        self.prompt = text_label("","sectionTitle",True)
        self.prompt.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
        self.answer = text_label("","caption3",True)
        self.answer.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
        layout.addWidget(self.prompt)
        layout.addWidget(self.answer,1)
        self.confidence = confidence_box()
        self.reveal_button = action(self,"Reveal",self.reveal,True)
        self.again = action(self,"Again",lambda:self.rate(False))
        self.good = action(self,"Remembered",lambda:self.rate(True))
        row(layout,self.reveal_button,None,text_label("Confidence"),self.confidence,self.again,self.good)
        self.active = None
        self.rows = []
        self.queue = []
        self.course.currentIndexChanged.connect(self.refresh)
        self.deck.currentIndexChanged.connect(self.reload)
        self.search.textChanged.connect(self.filter_rows)
        self.cards.itemSelectionChanged.connect(self.select)
        self.cards.cellDoubleClicked.connect(lambda *_:guarded(self,self.edit_card))

    def refresh(self,*_):
        fill_combo(self.course,self.store.list("courses"),"All courses",course_label,self.course.currentData())
        self.decks = deck_picker(self.deck,self.store,self.deck.currentData(),self.course.currentData())
        self.reload()

    def reload(self,*_):
        self.pool = E.cards(self.store,self.deck.currentData(),self.course.currentData())
        self.filter_rows()

    def filter_rows(self,*_):
        text = E.norm(self.search.text())
        self.queue = []
        self.rows = [r for r in self.pool if text in E.norm(" ".join([r["front"],r["back"],r["topic"]]))]
        due = sum(r["due"] <= date.today().isoformat() for r in self.rows)
        self.summary.setText(f"{len(self.rows)} cards   ·   {due} due   ·   {sum(r['weak'] for r in self.rows)} need practice"
                             if self.rows else "No matching cards." if text else "Create a deck, then add a card or import a CSV.")
        self.cards.blockSignals(True)
        populate(self.cards,self.rows,lambda r:[r["front"],r["deck"] or "Unfiled",r["topic"],
                r["due"],str(r["confidence"]) + "/5" if r["confidence"] else "—"])
        self.cards.blockSignals(False)
        self.show_card(None)

    def locate(self,key):
        self.search.clear()
        self.course.setCurrentIndex(0)
        self.deck.setCurrentIndex(0)
        self.refresh()
        for n,r in enumerate(self.rows):
            if r["id"] == key:
                self.cards.selectRow(n)
                self.cards.scrollToItem(self.cards.item(n,0))
                break

    def new_deck(self):
        self.deck_form({})

    def current_deck(self):
        return next((d for d in self.decks if d["id"]==self.deck.currentData()),None)

    def edit_deck(self):
        record = self.current_deck()
        if not record:
            raise ValueError("Choose a named deck to edit.")
        self.deck_form(record)

    def deck_form(self,record):
        d = Sheet(self,"Edit deck" if record else "New deck",510,280)
        name = line("Deck name",record.get("name"))
        course = picker()
        fill_combo(course,self.store.list("courses"),"No course",course_label,
                   record.get("course_id",self.course.currentData()))
        d.box.addWidget(name)
        d.box.addWidget(course)
        d.box.addWidget(text_label("Cards in a deck share its course.","muted",True))
        d.box.addStretch()
        def save():
            d.key = E.save_deck(self.store,name.text(),course.currentData(),record.get("id"))
        def remove():
            if confirm(d,"Remove this deck? The cards will move to Unfiled."):
                E.remove(self.store,"decks",record["id"])
                d.key = E.UNFILED
                d.accept()
        d.buttons(save,extra=[action(d,"Remove deck",remove)] if record else [])
        if d.exec():
            self.search.clear()
            self.course.setCurrentIndex(0)
            self.refresh()
            set_key(self.deck,d.key)

    def new_card(self):
        self.card_form(None)

    def edit_card(self):
        if not self.active:
            raise ValueError("Choose a card first.")
        self.card_form(self.active)

    def card_form(self,record):
        d = CardForm(self,record)
        if d.exec():
            self.search.clear()
            if self.course.currentData() != d.course.currentData():
                self.course.setCurrentIndex(0)
            self.refresh()
            set_key(self.deck,d.deck.currentData() or E.UNFILED)
            for n,r in enumerate(self.rows):
                if r["id"]==d.key:
                    self.cards.selectRow(n)
                    break

    def load_csv(self):
        path = W.QFileDialog.getOpenFileName(self,"Import front, back and optional topic","","CSV (*.csv);;All files (*)")[0]
        if not path:
            return
        data = E.read_csv(path)
        deck = self.current_deck()
        target = deck["name"] if deck else "Unfiled cards"
        preview = "\n".join(f"• {f[:48]} → {b[:48]}" for f,b,_ in data[:3])
        box = W.QMessageBox(self)
        box.setWindowTitle("Check CSV import")
        box.setTextFormat(C.Qt.PlainText)
        box.setText(f"Import {len(data)} rows into {target}?\n\n{preview}\n\nRepeated pairs will be skipped.")
        box.setStandardButtons(W.QMessageBox.Ok | W.QMessageBox.Cancel)
        if box.exec() == W.QMessageBox.Ok:
            n,skipped = E.import_cards(self.store,data,deck["id"] if deck else None,self.course.currentData())
            self.search.clear()
            self.main.changed(f"Imported {n} cards. Skipped {skipped} duplicates.")

    def show_card(self,r,empty="Select a card or start a due review."):
        self.active = r
        self.revealed = False
        self.answer.clear()
        self.prompt.setText(r["front"] if r else empty)
        self.reveal_button.setEnabled(bool(r))
        set_key(self.confidence,3)
        for w in (self.good,self.again,self.confidence):
            w.setEnabled(False)

    def select(self):
        self.queue = []
        key = selected_id(self.cards)
        self.show_card(next((r for r in self.rows if r["id"]==key),None))

    def review(self):
        self.queue = [r["uid"] for r in self.rows if r["due"] <= date.today().isoformat()]
        self.advance()

    def advance(self):
        if not self.queue:
            self.cards.clearSelection()
            self.show_card(None,"No more cards in this round. Choose Review due to retry missed cards.")
            return
        uid = self.queue.pop(0)
        for n,r in enumerate(self.rows):
            if r["uid"] == uid:
                self.cards.blockSignals(True)
                self.cards.selectRow(n)
                self.cards.scrollToItem(self.cards.item(n,0))
                self.cards.blockSignals(False)
                self.show_card(r)
                break

    def reveal(self):
        if self.active:
            self.answer.setText(self.active["back"])
            self.revealed = True
            for w in (self.good,self.again,self.confidence):
                w.setEnabled(True)

    def rate(self,remembered):
        if not self.active or not self.revealed:
            return
        E.review(self.store,self.active["uid"],remembered,self.confidence.currentData())
        queue = self.queue
        self.reload()
        self.queue = queue
        self.advance()

    def remove(self):
        if self.active and confirm(self,"Delete the selected card? Previous results will stay in History."):
            E.remove(self.store,"flashcards",self.active["id"])
            self.refresh()

    def practice(self):
        self.main.navigate("Exam Prep")
        if self.main.current == "Exam Prep":
            prep = self.main.pages["Exam Prep"]
            set_key(prep.course,self.course.currentData())
            set_key(prep.deck,self.deck.currentData())
            prep.tabs.setCurrentIndex(0)

