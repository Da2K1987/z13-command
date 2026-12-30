"""Everyday controls that belong to the desktop: brightness, sound, radios and touchpad.

Every value is None when this machine or session doesn't offer it.
"""
import glob
import os
import re
import subprocess

from PySide6.QtDBus import QDBus, QDBusConnection, QDBusMessage

BRIGHTNESS = "org.kde.ScreenBrightness"
SINK, SOURCE = "@DEFAULT_AUDIO_SINK@", "@DEFAULT_AUDIO_SOURCE@"
MIN_BRIGHTNESS = 5  # %; lower can look like the screen is off


def _get(bus, service, path, interface, name):
    message = QDBusMessage.createMethodCall(service, path, "org.freedesktop.DBus.Properties", "Get")
    message.setArguments([interface, name])
    reply = bus.call(message, QDBus.CallMode.Block, 1500)
    if reply.type() != QDBusMessage.MessageType.ReplyMessage or not reply.arguments():
        return None
    return reply.arguments()[0].variant()


def _run(*command):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=10, env={**os.environ, "LC_ALL": "C"})
    except subprocess.TimeoutExpired as e:
        raise OSError(f"{command[0]} didn't answer") from e
    if done.returncode:
        raise OSError((done.stderr.strip() or f"{command[0]} failed").splitlines()[-1])
    return done.stdout


def _screen(bus):
    """Path and maximum of the built-in screen, or of the first one that can be dimmed."""
    paths = [f"/org/kde/ScreenBrightness/{n}" for n in _get(bus, BRIGHTNESS, "/org/kde/ScreenBrightness", BRIGHTNESS, "DisplaysDBusNames") or []]
    display = BRIGHTNESS + ".Display"
    path = next((p for p in paths if _get(bus, BRIGHTNESS, p, display, "IsInternal")), paths[0] if paths else "")
    return path, (_get(bus, BRIGHTNESS, path, display, "MaxBrightness") or 0) if path else 0


def _touchpad(bus):
    for event in _get(bus, "org.kde.KWin", "/org/kde/KWin/InputDevice", "org.kde.KWin.InputDeviceManager", "devicesSysNames") or []:
        path = f"/org/kde/KWin/InputDevice/{event}"
        if _get(bus, "org.kde.KWin", path, "org.kde.KWin.InputDevice", "touchpad"):
            return _get(bus, "org.kde.KWin", path, "org.kde.KWin.InputDevice", "enabled")
    return None


def _volume(node):
    try:
        found = re.search(r"Volume: ([\d.]+)( \[MUTED\])?", _run("wpctl", "get-volume", node))
    except OSError:
        found = None
    return (round(float(found[1]) * 100), bool(found[2])) if found else (None, None)


def _bluetooth_path():
    adapters = sorted(os.path.basename(p) for p in glob.glob("/sys/class/bluetooth/hci*") if ":" not in p)
    return f"/org/bluez/{adapters[0]}" if adapters else ""


def read():
    session, system = QDBusConnection.sessionBus(), QDBusConnection.systemBus()
    path, maximum = _screen(session)
    level = _get(session, BRIGHTNESS, path, BRIGHTNESS + ".Display", "Brightness") if maximum else None
    volume, muted = _volume(SINK)
    mic, mic_muted = _volume(SOURCE)
    has_wifi = any(os.path.isdir(p) for p in glob.glob("/sys/class/net/*/wireless"))
    wifi = _get(system, "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager",
                "org.freedesktop.NetworkManager", "WirelessEnabled") if has_wifi else None
    adapter = _bluetooth_path()
    bluetooth = _get(system, "org.bluez", adapter, "org.bluez.Adapter1", "Powered") if adapter else None
    radios = [r for r in (wifi, bluetooth) if r is not None]
    return {"brightness": round(level * 100 / maximum) if level is not None else None,
            "volume": volume, "muted": muted, "mic": mic, "micMuted": mic_muted,
            "wifi": wifi, "bluetooth": bluetooth, "airplane": not any(radios) if radios else None,
            "touchpad": _touchpad(session)}


def set_brightness(percent):
    path, maximum = _screen(QDBusConnection.sessionBus())
    if not maximum:
        raise OSError("this screen's brightness can't be changed")
    value = round(max(MIN_BRIGHTNESS, min(100, percent)) * maximum / 100)
    # Flag 1 leaves out Plasma's own on-screen indicator.
    _run("busctl", "--user", "call", BRIGHTNESS, path, BRIGHTNESS + ".Display", "SetBrightness", "iu", str(value), "1")


def set_volume(percent):
    _run("wpctl", "set-volume", SINK, f"{max(0, min(100, percent))}%")


def set_mic(percent):
    _run("wpctl", "set-volume", SOURCE, f"{max(0, min(100, percent))}%")


def set_muted(on):
    _run("wpctl", "set-mute", SINK, str(int(on)))


def set_mic_muted(on):
    _run("wpctl", "set-mute", SOURCE, str(int(on)))


def set_wifi(on):
    _run("nmcli", "radio", "wifi", "on" if on else "off")


def set_bluetooth(on):
    adapter = _bluetooth_path()
    if on:
        _run("rfkill", "unblock", "bluetooth")
    _run("busctl", "call", "org.bluez", adapter, "org.freedesktop.DBus.Properties", "Set", "ssv",
         "org.bluez.Adapter1", "Powered", "b", "true" if on else "false")


def set_touchpad(on):
    _run("busctl", "--user", "call", "org.kde.touchpad", "/modules/kded_touchpad", "org.kde.touchpad", "enable" if on else "disable")
