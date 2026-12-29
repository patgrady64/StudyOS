# StudyOS 1.0.0 — desktop release candidate

## Build and install
Use Python 3.12 on each target OS. Run `python -m pip install -r requirements.txt pyinstaller`, then `python -m unittest discover -s tests -v` and `python packaging/build.py`. On Windows install Inno Setup 6 and compile `packaging/StudyOS.iss` with ISCC. On macOS open the DMG in dist and drag StudyOS into Applications. On Windows run the installer in dist. Builds are unsigned until signing and notarization are configured; do not distribute them as verified production binaries yet.

GitHub Actions: push the source to your repository, open Actions → Desktop build and validation → Run workflow. Download each artifact after all jobs succeed. Publish a GitHub release manually only after the checklist below passes. Tag v1.0.0 when ready. Help → Check for updates accepts your public repository owner/name and checks the latest stable release on demand. No automatic installation or account token is used.

## Release gates (not yet certified)
- [ ] All automated tests pass on macOS Intel, Apple Silicon and Windows x64.
- [ ] Install on clean machines without Python; launch, reopen, sample workspace, offline guide, file preview and export.
- [ ] Back up an existing v0.9 workspace and verify upgrade retains all data. Test older schema migration on copies.
- [ ] Pair two physical desktops on a trusted LAN; sync in both directions, compare records and attachments.
- [ ] Disconnect mid-transfer, retry, verify no duplicates or lost data; test conflicting edits and preserve both drafts.
- [ ] Verify wrong pairing code, revoked peer, tampered payload and corrupted backup are rejected.
- [ ] Restore verified backup and compare record counts and attachment hashes.
- [ ] Verify platform data locations match existing source installs before using real coursework.
- [ ] Sign Windows installer; sign and notarize macOS app and DMG; verify signatures and publish SHA-256 checksums.
- [ ] Publish GitHub release and PGDevHouse product page with real download URLs.

Existing schema 8 and sync protocol are retained. Android is not included. Keep a separate backup before upgrading. Do not run source and packaged versions against the same workspace concurrently.

## v1.1.0 local Mac updates
Quit StudyOS, back up your workspace from Settings, then run `bash Update-StudyOS.command` from the checkout. This builds the current source (including uncommitted changes), verifies the bundle signature and replaces `/Applications/StudyOS.app`, retaining the previous bundle. It does not pull Git changes or alter the workspace database. Settings → Software Updates checks GitHub and opens the release page; downloading and installing published releases is manual. Publish tested installers manually as before.
