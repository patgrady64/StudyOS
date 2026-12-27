"""Local Sync controls. Only the open, explicitly started dialog accepts connections."""
from __future__ import annotations
import json
import threading
import time
from .qt import QtCore as C, QtGui as G, QtWidgets as W
from . import academic as A, writing
from .board import Sheet, action, text_label, row, set_key
from .ui import line, guarded, confirm, message
from .lan import Endpoint,interfaces


def qr_pixmap(text):
    import qrcode
    code = qrcode.QRCode(border=4)
    code.add_data(text)
    code.make(fit=True)
    matrix = code.get_matrix()
    size = max(2,260//len(matrix))
    pix = G.QPixmap(size*len(matrix),size*len(matrix))
    pix.fill(G.QColor("white"))
    painter = G.QPainter(pix)
    for y,r in enumerate(matrix):
        for x,dark in enumerate(r):
            if dark:
                painter.fillRect(x*size,y*size,size,size,G.QColor("#101820"))
    painter.end()
    return pix


def open_sync(main):
    if not main.save_all():
        raise ValueError("Finish saving your edits before starting Local Sync.")
    if main.pages["Focus"].duration:
        raise ValueError("Finish or reset the Focus timer before starting Local Sync.")
    dialog = SyncWindow(main)
    dialog.exec()
    main.reset_views()
    main.navigate(main.current)


class SyncWindow(Sheet):
    notice = C.Signal(str,object)
    def __init__(self,main):
        super().__init__(main,"Local Sync · Settings",735,705)
        self.store = main.store
        self.endpoint = None
        self.outbound = False
        self.nearby = {}
        self.notice.connect(self.update_status,C.Qt.QueuedConnection)
        self.box.addWidget(text_label("Local Sync","section4"))
        self.box.addWidget(text_label("Open Sync on both desktops. Start listening on your own Wi-Fi network. Closing this window stops listening.","caption3",True))
        self.net = W.QComboBox()
        for ip in interfaces():
            self.net.addItem(ip+(" · This computer only" if ip.startswith("127.") else ""),ip)
        self.start_button = action(self,"Start listening",self.start,True)
        row(self.box,text_label("This device"),(self.net,1),self.start_button)
        self.here = text_label("Offline  ·  No incoming connections","heavy3",True)
        self.here.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
        self.box.addWidget(self.here)
        self.tabs = W.QTabWidget()
        self.box.addWidget(self.tabs,1)
        self.transfer = W.QWidget()
        self.tabs.addTab(self.transfer,"Devices")
        v = W.QVBoxLayout(self.transfer)
        self.found = W.QComboBox()
        self.found.addItem("Discovered devices or manual address")
        self.found.currentIndexChanged.connect(self.pick_found)
        v.addWidget(self.found)
        self.peer = W.QComboBox()
        self.peer.currentIndexChanged.connect(self.pick_peer)
        row(v,text_label("Trusted device"),(self.peer,1),action(self,"Forget",self.forget))
        self.dest = line("Other device address and port, e.g. 192.168.1.8:53142")
        v.addWidget(self.dest)
        self.last = text_label("","caption3",True)
        self.last.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
        v.addWidget(self.last)
        v.addWidget(text_label("Sync shares coursework, drafts, revisions and files, including syllabi, PDFs and assignment attachments. Both desktops back up before changes. Retry a failed transfer with Sync now.","caption3",True))
        v.addStretch()
        self.go = action(self,"Sync now",self.sync,True)
        row(v,action(self,"Pair a device",lambda:self.tabs.setCurrentIndex(1)),None,self.go)
        pair = W.QWidget()
        self.tabs.addTab(pair,"Pair")
        v = W.QVBoxLayout(pair)
        v.addWidget(text_label("On the first device, create a private one-use invitation. Anyone with this invitation can pair until it expires. Share it only with your own device.","caption3",True))
        self.new_code = action(self,"Create invitation",self.invite)
        row(v,self.new_code,action(self,"Cancel invitation",self.cancel),None)
        self.code = line("Your invitation appears here")
        self.code.setReadOnly(True)
        self.code.setMaxLength(512)
        v.addWidget(self.code)
        self.countdown = text_label("")
        v.addWidget(self.countdown)
        v.addWidget(text_label("On the second device, select the first device under Devices or type its address below. Enter its code, paste the scanned invitation or load a QR image.","caption3",True))
        self.pair_addr = line("First device IP:port")
        self.pair_code = line("Pairing code or studyos:// invitation")
        self.connect_button = action(self,"Pair",self.pair,True)
        v.addWidget(self.pair_addr)
        v.addWidget(self.pair_code)
        row(v,action(self,"Load QR image",self.load_qr),None,self.connect_button)
        conflicts = W.QWidget()
        self.tabs.addTab(conflicts,"Review conflicts")
        v = W.QVBoxLayout(conflicts)
        self.conflicts = W.QComboBox()
        self.conflicts.currentIndexChanged.connect(self.show_conflict)
        v.addWidget(self.conflicts)
        v.addWidget(text_label("Choose on one device, then sync again. Both draft histories will remain available. Keep both drafts saves a separate paper immediately.","caption3",True))
        self.left,self.right = W.QPlainTextEdit(),W.QPlainTextEdit()
        for field in (self.left,self.right):
            field.setReadOnly(True)
        row(v,(self.left,1),(self.right,1))
        self.both = action(self,"Keep both drafts",self.keep_both,True)
        v.addWidget(self.both)
        row(v,action(self,"Keep this version",lambda:self.choose("mine")),None,
            action(self,"Clear choice",lambda:self.choose(None)),None,
            action(self,"Keep other version",lambda:self.choose("theirs")))
        self.status = text_label("Start listening to find nearby devices.","heavy3",True)
        self.outer.addWidget(self.status)
        row(self.outer,None,action(self,"Close",self.reject))
        self.clock = C.QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.clock.start(500)
        self.refresh_devices()

    def start(self):
        if self.endpoint:
            return
        endpoint = Endpoint(self.store,self.notice.emit)
        try:
            endpoint.start(self.net.currentData())
        except Exception:
            endpoint.stop()
            raise
        self.endpoint = endpoint
        self.net.setEnabled(False)
        self.start_button.setEnabled(False)
        self.here.setText(endpoint.name+"   ·   "+endpoint.location)
        self.status.setText("Listening. Select a trusted device or create an invitation.")
        self.refresh_devices()

    def ensure(self):
        if not self.endpoint:
            self.start()
        if self.outbound or self.endpoint.gate.locked():
            raise ValueError("A connection is in progress. Wait a moment and retry.")

    def invite(self):
        self.ensure()
        code = self.endpoint.invite()
        self.code.setText(code)
        self.tick()
        link = "studyos://pair?at="+self.endpoint.location+"&code="+code
        dlg = W.QDialog(self)
        dlg.setWindowTitle("Private invitation")
        v = W.QVBoxLayout(dlg)
        image = W.QLabel()
        image.setAlignment(C.Qt.AlignCenter)
        image.setPixmap(qr_pixmap(link))
        v.addWidget(image)
        v.addWidget(text_label(self.endpoint.location,"heavy3"))
        w = line("",code)
        w.setReadOnly(True)
        w.setMinimumWidth(400)
        v.addWidget(w)
        v.addWidget(text_label("Scan with your other device or enter the code there."))
        row(v,action(dlg,"Copy invitation",lambda:W.QApplication.clipboard().setText(link)),None,
            action(dlg,"Done",dlg.accept,True))
        check = C.QTimer(dlg)
        check.timeout.connect(lambda:dlg.accept() if not self.endpoint.code else None)
        check.start(400)
        dlg.exec()
        check.stop()
        dlg.deleteLater()

    def cancel(self):
        if self.endpoint:
            self.endpoint.cancel_code()
        self.tick()

    def tick(self):
        if self.endpoint and self.endpoint.code:
            n = int(self.endpoint.deadline-time.monotonic())
            if n>0:
                self.countdown.setText(f"Valid for {n//60}:{n%60:02d}    ·    One use")
                return
            self.endpoint.cancel_code()
        if self.code.text():
            self.code.clear()
            self.countdown.setText("Invitation used, expired or canceled.")

    def load_qr(self):
        path,_ = W.QFileDialog.getOpenFileName(self,"Choose invitation image","","QR image (*.png *.jpg *.jpeg)")
        if not path:
            return
        from PIL import Image
        import zxingcpp
        with Image.open(path) as img:
            if img.width*img.height>20000000:
                raise ValueError("Use a smaller QR image.")
            for qr in zxingcpp.read_barcodes(img.convert("L")):
                if qr.text.startswith("studyos://pair?"):
                    self.pair_code.setText(qr.text)
                    return
        raise ValueError("No StudyOS invitation found.")

    def run_job(self,kind,fn):
        self.outbound = True
        self.status.setText("Pairing…" if kind=="joined" else "Checking changes and backing up incoming work…")
        def work():
            try:
                data = fn()
                if kind=="joined":
                    self.notice.emit(kind,data)
            except Exception as exc:
                self.notice.emit("error",str(exc))
            finally:
                self.notice.emit("finished",None)
        threading.Thread(target=work,daemon=True).start()

    def pair(self):
        self.ensure()
        code = self.pair_code.text()
        addr = self.pair_addr.text().strip() or self.dest.text().strip()
        self.pair_code.clear()
        self.run_job("joined",lambda:self.endpoint.pair(code,addr))

    def sync(self):
        self.ensure()
        peer = self.peer.currentData()
        if not peer:
            raise ValueError("Select a trusted device or pair one first.")
        addr = self.dest.text().strip()
        if confirm(self,"Exchange all supported records with StudyOS "+peer[:8].upper()+"? This includes file contents and deletions. Both desktops create backups before changes."):
            self.run_job("sync",lambda:self.endpoint.sync(peer,addr))

    def refresh_devices(self,select=None):
        current = select or self.peer.currentData()
        found = self.found.currentData()
        self.found.blockSignals(True)
        self.found.clear()
        self.found.addItem("Nearby devices  /  Manual address")
        for name,(k,addr) in sorted(self.nearby.items()):
            self.found.addItem("StudyOS "+k[:8].upper()+"   ·   "+addr,name)
        set_key(self.found,found)
        self.found.blockSignals(False)
        self.peer.blockSignals(True)
        self.peer.clear()
        peers = self.endpoint.known() if self.endpoint else {}
        for k in peers:
            self.peer.addItem("StudyOS "+k[:8].upper(),k)
        set_key(self.peer,current)
        self.peer.blockSignals(False)
        self.go.setEnabled(bool(peers))
        self.pick_peer()

    def pick_found(self,*_):
        entry = self.nearby.get(self.found.currentData())
        if entry:
            k,addr = entry
            if self.peer.findData(k)>=0:
                set_key(self.peer,k)
            self.dest.setText(addr)
            self.pair_addr.setText(addr)

    def pick_peer(self,*_):
        key = self.peer.currentData()
        if self.endpoint and key:
            data = self.endpoint.known()[key]
            addr = next((a for k,a in self.nearby.values() if k==key),data["address"])
            self.dest.setText(addr)
            self.last.setText("Last sync  ·  "+(data["last"] or "Never")+"\nCertificate  ·  "+" ".join(key[i:i+8] for i in range(0,len(key),8)))
        else:
            self.last.setText("No paired device selected.")
        self.review()

    def forget(self):
        self.ensure()
        key = self.peer.currentData()
        if key and confirm(self,"Revoke this pairing? Saved coursework will stay here."):
            self.endpoint.forget(key)
            self.refresh_devices()
            self.status.setText("Device removed.")

    def review(self,selected=0):
        key = self.peer.currentData()
        self.items4 = A.query(self.store,"SELECT * FROM sync_conflicts WHERE peer=? ORDER BY uid",(key,)) if key else []
        self.conflicts.blockSignals(True)
        self.conflicts.clear()
        for r in self.items4:
            t,d = json.loads(r["local_data"])
            d = d or json.loads(r["remote_data"])[1] or {}
            suffix = {"mine":"This device","theirs":"Other device"}.get(r["choice"],"Choose")
            self.conflicts.addItem(f"{t}  ·  {d.get('title') or d.get('name') or r['uid'][:8]}  /  {suffix}")
        self.conflicts.setCurrentIndex(min(selected,len(self.items4)-1))
        self.conflicts.blockSignals(False)
        self.tabs.setTabText(2,f"Conflicts ({len(self.items4)})")
        self.show_conflict()

    def show_conflict(self,*_):
        i = self.conflicts.currentIndex()
        self.both.setVisible(i>=0 and all(json.loads(self.items4[i][k])[0]=="papers" and
            json.loads(self.items4[i][k])[1] is not None for k in ("local_data","remote_data")))
        self.both.setEnabled(i>=0 and not self.items4[i]["choice"])
        for w,field,title in [(self.left,"local_data","This device"),(self.right,"remote_data","Other device")]:
            if i<0:
                w.setPlainText("No pending conflicts for this device.")
            else:
                kind,d = json.loads(self.items4[i][field])
                if kind=="papers" and d:
                    w.setPlainText(title+"\n\n"+writing.preview(d))
                    continue
                w.setPlainText(title+"\n\n"+(json.dumps(d,indent=2,ensure_ascii=False) if d else "Deleted"))

    def keep_both(self):
        self.ensure()
        i = self.conflicts.currentIndex()
        if i<0:
            return
        conflict = self.items4[i]
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            writing.keep_both(db,conflict)
        self.review(i)
        self.status.setText("Created an independent paper from the other device. Sync again to share both drafts.")

    def choose(self,choice):
        self.ensure()
        i = self.conflicts.currentIndex()
        if i>=0:
            r = self.items4[i]
            A.execute(self.store,"UPDATE sync_conflicts SET choice=? WHERE peer=? AND uid=?",(choice,r["peer"],r["uid"]))
            self.review(i)
            self.status.setText("Choices apply on the next sync if neither version has changed.")

    def update_status(self,kind,data):
        if kind=="finished":
            self.outbound = False
        elif kind=="found":
            name,k,addr = data
            self.nearby[name]=(k,addr)
            self.refresh_devices()
        elif kind=="lost":
            self.nearby.pop(data,None)
            self.refresh_devices()
        elif kind in ("joined","paired"):
            self.tabs.setCurrentIndex(0)
            self.refresh_devices(data)
            self.status.setText("Paired. Confirm the other device name and choose Sync now.")
        elif kind=="sync":
            self.refresh_devices()
            if data["conflicts"]:
                self.tabs.setCurrentIndex(2)
                self.status.setText("Sync paused. Review both copies before trying again.")
            else:
                self.status.setText(f"Sync complete  ·  {data['sent']} sent  ·  {data['received']} received")
        else:
            self.status.setText(str(data)[:300])

    def done(self,result):
        if self.outbound or (self.endpoint and self.endpoint.gate.locked()):
            self.status.setText("Wait for the current connection to finish before closing.")
            return
        self.clock.stop()
        if self.endpoint:
            self.endpoint.stop()
        super().done(result)
