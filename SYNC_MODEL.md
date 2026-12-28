# StudyOS v0.9.0 local data exchange · schema 8

## Scope

The v3 local identity journal continues to track changes. The LAN protocol StudyOS-LAN-8/1 uses stable UUIDs, per-peer agreed record digests and deletion markers. Each exchange includes a complete digest manifest. Only new, modified, deleted or conflicting record bodies cross the network. Unchanged records still cost a digest entry. Preferences and local device credentials are excluded. Frames use a four-byte unsigned big-endian length and JSON in UTF-8, limited to 32 MiB each. The manifest limit is 50,000 records per workspace. Large transfers require future batching.

Each body consists of the entity name followed by a field object or null for deletion. Local foreign keys become UUID fields. Standard columns use shared identifiers derived from the four statuses. Inserts allocate new local keys before references are resolved. No peer-supplied SQL or filesystem paths are executed.

## Privacy and availability

The user chooses a private IPv4 interface. Listening starts on explicit request in Sync or when a saved automatic schedule is enabled. Discovery advertises a pseudonymous device identifier and port via _studyos._tcp.local. Discovery is only a connection hint. Manual addressing still requires authentication. Keep this feature on trusted networks. No cloud account or server is involved.

Each workspace has a local TLS identity outside the database, adjacent to the database in a hidden .local-sync folder. The invitation contains a certificate fingerprint prefix and a random single-use secret. The joining device checks that prefix before transmitting the secret over TLS. After pairing both peers store the complete public certificates. Sync requires mutual TLS and a match with the stored certificate. Each pairing code has a three-minute lifetime and at most five attempts. Keep the invitation private, including copied text, photos and screenshots. The local key is stored unencrypted in a private file protected by OS permissions. Never include it in a release. Database backups and before-sync copies contain personal data and are unencrypted. Certificate renewal is manual in this first version. The generated certificate lasts two years. A lost identity needs fresh pairing.

## Consistency

The client and server independently compare their manifests and check the change lists. The client validates and rolls back a trial merge before transmitting its batch. The server then commits its local transaction and acknowledges. The client commits its own transaction only after that reply. Before a network exchange with changed records each peer makes a verified before-sync database backup. It checks for a changed local snapshot and validates links and content before commit. Restoring a database resets per-peer baselines and choices. Trust files remain device-local.

Each side commits independently. If a connection breaks between commits, another sync reconciles the remaining changes. An ambiguous baseline, edit versus deletion or competing edits require explicit review. Choices bind to both exact record digests and expire when a record changes. The app pauses the whole batch for unresolved conflicts. A separately created column or category with a colliding name may need manual renaming. Records entered independently on two machines have distinct IDs. No title-based automatic merge is attempted. There is no WAN relay or system service.

## Implementation references

- [Python TLS contexts and peer certificates](https://docs.python.org/3/library/ssl.html)
- [Cryptography certificate builder](https://cryptography.io/en/stable/x509/reference/)
- [Zeroconf discovery API](https://python-zeroconf.readthedocs.io/en/stable/api.html)
- [Qt color roles](https://doc.qt.io/qt-6/qpalette.html)

## Writing Studio

Each paper has a stable UUID. Its course and assignment use the existing portable links. The editable manuscript consists of paragraph types and text runs with emphasis flags and optional inline citation IDs. A plain representation supports search. Citation IDs address a paper-local map of source metadata and locators. Library references use source UUIDs. No file paths or executable markup are needed to render a draft.

A successful changed save creates a separate revision in the same database transaction. It contains the paper content and citation snapshots in compressed JSON with a timestamp and label. Each revision links to its paper through its portable UUID during sync. Restoring appends another revision. Archiving leaves revisions available. Backups and database contents remain unencrypted on disk.

Competing changes pause the exchange. Each side keeps its own paper and the reviewed pair until resolution. A Keep both decision creates a separate local paper from the other version and records a preference for the current original. The next successful sync shares that copy and the individual revisions from both devices. Clearing a choice does not remove an already saved independent copy.

## File contents

Assignments, research PDFs and library files send their name, parent links, size and SHA-256 hash in the authenticated manifest exchange. Raw bytes follow the metadata frame on the same TLS connection, ordered by record UUID, in chunks of up to 256 KiB. The file limit is 50 MiB per item. File contents are excluded from JSON and from conflict descriptions.

A receiving peer validates the metadata first. It stages files in a private temporary directory, uses UUIDs as temporary filenames and checks the exact byte count and digest. It rechecks bytes before writing the transaction, uses remapped local keys, and verifies file integrity before commit. A failed transfer can be retried with Sync now. There is no partial-file resume. Retain enough free space for backups, staged files and SQLite transactions. Automatic backups accumulate until the user removes them.

The full workspace backup includes database-resident settings, learning logs, file contents and revisions. Restoring clears old agreement digests and unresolved choices. Keys and trust records are kept separately on each desktop.

## Exam Preparation

Desktop releases v0.8.0 and v0.9.0 share the same transfer protocol. Decks and flashcards follow the normal edit and conflict rules. Their course and deck references resolve by UUID. Schema 7 retains the last due date and interval from the old card as the starting point for review scheduling. Old review counts cannot be inferred from those two values.

A rating creates one review event with a unique ID, card UUID, UTC timestamp, local calendar day, outcome and confidence. Review order is UTC timestamp then event ID, including when timestamps tie. Each device derives the next review from this ordered set. A completed quiz or practice exam is a single event with a unique ID, optional exam and deck UUIDs, timing, mode and question snapshots. One question contributes one observation per attempt. A timeout uses the same completion path and ID as submitting by hand. Quiz answers do not generate extra review events. Score, weakness and counts are derived locally from the same evidence on each desktop.

Sync exchanges these events by identity. Repeated transfer, missing acknowledgements and backups with identical IDs cannot create extra results. Two real reviews on separate machines count separately even on the same day. Completed records cannot be overwritten by a sync. Snapshots remain readable after an edit or deletion. Import a CSV on one desktop and sync it to the other. Independent deck creations and imports on different desktops have separate identities.

Scheduled exams use the existing assignment record. A planned study block uses the exam UUID, deck scope and date for identity. Generating the same plan twice leaves previously scheduled days alone. Different edits to the same day use the standard conflict screen. A saved guide is a regular note. Exported text and unfinished quizzes stay local.

## Academic Intelligence

One desktop is sufficient. Sync remains an optional desktop feature. Data is stored locally even if the computer never pairs. An Android app is not included.

Schema 8 retains each existing study session and its identity. Legacy rows receive an empty subject and Focus as the source. Sessions exchange UUIDs, course and assignment UUID links, the study day, duration in seconds, subject and origin. A Focus run gets an ID when started and a manual entry gets an ID when its form opens. Multiple saves of that same record are idempotent. Two genuine sessions with the same date and duration remain distinct. Removing a session sends a deletion marker. A renamed subject follows the normal record conflict rules.

Study goals are individual revisions to Daily or Weekly, shared by UUID. A zero turns off the selected target. Use the most recent effective day on or before the requested day, then UTC timestamp, then UUID. Daily reports use the target in force on each day. Weekly reports use the target in force on the last day covered by the report. Each changes independently. A synced history entry contains a dated personal milestone or reflection. Deleting an entry is shared. The activity dates use the recorded calendar day. Quiz and exam timestamps appear in the local time zone, matching Exam Prep history.

A merge exchanges records, never counters, charts, predicted grades or achievement totals. After each merge the UI reads the combined records and rebuilds reports, streaks and automatic achievements. A milestone that only becomes possible after merging is visible on each workspace. Corrections can remove automatic achievements. Weekly reporting honors the local Sunday or Monday preference. Use the same calendar preference and reporting date when comparing reports. The time budget, forecast assumptions and selected report week are view controls.


## Local controls in v0.9.0

Only the manual Sync window can create invitations. When automatic sync is enabled, the listener checks the selected peer identity before sending a manifest or any coursework. It requires a matching private interface and the previously paired device. The default is off. Closing the app stops the listener. Opening Sync pauses the automatic listener and gives the user manual control over trusted devices. Automatic sync resumes on closing that dialog if enabled. A network change may require choosing the interface again.

A timer runs at the chosen interval plus a short random offset. A worker performs transfers. The Qt thread checks the current page and edit state before sharing and again before applying incoming changes. The UI briefly blocks input during that final write. Database snapshot validation protects against changes during a transfer. Unresolved conflict rows pause scheduled transfers until a manual sync resolves them.

The pending number counts locally changed records against the selected device's agreed digests, including deletion markers. Initial built-in board lanes are omitted. A single user action may change several records. The remote state is unknown until exchange. Last success changes only after a conflict-free local transaction. History retains 100 local entries with time, abbreviated peer ID, local nickname, mode, result and counts. A failed connection can leave the other side committed. Retry to confirm the common baseline.

Device keys, trust, connection settings, timestamps and history live beside the database in its private device folder. They stay off the network and outside database backup files. Display, alert and keyboard preferences are local database settings. They are included in backups. Restore clears baselines and disables the local schedule. Pairing alone never enables automatic transfers. Test coverage uses disposable workspaces on a single machine over loopback. Test actual Wi-Fi discovery and cross-platform behavior before relying on unattended transfers.
