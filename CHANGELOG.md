# v1.0.0 · Desktop release candidate

- Native packaging scripts, CI build matrix, manual update notifications, packaged sample launch fix, release checklist and product copy.
- Native binaries, signing and physical cross-platform validation pending.

# v0.9.0 · Customization & Polish

- Personalize the app with light or dark mode, six accents, four text sizes and a higher contrast option. Keyboard focus has a visible outline.
- Show, hide and reorder Dashboard sections, change the number of deadlines, and customize ten keyboard shortcuts.
- Configure in-app reminders for deadlines, overdue work, Focus and sync. Quiet hours can span midnight. Sound is optional.
- Added a short welcome tour and a separate temporary practice workspace. Pages load when first opened. File and database errors include recovery suggestions.
- Manage trusted devices offline, check local changes, see the last successful sync per device and review up to 100 transfers.
- Opt in to automatic desktop sync with one selected peer while StudyOS is open. Choose your interface, discovery, port and interval. Automatic sync starts off. Restoring a backup switches it off again.
- Retained schema 8 and the v0.8.0 desktop transfer protocol. Added 24 tests, including two local desktop schedulers.

# v0.8.0 · Academic Intelligence

- Added Insights to the sidebar and Dashboard. Set daily and weekly goals, view daily activity and streaks, and see a suggested assignment to work on next.
- Added subject labels to Focus and a dated manual time log. Correct labels or remove a session from Focus history.
- Added weekly reports with course and subject breakdowns, practice results, week-to-date comparisons, reflections and text export.
- Added workload and semester views with daily capacity, deadline shortfalls, assignment completion and weighted grade scenarios. Grades can now save possible points on ungraded work directly.
- Added an achievement timeline, personal milestones and goal history. Automatic awards and statistics are recalculated after corrections and sync.
- Added schema 8, preserving Focus identities and previous study data. Local Sync exchanges study sessions, goals, reflections and milestones. Includes 23 new tests.

# v0.7.0 · Exam Preparation

- Organize flashcards into course decks, import UTF-8 CSVs and rate recall from 1 to 5. Search decks and card topics across the workspace.
- Take multiple-choice, written and mixed quizzes or timed exams with automatic submission. Revisit questions, answers and scores in History.
- Track the next exam on Dashboard. Schedule exams through Assignments, send study sessions to Planner and save study guides to Notes or text.
- Prioritize cards missed in the last five tries or rated 1 or 2 on the latest try.
- Upgrade to schema 7, preserving card identities, due dates and intervals. Sync decks, cards, review events and completed attempts with paired v0.7.0 desktops. Replaying a transfer does not increase the counts.
- Add 19 automated tests, an illustrated guide and a networking deck to try.

# v0.6.1 · Sunday-first calendars

- Start Planner weeks and date pickers on Sunday.

# v0.6.0 · Course & Document Management

- Added academic terms, course contacts and office hours, modules, linked lecture notes, reading progress and assignment rubrics.
- Added reviewed syllabus extraction, document organization, local previews and workspace search with Command-K.
- Added iCalendar import and export through Planner.
- Extended Local Sync to assignment files, source PDFs and library documents. Added automatic backups on both peers, chunked transfers, SHA-256 verification and retry after interruptions.
- Added schema 6, preserving older work and backfilling terms and PDF identities. Included an illustrated guide and 14 new tests.

# v0.5.0 · Writing Studio

- Added a rich text editor, outline, academic templates, draft picker, word goals, instructions, rubric, autosave, milestones, history and archiving.
- Connected evidence cards and sources in a split view. Added citation insertion, style switching, reference pages and DOCX, PDF, Markdown and plain-text exports.
- Migrated existing papers in place with an initial revision and a pre-upgrade database backup.
- Added two-way paper and revision sync, conflict comparison and Keep both drafts. Restricted systems can still use a local test address when adapter discovery is unavailable.
- Added 17 temporary-workspace tests covering migration, recovery, drafting, citations, export and encrypted sync.

# v0.4.0 · Research & Citations

- Fixed the dark background and low-contrast text in assignment forms. Added explicit light surfaces, dark foregrounds and selection colors.
- Added research source evaluation, metadata matching, local PDFs, annotations, evidence cards and project boards.
- Added APA 7, MLA 9 and IEEE citation drafts, rich clipboard text and HTML, Markdown, text and JSON exports.
- Added desktop Local Sync with opt-in discovery, manual addressing, expiring code and QR pairing, trusted certificates, selective record exchange and conflict review.
- Added schema 4 and temporary-workspace tests for migrations, dialog contrast, pairing, TLS, edits, retries, duplicate prevention and local attachments.


# StudyOS v0.3.0 · Academic Planning & StudyBoard

- One assignment across master, course and optional project boards, with custom columns, ordering, checklists, archive, search and filters.
- Integrated daily, weekly and monthly planner, scheduled study blocks and repeated assignments.
- Course settings, scores, category weights, GPA, target and hypothetical grades.
- Manual and Focus time per assignment. Scrollable sidebar and interpreter detection for macOS and Windows.
- Schema v3, transactional migration, pre-upgrade database copy, portable identities, local journal, tombstones and attachment hashes. See SYNC_MODEL.md.
- This release contains local foundations only. Device pairing and Wi-Fi exchange are future work.

## Earlier releases

# 0.2.0
- Added flashcards and basic spaced repetition.
- Added focus timer and local study session history.
- Added custom StudyOS icon assets and Qt branding.
- Added schema v2 migration and compatibility with v1 backups.
- Existing coursework pages retained.

Git commit: feat: add flashcards, focus sessions and StudyOS branding

## Verification checklist
- Back up existing data; open updated application and verify courses and assignments.
- Add a flashcard, reveal it, rate Remembered and verify tomorrow's review date.
- Run a one-minute focus session; verify it appears in history after completion.
- Restart and verify cards and sessions persist; create a new backup.
- Check sidebar icon and all existing pages.
- Automated storage tests passed; native Qt UI not tested in build environment.
