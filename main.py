#!/usr/bin/python3
"""Z13 Command: control panel for the 2025 ASUS ROG Flow Z13."""
import os
import signal
import sys

from PySide6.QtCore import QMetaObject, QTimer, QUrl
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from backend import VERSION, Backend

HERE = os.path.dirname(os.path.realpath(__file__))
INSTANCE = f"z13-command-{os.getuid()}"


def load_ui(backend):
    engine = QQmlApplicationEngine()
    engine.warnings.connect(lambda errors: [print(e.toString(), file=sys.stderr, flush=True) for e in errors])
    engine.setOutputWarningsToStandardError(False)
    engine.rootContext().setContextProperty("backend", backend)
    for page in ("Main", "Flyout"):
        engine.load(QUrl.fromLocalFile(os.path.join(HERE, "qml", page + ".qml")))
    if len(engine.rootObjects()) != 2:
        sys.exit("The interface failed to load")
    return engine, engine.rootObjects()[0]


def main():
    if "--version" in sys.argv:
        print("Z13 Command", VERSION)
        return
    app = QApplication(sys.argv)
    app.setApplicationName("Z13 Command")
    app.setDesktopFileName("z13-command")
    icon = QIcon(os.path.join(HERE, "icon.svg"))
    app.setWindowIcon(icon)

    other = QLocalSocket()
    other.connectToServer(INSTANCE)
    if other.waitForConnected(300):
        return
    QLocalServer.removeServer(INSTANCE)
    server = QLocalServer()
    server.listen(INSTANCE)

    backend = Backend()
    engine, window = load_ui(backend)

    def show():
        window.show()
        window.raise_()
        window.requestActivate()

    def open_main():
        window.hide()  # a freshly mapped window gets focus; Wayland may refuse to raise an old one
        show()

    flyout = engine.rootObjects()[1]
    backend.buttonPressed.connect(lambda: QMetaObject.invokeMethod(flyout, "toggle"))
    backend.mainRequested.connect(open_main)
    server.newConnection.connect(lambda: (server.nextPendingConnection().close(), show()))
    in_tray = "--tray" in sys.argv
    # Started at login, it has to outlive its windows: the side button needs it.
    app.setQuitOnLastWindowClosed(not in_tray)

    def add_tray():
        """False while there is no tray. At login Plasma's may appear after this app has started."""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return False
        tray, menu = QSystemTrayIcon(icon, app), QMenu()
        menu.addAction("Quick controls", lambda: QMetaObject.invokeMethod(flyout, "toggle"))
        menu.addAction("Full controls", show)
        menu.addSeparator()
        for mode in ("silent", "balanced", "performance", "turbo", "custom"):
            menu.addAction(mode.capitalize(), lambda m=mode: backend.setMode(m))
        menu.addSeparator()
        menu.addAction("Quit", app.quit)
        tray.setContextMenu(menu)
        tray.setToolTip("Z13 Command")
        tray.activated.connect(lambda r: show() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        tray.show()
        app.setQuitOnLastWindowClosed(False)
        app.tray = tray, menu  # keep them alive
        return True

    if not add_tray():
        retry = QTimer(app, interval=2000)
        retry.timeout.connect(lambda: add_tray() and retry.stop())
        retry.start()
    if in_tray:
        backend.setVisible("main", False)
    else:
        show()
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    tick = QTimer()
    tick.timeout.connect(lambda: None)
    tick.start(1000)
    app.exec()
    os._exit(0)


if __name__ == "__main__":
    main()
