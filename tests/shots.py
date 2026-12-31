"""Render every page offscreen (read-only) for visual checks: shots.py OUTDIR"""
import os
import sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6 import QtQuick  # noqa: F401  registers QQuickWindow
from PySide6.QtCore import QEventLoop, QMetaObject, QTimer
from PySide6.QtWidgets import QApplication
from backend import Backend
from main import load_ui



def wait(ms):
    """wait holds the GIL, which would starve the sensor thread."""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


app = QApplication([])
b = Backend()
engine, win = load_ui(b)
win.resize(1120, 900)
win.show()
wait(6000)
for i, name in enumerate(["dashboard", "power", "fans", "lighting", "memory", "device", "sensors"]):
    win.setProperty("page", i)
    wait(3000 if name == "sensors" else 700)
    win.grabWindow().save(f"{sys.argv[1]}/{name}.png")
fly = engine.rootObjects()[1]
fly.resize(1707, 1067)
QMetaObject.invokeMethod(fly, "toggle")
wait(900)
fly.grabWindow().save(f"{sys.argv[1]}/flyout.png")
os._exit(0)
