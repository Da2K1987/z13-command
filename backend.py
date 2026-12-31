"""Application state and actions exposed to QML."""
import json
import os
import select
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import Property, QAbstractListModel, QObject, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtDBus import QDBusConnection, QDBusInterface
from PySide6.QtGui import QDesktopServices, QOffscreenSurface, QOpenGLContext

import desktop
import hardware as hw
import sensors

VERSION = "1.3.1"
UI_SIZES = (75, 90, 100, 110, 125, 150, 175, 200)  # %, on top of the system's own scaling
CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "z13-command")
AUTOSTART = os.path.join(os.path.dirname(CONFIG), "autostart", "z13-command.desktop")
# mode: (daemon profile, firmware profile underneath, (sustained, 2-minute boost, 10-second boost) W)
# The 2-minute boost equals the sustained limit on purpose: with it higher, a long
# load settles above the sustained figure (35/50 W measured 43 W after 4 minutes).
MODES = {
    "silent": ("z13-silent", "quiet", (35, 35, 45)),
    "balanced": ("z13-balanced", "balanced", (40, 40, 55)),
    "performance": ("z13-performance", "balanced", (45, 45, 65)),
    "turbo": ("z13-turbo", "performance", (60, 60, 80)),
}
TURBO_USB_C = (50, 50, 65)  # 60 W drained the battery on a 90 W dock; 45 W charged it
FLOOR_WATTS = 75  # above this z13ctl keeps the fans at 50% or more, rising to 100% at 80 °C
BY_PROFILE = {p: m for m, (p, _, _) in MODES.items()}
FIRMWARE_WATTS = {"quiet": 40, "balanced": 52, "performance": 70}
# Points are [temperature °C, fan %].
BUILTIN_CURVES = {
    "Quiet": [[30, 0], [55, 8], [62, 14], [68, 22], [74, 32], [80, 45], [87, 65], [95, 100]],
    "Standard": [[30, 1], [53, 9], [57, 12], [60, 17], [65, 27], [70, 35], [76, 45], [88, 80]],
    "Cool": [[30, 15], [48, 25], [55, 35], [62, 45], [68, 58], [74, 72], [80, 88], [86, 100]],
    "Full speed": [[30, 100], [40, 100], [50, 100], [60, 100], [70, 100], [80, 100], [90, 100], [100, 100]],
}


def curve_to_wire(points):
    return ",".join(f"{int(t)}:{round(p * 255 / 100)}" for t, p in hw.anchored(points))


def from_left(points):
    """The curve as the editor draws it, with the first point at its left edge (30 °C)."""
    return [[30, points[0][1]], *points[1:]] if points else []


def mode_watts(mode):
    return TURBO_USB_C if mode == "turbo" and hw.on_usb_c() else MODES[mode][2]


def gl_version():
    """OpenGL version string; it's the portable way to learn the Mesa version."""
    surface, context = QOffscreenSurface(), QOpenGLContext()
    surface.create()
    if not (context.create() and context.makeCurrent(surface)):
        return ""
    version = context.functions().glGetString(0x1F02) or ""
    context.doneCurrent()
    return version


def launcher():
    """Absolute path to start the app with; ~/.local/bin may not be on the login PATH."""
    return shutil.which("z13-command") or os.path.join(os.path.dirname(os.path.realpath(__file__)), "main.py")


class Readings(QAbstractListModel):
    """One component's rows on the Sensors page. Only values that changed are sent to the page."""
    ROLES = ("name", "now", "low", "high", "mean")

    def __init__(self, rows, parent=None):
        super().__init__(parent)
        self._rows = self._text(rows)

    @staticmethod
    def _text(rows):
        return [(name, *(sensors.text(v, unit) for v in values)) for name, *values, unit in rows]

    def rowCount(self, parent=None):
        return 0 if parent and parent.isValid() else len(self._rows)

    def roleNames(self):
        return {Qt.ItemDataRole.UserRole + i: r.encode() for i, r in enumerate(self.ROLES)}

    def data(self, index, role=0):
        i = role - Qt.ItemDataRole.UserRole
        return self._rows[index.row()][i] if index.isValid() and 0 <= i < len(self.ROLES) else None

    def show(self, rows):
        new, old = self._text(rows), self._rows
        if [r[0] for r in new] != [r[0] for r in old]:
            self.beginResetModel()
            self._rows = new
            self.endResetModel()
            return
        self._rows = new
        for i, (a, b) in enumerate(zip(old, new)):
            if a != b:
                self.dataChanged.emit(self.index(i), self.index(i))


class Backend(QObject):
    sensorsChanged = Signal()
    readingsChanged = Signal()
    _readingsRead = Signal()
    stateChanged = Signal()
    toast = Signal(str, bool)
    updateChanged = Signal()
    deskChanged = Signal()
    uiSizeChanged = Signal()
    drivesChanged = Signal()
    _drivesRead = Signal(list)
    _deskRead = Signal(dict, float)
    _deskDone = Signal()
    buttonPressed = Signal()
    mainRequested = Signal()
    _sampled = Signal(dict)
    _loaded = Signal(dict, str)

    def __init__(self, threads=True):
        super().__init__()
        self._path = os.path.join(CONFIG, "settings.json")
        self._update = {"state": "", "version": ""}
        self._desk = {}
        self._drives, self._reading_drives = [], False
        self._drivesRead.connect(self._on_drives)
        self._desk_pool = ThreadPoolExecutor(1)  # apart from _pool, so sliders never wait for a mode change
        self._desk_jobs, self._desk_lock, self._desk_changed = {}, threading.Lock(), 0.0
        self._deskRead.connect(self._on_desk)
        self._deskDone.connect(lambda: QTimer.singleShot(400, self._poll_desk))
        self._desk_timer = QTimer(self, interval=1500)
        self._desk_timer.timeout.connect(self._poll_desk)
        self._cfg = {"custom": [45, 45, 45], "low": False, "lowCurve": [], "curves": {}, "uiSize": 100}
        try:
            with open(self._path) as f:
                self._cfg.update(json.load(f))
        except (OSError, ValueError):
            pass
        self._sensors, self._history = {}, {k: [] for k in ("cpu", "gpu", "cpuTemp", "power")}
        self._state, self._error = {}, ""
        self._all_sensors, self._watch = None, False
        self._groups, self._readings_since = [], ""
        self._readingsRead.connect(self._show_readings)
        self._visible = threading.Event()
        self._visible.set()
        self._shown = set()
        self._own_action = 0.0
        self._resumed = 0.0
        self._reapply_pending = False
        self._recheck_pending = False
        self._reader = hw.Sensors()
        self._pool = ThreadPoolExecutor(1)
        self._sampled.connect(self._on_sample)
        self._loaded.connect(self._on_loaded)
        self._info = None
        self._board = hw.read("/sys/class/dmi/id/board_name", "unknown")
        if self._allowed():
            self._run(self._restore_low)
            self._run(self._sync_base)
        else:
            self._pool.submit(self._load)
        if threads:
            for target in (self._sensor_loop, self._event_loop, self._policy_loop):
                threading.Thread(target=target, daemon=True).start()

    # --- plumbing -----------------------------------------------------------
    def _save(self):
        os.makedirs(CONFIG, exist_ok=True)
        tmp = self._path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self._cfg, f, indent=2)
        os.replace(tmp, self._path)

    def _allowed(self):
        """Limits and fan rules were only checked on the 2025 Flow Z13 (GZ302)."""
        return self._board.startswith("GZ302") or self._cfg.get("accepted_board") == self._board

    @Slot()
    def acceptBoard(self):
        self._cfg["accepted_board"] = self._board
        self._save()
        self.stateChanged.emit()

    def _run(self, fn, *args, done=""):
        """Run a hardware action off the UI thread; actions never overlap."""
        def job():
            self._own_action = time.monotonic()
            try:
                if not self._allowed():
                    raise hw.DaemonError(f"This device ({self._board}) hasn't been tested. Open full controls to continue")
                fn(*args)
                if done:
                    self.toast.emit(done, False)
            except (hw.DaemonError, OSError, ValueError) as e:
                self.toast.emit(str(e), True)
            finally:
                self._own_action = time.monotonic()
            self._load()
        return self._pool.submit(job)

    def _load(self):
        try:
            state = hw.call("get-state")["state"]
            # get-state only reports these once they were set through the daemon.
            for key, cmd in (("battery_limit", "batterylimit-get"), ("panel_overdrive", "paneloverdrive-get"),
                             ("boot_sound", "bootsound-get")):
                try:
                    state[key] = int(hw.call(cmd)["value"])
                except (hw.DaemonError, KeyError, ValueError):
                    pass
            self._loaded.emit(state, "")
        except hw.DaemonError as e:
            self._loaded.emit({}, str(e))

    def _on_loaded(self, state, error):
        self._state, self._error = state, error
        self.stateChanged.emit()

    def _on_sample(self, s):
        self._sensors = s
        for k, values in self._history.items():
            values.append(s[k])
            del values[:-90]
        self.sensorsChanged.emit()

    def _sensor_loop(self):
        n = 0
        while True:
            self._visible.wait()
            self._sampled.emit(self._reader.sample())
            if self._watch and "main" in self._shown:
                self._read_all()
            n += 1
            if n % 10 == 0:
                self._pool.submit(self._load)
            time.sleep(1)

    def _read_all(self):
        """Read every sensor for the Sensors page. Runs on the sensor thread only."""
        if not self._all_sensors:
            reader = sensors.AllSensors()
            reader.sample()  # speeds and loads need two readings
            time.sleep(0.3)
            self._all_sensors = reader
        self._all_sensors.sample()
        self._readingsRead.emit()

    def _show_readings(self):
        self._on_readings(self._all_sensors.report(), self._all_sensors.since)

    def _on_readings(self, groups, since):
        since = time.strftime("%H:%M:%S", time.localtime(since))
        same = [g["name"] for g in self._groups] == [name for name, _ in groups]
        if same:
            for group, (_, rows) in zip(self._groups, groups):
                group["model"].show(rows)
        else:
            old = self._groups
            self._groups = [{"name": name, "model": Readings(rows, self)} for name, rows in groups]
            for group in old:
                group["model"].deleteLater()
        if not same or since != self._readings_since:
            self._readings_since = since
            self.readingsChanged.emit()

    @Slot()
    def watchReadings(self):
        """The Sensors page was opened. Reading then goes on while the main window is open."""
        self._watch = True

    @Slot()
    def resetReadings(self):
        if self._all_sensors:
            self._all_sensors.reset()
            self._show_readings()

    @Slot(str, int)
    def resetColumn(self, group, column):
        """Start one component's lowest (0), highest (1) or average (2) over."""
        if self._all_sensors:
            self._all_sensors.reset(group, column)
            self._show_readings()

    def _event_loop(self):
        while True:
            try:
                for event in hw.subscribe():
                    if event == "gui-toggle":
                        self.buttonPressed.emit()
                        continue
                    if event == "power-source":
                        self._queue_reapply(2)
                        self._run(self._sync_base)
                    self._pool.submit(self._external_change)
            except (OSError, ValueError):
                pass
            time.sleep(5)

    def _policy_loop(self):
        """Re-apply a low limit when the firmware resets it (profile write, resume)."""
        files = []
        for p in ("/sys/firmware/acpi/platform_profile", hw.PPT_DIR + "/throttle_thermal_policy"):
            try:
                files.append(open(p))
            except OSError:
                pass
        poller = select.poll()
        for f in files:
            f.read()
            poller.register(f, select.POLLPRI | select.POLLERR)
        offset = hw.suspend_offset()
        while True:
            fired = poller.poll(3000)
            for f in files:
                f.seek(0)
                f.read()
            now = hw.suspend_offset()
            if now - offset > 1:
                self._resumed = time.monotonic()
                self._queue_reapply(10)
            elif fired:
                self._queue_reapply(1)
            offset = now

    # --- low power (below the daemon's minimum) -------------------------------
    def _set_low(self, on):
        if self._cfg["low"] != on:
            self._cfg["low"] = on
            self._save()

    def _write_low(self):
        hw.write_low_curve(self._cfg["lowCurve"])  # first, because it can reset the limits
        hw.write_low_limits(*self._cfg["custom"])

    def _queue_reapply(self, delay):
        """Firmware changes arrive in bursts; one pending re-apply covers them all."""
        if self._cfg["low"] and not self._reapply_pending:
            self._reapply_pending = True
            self._pool.submit(self._reapply_low, delay)

    def _reapply_low(self, delay):
        time.sleep(delay)
        self._reapply_pending = False
        if not self._cfg["low"]:
            return
        try:
            if hw.call("get-state")["state"].get("profile") == "quiet":
                self._write_low()
        except (hw.DaemonError, OSError) as e:
            self.toast.emit(f"Couldn't restore the {self._cfg['custom'][0]} W limit: {e}", True)

    def _restore_low(self):
        if self._cfg["low"]:
            if hw.call("get-state")["state"].get("profile") == "quiet":
                self._write_low()
            else:
                self._set_low(False)

    def _recheck(self):
        self._recheck_pending = False
        self._external_change()

    def _external_change(self):
        """Another tool changed the mode, so the low limit is no longer wanted."""
        now = time.monotonic()
        # Our own writes and a resume cause events too, so look again once those settle.
        wait = max(self._own_action + 3, self._resumed + 30) - now
        if self._cfg["low"] and wait > 0:
            if not self._recheck_pending:
                self._recheck_pending = True
                timer = threading.Timer(wait + 0.2, lambda: self._pool.submit(self._recheck))
                timer.daemon = True
                timer.start()
        elif self._cfg["low"]:
            try:
                profile = hw.call("get-state")["state"].get("profile")
            except hw.DaemonError:
                return
            if profile != "quiet":
                self._set_low(False)
                # Our limit or curve may have been written just after the other tool's
                # change, so select its mode again to clear them.
                try:
                    if profile in BY_PROFILE:
                        self._do_mode(BY_PROFILE[profile])
                    else:
                        hw.call("profile", set=profile)
                except (hw.DaemonError, OSError) as e:
                    self.toast.emit(str(e), True)
        self._load()

    # --- power modes ----------------------------------------------------------
    def _limits(self):
        l = hw.call("get-state")["state"].get("tdp_limits")
        if not l:
            raise hw.DaemonError("This kernel exposes no power limit controls")
        return l

    def _ensure_mode(self, mode):
        profile, watts = MODES[mode][0], mode_watts(mode)
        state = hw.call("get-state")["state"]
        saved = state.get("custom_profiles", {}).get(profile)
        if saved is None:
            hw.call("profile-create", set=profile)
        l = state.get("tdp_limits") or {}
        want = [min(w, l.get(k, {}).get("max", w)) for w, k in zip(watts, ("pl1", "pl2", "pl3"))]
        tdp = (saved or {}).get("tdp") or {}
        if [tdp.get("pl1_spl"), tdp.get("pl2_sppt"), tdp.get("fppt")] != want:
            self._send_tdp(profile, *want)

    def _sync_base(self):
        """Match Turbo to the charger and restore the firmware profile under the active mode."""
        state = hw.call("get-state")["state"]
        mode = BY_PROFILE.get(state.get("profile"))
        if MODES["turbo"][0] in state.get("custom_profiles", {}):
            self._ensure_mode("turbo")  # its limit depends on the charger
        if mode and hw.read("/sys/firmware/acpi/platform_profile") != MODES[mode][1]:
            self._do_mode(mode)

    @staticmethod
    def _send_tdp(profile, pl1, pl2, pl3):
        hw.call("tdp", set=str(pl1), pl1=str(pl1), pl2=str(pl2), pl3=str(pl3), force=pl1 > FLOOR_WATTS, profile=profile)

    def _do_mode(self, mode):
        if mode == "custom":
            return self._do_custom(*self._cfg["custom"])
        profile, base, _ = MODES[mode]
        self._ensure_mode(mode)
        self._set_low(False)
        hw.call("profile", set=base)
        hw.call("profile", set=profile)

    def _do_custom(self, pl1, pl2, pl3):
        l = self._limits()
        pl1 = max(hw.LOW_MIN, min(pl1, l["pl1"]["max"]))
        pl2 = max(pl1, min(pl2, l["pl2"]["max"]))
        pl3 = max(pl2, min(pl3, l["pl3"]["max"]))
        if pl1 < l["pl1"]["min"]:
            hw.call("profile", set="quiet")
            self._cfg["custom"] = [pl1, pl2, pl3]
            self._write_low()
            self._cfg["low"] = True
            self._save()
            return
        live = hw.call("get-state")["state"].get("profile") == "custom"
        # The daemon raises a slow fan curve to its minimum only while the profile is in use.
        late = pl1 > FLOOR_WATTS and not live
        self._send_tdp("custom", FLOOR_WATTS if late else pl1, pl2, pl3)
        self._cfg["custom"] = [pl1, pl2, pl3]
        self._cfg["low"] = False
        self._save()
        if not live:
            hw.call("profile", set="balanced" if pl1 < 60 else "performance")
            hw.call("profile", set="custom")
        if late:
            self._send_tdp("custom", pl1, pl2, pl3)

    @Slot(str)
    def setMode(self, mode):
        self._run(self._do_mode, mode)

    @Slot(int, int, int)
    def applyCustom(self, pl1, pl2, pl3):
        self._run(self._do_custom, pl1, pl2, pl3, done=f"Custom limit set to {pl1} W")

    @Slot(bool, str, str)
    def setAutoswitch(self, on, ac, battery):
        def do():
            for profile in {ac, battery} & BY_PROFILE.keys():
                self._ensure_mode(BY_PROFILE[profile])
            hw.call("autoswitch", enabled=on, ac=ac, battery=battery)
        self._run(do)

    # --- fans -------------------------------------------------------------------
    def _set_low_curve(self, points):
        self._cfg["lowCurve"] = points
        self._save()
        self._write_low()

    def _call_fans(self, cmd, state, profile, **fields):
        """Change a mode's fan curve.

        Above FLOOR_WATTS the daemon refuses curves that go under its minimum fan speed, but it
        raises an already saved one to that minimum by itself. So save the curve at a lower
        limit first. It also comes back as drawn when the limit is lowered.
        """
        tdp = (state.get("custom_profiles", {}).get(profile) or {}).get("tdp") or {}
        if tdp.get("pl1_spl", 0) <= FLOOR_WATTS:
            hw.call(cmd, profile=profile, **fields)
            return
        self._send_tdp(profile, FLOOR_WATTS, tdp["pl2_sppt"], tdp["fppt"])
        try:
            hw.call(cmd, profile=profile, **fields)
        finally:
            if state.get("profile") == profile:
                self._send_tdp(profile, tdp["pl1_spl"], tdp["pl2_sppt"], tdp["fppt"])

    def _do_curve(self, points):
        if self._cfg["low"]:
            self._set_low_curve(points)
            self.toast.emit("Fan curve applied", False)
            return
        state = hw.call("get-state")["state"]
        profile = state.get("profile")
        target = profile if profile in BY_PROFILE else "custom"
        if target == "custom" and not (state.get("custom_profiles", {}).get("custom") or {}).get("tdp"):
            l = state["tdp_limits"]
            self._send_tdp("custom", *(max(w, l[k]["min"]) for w, k in zip(self._cfg["custom"], ("pl1", "pl2", "pl3"))))
        self._call_fans("fancurve", state, target, set=curve_to_wire(points))
        if profile != target:
            self._do_custom(*self._cfg["custom"])
            self.toast.emit("Fan curve applied; switched to Custom mode", False)
        else:
            self.toast.emit("Fan curve applied", False)

    @Slot("QVariantList")
    def applyCurve(self, points):
        self._run(self._do_curve, [[int(t), int(p)] for t, p in points])

    @Slot()
    def resetCurve(self):
        def do():
            if self._cfg["low"]:
                return self._set_low_curve([])
            state = hw.call("get-state")["state"]
            self._call_fans("fancurve-reset", state, state["profile"] if state.get("profile") in BY_PROFILE else "custom")
        self._run(do, done="Fans are back on automatic")

    @Slot(str, "QVariantList")
    def saveCurve(self, name, points):
        name = name.strip()[:24]
        if not name or name in BUILTIN_CURVES:
            self.toast.emit("Choose a different name for this fan profile", True)
            return
        self._cfg["curves"][name] = [[int(t), int(p)] for t, p in points]
        self._save()
        self.stateChanged.emit()
        self.toast.emit(f"Saved fan profile “{name}”", False)

    @Slot(str)
    def deleteCurve(self, name):
        if self._cfg["curves"].pop(name, None):
            self._save()
            self.stateChanged.emit()

    # --- lighting ----------------------------------------------------------------
    @Slot(str, str, str, str, str, int)
    def setLighting(self, device, mode, color, color2, speed, brightness):
        color, color2 = color.lstrip("#").upper(), color2.lstrip("#").upper()
        for dev in ("keyboard", "lightbar") if device == "both" else (device,):
            if brightness == 0:
                self._run(lambda d=dev: hw.call("off", device=d))
            else:
                # The firmware treats pure black as "pick a colour".
                self._run(lambda d=dev: hw.call(
                    "apply", device=d, mode=mode, color="010101" if color == "000000" else color,
                    color2=color2, speed=speed, brightness=brightness))

    # --- device ------------------------------------------------------------------
    @Slot(int)
    def setBatteryLimit(self, pct):
        self._run(lambda: hw.call("batterylimit", set=str(pct)), done=f"Charge limit set to {pct}%")

    @Slot(bool)
    def setOverdrive(self, on):
        self._run(lambda: hw.call("paneloverdrive", set=str(int(on))))

    @Slot(bool)
    def setBootSound(self, on):
        self._run(lambda: hw.call("bootsound", set=str(int(on))))

    @Slot(int)
    def setUndervolt(self, offset):
        self._run(lambda: hw.call("undervolt", set=str(offset), profile="custom"), done=f"CPU offset set to {offset}")

    @Slot(bool)
    def setAutostart(self, on):
        if on:
            os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
            with open(AUTOSTART, "w") as f:
                f.write("[Desktop Entry]\nType=Application\nName=Z13 Command\nIcon=z13-command\n"
                        f"Exec={launcher()} --tray\n")
        elif os.path.exists(AUTOSTART):
            os.remove(AUTOSTART)
        self.stateChanged.emit()

    @Slot(result="QVariantList")
    def systemInfo(self):
        if self._info is None:
            self._info = hw.system_info(self._reader, gl_version())
        return self._info

    # --- brightness, sound, radios, touchpad ---------------------------------------
    def _poll_desk(self):
        def job():
            asked = time.monotonic()
            try:
                self._deskRead.emit(desktop.read(), asked)
            except OSError:
                pass
        self._desk_pool.submit(job)

    def _on_desk(self, values, asked):
        # A reading older than the latest change would make the control jump back.
        if asked > self._desk_changed and values != self._desk:
            self._desk = values
            self.deskChanged.emit()

    def _set_desk(self, key, fn, value, **shown):
        """Apply off the UI thread. While a slider moves, only its newest value is sent."""
        self._desk = {**self._desk, key: value, **shown}
        self._desk_changed = time.monotonic()
        self.deskChanged.emit()
        with self._desk_lock:
            waiting = key in self._desk_jobs
            self._desk_jobs[key] = (fn, value)
        if waiting:
            return

        def job():
            with self._desk_lock:
                f, v = self._desk_jobs.pop(key)
            try:
                f(v)
            except OSError as e:
                self.toast.emit(f"That didn't work: {e}", True)
            self._desk_changed = time.monotonic()
            self._deskDone.emit()
        self._desk_pool.submit(job)

    @Slot(str, int)
    def setLevel(self, key, value):
        self._set_desk(key, {"brightness": desktop.set_brightness, "volume": desktop.set_volume, "mic": desktop.set_mic}[key], value)

    @Slot(str, bool)
    def setSwitch(self, key, on):
        if key == "airplane":
            return self._set_airplane(on)
        radios = {k: self._desk.get(k) for k in ("wifi", "bluetooth")}
        shown = {}
        if key in radios:
            radios[key] = on
            shown["airplane"] = not any(radios.values())
        self._set_desk(key, {"muted": desktop.set_muted, "micMuted": desktop.set_mic_muted, "touchpad": desktop.set_touchpad,
                             "wifi": desktop.set_wifi, "bluetooth": desktop.set_bluetooth}[key], on, **shown)

    def _set_airplane(self, on):
        """Turn both radios off, and later bring back the ones that were on."""
        have = [k for k in ("wifi", "bluetooth") if self._desk.get(k) is not None]
        if on:
            self._cfg["radios"] = [k for k in have if self._desk[k]]
            self._save()
        back = [k for k in self._cfg.get("radios") or have if k in have] or have
        for key in have if on else back:
            self.setSwitch(key, not on)

    # --- drives ---------------------------------------------------------------------
    @Slot()
    def refreshDrives(self):
        if self._reading_drives:
            return
        self._reading_drives = True

        def job():  # own thread: a drive that stopped answering can hold this up
            try:
                found = hw.drives()
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                found = []
            self._drivesRead.emit(found)
        threading.Thread(target=job, daemon=True).start()

    def _on_drives(self, found):
        self._reading_drives = False
        if found != self._drives:
            self._drives = found
            self.drivesChanged.emit()

    # --- interface size ---------------------------------------------------------------
    @Slot(int)
    def setUiSize(self, percent):
        percent = max(UI_SIZES[0], min(UI_SIZES[-1], percent))
        if percent != self._cfg["uiSize"]:
            self._cfg["uiSize"] = percent
            self._save()
            self.uiSizeChanged.emit()

    @Slot(int)
    def stepUiSize(self, direction):
        now = self._cfg["uiSize"]
        steps = [s for s in UI_SIZES if (s > now if direction > 0 else s < now)]
        if steps:
            self.setUiSize(steps[0] if direction > 0 else steps[-1])

    # --- about --------------------------------------------------------------------
    def _set_update(self, state, version=""):
        self._update = {"state": state, "version": version}
        self.updateChanged.emit()

    @Slot()
    def checkUpdate(self):
        """Ask GitHub for the newest release. Runs only when the user asks."""
        if self._update["state"] == "checking":
            return
        self._set_update("checking")
        number = lambda v: [int(n) for n in v.split(".")]

        def job():
            try:
                latest = hw.latest_release()
                self._set_update("available" if number(latest) > number(VERSION) else "current", latest)
            except (OSError, ValueError):  # offline, rate limited, or an odd reply
                self._set_update("failed")
        threading.Thread(target=job, daemon=True).start()

    @Slot(str)
    def openGitHub(self, version):
        """The release page for a version, or the project page."""
        QDesktopServices.openUrl(QUrl(f"https://github.com/{hw.REPO}" + (f"/releases/tag/v{version}" if version else "")))

    @Slot(int)
    def setVram(self, index):
        def job():  # own thread: the password prompt can stay open for a while
            try:
                if not self._allowed():
                    raise hw.DaemonError("Turn on controls for this device first")
                self.toast.emit(f"{hw.request_vram(index)} GB of video memory is set for the next restart", False)
            except (hw.DaemonError, OSError) as e:
                self.toast.emit(str(e), True)
            self._pool.submit(self._load)
        threading.Thread(target=job, daemon=True).start()

    @Slot()
    def promptRestart(self):
        """KDE's own restart screen, which still lets the user cancel."""
        QDBusInterface("org.kde.LogoutPrompt", "/LogoutPrompt", "org.kde.LogoutPrompt",
                       QDBusConnection.sessionBus()).asyncCall("promptReboot")

    @Slot(str, bool)
    def setVisible(self, window, on):
        """Stop sampling while no window is visible."""
        (self._shown.add if on else self._shown.discard)(window)
        (self._visible.set if self._shown else self._visible.clear)()
        if not self._shown:
            self._desk_timer.stop()
        elif on:
            self._poll_desk()
            self._desk_timer.start()

    @Slot()
    def openMain(self):
        self.mainRequested.emit()

    # --- on-screen keyboard ----------------------------------------------------------
    @Slot(result=bool)
    def keyboardReady(self):
        """KWin shows whichever input method is configured; IBus and the like have no keys to show."""
        try:
            method = subprocess.run(["kreadconfig6", "--file", "kwinrc", "--group", "Wayland", "--key", "InputMethod"],
                                    capture_output=True, text=True, timeout=3).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            return False
        return any(k in method.lower() for k in ("keyboard", "maliit")) and os.path.exists(method)

    @Slot()
    def showKeyboard(self):
        def activate():
            QDBusInterface("org.kde.KWin", "/VirtualKeyboard", "org.kde.kwin.VirtualKeyboard",
                           QDBusConnection.sessionBus()).call("forceActivate")
        QTimer.singleShot(400, activate)  # once the flyout has closed and focus is back in the previous app

    # --- properties ----------------------------------------------------------------
    def _mode(self):
        if self._cfg["low"]:
            return "custom"
        p = self._state.get("profile", "")
        return BY_PROFILE.get(p, p if p == "custom" else "")

    def _view(self):
        st = self._state
        profiles = st.get("custom_profiles") or {}
        mode = self._mode()
        target = MODES[mode][0] if mode in MODES else "custom"
        curve = (profiles.get(target) or {}).get("fan_curve")
        limits = st.get("tdp_limits") or {}
        light = st.get("lighting") or {}
        return {
            "ready": bool(st), "allowed": self._allowed(), "board": self._board, "error": self._error, "mode": mode, "low": self._cfg["low"],
            "watts": {m: mode_watts(m)[0] for m in MODES}, "usbC": hw.on_usb_c(),
            "limitNow": self._cfg["custom"][0] if self._cfg["low"] else FIRMWARE_WATTS.get(
                st.get("profile"), (st.get("tdp") or {}).get("pl1_spl", 0)),
            "otherProfile": "" if mode else st.get("profile", ""),
            "custom": self._cfg["custom"],
            "pl1Max": limits.get("pl1", {}).get("max", 80), "pl1Min": limits.get("pl1", {}).get("min", 28),
            "pl2Min": limits.get("pl2", {}).get("min", 32), "pl3Min": limits.get("pl3", {}).get("min", 45),
            "pl2Max": limits.get("pl2", {}).get("max", 92), "pl3Max": limits.get("pl3", {}).get("max", 93),
            "fanFloor": not self._cfg["low"] and ((profiles.get(target) or {}).get("tdp") or {}).get("pl1_spl", 0) > FLOOR_WATTS,
            "curveMode": mode if mode in MODES else "custom",
            "curve": from_left(self._cfg["lowCurve"] if self._cfg["low"] else
                               [[p["temp"], round(p["pwm"] * 100 / 255)] for p in curve["points"]] if curve else []),
            "curves": [{"name": n, "points": p, "own": False} for n, p in BUILTIN_CURVES.items()] +
                      [{"name": n, "points": from_left(p), "own": True} for n, p in self._cfg["curves"].items()],
            "lighting": {d: (st.get("devices") or {}).get(d, light) for d in ("keyboard", "lightbar")},
            "batteryLimit": st.get("battery_limit", 100), "overdrive": bool(st.get("panel_overdrive")),
            "bootSound": bool(st.get("boot_sound")), "onAC": bool(st.get("on_ac")),
            "autoswitch": {"enabled": False, "ac": "", "battery": "", **(st.get("autoswitch") or {})},
            "profiles": ["", *BY_PROFILE] + [n for n, p in profiles.items() if n not in BY_PROFILE and len(p) > 1],
            "undervoltAvailable": bool(st.get("undervolt_available")),
            "undervolt": (st.get("undervolt") or {}).get("cpu_co", 0),
            "vram": hw.vram_info(),
            "autostart": os.path.exists(AUTOSTART), "cpuName": self._reader.cpu_name,
        }

    sensors = Property("QVariantMap", lambda self: self._sensors, notify=sensorsChanged)
    readings = Property("QVariantList", lambda self: self._groups, notify=readingsChanged)
    readingsSince = Property(str, lambda self: self._readings_since, notify=readingsChanged)
    history = Property("QVariantMap", lambda self: self._history, notify=sensorsChanged)
    view = Property("QVariantMap", _view, notify=stateChanged)
    update = Property("QVariantMap", lambda self: self._update, notify=updateChanged)
    desk = Property("QVariantMap", lambda self: self._desk, notify=deskChanged)
    drives = Property("QVariantList", lambda self: self._drives, notify=drivesChanged)
    uiSize = Property(int, lambda self: self._cfg["uiSize"], notify=uiSizeChanged)
    version = Property(str, lambda self: VERSION, constant=True)
