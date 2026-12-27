@echo off
setlocal
cd /d "%~dp0"
set PYTHONHOME=
set PYTHONPATH=
set "PYTHONNOUSERSITE=1"
for %%V in (.venv-studyos4 .venv .venv-studyos3) do (
  if exist "%%V\Scripts\python.exe" (
    "%%V\Scripts\python.exe" -c "import sys; from PySide6 import QtCore,QtWidgets; sys.exit(0 if sys.version_info[:2]>=(3,9) and tuple(map(int,QtCore.qVersion().split('.')[:2]))>=(6,6) else 1)" >nul 2>&1
    if not errorlevel 1 (
      set "PY=%%V\Scripts\python.exe"
      goto run
    )
  )
)
if exist .venv-studyos3 if not exist .venv-studyos3\.studyos-environment goto fail
for %%V in (3.12 3.13 3.11 3.10 3.14 3.9) do (
  py -%%V -c "import venv,sqlite3" >nul 2>&1
  if not errorlevel 1 (
    set "BASE=py -%%V"
    goto setup
  )
)
python -c "import sys,venv,sqlite3; sys.exit(0 if (3,9)<=sys.version_info[:2]<=(3,14) else 1)" >nul 2>&1
if errorlevel 1 goto fail
set "BASE=python"
:setup
if not exist .venv-studyos3 mkdir .venv-studyos3
type nul >.venv-studyos3\.studyos-environment
%BASE% -m venv .venv-studyos3
if errorlevel 1 goto fail
set "PY=.venv-studyos3\Scripts\python.exe"
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto fail
:run
"%PY%" -c "import zeroconf,ifaddr,qrcode,zxingcpp,PIL,docx,icalendar,pypdfium2; from cryptography import x509; from PySide6.QtQml import QJSEngine" >nul 2>&1
if errorlevel 1 (
    "%PY%" -m pip install --require-virtualenv -r requirements.txt
    if errorlevel 1 goto fail
)
if "%~1"=="--check" (
  set QT_QPA_PLATFORM=offscreen
  "%PY%" -m unittest discover -s tests -v
) else (
  "%PY%" main.py %*
)
exit /b %errorlevel%
:fail
echo Check your internet connection and Python installation. Python 3.12 is recommended.
pause
exit /b 1
