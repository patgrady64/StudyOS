"""Local-only connection settings and activity. No preferences go on the wire."""
from __future__ import annotations

from datetime import datetime
import json
import re
import threading

from .exchange import BUILTINS,digest,snapshot
from .lan import local,save_private

DEFAULT=dict(ip="",port=0,discover=True,interval=5,peer="",enabled=False)
LOCK=threading.RLock()


def folder(store):
    return store.path.with_name("."+store.path.name+".local-sync")


def validate(options):
    if not isinstance(options,dict) or any(type(options.get(k))!=type(v) for k,v in DEFAULT.items()):
        raise ValueError("Review the connection settings and save again.")
    opts={k:options[k] for k in DEFAULT}
    if opts["ip"]:
        local(opts["ip"])
    if opts["port"] and not 1024<=opts["port"]<=65535:
        raise ValueError("Use 0 for a free port or select a port from 1024 to 65535.")
    if not 1<=opts["interval"]<=1440:
        raise ValueError("Set the interval between 1 and 1,440 minutes.")
    if opts["peer"] and not re.fullmatch("[a-f0-9]{64}",opts["peer"]):
        raise ValueError("Choose a paired device.")
    if opts["enabled"] and not (opts["ip"] and opts["peer"]):
        raise ValueError("Choose a network address and one paired device first.")
    return opts


def read_config(store):
    path=folder(store)/"connection.json"
    if not path.exists():
        return DEFAULT.copy()
    if path.parent.is_symlink():
        raise ValueError("Choose an unlinked workspace for Local Sync.")
    return validate(json.loads(path.read_text("utf8")))


def configure(endpoint,options):
    opts=validate(options)
    if opts["enabled"] and opts["peer"] not in endpoint.known():
        raise ValueError("Choose a trusted device for automatic sync.")
    save_private(endpoint.folder/"connection.json",json.dumps(opts).encode())
    return opts


def history(store):
    path=folder(store)/"history.json"
    with LOCK:
        if not path.exists() or path.parent.is_symlink():
            return []
        try:
            values=json.loads(path.read_text("utf8"))
            if isinstance(values,list):
                return [r for r in values[:100] if isinstance(r,dict) and
                        all(type(r.get(k))==str for k in ("time","peer","device","mode","result")) and
                        all(type(r.get(k))==int for k in ("sent","received","conflicts"))]
        except (OSError,ValueError,RecursionError):
            pass
        return []


def record(endpoint,key,stats=None):
    peer=endpoint.known().get(key)
    if peer is None:
        return
    result="Failed" if stats is None else ("Conflict" if stats["conflicts"] else "Complete")
    counts=stats or dict(sent=0,received=0,conflicts=0)
    entry=dict(time=datetime.now().astimezone().isoformat(timespec="seconds"),peer=key[:8].upper(),
               device=peer.get("alias",""),mode="Automatic" if endpoint.auto_peer else "Manual",
               result=result,sent=counts["sent"],received=counts["received"],conflicts=counts["conflicts"])
    with LOCK:
        values=[entry]+history(endpoint.store)[:99]
        save_private(endpoint.folder/"history.json",json.dumps(values).encode())


def pending(store,key):
    """Count local rows changed since the common baseline, including tombstones."""
    with store.connection() as db:
        db.execute("BEGIN")
        records,_=snapshot(db)
        base=dict(db.execute("SELECT uid,digest FROM sync_base WHERE peer=?",(key,)))
    return sum(1 for uid,row in records.items() if (base or uid not in BUILTINS.values())
               and base.get(uid)!=digest(row))


def unresolved(store,key):
    with store.connection() as db:
        return bool(db.execute("SELECT 1 FROM sync_conflicts WHERE peer=? LIMIT 1",(key,)).fetchone())

