"""Manual and opt-in Local Sync using certificate-pinned TLS and paired client certificates."""
from __future__ import annotations

import base64
from datetime import datetime,timedelta,timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import struct
import tempfile
import threading
import time
from urllib.parse import parse_qs,urlsplit

from .exchange import Batch, Session, encode, PROTOCOL

SERVICE = "_studyos._tcp.local."
MAX_FRAME = 32*1024*1024
LAN = [ipaddress.ip_network(s) for s in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16","169.254.0.0/16","127.0.0.0/8")]


def local(ip):
    addr = ipaddress.IPv4Address(ip)
    if not any(addr in net for net in LAN):
        raise ValueError("Choose a private local IPv4 address.")
    return str(addr)


def address(text):
    ip,sep,port = text.strip().partition(":")
    if not sep or not port.isdecimal() or not 1<=int(port)<=65535:
        raise ValueError("Enter the address and port shown on the other device.")
    return local(ip),int(port)


def interfaces():
    import ifaddr
    choices = []
    try:
        adapters = ifaddr.get_adapters()
    except OSError:
        # Restricted hosts may only permit same-machine sync.
        adapters = []
    for a in adapters:
        for ip in a.ips:
            if isinstance(ip.ip,str):
                try:
                    s = local(ip.ip)
                    if not s.startswith("127.") and s not in choices:
                        choices.append(s)
                except ValueError:
                    pass
    return choices+["127.0.0.1"]


def fingerprint(der):
    return hashlib.sha256(der).hexdigest()


def code_pin(der):
    return base64.b32encode(hashlib.sha256(der).digest()).decode("ascii")[:20]


def unpack_invite(text,location):
    value = text.strip()
    if value.startswith("studyos://"):
        u = urlsplit(value)
        if u.netloc!="pair" or u.path not in ("","/"):
            raise ValueError("Unexpected invitation.")
        q = parse_qs(u.query)
        location = q.get("at",[""])[0]
        value = q.get("code",[""])[0]
    value = re.sub(r"[\s-]","",value.upper())
    if not re.fullmatch("[A-Z2-7]{36}",value):
        raise ValueError("Copy all nine groups from the active pairing code.")
    return address(location),value


def save_private(path,data):
    f = tempfile.NamedTemporaryFile(dir=path.parent,delete=False)
    try:
        with f:
            f.write(data)
        os.chmod(f.name,0o600)
        os.replace(f.name,path)
    finally:
        if os.path.exists(f.name):
            os.unlink(f.name)


def make_identity(folder):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"StudyOS-"+secrets.token_hex(12))])
    start = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(start-timedelta(days=1)).not_valid_after(start+timedelta(days=730))
        .add_extension(x509.BasicConstraints(ca=False,path_length=None),True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH,ExtendedKeyUsageOID.CLIENT_AUTH]),False)
        .sign(key,hashes.SHA256()))
    save_private(folder/"identity.pem",cert.public_bytes(serialization.Encoding.PEM)+
        key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))


def packet(stream,obj):
    buf = encode(obj).encode("utf8")
    if len(buf)>MAX_FRAME:
        raise ValueError("Record metadata exceeds 32 MiB. File bytes are separate.")
    stream.sendall(struct.pack("!I",len(buf))+buf)


def read_exact(stream,n):
    buf = bytearray()
    while len(buf)<n:
        b = stream.recv(min(n-len(buf),65536))
        if not b:
            raise ConnectionError("The other device disconnected. Reconnect and retry.")
        buf.extend(b)
    return buf


def send_batch(stream,records):
    packet(stream,records)
    for uid,info in records.files():
        view = memoryview(records.read_file(uid))
        for pos in range(0,len(view),262144):
            stream.sendall(view[pos:pos+262144])
        del view


def receive_batch(stream,session,folder):
    records = Batch(receive(stream),folder=Path(folder))
    session.check_offer(records)
    for uid,info in records.files():
        digest = hashlib.sha256()
        left = info["size"]
        # The local UUID filename comes from an already validated manifest.
        with (records.folder/uid).open("xb") as dest:
            while left:
                data = read_exact(stream,min(left,262144))
                digest.update(data)
                dest.write(data)
                left -= len(data)
        if info["sha256"]!=digest.hexdigest():
            raise ValueError("An attachment failed verification. No changes applied. Retry sync.")
    return records


def receive(stream,limit=MAX_FRAME):
    n = struct.unpack("!I",read_exact(stream,4))[0]
    if n==0 or n>limit:
        raise ValueError("Unexpected packet size.")
    msg = json.loads(read_exact(stream,n))
    if not isinstance(msg,dict):
        raise ValueError("Invalid message.")
    if "failure" in msg:
        raise ValueError("Other device stopped sync. "+str(msg["failure"])[:180])
    return msg


def cert_bytes(pem):
    return ssl.PEM_cert_to_DER_cert(pem)


class Endpoint:
    def __init__(self,store,notify=None):
        self.store = store
        self.folder = store.path.with_name("."+store.path.name+".local-sync")
        self.folder.mkdir(mode=0o700,exist_ok=True)
        if self.folder.is_symlink():
            raise ValueError("Choose an unlinked workspace for Local Sync.")
        if os.name=="posix":
            os.chmod(self.folder,0o700)
        self.path = self.folder/"identity.pem"
        self.trust = self.folder/"trusted.json"
        if not self.path.exists():
            if self.trust.exists():
                raise ValueError("Missing local identity. Recover the original profile or use a fresh workspace.")
            make_identity(self.folder)
        data = self.path.read_text("ascii")
        end = "-----END CERTIFICATE-----"
        self.pem = data.split(end)[0]+end+"\n"
        self.der = cert_bytes(self.pem)
        self.id = fingerprint(self.der)
        self.name = "StudyOS "+self.id[:8].upper()
        self.peers = json.loads(self.trust.read_text("utf8")) if self.trust.exists() else {}
        self.notify = notify or (lambda *args:None)
        self.auto_peer = None
        self.check_ready = None
        self.unfreeze = None
        self.gate = threading.Lock()
        self.guard = threading.RLock()
        self.quit = threading.Event()
        self.current = None
        self.thread = self.listener = self.discovery = None
        self.code = ""
        self.deadline = 0
        self.failures = 0

    def known(self):
        with self.guard:
            return {k:dict(v) for k,v in self.peers.items()}

    def remember(self,der,location,*,mobile=False):
        from cryptography import x509
        cert = x509.load_der_x509_certificate(der)
        # Android Keystore can omit the optional end-entity BasicConstraints.
        if mobile:
            from cryptography.hazmat.primitives.asymmetric import ec
            key = cert.public_key()
            if not isinstance(key,ec.EllipticCurvePublicKey) or not isinstance(key.curve,ec.SECP256R1):
                raise ValueError("Expected a P-256 mobile identity.")
            if cert.issuer != cert.subject:
                raise ValueError("Expected a self-issued phone certificate.")
            # Keystore uses ECDSA. Check the signature even on older cryptography builds.
            key.verify(cert.signature, cert.tbs_certificate_bytes,
                       ec.ECDSA(cert.signature_hash_algorithm))
        try:
            is_ca = cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
        except x509.ExtensionNotFound:
            if not mobile:
                raise
            is_ca = False
        if is_ca:
            raise ValueError("Expected a device certificate.")
        key = fingerprint(der)
        if key==self.id:
            raise ValueError("Choose a different StudyOS workspace.")
        with self.guard:
            wanted = dict(self.peers)
            wanted[key] = dict(pem=ssl.DER_cert_to_PEM_cert(der),address=location,
                               last=self.peers.get(key,{}).get("last",""),alias=self.peers.get(key,{}).get("alias",""))
            save_private(self.trust,encode(wanted).encode())
            self.peers = wanted
        return key

    def edit_peer(self,key,alias,location):
        ip,port=address(location)
        if not self.gate.acquire(False):
            raise ValueError("Wait for the current transfer to finish.")
        try:
            with self.guard:
                if key not in self.peers:
                    raise ValueError("Choose a trusted device first.")
                peers=self.known()
                peers[key].update(alias=alias.strip()[:48],address=f"{ip}:{port}")
                save_private(self.trust,encode(peers).encode())
                self.peers=peers
        finally:
            self.gate.release()

    def log(self,key,stats=None):
        from .sync_state import record
        try:
            record(self,key,stats)
        except OSError:
            self.notify("notice","Could not save sync history. Check disk space and permissions.")

    def ready(self,peer):
        if self.auto_peer:
            from .sync_state import unresolved
            if peer!=self.auto_peer:
                raise PermissionError("This device is not selected for automatic sync.")
            if unresolved(self.store,peer):
                raise ValueError("Review pending conflicts in Sync, then sync manually.")
            if self.check_ready:
                self.check_ready(False)

    def commit(self,session,batch):
        if not self.check_ready or not (session.take or session.conflict):
            return session.process(batch,True)
        self.check_ready(True)
        stats=None
        try:
            stats=session.process(batch,True)
            return stats
        finally:
            self.unfreeze(stats)

    def forget(self,key):
        if not self.gate.acquire(False):
            raise ValueError("Wait for the current transfer to finish.")
        try:
            with self.guard:
                peers = dict(self.peers)
                peers.pop(key,None)
                save_private(self.trust,encode(peers).encode())
                self.peers = peers
            with self.store.connection() as db:
                db.execute("DELETE FROM sync_base WHERE peer=?",(key,))
                db.execute("DELETE FROM sync_conflicts WHERE peer=?",(key,))
        finally:
            self.gate.release()

    def success(self,key,stats,location=""):
        if not stats["conflicts"]:
            with self.guard:
                self.peers[key]["last"] = datetime.now().astimezone().isoformat(timespec="seconds")
                if location:
                    self.peers[key]["address"] = location
                try:
                    save_private(self.trust,encode(self.peers).encode())
                except OSError:
                    self.notify("notice","Transfer complete. Could not save the device timestamp.")
        self.log(key,stats)
        self.notify("sync",stats)

    def start(self,ip,discover=True,port=0):
        if self.thread:
            raise ValueError("Already listening.")
        self.ip = local(ip)
        sock = socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        try:
            if port and os.name=="posix":
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.bind((self.ip,port))
            sock.listen(6)
        except Exception:
            sock.close()
            raise
        sock.settimeout(0.3)
        self.listener = sock
        self.port = sock.getsockname()[1]
        self.location = f"{self.ip}:{self.port}"
        self.thread = threading.Thread(target=self.serve,daemon=True)
        self.thread.start()
        if discover and self.ip!="127.0.0.1":
            self.discovery = threading.Thread(target=self.advertise,daemon=True)
            self.discovery.start()
        return self.location

    def advertise(self):
        zc = browser = info = None
        try:
            from zeroconf import Zeroconf,ServiceInfo,ServiceBrowser,IPVersion
            zc = Zeroconf(interfaces=[self.ip],ip_version=IPVersion.V4Only)
            label = "StudyOS-"+self.id[:12]
            info = ServiceInfo(SERVICE,label+"."+SERVICE,addresses=[socket.inet_aton(self.ip)],
                               port=self.port,properties={"device":self.id},server=label+".local.")
            zc.register_service(info)
            browser = ServiceBrowser(zc,SERVICE,listener=self)
            self.quit.wait()
        except Exception as e:
            if not self.quit.is_set():
                self.notify("notice","Discovery unavailable. Use the address and port. "+str(e))
        finally:
            if browser:
                browser.cancel()
            if zc:
                try:
                    if info:
                        zc.unregister_service(info)
                finally:
                    zc.close()

    def add_service(self,zc,kind,name):
        if self.quit.is_set():
            return
        info = zc.get_service_info(kind,name,timeout=1800)
        if not info:
            return
        key = info.properties.get(b"device",b"").decode("ascii","ignore")
        if key==self.id or not re.fullmatch("[0-9a-f]{64}",key):
            return
        for addr in info.parsed_addresses():
            try:
                location = f"{local(addr)}:{info.port}"
            except ValueError:
                continue
            self.notify("found",(name,key,location))
            break

    update_service = add_service

    def remove_service(self,zc,kind,name):
        self.notify("lost",name)

    def invite(self):
        if not self.listener or self.quit.is_set():
            raise ValueError("Start listening first.")
        with self.guard:
            self.code = code_pin(self.der)+base64.b32encode(secrets.token_bytes(10)).decode()
            self.failures = 0
            self.deadline = time.monotonic()+180
            return "-".join(self.code[i:i+4] for i in range(0,len(self.code),4))

    def cancel_code(self):
        with self.guard:
            self.code = ""
            self.deadline = 0

    def valid_code(self,value):
        with self.guard:
            if not self.code or time.monotonic()>=self.deadline or self.failures>=5:
                return False
            self.failures+=1
            if not isinstance(value,str) or not secrets.compare_digest(value,self.code):
                if self.failures>=5:
                    self.cancel_code()
                return False
            self.cancel_code()
            return True

    def tls(self,server,peer=None):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        if server:
            ctx.load_cert_chain(str(self.path))
            for pair in self.known().values():
                ctx.load_verify_locations(cadata=pair["pem"])
            ctx.verify_mode = ssl.CERT_OPTIONAL
        else:
            ctx.check_hostname = False
            if peer is None:
                # Bootstrap only. Compare the invitation pin before transmitting the one-use secret.
                ctx.verify_mode = ssl.CERT_NONE
            else:
                ctx.load_verify_locations(cadata=self.known()[peer]["pem"])
                ctx.verify_mode = ssl.CERT_REQUIRED
                ctx.load_cert_chain(str(self.path))
        return ctx

    def connect(self,where,peer=None,invite=None):
        if not self.gate.acquire(False):
            raise ValueError("A connection is already running. Try again in a moment.")
        try:
            if self.quit.is_set():
                raise ValueError("Sync has stopped.")
            self.ready(peer)
            with socket.create_connection(where,timeout=8) as raw:
                raw.settimeout(45)
                with self.tls(False,peer).wrap_socket(raw) as stream:
                    self.current = stream
                    der = stream.getpeercert(binary_form=True)
                    location = f"{where[0]}:{where[1]}"
                    if peer is None:
                        if not invite or not secrets.compare_digest(code_pin(der),invite[:20]):
                            raise ValueError("This device does not match the invitation. Nothing was sent.")
                        packet(stream,{"op":"pair","code":invite,"cert":self.pem,"port":self.port,"protocol":PROTOCOL})
                        if receive(stream,4096).get("ok") is not True:
                            raise ValueError("Pairing was declined. Request a fresh code.")
                        return self.remember(der,location)
                    if not secrets.compare_digest(fingerprint(der),peer):
                        raise ValueError("The certificate changed. Verify the device before pairing again.")
                    packet(stream,{"op":"sync","protocol":PROTOCOL,"port":self.port})
                    session = Session(self.store,peer)
                    packet(stream,session.meta)
                    remote = receive(stream)
                    offer = session.offer(remote)
                    session.protect()
                    with tempfile.TemporaryDirectory(prefix="studyos-sync-") as folder:
                        other = receive_batch(stream,session,folder)
                        session.process(other,False)
                        send_batch(stream,offer)
                        if receive(stream,4096).get("ok") is not True:
                            raise ValueError("The other device has not confirmed its transaction.")
                        stats = self.commit(session,other)
                    self.success(peer,stats,location)
                    return stats
        finally:
            self.current = None
            self.gate.release()

    def pair(self,text,location=""):
        dest,invite = unpack_invite(text,location)
        return self.connect(dest,invite=invite)

    def sync(self,peer,location):
        if peer not in self.known():
            raise ValueError("Pair with a trusted device first.")
        try:
            return self.connect(address(location),peer=peer)
        except Exception:
            self.log(peer)
            raise

    def mobile_status(self, message):
        # Fixed diagnostic labels only. Never print invitations or peer data.
        print("StudyOS Mobile · "+message, flush=True)
        self.notify("notice","Mobile · "+message)

    def trace(self, stage):
        stamp=datetime.now().strftime("%H:%M:%S")
        print(f"StudyOS {stamp} Mac:{self.port} client:{getattr(self,'source_port',0)} {stage}",flush=True)

    def handle(self,stream,ip):
        request = receive(stream,8192)
        port = request.get("port")
        op = request.get("op")
        mobile = type(port) is int and port == 0 and op in ("pair","verify","sync")
        offered = request.get("protocol")
        supported = ("StudyOS-LAN-8/1", "StudyOS-LAN-9/1")
        # Only the data-free phone operations share a wire format across these versions.
        compatible = mobile and op in ("pair","verify") and offered in supported and PROTOCOL in supported
        if mobile and op == "sync" and (offered != PROTOCOL or PROTOCOL != "StudyOS-LAN-9/1"):
            packet(stream, {"failure":"Mobile sync requires LAN 9 on both devices."})
            return
        if mobile or offered != PROTOCOL:
            label = offered if offered in supported else "unknown or missing"
            action = op if op in ("pair","verify","sync") else "unknown"
            self.mobile_status("P0 " + action + " received " + label + " / desktop " + PROTOCOL
                               + (" / mobile" if mobile else " / other"))
        if offered != PROTOCOL and not compatible:
            packet(stream, {"ok":False, "failure":"Incompatible protocol."})
            return
        der = stream.getpeercert(binary_form=True)
        if not mobile and (type(port)!=int or not 1<=port<=65535):
            raise ValueError("Missing return port.")
        location = "" if mobile else f"{ip}:{port}"
        if request.get("op")=="pair":
            if self.auto_peer or not self.valid_code(request.get("code")):
                if mobile:
                    self.mobile_status("P1 invitation unavailable, expired or incorrect.")
                packet(stream,{"ok":False})
                return
            try:
                peer = self.remember(cert_bytes(request["cert"]),location,mobile=mobile)
            except Exception as exc:
                if not mobile:
                    raise
                stage = "saving trust" if isinstance(exc,OSError) else "checking phone certificate"
                self.mobile_status("P1 failed "+stage+" ("+type(exc).__name__+"). Create a fresh invitation.")
                packet(stream,{"ok":False})
                return
            packet(stream,{"ok":True})
            self.notify("paired",peer)
            if mobile:
                self.mobile_status("P1 phone registered. Waiting for authenticated verification.")
            return
        if request.get("op")=="verify":
            if not der or fingerprint(der) not in self.known():
                self.mobile_status("P2 phone certificate missing." if not der else "P2 phone is no longer trusted.")
                packet(stream,{"ok":False})
                return
            if self.auto_peer and self.auto_peer!=fingerprint(der):
                raise PermissionError("Wrong scheduled peer.")
            packet(stream,{"ok":True})
            self.mobile_status("P2 mutual trust verified. No coursework transferred.")
            return
        if not der or request.get("op")!="sync" or fingerprint(der) not in self.known():
            raise PermissionError("Untrusted connection.")
        peer = fingerprint(der)
        self.trace("authenticated sync")
        self.ready(peer)
        session = Session(self.store,peer)
        remote = receive(stream)
        outgoing = session.offer(remote)
        self.trace(f"planned send={len(session.send)} receive={len(session.take)} conflicts={len(session.conflict)}")
        session.protect()
        packet(stream,session.meta)
        send_batch(stream,outgoing)
        with tempfile.TemporaryDirectory(prefix="studyos-sync-") as folder:
            incoming = receive_batch(stream,session,folder)
            stats = self.commit(session,incoming)
        packet(stream,{"ok":True})
        self.trace(f"confirmed sent={stats['sent']} received={stats['received']} conflicts={stats['conflicts']}")
        self.success(peer,stats,location)

    def serve(self):
        while not self.quit.is_set():
            try:
                raw,(ip,self.source_port) = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with raw:
                self.trace("accepted TCP")
                if self.quit.is_set() or not self.gate.acquire(False):
                    self.trace("busy or stopping")
                    continue
                try:
                    local(ip)
                    raw.settimeout(8)
                    with self.tls(True).wrap_socket(raw,server_side=True) as stream:
                        self.trace("TLS established")
                        self.current = stream
                        try:
                            stream.settimeout(45 if stream.getpeercert(binary_form=True) else 8)
                            self.handle(stream,ip)
                        except Exception as exc:
                            self.trace("request failed "+type(exc).__name__)
                            if stream.getpeercert(binary_form=True):
                                self.log(fingerprint(stream.getpeercert(binary_form=True)))
                                self.notify("error",str(exc))
                                packet(stream,{"failure":"The merge failed. Check the receiving workspace."})
                            else:
                                self.mobile_status("Request closed ("+type(exc).__name__+").")
                except ssl.SSLError as exc:
                    self.trace("TLS error "+str(exc.reason or type(exc).__name__))
                    self.mobile_status("TLS failed ("+str(exc.reason or type(exc).__name__)+").")
                except (ValueError,OSError) as exc:
                    self.trace("socket closed "+type(exc).__name__)
                finally:
                    self.current = None
                    self.gate.release()

    def stop(self):
        self.quit.set()
        self.cancel_code()
        if self.listener:
            self.listener.close()
        current = self.current
        if current:
            try:
                current.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        if self.thread:
            self.thread.join(timeout=1)
