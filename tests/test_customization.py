"""The preference and scheduler tests only use throwaway databases and loopback."""
import json
import os
import socket
import sqlite3
import tempfile
import threading
import time
import unittest
from datetime import date,timedelta
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from studyos.app import MainWindow,make_application
from studyos.automatic import AutoSync
from studyos import appearance,customize as prefs,sync_state as state
from studyos.lan import Endpoint
from studyos.qt import QtCore as C, QtWidgets as W, QtGui as G
from studyos.store import Store
from studyos.sync_ui import SyncWindow,open_sync
from studyos.ui import error_text


class Workspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=make_application()

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.a=Store(self.root/"a.sqlite3")
        self.b=Store(self.root/"b.sqlite3")
        self.w=MainWindow(self.a)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        if self.w.auto:
            self.w.auto.stop()
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()
        C.QCoreApplication.sendPostedEvents(None,C.QEvent.DeferredDelete)

    def wait(self,condition,seconds=8):
        until=time.monotonic()+seconds
        while not condition() and time.monotonic()<until:
            self.app.processEvents()
            time.sleep(.01)
        self.app.processEvents()
        self.assertTrue(condition(),"Timed out waiting for a local operation")


class Preferences(Workspace):
    def test_lazy_routes_and_failed_navigation(self):
        self.assertEqual(list(self.w.pages.built),["Dashboard"])
        with patch("studyos.ui.error") as error:
            self.w.pages.factories["Grades"]=lambda w:1/0
            self.w.navigate("Grades")
            error.assert_called_once()
        self.assertEqual(self.w.current,"Dashboard")
        self.assertTrue(self.w.nav["Dashboard"].isChecked())

    def test_theme_accent_scale_and_contrast(self):
        self.w.navigate("Settings")
        page=self.w.pages["Settings"]
        page.mode.setCurrentText("Dark")
        page.accent.setCurrentText("Rose")
        page.scale.setCurrentText("125%")
        page.high.setChecked(True)
        page.apply_look()
        self.assertEqual(appearance.THEME,("Dark","Rose",125,True))
        self.assertEqual(self.w.prefs,prefs.read_prefs(self.a))
        self.assertEqual(self.w.pages["Dashboard"].t.verticalHeader().defaultSectionSize(),49)
        self.assertLess(self.app.palette().color(G.QPalette.Window).lightness(),60)
        self.w.command("Toggle theme")
        self.assertEqual(page.mode.currentText(),"Light")
        self.assertEqual(prefs.read_prefs(self.b)["theme"],"Light")
        page.defaults()
        page.apply_look()
        self.assertEqual(appearance.THEME,appearance.DEFAULT)

    def test_invalid_settings_recovery(self):
        self.a.set_setting("preferences9","{")
        self.assertEqual(prefs.read_prefs(self.a),prefs.DEFAULTS)
        self.a.set_setting("preferences9",json.dumps(dict(theme="Dark",accent="bad",scale=350,
                          limit=-5,sections=[],keys={"Focus":"Q"})))
        self.assertEqual(prefs.read_prefs(self.a),dict(prefs.DEFAULTS,theme="Dark"))

    def test_dashboard_visibility_order_and_limit(self):
        prefs.seed_sample(self.a)
        page=self.w.pages["Settings"]
        for i in (0,3):
            page.sections.item(i).setCheckState(C.Qt.Unchecked)
        page.sections.setCurrentRow(2)
        page.move_section(-1)
        page.limit.setValue(2)
        page.save_home()
        home=self.w.pages["Dashboard"]
        self.assertEqual(home.order,(prefs.SECTIONS[2],prefs.SECTIONS[1]))
        self.assertTrue(home.panels[0].isHidden())
        self.assertEqual(home.t.rowCount(),2)
        for i in range(page.sections.count()):
            page.sections.item(i).setCheckState(C.Qt.Unchecked)
        self.assertRaises(ValueError,page.save_home)
        self.assertEqual(prefs.read_prefs(self.a)["limit"],2)

    def test_custom_keys_shortcut_help_and_collisions(self):
        page=self.w.pages["Settings"]
        for key in ("Ctrl+1","Ctrl+K","Ctrl+S","J","Ctrl+C"):
            page.keys["Focus"].setKeySequence(G.QKeySequence(key))
            self.assertRaises(ValueError,page.save_keys)
        page.keys["Focus"].setKeySequence(G.QKeySequence("Ctrl+9"))
        page.keys["Planner"].clear()
        page.save_keys()
        self.assertFalse(self.w.commands["Planner"].isEnabled())
        self.assertEqual(prefs.read_prefs(self.a)["keys"]["Focus"],"Ctrl+9")
        self.w.commands["Focus"].activated.emit()
        self.assertEqual(self.w.current,"Focus")
        self.w.command("Show shortcuts")
        self.assertEqual(page.tabs.currentIndex(),2)

    def test_reminders_exclude_finished_or_distant(self):
        for offset,status in [(-1,"In progress"),(0,"Completed"),(1,"Not started"),(3,"Not started")]:
            self.a.create("assignments",dict(title=str(offset),due_date=(date.today()+timedelta(days=offset)).isoformat(),status=status))
        self.assertEqual(len(prefs.reminders(self.a,self.w.prefs)),2)
        self.assertEqual([r["title"] for r in prefs.reminders(self.a,dict(self.w.prefs,overdue=False))],["1"])
        alerts=self.w.alerts
        alerts.tick()
        self.assertTrue(alerts.isVisible())
        alerts.hide()
        alerts.last_check=None
        alerts.tick()
        self.assertFalse(alerts.isVisible())

    def test_quiet_hours_and_alert_switches(self):
        for start,end,hours in [(22,8,[0,7,22,23]),(8,22,[8,10,21])]:
            p=dict(self.w.prefs,quiet=True,start=start,end=end)
            for h in hours:
                self.assertTrue(prefs.quiet(p,h))
            self.assertFalse(prefs.quiet(p,end))
        page=self.w.pages["Settings"]
        page.flags["focus"].setChecked(False)
        page.save_alerts()
        self.assertFalse(self.w.alerts.alert("focus","Done","Focus"))
        page.flags["quiet"].setChecked(True)
        page.end.setValue(page.start.value())
        self.assertRaises(ValueError,page.save_alerts)

    def test_tour_can_be_skipped_and_reopened(self):
        for _ in range(2):
            C.QTimer.singleShot(5,lambda:W.QApplication.activeModalWidget().reject())
            self.w.tour()
            self.assertEqual(self.a.get_setting("welcome9"),"done")

    def test_sample_is_separate_and_cannot_sync(self):
        self.a.create("notes",dict(title="Original"))
        with patch.object(C.QProcess,"startDetached",return_value=(True,17)) as launch:
            self.w.open_sample()
            self.assertEqual(launch.call_args.args[1][-1],"--sample")
        prefs.seed_sample(self.b)
        self.assertRaises(ValueError,prefs.seed_sample,self.b)
        sample=MainWindow(self.b,True)
        self.addCleanup(sample.close)
        self.assertEqual(len(sample.store.list("courses")),3)
        self.assertFalse(sample.sync4.isEnabled())
        self.assertRaises(ValueError,open_sync,sample)
        self.assertFalse(self.a.list("courses"))
        self.assertFalse(state.folder(self.b).exists())

    def test_errors_are_actionable(self):
        for exc,word in [(PermissionError(),"permissions"),(FileNotFoundError(),"location"),
                         (sqlite3.OperationalError("database is locked"),"retry"),(OSError(28,"space"),"full")]:
            self.assertIn(word,error_text(exc))


class LocalSync(Workspace):
    def peers(self):
        first=Endpoint(self.a)
        self.other=Endpoint(self.b)
        self.addCleanup(self.other.stop)
        self.other.start("127.0.0.1",False)
        first.start("127.0.0.1",False)
        first.pair(self.other.invite(),self.other.location)
        first.stop()
        self.wait(lambda:not self.other.gate.locked())
        self.options=dict(state.DEFAULT,ip="127.0.0.1",discover=False,peer=self.other.id,interval=1,enabled=True)
        return first

    def auto(self):
        first=self.peers()
        state.configure(first,self.options)
        self.w.auto=auto=AutoSync(self.w)
        auto.start()
        self.assertIsNotNone(auto.endpoint,self.w.sync4.toolTip())
        return auto

    def run_now(self,auto):
        auto.last_transfer=0
        auto.tick()
        self.wait(lambda:not auto.busy() and not self.other.gate.locked())
        self.assertFalse(auto.frozen)
        self.assertTrue(self.w.isEnabled())

    def test_default_starts_without_identity_or_timer(self):
        auto=self.w.auto=AutoSync(self.w)
        auto.start()
        self.assertFalse(auto.timer.isActive())
        self.assertIsNone(auto.endpoint)
        self.assertFalse(state.folder(self.a).exists())

    def test_validation_requires_trusted_private_endpoint(self):
        first=Endpoint(self.a)
        for opts in (dict(ip="8.8.8.8"),dict(interval=0),dict(port=83),dict(port=65536),
                     dict(ip="127.0.0.1",enabled=True,peer="0"*64)):
            self.assertRaises(ValueError,state.configure,first,dict(state.DEFAULT,**opts))
        self.assertFalse(state.read_config(self.a)["enabled"])

    def test_offline_nickname_schedule_and_forget(self):
        self.peers()
        dlg=SyncWindow(self.w)
        self.assertIsNone(dlg.endpoint)
        dlg.alias.setText("Laptop")
        dlg.edit_peer()
        dlg.net.setCurrentIndex(dlg.net.findData("127.0.0.1"))
        dlg.auto_check.setChecked(True)
        dlg.auto_device.setCurrentIndex(1)
        dlg.interval.setValue(15)
        dlg.save_connection()
        self.assertEqual(Endpoint(self.a).known()[self.other.id]["alias"],"Laptop")
        self.assertEqual(state.read_config(self.a)["interval"],15)
        with patch("studyos.sync_ui.confirm",return_value=True):
            dlg.forget()
        self.assertFalse(Endpoint(self.a).known())
        self.assertFalse(state.read_config(self.a)["enabled"])
        self.assertIsNone(dlg.endpoint)

    def test_pending_history_and_no_double_count(self):
        auto=self.auto()
        peer=self.other.id
        self.assertEqual(state.pending(self.a,peer),0)
        k=self.a.create("notes",dict(title="My private note"))
        self.b.create("courses",dict(name="From device B"))
        self.assertEqual(state.pending(self.a,peer),1)
        self.run_now(auto)
        self.assertEqual(self.w.pages["Dashboard"].metrics["Courses"].text(),"1")
        self.assertEqual(state.pending(self.a,peer),0)
        self.assertTrue(auto.endpoint.known()[peer]["last"])
        self.run_now(auto)
        self.assertEqual(len(self.b.list("notes")),1)
        rows=state.history(self.a)
        self.assertEqual(len(rows),2)
        self.assertEqual([rows[0][k] for k in ("sent","received","mode")],[0,0,"Automatic"])
        self.assertEqual(state.history(self.b)[0]["mode"],"Manual")
        self.assertNotIn("private note",json.dumps(rows))
        self.a.delete("notes",k)
        self.assertEqual(state.pending(self.a,peer),1)
        self.run_now(auto)
        self.assertFalse(self.b.list("notes"))

    def test_incoming_auto_refresh_and_pause(self):
        auto=self.auto()
        self.b.create("courses",dict(name="Added remotely"))
        result=[]
        def worker():
            result.append(self.other.sync(auto.endpoint.id,auto.endpoint.location))
        thread=threading.Thread(target=worker)
        thread.start()
        self.wait(lambda:not thread.is_alive() and not auto.busy())
        self.assertEqual(result[0]["sent"],1)
        self.assertEqual(self.w.pages["Dashboard"].metrics["Courses"].text(),"1")
        self.assertTrue(auto.pause())
        self.assertIsNone(auto.endpoint)
        auto.start()
        self.assertTrue(auto.timer.isActive())
        auto.disable()
        auto.start()
        self.assertIsNone(auto.endpoint)

    def test_auto_waits_for_editor_focus_and_dialog(self):
        auto=self.auto()
        for name in ("Notes","Writing","Flashcards","Settings"):
            self.w.navigate(name)
            self.assertFalse(auto.safe())
            auto.tick()
            self.assertIsNone(auto.worker)
        self.w.navigate("Dashboard")
        self.w.pages["Notes"].dirty=True
        self.assertFalse(auto.safe())
        self.w.pages["Notes"].dirty=False
        self.w.pages["Focus"].duration=100
        self.assertFalse(auto.safe())
        self.w.pages["Focus"].duration=0
        dlg=W.QDialog(self.w)
        dlg.setModal(True)
        dlg.show()
        self.assertFalse(auto.safe())
        dlg.reject()
        self.assertTrue(auto.safe())

    def test_conflicts_preserve_both_versions(self):
        auto=self.auto()
        key=self.a.create("notes",dict(title="Plain"))
        self.run_now(auto)
        last=auto.endpoint.known()[self.other.id]["last"]
        self.a.update("notes",key,dict(title="One"))
        self.b.update("notes",self.b.list("notes")[0]["id"],dict(title="Two"))
        self.run_now(auto)
        self.assertTrue(state.unresolved(self.a,self.other.id))
        self.assertEqual(state.history(self.a)[0]["result"],"Conflict")
        self.assertEqual(auto.endpoint.known()[self.other.id]["last"],last)
        self.run_now(auto)
        self.assertEqual(len(state.history(self.a)),2)
        self.assertEqual(self.a.list("notes")[0]["title"],"One")
        self.assertEqual(self.b.list("notes")[0]["title"],"Two")

    def test_offline_peer_is_logged_and_preserves_records(self):
        auto=self.auto()
        self.other.stop()
        self.a.create("notes",dict(title="Local only"))
        self.run_now(auto)
        self.assertEqual(state.history(self.a)[0]["result"],"Failed")
        self.assertEqual(state.pending(self.a,self.other.id),1)
        self.assertFalse(auto.endpoint.known()[self.other.id]["last"])

    def test_automatic_peer_allowlist(self):
        ep=self.peers()
        third=Endpoint(Store(self.root/"third.sqlite3"))
        self.addCleanup(third.stop)
        third.start("127.0.0.1",False)
        ep.remember(third.der,third.location)
        third.remember(ep.der,"127.0.0.1:45678")
        state.configure(ep,self.options)
        auto=self.w.auto=AutoSync(self.w)
        auto.start()
        self.a.create("notes",dict(title="Keep private"))
        with self.assertRaises((ValueError,OSError)):
            third.sync(ep.id,auto.endpoint.location)
        self.assertFalse(third.store.list("notes"))
        self.wait(lambda:not auto.busy())

    def test_invalid_config_fails_closed(self):
        ep=Endpoint(self.a)
        (ep.folder/"connection.json").write_text("broken")
        auto=self.w.auto=AutoSync(self.w)
        auto.start()
        self.assertIsNone(auto.endpoint)
        dlg=SyncWindow(self.w)
        self.assertFalse(dlg.auto_check.isChecked())
        dlg.save_connection()
        self.assertFalse(state.read_config(self.a)["enabled"])

    def test_port_in_use_and_idempotent_start(self):
        ep=self.peers()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            sock.listen()
            port=sock.getsockname()[1]
            state.configure(ep,dict(self.options,port=port))
            auto=self.w.auto=AutoSync(self.w)
            auto.start()
            self.assertIsNone(auto.endpoint)
        auto.start()
        auto.start()
        self.assertEqual(auto.endpoint.port,port)
        self.assertTrue(auto.timer.isActive())


    def test_two_scheduled_desktops_loopback(self):
        first=self.peers()
        self.other.stop()
        state.configure(first,self.options)
        state.configure(self.other,dict(self.options,peer=first.id))
        second=MainWindow(self.b)
        second.show()
        self.addCleanup(second.close)
        left=self.w.auto=AutoSync(self.w)
        right=second.auto=AutoSync(second)
        self.addCleanup(right.stop)
        left.start()
        right.start()
        # On loopback there is no discovery. Use the new listener addresses.
        left.endpoint.edit_peer(right.endpoint.id,"Partner B",right.endpoint.location)
        right.endpoint.edit_peer(left.endpoint.id,"Partner A",left.endpoint.location)
        self.a.create("notes",dict(title="Study notes"))
        self.b.create("courses",dict(name="Networking"))
        self.a.set_setting("preferences9",json.dumps(dict(theme="Dark")))
        left.timer.setSingleShot(True)
        left.timer.start(40)
        self.wait(lambda:bool(left.worker) and not left.busy() and not right.busy())
        self.assertEqual(len(self.b.list("notes")),1)
        self.assertEqual(len(self.a.list("courses")),1)
        self.assertEqual(prefs.read_prefs(self.b)["theme"],"Light")
        for store in (self.a,self.b):
            self.assertEqual(state.history(store)[0]["mode"],"Automatic")
            self.assertEqual(state.history(store)[0]["result"],"Complete")
            self.assertTrue(list(self.root.glob("before-sync-*.sqlite3")))
        self.b.create("notes",dict(title="Follow up"))
        self.run_now(right)
        self.wait(lambda:not left.busy())
        self.assertEqual(len(self.a.list("notes")),2)

    def test_history_is_bounded_and_local(self):
        ep=self.peers()
        for i in range(103):
            ep.log(self.other.id,dict(sent=i,received=0,conflicts=0))
        rows=state.history(self.a)
        self.assertEqual([len(rows),rows[0]["sent"],rows[-1]["sent"]],[100,102,3])
        self.assertFalse(state.history(self.b))
        self.assertNotIn("CERTIFICATE",json.dumps(rows))

    def test_closed_or_late_check_cannot_freeze_window(self):
        auto=self.auto()
        req=dict(endpoint=auto.endpoint,freeze=True,ready=threading.Event(),lock=threading.Lock(),accepted=False)
        req["ready"].set()
        auto.authorize(req)
        self.assertTrue(self.w.isEnabled())
        self.assertFalse(req["accepted"])
        auto.stop()
        req["ready"].clear()
        auto.authorize(req)
        self.assertTrue(self.w.isEnabled())
        self.assertFalse(req["accepted"])

