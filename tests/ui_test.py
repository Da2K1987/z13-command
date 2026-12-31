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
import sensors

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
    # Like the real one, refuse a slow curve together with a high limit unless the profile is in use.
    saved = STATE["custom_profiles"].get(k.get("profile")) or {}
    slow = lambda points: any(p["pwm"] < 127 for p in points)
    if cmd == "fancurve":
        points = [dict(zip(("temp", "pwm"), map(int, p.split(":")))) for p in k["set"].split(",")]
        if (saved.get("tdp") or {}).get("pl1_spl", 0) > 75 and slow(points):
            raise hw.DaemonError("fancurve: below the minimum")
        STATE["custom_profiles"].setdefault(k["profile"], {"name": k["profile"]})["fan_curve"] = {"mode": 1, "points": points}
    elif cmd == "fancurve-reset":
        if (saved.get("tdp") or {}).get("pl1_spl", 0) > 75:
            raise hw.DaemonError("fancurve-reset: lower the limit first")
        saved.pop("fan_curve", None)
    elif cmd == "tdp" and int(k["pl1"]) > 75 and k["profile"] != STATE["profile"] and slow((saved.get("fan_curve") or {}).get("points", [])):
        raise hw.DaemonError("tdp: curve below the minimum")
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
sent = [k for c, k in got if c == "tdp"]
check("limits are clamped", sent[-1]["pl1"] == "80" and sent[-1]["force"], got)
own = lambda: STATE["custom_profiles"]["custom"]
b.applyCurve(full)
b.applyCurve(be.BUILTIN_CURVES["Standard"])
got = taken(b)
check("Standard replaces Full speed at 80 W", own()["fan_curve"]["points"][0] == {"temp": 20, "pwm": 3} and own()["tdp"]["pl1_spl"] == 80 and b._view()["fanFloor"], (got, own()))
b.setMode("balanced")
taken(b)
check("  other modes have no minimum", not b._view()["fanFloor"])
b.setMode("custom")
got = taken(b)
check("  80 W with that curve can be chosen again", STATE["profile"] == "custom" and own()["tdp"]["pl1_spl"] == 80, got)
b.resetCurve()
got = taken(b)
check("  and automatic fans work at 80 W", "fan_curve" not in own() and own()["tdp"]["pl1_spl"] == 80, got)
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
check("  and no separate mute buttons", not any(shows(win.contentItem(), x) for x in ("Mute mic", "Mute")))
icon = next(i for i in walk(win.contentItem()) if i.inherits("QQuickAbstractButton") and i.height() == 44 and i.isEnabled())
QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, middle(icon))
got = desk()
check("  tapping the speaker icon mutes", got == [("muted", True)], got)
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

# Every page at many sizes: nothing may leave the window, be cut short, or land outside its card.
STATE["lighting"]["mode"] = "breathe"  # shows both color editors
STATE["autoswitch"] = {"enabled": True, "ac": "", "battery": ""}
b._pool.submit(b._load).result()
wait(200)


def misfits():
    out = []
    for item in walk(win.contentItem()):
        text = str(item.property("text") or "")
        if not text or item.width() <= 0:
            continue
        left, right = item.mapToScene(QPointF(0, 0)).x(), item.mapToScene(QPointF(item.width(), 0)).x()
        if left < 0 or right > win.width() - 10 * win.property("zoom"):
            out.append(f"outside: {text[:30]}")
        elif item.property("truncated"):
            out.append(f"cut short: {text[:30]}")
    return sorted(set(out))


names = [("CPU", "Highest clock allowed", "MHz"), ("CPU", "Package power (RAPL)", "W"), ("CPU thread load", "Core 16, thread 2", "%"), ("Graphics", "Highest clock allowed", "MHz"),
         ("Graphics", "Borrowed memory used", "GB"), ("Memory", "Read speed", "MB/s"), ("Battery and power", "USB-C port 2 current", "A"), ("Drive: WD PC SN5000S SDEQTSJ-1T00-1002", "Temperature", "°C"),
         ("Network", "Wi-Fi temperature", "°C"), ("System board", "Chip SoC temperature", "°C"), ("System board", "Surface temperature", "°C"), ("Motion", "Acceleration X", "m/s²")]
wide = {"MHz": 5187, "MB/s": 65000, "%": 100, "m/s²": -19.61, "W": 120.55, "GB": 127.55}
b._on_readings([(g, [(n, *[wide.get(u, 88.88)] * 4, u) for g2, n, u in names if g2 == g]) for g in dict.fromkeys(g for g, _, _ in names)], 0)
for w, h, size in [(1120, 900, 100), (1280, 800, 75), (860, 700, 100), (800, 1280, 100), (690, 700, 100), (540, 900, 100),
                   (1024, 600, 125), (1707, 1067, 150), (1707, 1067, 200), (1000, 700, 200), (400, 320, 200)]:
    b.setUiSize(size)
    win.resize(w, h)
    bad = []
    for i, name in enumerate(("Dashboard", "Power", "Fans", "Lighting", "Memory", "Device", "Sensors")):
        win.setProperty("page", i)
        wait(120)
        bad += [f"{name} {m}" for m in misfits()]
        if (w, h) in ((540, 900), (400, 320)):
            shot(f"fit_{w}_{i}")
    bad += [] if shows(win.contentItem(), "65000 MB/s") else ["Sensors is empty"]
    check(f"{w}x{h} at {size}% fits", not bad, bad)
# The Sensors page, on made-up readings
fake = sensors.AllSensors()
fake.values = [("Fans", "CPU fan", 10, "RPM"), ("CPU", "Load", 5, "%"), ("CPU", "Broken", None, "V"), ("Fans", "CPU fan", 7, "RPM"), ("Odd chip", "X", 1, "V")]
for _name in ("_cpu", "_smu", "_chip", "_hwmon", "_memory", "_power", "_drives", "_network", "_motion"):
    setattr(fake, _name, lambda: ())
fake._cpu = lambda: iter(fake.values)


def broken():
    yield "CPU", "Before the fault", 1, "V"
    raise OSError


fake._chip = broken


def read_fake():
    fake.sample()
    return fake.report()


got = read_fake()
check("sensors are grouped in order, unknown ones last", [g for g, _ in got] == ["CPU", "Fans", "Odd chip"], got)
check("  a source that fails doesn't hide the others", [r[0] for r in got[0][1]] == ["Load", "Before the fault"], got)
check("  a sensor that never reports is left out, twins are kept", [r[0] for r in got[1][1]] == ["CPU fan", "CPU fan (2)"], got)
fake.values[0] = ("Fans", "CPU fan", 40, "RPM")
fake.sample()
fake.values[0] = ("Fans", "CPU fan", None, "RPM")
row = read_fake()[1][1][0]
check("  lowest, highest and average are kept through a gap", row == ("CPU fan", None, 10, 40, 25, "RPM"), row)
fake.reset()
fake.values[0] = ("Fans", "CPU fan", 20, "RPM")
row = read_fake()[1][1][0]
check("  and start over after a reset", row == ("CPU fan", 20, 20, 20, 20, "RPM"), row)
rate = sensors.Rates()
rate("a", 100)
wait(50)
check("  a counter that restarts gives no reading", rate("a", 5) is None and rate("new", 5) is None)
fake.values[0] = ("Fans", "CPU fan", 50, "RPM")
read_fake()
fake.values[0] = ("Fans", "CPU fan", 30, "RPM")
read_fake()
before = fake.report()
fake.reset("Fans", sensors.HIGH)
after = fake.report()
check("  one column of one component can be reset alone", before[1][1][0][2:5] == (20, 50, 100 / 3) and after[1][1][0][2:5] == (20, 30, 100 / 3) and after[0] == before[0], (before, after))
# The ryzen_smu driver's table, for a 12-core chip that leaves four of the 16 slots empty
import struct  # noqa: E402
smu_dir = tempfile.mkdtemp() + "/"
table = bytearray(3664)
for slot in range(16):
    if slot % 4 != 3:
        struct.pack_into("<f", table, 0xBD0 + 4 * slot, 0.9)
        struct.pack_into("<f", table, 0xC10 + 4 * slot, 50.0 + slot)
open(smu_dir + "pm_table", "wb").write(table)
chip = sensors.AllSensors()
chip.cores = [[n] for n in range(12)]
got = {}
for version in (hw.SMU_TABLE, 0x64010C):
    open(smu_dir + "pm_table_version", "wb").write(struct.pack("<I", version))
    with mock.patch.object(hw, "SMU", smu_dir):
        got[version] = [(n, v) for g, n, v, _ in chip._smu() if g == "CPU core temperatures"]
check("a 12-core chip's temperatures skip the unused slots", len(got[hw.SMU_TABLE]) == 12 and got[hw.SMU_TABLE][3] == ("Core 4", 54.0), got)
check("  an unknown table layout is ignored", got[0x64010C] == [], got)
with mock.patch.object(hw, "SMU", "/nonexistent/"):
    check("  and so is a missing driver", list(chip._smu()) == [])
check("  values are written with their unit", [sensors.text(*v) for v in ((None, "V"), (1.23456, "V"), (4812.0, "MB/s"), (-8.957, "m/s²"))] == ["–", "1.235 V", "4812 MB/s", "-8.96 m/s²"])
b._watch = False
b.setUiSize(100)
win.resize(1120, 900)
win.setProperty("page", 0)
wait(1600)  # let a reading already under way finish
b._on_readings([("CPU", [("Load", 5, 1, 9, 4, "%")]), ("Fans", [("CPU fan", 3000, 0, 5000, 2500, "RPM")])], 0)
# Core bars take their color from temperature
base = {**b._reader.sample(), "cores": [80.0, 20.0] * 16, "freqs": [3.0] * 32, "cpuTemp": 85.0}
heat = [45, 59.9, 60, 79.9, 80, 92.9, 93, 99] * 2
b._sampled.emit({**base, "coreTemps": heat})
wait(700)
shot("heat")
colors = lambda: [i.property("color").name() for i in walk(win.contentItem()) if i.objectName() == "load"]
want = ["#35c46a"] * 2 + ["#f2d024"] * 2 + ["#ff8a1f"] * 2 + ["#ff3355"] * 2
check("core bars go green, yellow, orange, then red", colors() == [c for c in want * 2 for _ in range(2)], colors())
bars = [i.height() / i.parentItem().height() for i in walk(win.contentItem()) if i.objectName() == "load"]
check("  and their height still shows load", {round(x, 2) for x in bars} == {0.8, 0.2}, bars)
b._sampled.emit({**base, "coreTemps": []})
wait(700)
check("  without the driver they follow the CPU's temperature", set(colors()) == {"#ff8a1f"} and shows(win.contentItem(), "overall temperature"), colors())
b._all_sensors = None
win.setProperty("page", 6)
b._watch = False
wait(200)
check("the Sensors page lists readings by component", all(shows(win.contentItem(), t) for t in ("CPU", "Fans", "3000 RPM", "5000 RPM", "2500 RPM", "4.0 %")))
b._on_readings([("CPU", [("Load", 6, 1, 9, 4, "%")]), ("Fans", [("CPU fan", 3100, 0, 5000, 2500, "RPM")])], 0)
wait(100)
check("  new values replace old ones", shows(win.contentItem(), "3100 RPM") and not shows(win.contentItem(), "3000 RPM"))
head = next(i for i in walk(win.contentItem()) if i.inherits("QQuickAbstractButton") and any(c.property("text") == "Fans" for c in walk(i)) and i.metaObject().indexOfProperty("on") < 0)
press(middle(head).x(), middle(head).y())
wait(150)
check("  a component can be closed", not shows(win.contentItem(), "3100 RPM") and shows(win.contentItem(), "6.0 %"))
press(middle(head).x(), middle(head).y())
wait(150)
check("  and opened again", shows(win.contentItem(), "3100 RPM"))
fake.values = [("Fans", "CPU fan", 40, "RPM")]
fake.reset()
fake._chip = lambda: ()
fake.sample()
fake.values = [("Fans", "CPU fan", 20, "RPM")]
fake.sample()
b._all_sensors = fake
b._show_readings()
wait(150)
column = lambda: b._groups[0]["model"]._rows[0]
label = lambda text: next(i for i in walk(win.contentItem()) if i.property("text") == text)
check("  the page follows the sensors", column() == ("CPU fan", "20 RPM", "20 RPM", "40 RPM", "30 RPM"), column())
was = column()
press(middle(label("Highest")).x(), middle(label("Highest")).y(), 150)
check("  clicking Highest resets only that column", column() == (*was[:3], "20 RPM", was[4]) and shows(win.contentItem(), "CPU fan"), (was, column()))
fake.values = [("Fans", "CPU fan", 30, "RPM")]
fake.sample()
b._show_readings()
wait(100)
press(middle(label("Lowest")).x(), middle(label("Lowest")).y(), 150)
press(middle(label("Average")).x(), middle(label("Average")).y(), 150)
check("  and so do Lowest and Average", column() == ("CPU fan", "30 RPM", "30 RPM", "30 RPM", "30 RPM"), column())
press(middle(label("Now")).x(), middle(label("Now")).y(), 150)
check("  Now still folds the component", not shows(win.contentItem(), "CPU fan"))
b.setUiSize(200)
win.resize(400, 320)
wait(200)
nav = [i for i in walk(win.contentItem()) if i.inherits("QQuickAbstractButton") and i.metaObject().indexOfProperty("on") >= 0]
check("the smallest window still reaches every page", len(nav) == 7 and all(middle(n).y() < win.height() for n in nav))
b.setUiSize(150)
win.resize(1500, 1000)
win.setProperty("page", 1)
wait(400)
taken(b)
root = win.contentItem()
while root.parentItem():
    root = root.parentItem()
for place in ("below", "above"):
    if place == "above":
        win.resize(1500, 950)
        wait(300)
    else:
        win.resize(1500, 1500)
        wait(300)
    drop = next(i for i in walk(win.contentItem()) if i.inherits("QQuickComboBox"))
    press(middle(drop).x(), middle(drop).y())
    shot("drop_" + place)
    entries = [i for i in walk(root) if i.inherits("QQuickItemDelegate")]
    ys = [middle(i).y() for i in entries]
    top, half = middle(drop).y(), drop.height() * 0.75
    near = min(abs(y - top) for y in ys) if ys else 999
    check(f"a drop-down opens {place}, next to its box", ys and near < half + 45 and all(0 < y < win.height() for y in ys)
          and (min(ys) > top if place == "below" else max(ys) < top), (top, ys))
    if len(entries) > 1:
        press(middle(entries[1]).x(), middle(entries[1]).y())
    got = taken(b)
    check("  and picks the entry that was tapped", ("autoswitch", {"enabled": True, "ac": "z13-silent", "battery": ""}) in got, got)
for size, (w, h) in ((200, (1707, 1067)), (150, (1280, 720)), (75, (1707, 1067)), (200, (500, 800))):
    b.setUiSize(size)
    fly.resize(w, h)
    QMetaObject.invokeMethod(fly, "toggle")
    wait(500)
    STATE["profile"] = "quiet"
    fly_tap("balanced")
    edge = [i.mapToScene(QPointF(i.width(), 0)).x() for i in walk(fly.contentItem()) if i.property("mode")]
    check(f"flyout at {size}% on {w}x{h}", STATE["profile"] == "z13-balanced" and max(edge) <= w, (STATE["profile"], edge))
    if len(sys.argv) > 1:
        fly.grabWindow().save(f"{sys.argv[1]}/fly_{size}_{w}.png")
    QMetaObject.invokeMethod(fly, "toggle")
    wait(400)
b.setUiSize(100)
b.stepUiSize(1)
b.stepUiSize(1)
up = b._cfg["uiSize"]
b.setUiSize(999)
check("size steps and limits", up == 125 and b._cfg["uiSize"] == 200)
b.setUiSize(100)
win.resize(1120, 900)
taken(b)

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
