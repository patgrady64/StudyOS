"""Prefer the requested PySide6. Compatible PySide2 fallback for legacy systems/testing."""
try:
    from PySide6 import QtCore, QtGui, QtWidgets
    BINDING = "PySide6"
except ImportError:
    try:
        from PySide2 import QtCore, QtGui, QtWidgets
        BINDING = "PySide2"
    except ImportError as exc:
        raise ImportError("Install PySide6: python -m pip install -r requirements.txt") from exc
