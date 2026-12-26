# StudyOS — Development Roadmap

**PGDevHouse | Desktop and Android | December 26, 2026**

## Vision

A local-first academic workspace connecting courses, assignments, planning, research, writing, grades and learning. Desktop is the full workspace; Android enables productive short breaks. Both work offline and synchronize directly over local Wi-Fi without cloud accounts or subscriptions.

## Desktop releases

### v0.1.0 — Academic Foundation
- Dashboard with upcoming assignments and deadlines; course management; assignment priorities and completion status.
- Organized course notes, basic research library and writing workspace.
- SQLite database, automatic saving and database backup.

### v0.2.0 — Learning & Focus
- Flashcards, spaced repetition, active recall, focus/Pomodoro timer and study session history.
- Application icon and database migration support.
- Verify existing functionality and Python compatibility locally before upgrading.

### v0.3.0 — Academic Planning & StudyBoard
- Master board, automatically available course boards and optional project boards; one underlying assignment record shared across views.
- Drag-and-drop cards, custom columns, ordering, checklists, labels, due dates, priorities, descriptions, links, attachments, notes, estimated and actual study time, search, filters and completed-card archive.
- Daily, weekly and monthly planner; recurring assignments, study scheduling, overdue work, upcoming deadlines, course colors and board/calendar synchronization.
- Assignment and course grades, weighted categories, GPA, target grades, what-if scenarios, extra credit and customizable grading scales.
- Reorganized sidebar and automatic compatible Python detection.
- Local Sync foundations: UUIDs, revisions, timestamps, deletion tombstones, change tracking, portable attachment references, versioned migrations and shared data model. Backfill existing records safely.

### v0.4.0 — Research & Citations
- Source library, research cards, annotations, tagging, credibility, duplicate detection, PDF attachments and project-linked research boards.
- APA 7, MLA and IEEE citations; in-text citations, bibliography generation and research export.
- Local Sync: toolbar button and settings page, mDNS discovery, manual IP fallback, pairing codes/QR, trusted devices, authenticated encrypted transfers and incremental two-way record exchange. Sync existing courses, assignments, boards, notes and research records.

### v0.5.0 — Writing Studio
- Rich text editor, paper outlines, academic templates (essays, research papers, lab reports), drafts, automatic saving and revision history.
- Word counts and goals, split-screen research, citation insertion, reference pages, rubrics and assignment instructions.
- DOCX, PDF, Markdown and plain-text exports.
- Synchronize drafts and revisions; detect concurrent edits and preserve both versions for manual resolution.

### v0.6.0 — Course & Document Management
- Academic terms, syllabus import, course modules, weekly lecture notes, textbook and reading tracker, instructor contacts and office hours, assignment rubrics.
- Document library, previews, global search, calendar import/export and full backup/restore.
- Attachment synchronization with hashes, resumable or retryable transfers, integrity verification and automatic pre-sync backups.

### v0.7.0 — Exam Preparation
- Flashcard decks and CSV import, multiple-choice and written quizzes, timed practice exams, exam countdowns, weakness detection, study plans, study guides, confidence ratings and exam history.
- Synchronize decks, review events, quiz results and exam records without double-counting.

### v0.8.0 — Academic Intelligence
- Daily and weekly study goals, time by course and subject, productivity statistics, weekly progress reports, semester progress, workload forecasting, next-assignment recommendations, grade forecasting, streaks and achievement history.
- Synchronize study sessions, goals and history; derive statistics from merged records.

### v0.9.0 — Customization & Polish
- Light/dark themes, accent colors, configurable dashboard, keyboard shortcuts, accessibility, notification preferences, onboarding, optional sample workspace, performance and error handling.
- Optional automatic local sync, connection settings, trusted-device management, last-sync timestamp, pending changes and sync history.

### v1.0.0 — Production Release
- Standalone macOS app/DMG and Windows installer, GitHub Actions builds, migration and regression tests, documentation, update notifications and PGDevHouse product page.
- Validate cross-platform sync, interrupted transfers, conflicts, backups, restore and security before production release.

## StudyOS Android roadmap

Separate repository: `StudyOS-Android`. Kotlin, Jetpack Compose, Room/SQLite, MVVM, OkHttp, WorkManager, DataStore and Android notifications. Share branding, icon, data model and versioned sync protocol with desktop.

| Version | Scope |
|---|---|
| v0.1.0 | Foundation: dashboard, navigation, courses, local database, offline access and Local Sync pairing/transport |
| v0.2.0 | Assignments, master/course/project StudyBoards, calendar, planner and checklists |
| v0.3.0 | Notes, flashcards, spaced repetition, quizzes and Study Break |
| v0.4.0 | Research sources/cards, citations, Chrome share integration, paper drafts, outlines and autosave |
| v0.5.0 | Grades, practice exams, timers, notifications, widgets, goals and analytics |
| v0.6.0 | Camera capture, document scanning, voice-to-text notes and attachment management |
| v0.7.0 | Improved mobile writing, document viewing and offline workflows |
| v0.8.0 | Sync reliability, conflict interface and accessibility |
| v0.9.0 | Refinement, performance, customization and cross-device regression testing |
| v1.0.0 | Signed APK, documentation and potential Play Store release |

### Study Break

Offer 5, 10, 15, 20 and 30-minute sessions based on deadlines, pending work and review needs. Include flashcards, quizzes, course notes, research capture, writing and assignment checklists. Save progress immediately so a session can be interrupted at any time.

## Local Sync architecture

- Desktop: Python/PySide6, SQLite, Zeroconf/mDNS, FastAPI/Uvicorn or equivalent local transport.
- Android: Kotlin/Compose, Room, Android network service discovery and OkHttp.
- Versioned JSON records and attachment manifests; stable UUIDs, revisions, change logs and tombstones.
- Both devices maintain independent local databases. Never overwrite an entire live database as a normal sync operation.
- Pair devices using a verified code or QR; authenticate peers and encrypt transfers using a securely established trust relationship. Allow revocation of trusted devices.
- Manual Sync Now button on both platforms. Initially require both apps open and reachable. Optional automatic sync later.
- Exchange changes in both directions, acknowledge successful transactions, make retries idempotent and preserve concurrent conflicting edits. Do not rely solely on wall-clock timestamps.
- Transfer attachments with integrity checks; keep local backups before merges. Track pending changes, last successful sync and errors.
- Same Wi-Fi is primary; manual IP helps discovery failures, not client isolation. Phone hotspot is an alternative where supported; encrypted file-based exchange is a fallback. No required cloud service, account or recurring hosting fee.
- Test duplicate prevention, concurrent edits, deletion propagation, clock differences, schema mismatch, failed transfers, untrusted peers and restoration.

## Three-day desktop development sprint (EST)

| Date | Time | Work |
|---|---|---|
| Sun Dec 27 | 7–10 AM | v0.3.0 planning, StudyBoard, grades and sync foundations; install/test/commit |
| | 10 AM–12:30 PM | Local testing and preparation |
| | 12:30–4 PM | v0.4.0 research, citations and basic Local Sync; install/test/commit |
| Mon Dec 28 | 6–9 AM | v0.5.0 writing and draft synchronization; install/test/commit |
| | 9–11:15 AM | Local testing and preparation |
| | 11:15 AM–1 PM | v0.6.0 documents and attachment sync; install/test/commit |
| Tue Dec 29 | 6–9 AM | v0.7.0 exam preparation; install/test/commit |
| | 9–11:15 AM | Local testing and preparation |
| | 11:15 AM–1 PM | v0.8.0 analytics and v0.9.0 polish; install/test/commit; feature freeze |

## Testing and mobile development week

| Date | Desktop | Android |
|---|---|---|
| Wed Dec 30 | Courses, boards, planner, grades | Foundation and navigation |
| Thu Dec 31 | Research, writing, exports | Local Sync |
| Fri Jan 1 | Flashcards, exams, timers, analytics | Courses, assignments, boards |
| Sat Jan 2 | Performance, UI, data integrity | Notes, flashcards, Study Break and basic writing if feasible |
| Sun Jan 3 | Regression, backups, coursework setup | Cross-device testing |

These are ambitious targets, not guaranteed delivery dates or allowance reset times. Exact usage remaining is unknown. Protect desktop v0.3–0.6 first; v0.7 is strongly preferred, v0.8 a stretch goal and v0.9 deferrable. Prioritize reliable mobile sync, assignments, boards, notes, flashcards and Study Break over advanced mobile features. Keep the rest of the week primarily for testing and tweaking; defer mobile work if desktop reliability requires it.

## Release workflow

1. Finalize requirements and bundle related changes to conserve usage.
2. Back up source and personal data; implement migrations and tests.
3. Provide ZIP, changelog, installation commands and test checklist.
4. Install and test locally; collect bugs into batches.
5. Commit, tag and push verified releases to private GitHub repositories. Exclude databases, personal coursework, secrets and virtual environments.
6. Use patch releases for fixes after the feature freeze.

Desktop project: `~/Pat/Code/StudyOS`. Download directory: `~/Pat/Downloads/Code`. Verify the actual installed version and repository status before applying updates. The v0.1/v0.2 feature lists reflect prior planning and reported delivery, not a fresh source audit; v0.3 and later are development targets until verified.

## Daily usage goal

Sync laptop and phone in the morning; work offline during breaks; sync again in the evening; continue on desktop without losing progress. Keep one coherent academic workspace and avoid duplicated entry across modules.
