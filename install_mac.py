"""Install an extracted StudyOS 1.0.0 release in Patrick's existing checkout."""
from __future__ import annotations
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

SOURCE = Path(__file__).resolve().parent
LIVE = Path.home() / "Pat" / "Code" / "StudyOS"


def replace(target, data, mode):
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as temp:
        stage = Path(temp.name)
        temp.write(data)
    try:
        stage.chmod(mode)
        os.replace(stage,target)
    finally:
        stage.unlink(missing_ok=True)


def main():
    if LIVE.resolve()==SOURCE:
        raise ValueError("Run the installer from a fresh extraction, outside the app folder.")
    if not (LIVE/"studyos/store.py").is_file() or not (LIVE/"main.py").is_file():
        raise ValueError(f"Could not find the existing StudyOS project in {LIVE}. No files changed.")
    manifest = json.loads((SOURCE/"release.json").read_text(encoding="utf8"))
    payload = {}
    for name,digest in manifest.items():
        rel = Path(name)
        if rel.is_absolute() or ".." in rel.parts or not rel.parts:
            raise ValueError("Unexpected file path in release.")
        src,dest = SOURCE/rel,LIVE/rel
        if src.is_symlink() or dest.is_symlink() or LIVE.resolve() not in dest.resolve().parents:
            raise ValueError(f"Unexpected link at {name}.")
        data = src.read_bytes()
        if sha256(data).hexdigest()!=digest:
            raise ValueError(f"Release file is incomplete. Download the ZIP again. File {name}")
        if name==".gitignore" and dest.is_file():
            old = dest.read_text(encoding="utf8")
            missing = [v for v in data.decode().splitlines() if v and not v.startswith("#") and v not in old.splitlines()]
            if not missing:
                continue
            data = (old.rstrip()+"\n\n# Local StudyOS files\n"+"\n".join(missing)+"\n").encode()
        if dest.is_file() and dest.read_bytes()==data and (name!="run_mac.command" or os.access(dest,os.X_OK)):
            continue
        payload[rel] = data
    print("Checking v1.0.0 in a temporary workspace. Your coursework stays closed.",flush=True)
    env = dict(os.environ,STUDYOS_CHECK_ENV=str(LIVE),PYTHONDONTWRITEBYTECODE="1")
    subprocess.run(["bash",str(SOURCE/"run_mac.command"),"--check"],env=env,check=True)
    backup = LIVE.parent/"StudyOS-source-backups"/datetime.now().strftime("before-1.0.0-%Y%m%d-%H%M%S-%f")
    backup.mkdir(parents=True,mode=0o700)
    for rel in payload:
        if (LIVE/rel).exists():
            (backup/rel).parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(LIVE/rel,backup/rel)
    print("Replaced source files will be backed up in",backup,flush=True)
    written = []
    try:
        for rel,data in payload.items():
            replace(LIVE/rel,data,0o755 if rel.name=="run_mac.command" else 0o644)
            written.append(rel)
        for rel,data in payload.items():
            if (LIVE/rel).read_bytes()!=data:
                raise ValueError(f"Could not verify {rel}.")
    except BaseException:
        for rel in reversed(written):
            old = backup/rel
            if old.is_file():
                replace(LIVE/rel,old.read_bytes(),old.stat().st_mode & 0o777)
            else:
                (LIVE/rel).unlink(missing_ok=True)
        raise
    print(f"StudyOS v1.0.0 is ready. Updated {len(written)} project files in {LIVE}.")


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:
        sys.exit("Installation stopped. "+str(exc))
