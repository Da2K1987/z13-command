"""Started at login before the tray exists, the app must keep running when its windows close, then add its icon."""
import os
import sys
import tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.environ.get("Z13_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import QMetaObject, QTimer
from PySide6.QtWidgets import QApplication
import main

available, shown = [False], []


class FakeTray(main.QSystemTrayIcon):
    isSystemTrayAvailable = staticmethod(lambda: available[0])

    def show(self):
        shown.append(self)


main.QSystemTrayIcon = FakeTray
main.INSTANCE += f"-test-{os.getpid()}"
main.Backend = lambda real=main.Backend: real(threads=False)
load = main.load_ui


def load_ui(backend):
    engine, window = load(backend)
    flyout = engine.rootObjects()[1]
    for ms in (300, 900):  # open, then close
        QTimer.singleShot(ms, lambda: QMetaObject.invokeMethod(flyout, "toggle"))

    def report():
        ok = bool(shown) and not window.isVisible()
        if not ok:
            print("tray icons:", len(shown), "window visible:", window.isVisible())
        print("PASS" if ok else "FAIL", "still running after the flyout closed, and the tray icon was added late", flush=True)
        os._exit(not ok)
    QTimer.singleShot(2000, lambda: available.__setitem__(0, True))
    QTimer.singleShot(5000, report)
    return engine, window


main.load_ui = load_ui
sys.argv = ["z13-command", "--tray"]
real_exit = os._exit


def early(code):
    if sys._getframe(1).f_code.co_name == "main":
        print("FAIL the app quit by itself", flush=True)
        real_exit(1)
    real_exit(code)


os._exit = early
main.main()
