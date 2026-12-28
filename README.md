# StudyOS v1.0.0 | Desktop release candidate

Open [the illustrated offline user guide](StudyOS-Guide.html) or use Settings → Workspace → Open user guide for illustrated instructions.

StudyOS works entirely on your Mac. No second device, Android app, account or sync setup is required.

See [release build instructions and validation gates](RELEASE.md). Help → Check for updates provides an opt-in GitHub release check.

## Get started

- Choose Settings → Appearance. Pick Light or Dark, an accent and 100%, 110%, 125% or 140% text. Select higher contrast for stronger outlines. Use Apply appearance.
- In Settings → Dashboard, check sections, move them up or down and set the deadline row limit. Save dashboard opens the new arrangement.
- Press Command+/ on a Mac or Ctrl+/ on Windows for the shortcut editor. The defaults include Command+1 through 5 for Dashboard, Planner, StudyBoard, Focus and Insights. Command+Shift+L switches themes. Choose a field, press a new key combination and save. Clear a field to disable a shortcut.
- Use Settings → Alerts for the daily deadline summary, overdue work, Focus completion, sync notices, quiet hours and a beep. These alerts appear inside the running app.
- Settings → Workspace has the welcome tour, example workspace, calendar preferences, backups, restore, user guide and export. Open sample starts a temporary window with three courses and practice material. Its changes disappear on exit. Sync and restore are disabled there. You can also use bash run_mac.command --sample.

## Install on Patrick’s Mac

1. In the current app, make a database backup under Settings. Keep it outside the code folder. Quit StudyOS.
2. Save the release ZIP in ~/Pat/Downloads/Code. Keep the original filename. The installer uses the existing project at ~/Pat/Code/StudyOS.
3. Paste this entire block into Terminal. It stops if extraction, testing or installation fails.

    (
      set -e
      cd "$HOME/Pat/Downloads/Code"
      stage="$(mktemp -d)"
      unzip -q StudyOS-v1.0.0.zip -d "$stage"
      python3 "$stage/StudyOS/install_mac.py"
      cd "$HOME/Pat/Code/StudyOS"
      bash run_mac.command
    )

The installer checks the files against the release manifest and runs the tests on temporary data before copying the code. It uses the existing project’s virtual environment when compatible. Allow internet access for first-time package installation. The installer can run with Python 3.9.6. If the app dependencies cannot install with the system Python, install Python 3.12 from python.org, reopen Terminal and repeat the block.

The installer backs up changed source files under ~/Pat/Code/StudyOS-source-backups. It preserves Git history, extra files and custom ignore entries. Compare local source customizations to that backup before committing. The installer and its release manifest stay in the extracted folder. They are unnecessary after installation.

Data stays in your normal StudyOS application data directory. Upgrading from v0.8.0 keeps the same database format. Earlier databases migrate to schema 8, with a before-v8 backup beside the database. To roll back, quit the app and restore both the prior source files and a pre-upgrade database using the previous app. Keep a separate copy of newer work.

For a fresh installation extract the whole folder and run bash run_mac.command on macOS or run_windows.bat on Windows. From your installed folder, add --check to run tests. For a temporary practice workspace on Mac, use the command below.

    bash run_mac.command --data-dir "$(mktemp -d)"

## Use Academic Intelligence

1. Open Insights → Edit goals. Enter a daily and weekly target in minutes. For example, use 45 and 225 to aim for five 45-minute sessions. Zero turns a goal off. Daily changes apply starting today and weekly changes apply to the current week. Prior weeks keep their targets.
2. Use Focus to select a course and assignment, type a subject and start a timer. Finish and log saves elapsed time on the date you finish. Pause excludes breaks. For earlier work, use Log time and choose the date. Use Focus → Set subject to label earlier sessions. Remove corrects a duplicate entry.
3. Overview shows the current week's progress, average session length and your streak. A logged day counts once, whether or not you reached a goal. The current streak can end yesterday until you miss a full calendar day.
4. Weekly report compares the same part of the previous week. Use Previous, Next or This week. A session is included once in the total and appears in both breakdowns. Practice counts are separate from minutes. Planner blocks and undated StudyBoard manual minutes do not count as dated study time. Use Add reflection, Copy report or Export text.
5. Workload ranks open tasks by lateness, deadline pressure, priority and whether work is underway. Edit task opens the StudyBoard card. Set planned minutes there. The forecast subtracts linked session time and manual minutes from an estimate. With no estimate, an adjustable 30 minutes of remaining work is assumed. Avoid logging the same time twice. Use Open in Focus to load the assignment, then start the timer.
6. Choose 7, 14 or 28 days. Per day starts at your daily goal or 60 minutes. Overdue work counts today. Undated items stay in the list but are excluded from totals. The lower table compares cumulative time due and capacity through each day, including weekends, less today's logged time. Peak shortfall is the largest deficit before any deadline. The model is a planning estimate and does not reserve calendar slots.
7. Semester & grades uses Courses → Terms for term dates. The bar tracks submitted or completed work. The elapsed percentage includes today. A course's study time uses sessions linked to that course within the term. Choose All terms to remove the term filter.
8. In Grades, select an ungraded assignment → Enter grade → enter possible points and category → Save points only. In Insights change the assumed score to model all known ungraded items together. The default 85% is an editable assumption. Current uses the gradebook calculation. Needed is the average required on remaining modeled items to reach the course target. Weighted courses normalize active category weights. Missing point values and missing required categories are flagged and excluded. A recorded zero counts. A dash means there is insufficient data for that calculation.
9. History shows goal changes, study-time milestones, streaks, daily and weekly goals reached, reflections and your personal milestones. Manual entries can be removed. Automatic achievements are recomputed from the latest session history. Your existing sessions are preserved with an Unlabeled subject until you assign one.

## Try Exam Prep

1. Open Flashcards → + Deck. Name the deck and optionally pick a course. Earlier cards appear in Unfiled cards with their due dates intact. Select an existing card and use Edit card to move it. Removing a deck keeps its cards.
2. Choose Import CSV and open examples/exam-cards.csv, or use + Card. Check the preview. Import on one desktop, then sync. The importer skips matching question and answer pairs within the same deck, ignoring case and extra whitespace.
3. Select Review due. Think of the answer, click Reveal, choose a confidence from 1 to 5, then Again or Remembered. Each due card appears once per round. Again makes it due today. Remembered starts at one day and doubles the previous interval up to 365 days.
4. Choose Exam Prep → + Exam. Enter a name, course and date. The new entry is an Exam in Assignments. You can also use a dated Exam you already have. Dashboard shows the nearest open exam. The selector lists upcoming exams for the chosen course. Choose No linked exam for general practice.
5. On Practice choose Multiple choice, Written or Mixed. Set the question count and choose Start quiz or set minutes and choose Timed practice exam. Multiple choice needs at least two distinct prompts with different answers. Mixed alternates formats and uses written questions if there are no alternatives. A run uses up to 100 cards without replacement.
6. Use Back and Next to revise answers and optionally rate your confidence. Submit finishes immediately. A timer submits automatically at zero. Blank answers count as misses. Written answers must match the card after ignoring case and differences in whitespace. Punctuation and wording still matter. Quit discards the unfinished attempt.
7. Open History to inspect results, elapsed time, your answers and the answer key. Select Scheduled exams for assignments and grades. Practice scores never change course grades. Choose All courses and All decks for the full history, including removed cards.
8. What to practice flags a miss in the latest five tries or confidence of 1 or 2 on the latest try. A review and a quiz answer each count once. Double-click a row to study that card, or use Weak cards only for a focused quiz.
9. Study plan spreads sessions through the day before the exam, starting today. Choose a start time, duration and number of sessions, inspect each day and select Add to Planner. For an exam today, choose a time before it starts. Adding again keeps existing days for the same deck and exam. Edit or remove those sessions in Planner.
10. Study guide groups answers by topic. Use Weak cards only to focus the list. Save to Notes creates a separate editable copy each time. Export text writes a UTF-8 file.

### Make a CSV

Use a UTF-8, comma-separated file with front and back plus an optional topic. Headings can also be question and answer. Without headings use that column order. Quote values containing commas, quotes or newlines. Each file may contain up to 5,000 cards and 8 MiB. Invalid rows cancel the entire import. See [the sample deck](examples/exam-cards.csv).

    front,back,topic
    How many bits are in an IPv4 address?,32,Addressing
    Which protocol resolves domain names to IP addresses?,DNS,Name resolution

## Set up a course

1. Use Courses → Terms to create or date a term. On the Courses page, select + New course or Edit course, choose a term and record instructor contacts and office hours.
2. Choose Overview → Import syllabus. Check the year for short dates. Review the editable suggestions and check only the deadlines you need. Add missing rows manually. Unchecked rows stay out of Assignments. No OCR is included.
3. Add a weekly module and choose Lecture notes to open its persistent note in Notes. In Reading, add a book or chapter, set the total pages and update progress as you go. Reading dates are tracked here. Use an assignment for a deadline in Planner.
4. Save grading criteria under Assignments → Edit → Rubric or on the StudyBoard card. View those instructions beside a linked paper in Writing Studio → Brief.
5. Documents lists uploaded files, research PDFs and assignment attachments. Select a row to preview. Use Save as to export the original. Search or Command-K searches the workspace, including up to 500,000 readable characters per supported file. File previews cover PDFs, common images, text and DOCX text or tables.
6. Planner → Calendar files imports checked iCalendar events or exports deadlines and study sessions. Recurring, cancelled and unsupported entries are skipped. Repeat imports skip known IDs. This is a snapshot file exchange.
7. In Settings, use Create backup for a complete local database copy. Show backups folder locates the automatic copies. Restore backup verifies the database and files before replacing your workspace. Keys and pairing permissions are local to each installation.

## A first paper in five minutes

1. Open Writing Studio → + New paper. Choose Blank, Essay, Research paper or Lab report. Choose a course and assignment, set a word goal, and give your draft a title. Templates add headings to the manuscript and prompts to the private outline. Edit or remove them as needed.
2. Use the paragraph menu for headings, body, bullets and numbering. Select text and use B, I or U. The Mac shortcuts are Command-B, Command-I and Command-U. Use the curved arrows to undo or redo. Pasting brings in plain text. The draft count includes headings and in-text citations. It excludes the title, reference page and planning notes.
3. Use Outline for planning and the word target. Brief shows the linked assignment’s description, checklist, notes and links. Paste your rubric and any extra instructions into the fields below. Update the original assignment from Assignments. Drag the divider to resize the panels or choose Hide panel to concentrate.
4. Use Research to search sources or cards while you write. Select a result, place the cursor in your draft, optionally enter a page, then click Insert citation. Insert card text copies the card body. Add quotation marks where necessary and insert the citation separately. A card needs a linked source to cite it.
5. Open References to switch between APA 7, MLA 9 and IEEE. Sources are listed once. IEEE follows first appearance. A citation is a single field. Delete it and insert it again to change a locator. Ordinary text typed or pasted by hand is not tracked as a citation. Refresh from library updates saved citation metadata from sources still present. Deleted sources keep the details captured in the draft.
6. Watch for Saved after pausing for about a second. Command-S saves immediately. Navigation, Sync and closing the app also flush pending changes. A blank title blocks saving until corrected. Each changed save creates a compressed revision. Options → Name this revision adds a named milestone. History previews a revision and lets you restore it or make a new draft. Restoring keeps the current course and assignment links. Earlier drafts remain in History.
7. Options → Duplicate draft creates an independent paper. Archive paper moves a paper and its history out of the picker. Browse → Archived → Open paper brings it back. Browse also searches titles, outlines and manuscript text.
8. Export creates a DOCX, PDF, Markdown or UTF-8 plain-text copy of the saved title, body and cited references. DOCX and PDF start references on a new page. Markdown and text add a final section. Instructions, rubric and outline stay private to the workspace and paired devices. Check the finished document against your course requirements. Citation styles format the citations and references. They do not enforce every institution’s page layout.

## Sync and compare drafts

The v0.8.0 and v0.9.0 desktop releases use the same sync protocol. If a draft existed before upgrading it gets an initial revision. The first sync includes papers and their histories, including archived work. Only use trusted devices. A device that already has an independently created paper with the same title will keep its own separate paper.

If both sides edit the same paper between syncs, open Sync → Conflicts on one device and compare the text. Use Keep both drafts for manual merging. It immediately makes an independent copy of the other paper, retaining the local paper as the shared original. Resolve any other conflicts and sync again. You can now open each paper from Browse, copy the sections you need into one version, and archive the extra draft. Choosing a single winner instead also preserves both saved histories for the shared paper after sync. A later edit invalidates a pending choice. Closing an unresolved conflict keeps both originals intact.

The tests exercise two temporary desktops over encrypted loopback. Real Wi-Fi discovery, firewalls and device-specific appearance need testing on your computers. This is desktop-to-desktop sync. This release has no Android client. File content transfers separately, up to 50 MiB per file. Sync currently has a 32 MiB metadata limit per message and 50,000 records per workspace. Large histories can reach these limits. Keep regular backups and export important drafts separately.

## Research workflow

1. Open Research → Sources → + Source. Use Family, Given for people. Separate multiple authors with a semicolon. Enclose an organization in braces, such as {Example Institute}. Record the year, DOI or URL and any publication details. A full publication date overrides the year. Use YYYY-MM-DD for full dates.
2. Under Evaluation, record your own credibility rating, reasons and notes. Search covers titles, authors, tags and notes. Choose Duplicates in the rating filter to check possible matches. Matching uses normalized DOI or URL and similar title, author and year fields. Review the results yourself before deleting a source. The original filters are still under Classic filters.
3. Attach PDFs to a saved source with PDFs → Attach. Save as exports a copy. The app checks the file header, limits each file to 50 MB and rejects identical PDFs on the same source. It does not scan for malicious content. PDF bytes are in local database backups. Remove them before deleting a source.
4. Select a source and choose + Research card. Enter a quote, finding, question, idea or paraphrase. Keep your interpretation in Annotation. Link the card to a StudyBoard project. Drag it from Collect through Evaluate to Use in draft, or edit the stage directly. The research board's project selector and text filter control the Markdown card export.
5. Under Citations, choose all sources, the filtered library or sources for visible research cards. Check the entries to include. Use the page field for a quote. For IEEE, drag the checked sources into the order you first cite them. Recheck numbering after you change the selection. Selection, order and citation locators are session controls. Card locators are saved.
6. Use Copy in-text, Copy list or Export. HTML preserves italics. Plain text is portable. JSON includes selected source metadata, citations, cards and notes. PDFs stay separate. Review the generated draft against the course requirements, especially author names, title capitalization, special source types, abbreviated journal titles, dates, volume and issue. Webpage, book and journal article are the supported common formats. Other uses the webpage template.

## Local Sync on two computers

Skip this section when using StudyOS on one Mac. For optional desktop sync, use paired desktop workspaces on a trusted network. Try temporary data first.

1. Save edits and finish any running Focus session. On both computers choose Sync in the header or Settings → Workspace → Local Sync. Pick the IPv4 address for your own Wi-Fi on each machine. Select Start listening on each. Allow local network access if prompted. Keep both windows open.
2. On the first device select Pair → Create invitation. Keep the code and QR private. On the second, pick the first device from Nearby or enter its displayed IP and port in Pair. Enter the code or paste the scanned invitation. You may also load an invitation QR image. Select Pair. Invitations expire after three minutes or one use.
3. Verify each device name on the other computer. A pairing does not transfer coursework by itself. On one computer choose the trusted device and press Sync now. The other computer must still be listening. The displayed address can change between sessions. When discovery fails, use the current IP and port. A network that prevents direct connections may require a different trusted network.
4. If a conflict appears, compare the copies. Save any text you need before choosing a version. Resolve each on one computer and sync again. No pending changes are applied while conflicts remain. If both devices made opposite choices, clear both choices and decide on one device. If a project or column collides with a separately created item, rename it on one device before retrying.
5. Sync once more. With no changes, the sent and received record counts should be zero. Closing the manual window stops manual listening. A saved automatic schedule resumes when the window closes. Forget revokes the selected local trust entry. Forget on both computers when retiring a device.

Included records are courses, assignments, grade settings, categories, recurrence groups, study plans, columns, projects, notes, sources, research cards, papers and revisions. The exchange includes terms, modules, readings, syllabi, course documents, assignment files and research PDFs. Changes and deletions are shared. Decks, cards, reviews, quiz results and exam records now sync. Study sessions, daily and weekly goal changes, reflections and personal milestones now sync. Reports, streaks and automatic achievements are computed from the shared records. On transfer failure, reconnect and choose Sync now again. Files retry from the beginning. Both desktops back up automatically before exchanging changed work.

Never copy the private device folder to another computer. Database backups preserve record IDs. If you need to seed a second workspace containing the same work, restore a current backup into a new empty workspace instead of importing the same work separately. Independently created records have different IDs.

## Optional scheduled transfers

Under Sync → Devices select a paired workspace. You can give it a nickname, update its address and choose Save device while offline. The pending count compares local records with the last shared version for that peer. Sync → History shows up to 100 local attempts, including failures and conflicts.

1. Complete a manual transfer first. In Sync → Connection on each desktop, choose the private address for that computer at the top, select the other trusted device, enable automatic sync, set minutes and press Save connection. Close Sync and return to Dashboard. Both apps must remain open. Automatic sync includes files and deletions.
2. Discovery can locate a changed port. Without discovery use fixed ports from 1024 to 65535, then update the address on each side. Select 0 for automatic port selection. On one machine use distinct ports.
3. StudyOS waits while a dialog, editor for notes or papers, flashcards, Settings or Focus is open, during Focus timers and during unsaved edits. Conflicts need a manual decision and another manual transfer. Use Sync → History to inspect outcomes. A failed attempt will retry at the next eligible interval.
4. To stop, clear automatic sync and save the connection. Restoring a database or forgetting the selected peer also disables its schedule. No network service runs after StudyOS exits.

## Practice with two local windows

From two separate Terminal tabs run these commands, one per tab, from ~/Pat/Code/StudyOS. Each creates an empty practice workspace in a temporary folder.

    bash run_mac.command --data-dir "$(mktemp -d)"

In both windows choose 127.0.0.1 on the Sync screen. Use manual IP and port for this test. Add a sample note in one workspace and a source in the other. Verify both appear on each side, then change the same note differently in each and verify the conflict. A test on one computer cannot verify Wi-Fi discovery, firewalls or a different operating system.

## Release checklist

- Import the sample CSV twice on one device. Confirm it still has 12 cards. Sync, work offline on both desktops, then sync twice. Check History and confirm the last sync reports zero changes.

- Reopen both assignment forms and verify contrast in dark appearance.
- Open an older database copy and verify assignments, projects, notes, sources, attachments and grades.
- Save a journal article, check duplicate detection, add an annotated evidence card, switch projects and reopen.
- Compare all three formats against class examples. Check in-text page numbers, IEEE order and file exports.
- Back up, restore and check the PDF contents. Test real network pairing with sample data, a reconnect, an edit, a conflict, deletion and Forget.
- Review the Git diff and keep all device keys, personal data and backups outside commits.

## Optional Git checkpoint

After testing, review the changed files and commit only the release files you intend to keep. The installer leaves Git operations to you.

    git status --short
    git diff --stat
    git add -- README.md ROADMAP.md CHANGELOG.md SYNC_MODEL.md StudyOS-Guide.html run_mac.command studyos/__init__.py studyos/app.py studyos/appearance.py studyos/automatic.py studyos/board.py studyos/calendar6.py studyos/courses6.py studyos/customize.py studyos/exam_ui.py studyos/exchange.py studyos/insights_ui.py studyos/lan.py studyos/library6.py studyos/planner.py studyos/studio.py studyos/study.py studyos/sync_state.py studyos/sync_ui.py studyos/ui.py tests/test_customization.py studyos/assets/check.svg
    git diff --cached --stat
    git commit -m "v1.0.0 - Desktop packaging and release readiness"
     # Tag only after the release gates in RELEASE.md pass.
