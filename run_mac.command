#!/bin/bash
# StudyOS v0.6.0 • no activation or changes to the system Python required
set -eu
cd "$(dirname "$0")"
project="$PWD"
unset PYTHONHOME PYTHONPATH
export PYTHONNOUSERSITE=1
usable() {
    [ -x "$1" ] && "$1" -c 'import sys
if sys.version_info < (3,9): raise SystemExit(1)
from PySide6 import QtCore,QtWidgets,QtGui
if tuple(map(int,QtCore.qVersion().split(".")[:2])) < (6,6): raise SystemExit(1)' >/dev/null 2>&1
}
choose_base() {
    for name in python3.12 python3.13 python3.11 python3.10 python3.14 python3 python3.9; do
        for path in "$(command -v "$name" || true)" "/opt/homebrew/bin/$name" "/usr/local/bin/$name" "/Library/Frameworks/Python.framework/Versions/${name#python}/bin/$name" "/opt/homebrew/opt/python@${name#python}/bin/$name" "/usr/local/opt/python@${name#python}/bin/$name"; do
            if [ -x "$path" ] && "$path" -c 'import sys,venv,sqlite3
sys.exit(0 if (3,9)<=sys.version_info[:2]<=(3,14) else 1)' >/dev/null 2>&1; then
                printf '%s\n' "$path"
                return 0
            fi
        done
    done
    return 1
}
PY=""
if [ "${1:-}" = "--check" ] && [ -n "${STUDYOS_CHECK_ENV:-}" ]; then
    cd "$STUDYOS_CHECK_ENV"
fi
for env in .venv-studyos4 .venv .venv-studyos3; do
    if usable "$env/bin/python"; then
        PY="$PWD/$env/bin/python"
        break
    fi
done
if [ -z "$PY" ]; then
    base="$(choose_base)" || { echo "Install Python 3.12 from python.org, reopen Terminal, then run this launcher again."; exit 1; }
    env=.venv-studyos4
    if [ -e "$env" ] && [ ! -f "$env/.studyos-environment" ]; then
        echo "An unrelated $env exists. Move it aside before retrying."
        exit 1
    fi
    if [ ! -e "$env" ]; then
        mkdir "$env"
        touch "$env/.studyos-environment"
    fi
    "$base" -m venv "$env" || { echo "Could not create the environment. Install Python 3.12 and retry."; exit 1; }
    PY="$PWD/$env/bin/python"
    "$PY" -m pip install -r "$project/requirements.txt" || { echo "Qt installation failed. Check internet access and install Python 3.12 if the Mac's Python cannot use a compatible wheel."; exit 1; }
    usable "$PY" || { echo "PySide6 could not load. Try Python 3.12 and check the macOS version."; exit 1; }
fi
if ! "$PY" -c 'import zeroconf,ifaddr,qrcode,zxingcpp,PIL,docx,icalendar,pypdfium2; from cryptography import x509; from PySide6.QtQml import QJSEngine' >/dev/null 2>&1; then
    echo "Installing document and calendar dependencies in the StudyOS virtual environment…"
    "$PY" -m pip install --require-virtualenv -r "$project/requirements.txt" || { echo "Dependency installation failed. Check your internet connection and interpreter."; exit 1; }
fi
echo "StudyOS · $("$PY" --version) · $PY"
if [ "${1:-}" = "--check" ]; then
    cd "$project"
    export QT_QPA_PLATFORM=offscreen
    exec "$PY" -m unittest discover -s tests -v
fi
exec "$PY" main.py "$@"
