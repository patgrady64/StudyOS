"""Opt-in release checks; no downloads or execution of remote code."""
import json
import re
from urllib.parse import urlparse
from urllib.request import Request, urlopen


def version_tuple(value):
    match = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', value)
    if not match:
        raise ValueError('Expected a stable semantic version.')
    return tuple(map(int, match.groups()))


def release_url(repository):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
        raise ValueError('Enter a GitHub repository as owner/name.')
    if any(part in ('.', '..') for part in repository.split('/')):
        raise ValueError('Invalid repository.')
    return 'https://api.github.com/repos/' + repository + '/releases/latest'


def check(repository, current):
    url = release_url(repository)
    with urlopen(Request(url, headers={'Accept':'application/vnd.github+json','User-Agent':'StudyOS'}), timeout=8) as response:
        if urlparse(response.geturl()).hostname != 'api.github.com':
            raise ValueError('Unexpected update server.')
        raw = response.read(262145)
    if len(raw) > 262144:
        raise ValueError('Release response too large.')
    data = json.loads(raw)
    tag = data['tag_name']
    if data.get('draft') or data.get('prerelease') or version_tuple(tag) <= version_tuple(current):
        return None
    return tag, 'https://github.com/' + repository + '/releases/latest'


def show(window):
    from .qt import QtWidgets as W, QtCore as C, QtGui as G
    from . import __version__
    repo, ok = W.QInputDialog.getText(window, 'Check for updates', 'Public GitHub repository (owner/name):', text=window.store.get_setting('update_repository') or 'patgrady64/StudyOS')
    if not ok:
        return
    repo = repo.strip()
    try:
        release_url(repo)
        window.store.set_setting('update_repository', repo)
    except Exception as exc:
        W.QMessageBox.warning(window, 'Update check', str(exc)); return
    class Worker(C.QThread):
        result = C.Signal(object, str)
        def run(self):
            try:
                self.result.emit(check(repo, __version__), '')
            except Exception as exc:
                self.result.emit(None, str(exc))
    # Modal progress keeps the owning window alive until the bounded request finishes.
    dialog = W.QDialog(window)
    dialog.setWindowTitle('Checking for updates')
    layout = W.QVBoxLayout(dialog)
    layout.addWidget(W.QLabel('Checking GitHub…'))
    worker = Worker(dialog)
    result = []
    worker.result.connect(lambda value, error: result.append((value, error)))
    worker.finished.connect(dialog.accept)
    dialog.setWindowFlags(dialog.windowFlags() & ~C.Qt.WindowCloseButtonHint)
    dialog.reject = lambda: None
    worker.start()
    dialog.exec()
    worker.wait()
    if not result:
        return
    value, error = result[0]
    if error:
        W.QMessageBox.warning(window, 'Update check failed', error)
    elif value is None:
        W.QMessageBox.information(window, 'StudyOS', 'You have the latest stable release.')
    elif W.QMessageBox.question(window, 'Update available', f'StudyOS {value[0]} is available. Open the release page to download the installer? Back up your workspace and quit StudyOS before installing.') == W.QMessageBox.Yes:
        G.QDesktopServices.openUrl(C.QUrl(value[1]))
