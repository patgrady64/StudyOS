# StudyOS v0.2.0

A local-first academic workspace by PGDevHouse. Built with Python, PySide6 and SQLite. This is a clean source project, not a signed installer or compiled macOS/Windows application.

## Get started on macOS

1. Extract the ZIP and open the StudyOS folder.
2. Install Python 3.10 or newer (3.11 or 3.12 recommended) if you do not already have it.
3. Open Terminal in the extracted folder and run:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

After the first setup, you can use `./run_mac.command` in Terminal or double-click the command file if macOS permits it. If necessary, run `chmod +x run_mac.command` first. The launcher creates a project-local virtual environment and installs PySide6 if missing. Initial installation requires internet access; StudyOS itself works offline.

## Windows

Install Python 3.10 or newer, extract the ZIP, then double-click `run_windows.bat`. Or run these commands in Command Prompt from the extracted folder:

```bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

Keep the source folder while using the scripts. The workspace database is stored separately from it.

## First-week workflow

1. **Courses:** Create your classes. Add course codes, terms, instructors and syllabus notes.
2. **Assignments:** Add upcoming readings, quizzes, discussions and papers; set course, due date, priority and status. Select an assignment and use **Files** to store rubrics or instructions (50 MB per file).
3. **Dashboard:** Monitor open assignments, seven-day deadlines and overdue work.
4. **Calendar:** Select a day to see its assignments and add new deadlines.
5. **Research:** Store sources and research notes. Link each source to a course and optionally an assignment; filter by either. Copy a basic APA-style reference or all visible reference drafts.
6. **Notes:** Create lecture notes, tag them and link them to assignments. Edits autosave after a short delay or when navigating away.
7. **Writing:** Create a paper with an outline and draft, linked to a course and optionally an assignment. Export your writing as Markdown or plain text.
8. **Settings:** Create a backup before significant changes, export assignments to CSV, or restore a compatible backup.

## Storage and privacy

The program uses a local SQLite file in Qt's per-user application data location. The exact path appears under Settings. No external service, AI, account, cloud sync or network call is needed for normal operation. The database is **not encrypted**, so protect your device and backups if they contain private research or coursework.

To use a separate workspace, pass an alternate directory, e.g.:

```bash
python main.py --data-dir "$HOME/Documents/StudyOS-test"
```

Backups are SQLite files containing all data and stored assignment attachments. Save a backup somewhere other than this laptop (for example an external drive or a trusted storage provider). Restore verifies the backup and creates a safety copy of the previous database before replacing it.

Deleting a course removes its classification but preserves associated assignments, notes, sources and papers. Deleting an assignment removes its stored attachments, while notes, sources and papers remain available. Delete and restore actions require confirmation.

Citation drafts are generated from your own metadata. They are plain text, not guaranteed publication-ready APA formatting. Verify author ordering, dates, capitalization, italics, URLs and assignment instructions before handing in academic work.

## Project layout

```text
main.py                  Launch
studyos/
  app.py                 Application shell
  ui.py                  Screens and dialogs
  store.py               Data model, persistence, references and backup
  qt.py                  PySide6 binding, optional PySide2 fallback
tests/
  test_store.py          Data tests
  test_ui.py             Offscreen UI workflow tests
requirements.txt
run_mac.command
run_windows.bat
ROADMAP.md
```

## Tests

```bash
python -m unittest discover -s tests -v
```

The data tests use temporary databases, and the interface tests use an offscreen Qt platform. No sample coursework or test records are included in your actual workspace.

The available validation environment used a compatible PySide2 Qt runtime because PySide6 was unavailable there. The intended launcher uses PySide6; test startup and appearance on your Mac before relying on it for coursework. A commercial packaging and cross-platform release pass is still required.

## Updating from 0.1.0

Back up in Settings, close StudyOS, and extract this release into a separate folder. Run the launcher or reuse your existing source folder by copying the new source files over it. Do not delete your application data. The SQLite schema upgrades automatically. Older backups can be restored and upgraded. Do not open an upgraded database in 0.1.0.

Flashcards: select a course, enter a question and answer, add, then Review due. Reveal before rating. Again schedules today; Remembered doubles the interval from one day up to 365 days.
Focus: choose a course and duration, start, pause/resume or finish and log. Completed timers log automatically. Reset discards the unfinished session. Keep the application running during a session.
Icon: PNG, ICO and ICNS are included; the running Qt application and sidebar use the PNG. A standalone macOS Dock/Finder app icon requires future app packaging.
