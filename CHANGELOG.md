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
