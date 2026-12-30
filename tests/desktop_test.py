"""Change every desktop control for real, check it, and put it back. Wi-Fi and Bluetooth drop for a few seconds."""
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import QCoreApplication
import desktop

app = QCoreApplication([])
start = desktop.read()
print("start", start, flush=True)
failed = 0


def until(key, value, seconds=8):
    t = time.monotonic()
    while (now := desktop.read()[key]) != value and time.monotonic() - t < seconds:
        time.sleep(.2)
    return now == value, f"{now}, {time.monotonic() - t:.1f} s"


for key, setter, other in [
        ("brightness", desktop.set_brightness, lambda v: v - 10 if v > 50 else v + 10),
        ("volume", desktop.set_volume, lambda v: v - 5 if v >= 5 else v + 5),
        ("mic", desktop.set_mic, lambda v: v - 5 if v >= 5 else v + 5),
        *((k, f, lambda v: not v) for k, f in [("muted", desktop.set_muted), ("micMuted", desktop.set_mic_muted), ("touchpad", desktop.set_touchpad),
                                               ("bluetooth", desktop.set_bluetooth), ("wifi", desktop.set_wifi)])]:
    if start[key] is None:
        print("SKIP", key, "isn't available here")
        continue
    for name, value in (("changes", other(start[key])), ("goes back", start[key])):
        try:
            setter(value)
            ok, info = until(key, value)
        except OSError as e:
            ok, info = False, str(e)
        failed += not ok
        print("PASS" if ok else "FAIL", key, name, info, flush=True)
end = desktop.read()
failed += end != start
print("PASS" if end == start else "FAIL", "everything restored", "" if end == start else end)
sys.exit(failed)
