"""Opt-in sync while the desktop window is running. All UI work stays on Qt's thread."""
from __future__ import annotations

import random
import threading
import time

from .qt import QtCore as C, QtWidgets as W
from .lan import Endpoint,interfaces
from . import sync_state as state


class AutoSync(C.QObject):
    notice=C.Signal(object,str,object)
    check=C.Signal(object)

    def __init__(self,main):
        super().__init__(main)
        self.main=main
        self.endpoint=None
        self.worker=None
        self.frozen=False
        self.last_issue=""
        self.last_transfer=0
        self.timer=C.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.notice.connect(self.update,C.Qt.QueuedConnection)
        self.check.connect(self.authorize,C.Qt.QueuedConnection)

    def busy(self):
        return bool(self.frozen or (self.worker and self.worker.is_alive()) or
                    (self.endpoint and self.endpoint.gate.locked()))

    def pause(self):
        if self.busy():
            return False
        ep=self.endpoint
        if ep and not ep.gate.acquire(False):
            return False
        try:
            self.stop()
        finally:
            if ep:
                ep.gate.release()
        return True

    def stop(self):
        self.timer.stop()
        ep=self.endpoint
        self.endpoint=None
        if ep:
            ep.stop()
        if self.frozen:
            self.main.setEnabled(True)
            self.frozen=False

    def disable(self):
        self.stop()
        if (state.folder(self.main.store)/"connection.json").exists():
            state.configure(Endpoint(self.main.store),state.DEFAULT)

    def start(self):
        if self.endpoint or self.main.sample:
            return
        self.main.sync4.setToolTip("Local Sync  ·  Automatic sync is off")
        self.nearby={}
        self.last_issue=""
        self.last_transfer=0
        try:
            config=state.read_config(self.main.store)
            if not config["enabled"]:
                return
            if config["ip"] not in interfaces():
                raise ValueError("Choose an available address under Sync → Connection.")
            ep=Endpoint(self.main.store)
            if config["peer"] not in ep.known():
                raise ValueError("Choose a trusted device under Sync → Connection.")
            self.endpoint=ep
            ep.auto_peer=config["peer"]
            ep.notify=lambda kind,data:self.notice.emit(ep,kind,data)
            ep.check_ready=lambda freeze:self.request(ep,freeze)
            ep.unfreeze=lambda stats:ep.notify("release",stats)
            ep.start(config["ip"],config["discover"],config["port"])
            self.minutes=config["interval"]
            # Different offsets prevent two peers started together from staying in lockstep.
            self.timer.start(self.minutes*60000+random.randrange(3000))
            self.main.sync4.setToolTip(f"Automatic sync every {self.minutes} min  ·  {ep.location}")
        except Exception as exc:
            self.stop()
            self.issue("Automatic sync is off for now. "+str(exc)[:160])

    def safe(self):
        m=self.main
        if (not m.isEnabled() or W.QApplication.activeModalWidget() or W.QApplication.activePopupWidget()
                or W.QApplication.mouseButtons()!=C.Qt.NoButton
                or m.current in ("Notes","Writing","Flashcards","Focus","Settings")):
            return False
        pages=m.pages.built
        if "Focus" in pages and pages["Focus"].duration:
            return False
        return not any(getattr(p,"dirty",False) for p in pages.values())

    def request(self,ep,freeze):
        request=dict(endpoint=ep,freeze=freeze,ready=threading.Event(),lock=threading.Lock(),accepted=False)
        self.check.emit(request)
        request["ready"].wait(5)
        with request["lock"]:
            if not request["accepted"]:
                request["ready"].set()  # a late event must never disable the window
                raise ValueError("Automatic sync paused while you work. Try again from Dashboard.")

    @C.Slot(object)
    def authorize(self,req):
        with req["lock"]:
            if req["ready"].is_set():
                return
            if req["endpoint"] is self.endpoint and self.safe():
                if req["freeze"]:
                    self.frozen=True
                    self.main.setEnabled(False)
                req["accepted"]=True
            req["ready"].set()

    def tick(self):
        ep=self.endpoint
        if (not ep or self.busy() or not self.safe() or
                time.monotonic()-self.last_transfer<self.minutes*60-2):
            return
        key=ep.auto_peer
        addr=next(iter(self.nearby.values()),ep.known()[key]["address"])
        def work():
            try:
                if state.unresolved(ep.store,key):
                    ep.notify("error","Review conflicts in Sync and run a manual sync.")
                    return
                ep.sync(key,addr)
            except Exception as exc:
                ep.notify("error",str(exc))
        self.worker=threading.Thread(target=work,daemon=True)
        self.worker.start()

    def issue(self,text):
        self.main.sync4.setToolTip(text)
        if text!=self.last_issue:
            self.main.alerts.alert("issues",text,"Sync")
            self.last_issue=text

    @C.Slot(object,str,object)
    def update(self,ep,kind,data):
        if ep is not self.endpoint:
            return
        if kind=="found":
            name,key,location=data
            if key==ep.auto_peer:
                self.nearby[name]=location
        elif kind=="lost":
            self.nearby.pop(data,None)
        elif kind=="release":
            self.main.setEnabled(True)
            self.frozen=False
            if data and data["received"]:
                from .ui import guarded
                guarded(self.main,self.main.pages[self.main.current].refresh)
        elif kind=="sync":
            self.last_transfer=time.monotonic()
            if data["conflicts"]:
                self.issue("Sync paused. Review conflicts in Sync, then sync manually.")
            else:
                self.last_issue=""
                self.main.sync4.setToolTip("Last automatic sync  ·  "+ep.known()[ep.auto_peer]["last"])
                if data["sent"] or data["received"]:
                    self.main.alerts.alert("synced",f"Automatic sync  ·  {data['sent']} sent  ·  {data['received']} received","Sync")
        elif kind=="notice":
            self.issue(str(data)[:160])
        elif kind=="error" and not str(data).startswith("Automatic sync paused"):
            self.issue("Automatic sync needs attention. "+str(data)[:150])

