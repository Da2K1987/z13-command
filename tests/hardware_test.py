"""Exercise every control on the real machine through the UI's backend, then restore.

Briefly loads the CPU. Leaves the machine in the profile it started in.
"""
import glob, os, subprocess, sys, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import QCoreApplication, Qt
import backend as be
import hardware as hw

app = QCoreApplication([])
b = be.Backend()
errors = []
b.toast.connect(lambda t, bad: errors.append(t) if bad else None, Qt.DirectConnection)
state = lambda: hw.call("get-state")["state"]
gpu = hw.hwmon("amdgpu"); fan = hw.hwmon("asus_custom_fan_curve")
arm = "/sys/class/firmware-attributes/asus-armoury/attributes/"
limits = lambda: [hw.num(arm + f"ppt_{n}/current_value") for n in ("pl1_spl", "pl2_sppt", "pl3_fppt")]
failed = 0


def check(name, ok, info=""):
    global failed
    failed += not ok
    print("PASS" if ok else "FAIL", name, info, flush=True)


def run(fn, *a):
    b._run(fn, *a).result(30)
    app.processEvents()
    if errors:
        check("no error", False, errors.pop())


def wait_for(test, seconds):
    """Seconds until test() holds, or None if it never does."""
    t = time.monotonic()
    while time.monotonic() - t < seconds:
        if test():
            return time.monotonic() - t
        time.sleep(.3)


def watts():
    v = []
    for _ in range(4):
        v.append(hw.num(gpu + "/power1_average", 1e6)); time.sleep(.4)
    return sum(v) / len(v)


start = state()
first, bat = start["profile"], int(hw.call("batterylimit-get")["value"])
base = hw.read("/sys/firmware/acpi/platform_profile")
if base not in be.FIRMWARE_WATTS:  # reads "custom" when the drivers disagree
    base = first if first in be.FIRMWARE_WATTS else "balanced"
rpm = lambda: [hw.num(hw.hwmon("asus") + f"/fan{n}_input") for n in (1, 2)]
load = []
try:
    # While the chip is still cool: a curve has to slow the fans down again, not only speed them up.
    run(b._do_custom, 15, 15, 15)
    run(b._do_curve, be.BUILTIN_CURVES["Full speed"]); t = time.monotonic()
    while min(rpm()) < 4500 and time.monotonic() - t < 30:  # they ramp up slowly from a stop
        time.sleep(.5)
    fast = rpm()
    run(b._do_curve, [[45, 0]] + be.BUILTIN_CURVES["Quiet"][1:]); time.sleep(5); slow = rpm()
    check("fans slow down on a cool chip", min(fast) >= 4500 and all(s < f - 300 for s, f in zip(slow, fast)), f"{fast} to {slow} RPM, {hw.num(hw.hwmon('k10temp') + '/temp1_input', 1000):.0f} °C")
    run(b._set_low_curve, [])
    load += [subprocess.Popen(["timeout", "95", "sha256sum", "/dev/zero"]) for _ in range(os.cpu_count())]
    run(b._do_custom, 15, 15, 15); time.sleep(3)
    w = watts(); check("15 W limit", b._mode() == "custom" and 12 < w < 18, f"{w:.1f} W")
    prof = next(p for p in glob.glob("/sys/class/platform-profile/*/profile") if os.access(p, os.W_OK))
    open(prof, "w").write("quiet"); time.sleep(5)
    w = watts(); check("15 W survives a firmware reset", 12 < w < 18, f"{w:.1f} W")
    run(b._do_curve, be.BUILTIN_CURVES["Full speed"]); time.sleep(8)
    w, before = watts(), rpm()
    check("fan curve works at 15 W", min(before) > 1500 and 12 < w < 18, f"{before} RPM, {w:.1f} W")
    open(prof, "w").write("quiet"); time.sleep(5); ramp = wait_for(lambda: min(rpm()) > 4000, 10)
    w = watts(); check("  and survives a firmware reset", hw.read(fan + "/pwm1_enable") == "1" and ramp is not None and 12 < w < 18, f"{rpm()} RPM after 5 + {ramp or 10:.1f} s, {w:.1f} W")
    b.resetCurve(); b._pool.submit(lambda: None).result(30); time.sleep(4)
    w = watts(); check("  and goes back to automatic", hw.read(fan + "/pwm1_enable") == "2" and 12 < w < 18, f"{rpm()} RPM, {w:.1f} W")
    run(b._do_curve, be.BUILTIN_CURVES["Full speed"])
    subprocess.run(["z13ctl", "profile", "--set", "balanced"], capture_output=True)
    t = time.monotonic()
    while b._cfg["low"] and time.monotonic() - t < 8:
        time.sleep(.1)
    took = time.monotonic() - t; up = wait_for(lambda: hw.num(gpu + "/power1_average", 1e6) > 35, 6); time.sleep(1)
    w = watts(); check("another tool can take over", not b._cfg["low"] and b._cfg["custom"][0] == 15 and w > 35, f"{w:.1f} W, noticed after {took:.1f} s, full power {up if up is None else round(up, 1)} s later, low={b._cfg['low']}, saved={b._cfg['custom']}")
    check("  and the 15 W fan curve doesn't follow", hw.read(fan + "/pwm1_enable") == "2")
    run(b._do_custom, 35, 50, 60); time.sleep(5)
    check("35/50/60 W custom", limits() == [35, 50, 60] and state()["profile"] == "custom", str(limits()))
    w = watts(); check("boost stays within its limit", w < 61, f"{w:.1f} W")
    run(b._do_curve, be.BUILTIN_CURVES["Cool"]); time.sleep(.5)
    got = [hw.num(f"{fan}/pwm{n}_auto_point8_pwm") for n in (1, 2)]
    check("fan curve on both fans", hw.num(fan + "/pwm1_enable") == 1 and got == [255, 255], str(got))
    run(lambda: hw.call("fancurve-reset", profile="custom"))
    check("fans back to automatic", hw.num(fan + "/pwm1_enable") == 2)
    for m, (profile, under, _) in be.MODES.items():
        run(b._do_mode, m); time.sleep(5); w = watts()
        check(m, state()["profile"] == profile and limits() == list(be.mode_watts(m)) and b._mode() == m
              and hw.read("/sys/firmware/acpi/platform_profile") == under and abs(w - be.mode_watts(m)[0]) < 5, f"{w:.1f} W, {limits()}")
    # Above 75 W the daemon has a minimum fan speed. Choosing another curve must still work.
    first_pwm = lambda: hw.num(fan + "/pwm1_auto_point1_pwm")
    run(b._do_custom, 80, 80, 80); run(b._do_curve, be.BUILTIN_CURVES["Full speed"]); time.sleep(1); fast = first_pwm()
    run(b._do_curve, be.BUILTIN_CURVES["Standard"]); time.sleep(3); slow = first_pwm()
    check("Standard replaces Full speed at 80 W", fast == 255 and slow == 127 and limits()[0] == 80, f"{fast} -> {slow}, {limits()}")
    run(b._do_mode, "balanced"); run(b._do_custom, 80, 80, 80); time.sleep(3)
    check("  and 80 W can be chosen again with it", first_pwm() == 127 and limits()[0] == 80, f"{first_pwm()}, {limits()}")
    run(b._do_custom, 45, 45, 65); time.sleep(3)
    check("  at 45 W the curve applies as drawn", first_pwm() == 3 and hw.num(fan + "/pwm1_enable") == 1, str(first_pwm()))
    run(lambda: hw.call("fancurve-reset", profile="custom")); run(b._do_mode, "turbo"); time.sleep(1)
    run(b._do_curve, be.BUILTIN_CURVES["Cool"])
    check("fan curve belongs to turbo", state()["profile"] == "z13-turbo" and "fan_curve" in state()["custom_profiles"]["z13-turbo"])
    run(lambda: hw.call("fancurve-reset", profile="z13-turbo"))
finally:
    for p in load:
        p.kill()
    run(lambda: hw.call("profile", set=base))
    for name, p in start.get("custom_profiles", {}).items():
        t, c = p.get("tdp"), p.get("fan_curve")
        high = t and t["pl1_spl"] > be.FLOOR_WATTS
        if t:
            run(b._send_tdp, name, min(t["pl1_spl"], be.FLOOR_WATTS), t["pl2_sppt"], t["fppt"])
        if c:
            run(lambda: hw.call("fancurve", profile=name, set=",".join(f"{q['temp']}:{q['pwm']}" for q in c["points"])))
        if high:  # a slow curve is only accepted with this limit while the profile is in use
            run(lambda: hw.call("profile", set=name))
            run(b._send_tdp, name, t["pl1_spl"], t["pl2_sppt"], t["fppt"])
            run(lambda: hw.call("profile", set=base))
    if first != base:
        run(lambda: hw.call("profile", set=first))
b.setBatteryLimit(bat)
for d in ("keyboard", "lightbar"):
    l = start.get("devices", {}).get(d, start["lighting"])
    b.setLighting(d, l["mode"], l["color"], l["color2"], l["speed"], l["brightness"] if l["enabled"] else 0)
b._pool.submit(lambda: None).result(30)
end = state()
check("lighting accepted", not errors and end.get("devices") == start.get("devices"), str(errors))
check("battery limit unchanged", int(hw.call("batterylimit-get")["value"]) == bat, str(bat))
check("starting profile restored", end["profile"] == first and hw.read("/sys/firmware/acpi/platform_profile") == base, first)
saved = lambda s: {n: p for n, p in s.get("custom_profiles", {}).items() if p.get("tdp") or p.get("fan_curve")}
check("saved profiles restored", all(saved(end).get(n) == p for n, p in saved(start).items()))
print("fans", hw.num(hw.hwmon("asus") + "/fan1_input"), "limits", limits())
os._exit(failed)
