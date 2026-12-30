"""Click through the interface against a fake z13ctl. Safe on any machine: ui_test.py [SHOT_DIR]"""
from unittest import mock
import copy
import os
import sys
import tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6 import QtQuick  # noqa: F401  registers QQuickWindow
from PySide6.QtCore import QEventLoop, QMetaObject, QPoint, QPointF, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import backend as be
import hardware as hw

STATE = {"profile": "quiet", "on_ac": True, "custom_profiles": {},
         "lighting": {"enabled": True, "mode": "static", "color": "FF0000", "color2": "0000FF", "speed": "normal", "brightness": 3},
         "tdp_limits": {"pl1": {"min": 28, "max": 80}, "pl2": {"min": 32, "max": 92}, "pl3": {"min": 45, "max": 93}}}
VALUES = {"batterylimit-get": "80", "paneloverdrive-get": "1", "bootsound-get": "0", "tdp-get": ""}
calls = []


def fake_call(cmd, **k):
    if cmd == "get-state":
        return {"ok": True, "state": copy.deepcopy(STATE)}
    if cmd in VALUES:
        return {"ok": True, "value": VALUES[cmd]}
    calls.append((cmd, k))
    if cmd == "profile":
        STATE["profile"] = k["set"]
    elif cmd == "profile-create":
        STATE["custom_profiles"][k["set"]] = {"name": k["set"]}
    elif cmd == "tdp":
        STATE["custom_profiles"].setdefault(k["profile"], {"name": k["profile"]})["tdp"] = {
            "pl1_spl": int(k["pl1"]), "pl2_sppt": int(k["pl2"]), "fppt": int(k["pl3"])}
    return {"ok": True}


hw.call = fake_call
hw.write_low_limits = lambda *w: calls.append(("low", w))
hw.write_low_curve = lambda points: calls.append(("fans", points))
hw.on_usb_c = lambda: False
import desktop  # noqa: E402
DESK = {"brightness": 60, "volume": 30, "muted": False, "mic": 80, "micMuted": False, "wifi": True, "bluetooth": False, "touchpad": True}
desktop.read = lambda: {**DESK, "airplane": not (DESK["wifi"] or DESK["bluetooth"])}
for _key, _name in [("brightness", "brightness"), ("volume", "volume"), ("mic", "mic"), ("muted", "muted"), ("micMuted", "mic_muted"),
                    ("wifi", "wifi"), ("bluetooth", "bluetooth"), ("touchpad", "touchpad")]:
    setattr(desktop, "set_" + _name, lambda v, k=_key: (calls.append((k, v)), DESK.update({k: v})))
VRAM = {"supported": True, "path": "", "active": 48, "next": 48, "installed": 64,
        "options": [{"index": 2, "gb": 2}, {"index": 3, "gb": 4}, {"index": 4, "gb": 8}, {"index": 5, "gb": 16}, {"index": 6, "gb": 32}]}
real_vram_info = hw.vram_info
hw.vram_info = lambda: dict(VRAM)


def fake_request(index):
    calls.append(("vram", index))
    VRAM["next"] = next(o["gb"] for o in VRAM["options"] if o["index"] == index)
    return VRAM["next"]


hw.request_vram = fake_request
be.CONFIG = tempfile.mkdtemp()
real_read = hw.read
board = "GZ302EA"
hw.read = lambda p, d=None: board if p.endswith("board_name") else real_read(p, d)
from main import load_ui

failed = 0


def check(name, ok, info=""):
    global failed
    failed += not ok
    print("PASS" if ok else "FAIL", name, info if not ok else "", flush=True)


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def taken(b):
    b._pool.submit(lambda: None).result()
    wait(50)
    out = calls[:]
    calls.clear()
    return out


app = QApplication([])
b = be.Backend(threads=False)
engine, win = load_ui(b)
fly = engine.rootObjects()[1]
problems = []
engine.warnings.connect(lambda errors: problems.extend(e.toString() for e in errors))
fly.resize(1707, 1067)
b._on_sample(b._reader.sample())


def click(x, y, ms=400):
    QTest.mouseClick(fly, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
    wait(ms)


def find(item, text):
    if item.isVisible() and item.property("text") == text and item.inherits("QQuickAbstractButton"):
        return item
    return next((f for f in (find(c, text) for c in item.childItems()) if f), None)


def shows(item, text):
    return item.isVisible() and (text in str(item.property("text")) or any(shows(c, text) for c in item.childItems()))


def walk(item):
    if item.isVisible():
        yield item
        for child in item.childItems():
            yield from walk(child)


def middle(item, part=0.5):
    return item.mapToScene(QPointF(item.width() * part, item.height() / 2)).toPoint()


def fly_tap(label):
    """Click the flyout button whose accessible label, text or glyph matches."""
    button = next(i for i in walk(fly.contentItem()) if i.inherits("QQuickAbstractButton") and label in (i.property("text"), i.property("label"), i.property("mode")))
    if button.isEnabled():
        click(middle(button).x(), middle(button).y())


def sliders(window):
    return [i for i in walk(window.contentItem()) if i.inherits("QQuickSlider")]


win.show()
wait(500)
check("starting changes nothing", taken(b) == [])
for i in range(6):
    win.setProperty("page", i)
    wait(300)
check("browsing pages changes nothing", taken(b) == [])
info = b.systemInfo()
check("system information is filled in", len(info) == 4 and all(v for _, rows in info for _, v in rows), info)
QMetaObject.invokeMethod(fly, "toggle")
wait(600)
fly_tap("silent")
check("Silent tile", STATE["profile"] == "z13-silent" and STATE["custom_profiles"]["z13-silent"]["tdp"]["pl1_spl"] == 35, taken(b))
taken(b)
heading = next(i for i in walk(fly.contentItem()) if i.property("text") == "Custom TDP")
click(middle(heading).x(), middle(heading).y())
got = taken(b)
check("Custom card applies the saved limit", STATE["profile"] == "custom" and got[0][1]["pl1"] == "45", got)
b._run(b._do_custom, 15, 15, 15)
got = taken(b)
check("15 W uses the low-power path", ("low", (15, 15, 15)) in got and STATE["profile"] == "quiet" and b._mode() == "custom", got)
full = be.BUILTIN_CURVES["Full speed"]
b.applyCurve(full)
got = taken(b)
check("a fan curve reaches the fans below 28 W", got == [("fans", full), ("low", (15, 15, 15))] and b._view()["curve"] == full, got)
b._reapply_low(0)
got = taken(b)
check("  and is restored with the limit after sleep", got == [("fans", full), ("low", (15, 15, 15))], got)
b.resetCurve()
got = taken(b)
check("  and can go back to automatic", got == [("fans", []), ("low", (15, 15, 15))] and b._view()["curve"] == [], got)
check("every curve covers a cold chip", all(be.curve_to_wire(c).startswith("20:") for c in [*be.BUILTIN_CURVES.values(), [[48, 5]] + full[1:]]))
b._run(b._do_custom, 200, 200, 200)
got = taken(b)
check("limits are clamped", got[0][1]["pl1"] == "80" and got[0][1]["force"], got)
taken(b)
desk = lambda: (b._desk_pool.submit(lambda: None).result(), wait(100), taken(b))[2]
b._poll_desk()
wait(200)
for label, want in [("Wi-Fi", [("wifi", False)]), ("Wi-Fi", [("wifi", True)]), ("Bluetooth", [("bluetooth", True)]), ("Touchpad", [("touchpad", False)]),
                    ("Touchpad", [("touchpad", True)]), ("Mic", [("micMuted", True)]), ("Mic", [("micMuted", False)])]:
    fly_tap(label)
    got = desk()
    check(f"flyout {label} {'on' if want[0][1] else 'off'}", got == want, got)
b.setSwitch("bluetooth", False)
desk()
fly_tap("Airplane")
got = desk()
check("airplane mode turns both radios off", got == [("wifi", False), ("bluetooth", False)] and b._desk["airplane"], got)
fly_tap("Airplane")
got = desk()
check("  and brings back only Wi-Fi, which was on", got == [("wifi", True)] and not b._desk["airplane"], got)
bars = sliders(fly)
check("flyout sliders show the real levels", [round(s.property("value")) for s in bars[1:]] == [60, 30, 80], [s.property("value") for s in bars])
for bar, key in zip(bars[1:], ("brightness", "volume", "mic")):
    click(middle(bar).x(), middle(bar).y())
    got = desk()
    check(f"  dragging {key}", len(got) >= 1 and all(k == key for k, _ in got) and 45 <= got[-1][1] <= 57, got)
DESK["volume"] = 12  # changed by a volume key, for example
wait(700)
b._poll_desk()
wait(200)
check("  a change made elsewhere shows up", round(sliders(fly)[2].property("value")) == 12)
desk()
click(400, 400)
check("tapping outside closes the flyout", not fly.isVisible())
if len(sys.argv) > 1:
    win.setProperty("page", 0)
    wait(400)
    win.grabWindow().save(sys.argv[1] + "/ui.png")

win.setProperty("page", 0)
wait(400)
check("the dashboard has the sliders and no power modes", len(sliders(win)) == 3 and not shows(win.contentItem(), "Balanced"))
win.setProperty("page", 1)
wait(400)
check("the Power page keeps the power modes", shows(win.contentItem(), "Balanced"))
win.setProperty("page", 0)
wait(400)


def press(x, y, ms=400):
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
    wait(ms)


win.setProperty("page", 4)
wait(400)


def tap(text):
    """Click a visible button by its label; False if it isn't there or is disabled."""
    button = find(win.contentItem(), text)
    if not button or not button.isEnabled():
        return False
    center = button.mapToScene(QPointF(button.width() / 2, button.height() / 2)).toPoint()
    press(center.x(), center.y())
    return True


def shot(name):
    if len(sys.argv) > 1:
        win.grabWindow().save(f"{sys.argv[1]}/{name}.png")


check("choosing a size asks for nothing yet", tap("32 GB") and taken(b) == [] and find(win.contentItem(), "Set 32 GB for next restart"))
shot("memory_pick")
ok = tap("Set 32 GB for next restart")
wait(400)
check("32 GB is requested by its BIOS index", ok and taken(b) == [("vram", 6)] and b._view()["vram"]["next"] == 32)
shot("memory_set")

# The three trims, read by the real code from made-up BIOS files. The 32 and 128 GB lists are guesses.
LIST = ["Minimum (512 MB)", " (1 GB)", " (2 GB)", " (4 GB)", " (8 GB)", "Medium (16 GB)", "High (32 GB)"]
for installed, active, chosen, names, expect, nxt in [
        (32, 0.5, 0, LIST, [0.5, 2, 4, 8, 16], 0.5),
        (32, 4, 1, LIST, [1, 2, 4, 8, 16], 1),
        (64, 48, 7, LIST, [2, 4, 8, 16, 32], 48),
        (128, 2, 2, LIST + [" (48 GB)", " (64 GB)", " (96 GB)"], [2, 4, 8, 16, 32, 48, 64, 96], 2),
        (128, 96, 9, LIST + [" (64 GB)"], [2, 4, 8, 16, 32, 64], 96)]:
    root = tempfile.mkdtemp()
    os.makedirs(root + "/uma")
    for name, text in {"uma/carveout": chosen, "uma/carveout_options": "\n".join(f"{i}: {n}" for i, n in enumerate(names)),
                       "mem_info_vram_total": int(active * 2**30)}.items():
        with open(f"{root}/{name}", "w") as f:
            f.write(str(text))
    ram = int((installed - active) * 0.98 * 1048576)
    with mock.patch.object(hw.glob, "glob", lambda p: [root + "/uma/carveout"]), \
            mock.patch.object(hw, "read", lambda p, d=None: f"MemTotal: {ram} kB" if p == "/proc/meminfo" else real_read(p, d)):
        got = real_vram_info()
    sizes = [o["gb"] for o in got["options"]]
    check(f"{installed} GB tablet with {active} GB video memory",
          (sizes, got["active"], got["next"], got["installed"]) == (expect, active, nxt, installed), got)
    VRAM.clear()
    VRAM.update(got)
    win.setProperty("page", 0)
    b._pool.submit(b._load).result()
    wait(200)
    win.setProperty("page", 4)
    wait(400)
    warned = shows(win.contentItem(), "can't return")
    check("  warns only if the current size isn't listed", warned == (active not in expect))
    label = f"{expect[-1]} GB"
    check(f"  its largest size can be picked", tap(label) and find(win.contentItem(), f"Set {label} for next restart"))
    shot(f"memory_{installed}_{active}")
taken(b)

win.setProperty("page", 5)
wait(400)


def scroller(item):
    if item.isVisible() and item.inherits("QQuickFlickable") and item.property("contentHeight") > item.height():
        return item
    return next((f for f in map(scroller, item.childItems()) if f), None)


flick = scroller(win.contentItem())
flick.setProperty("contentY", flick.property("contentHeight") - flick.height())
wait(200)


def offline():
    raise OSError("offline")


LSBLK = {"blockdevices": [
    {"name": "zram0", "type": "disk", "size": 5e10, "mountpoints": ["[SWAP]"]},
    {"name": "mmcblk9", "type": "disk", "size": 1023871549440, "tran": "mmc", "children": [{"name": "a", "mountpoints": ["/mnt/sd"], "fssize": 1000e9, "fsavail": 50e9}]},
    {"name": "sda", "model": "Stick", "type": "disk", "size": 64e9, "tran": "usb", "children": [{"name": "b", "mountpoints": [None]}]},
    {"name": "sdb", "model": "Empty reader", "type": "disk", "size": 0, "tran": "usb"},
    {"name": "nvme0n1", "model": "Fast SSD", "type": "disk", "size": 1024e9, "tran": "nvme", "children": [
        {"name": "c", "mountpoints": ["/boot"], "fssize": 4e9, "fsavail": 3e9},
        {"name": "d", "mountpoints": [None], "children": [{"name": "crypt", "mountpoints": ["/home", "/"], "fssize": 1000e9, "fsavail": 400e9}]}]}]}
with mock.patch.object(hw.subprocess, "run", lambda *a, **k: mock.Mock(stdout=__import__("json").dumps(LSBLK))):
    got = hw.drives()
check("drives, cards, encryption and unmounted drives", [(d["name"], d["kind"], d["size"], d["free"]) for d in got] == [
    ("Fast SSD", "SSD", "1 TB", "400 GB"), ("SD card", "SD card", "1 TB", "50 GB"), ("Stick", "USB drive", "64 GB", "")], got)
b._on_drives(got)
wait(200)
check("  are shown", all(shows(win.contentItem(), x) for x in ("Fast SSD", "400 GB free", "50 GB free", "Not mounted")))
check("the version is shown", shows(win.contentItem(), "Z13 Command " + be.VERSION))
newer = be.VERSION + ".1"
for label, answer, text in [("a newer release is offered", lambda: newer, f"Version {newer} is available"),
                            ("10 is newer than 9", lambda: be.VERSION.rpartition(".")[0] + ".10", ".10 is available"),
                            ("the same release is current", lambda: be.VERSION, "latest version"),
                            ("an older release is not offered", lambda: "1.0.0", "latest version"),
                            ("being offline is explained", offline, "Couldn't check")]:
    hw.latest_release = answer
    ok = tap("Check for updates")
    wait(200)
    check(label, ok and shows(win.contentItem(), text) and bool(find(win.contentItem(), "View update")) == ("available" in text), b._update)
    shot("about_" + b._update["state"])
check("checking for updates changes nothing", taken(b) == [])

b._board = "GA403"
b.stateChanged.emit()
b.setMode("turbo")
check("untested device: controls blocked", taken(b) == [])
if len(sys.argv) > 1:
    win.setProperty("page", 0)
    wait(400)
    win.grabWindow().save(sys.argv[1] + "/untested.png")
b.acceptBoard()
b.setMode("turbo")
check("untested device: allowed after consent", taken(b) != [] and STATE["profile"] == "z13-turbo")
check("no interface errors", not problems, "\n".join(problems))
print("all passed" if not failed else f"{failed} failed", flush=True)
os._exit(failed)
