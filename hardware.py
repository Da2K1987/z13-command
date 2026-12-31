"""Sensor readings, the z13ctl daemon client, and direct low-power limits."""
import ctypes as C
import glob
import json
import os
import platform
import re
import socket
import struct
import subprocess
import time
import urllib.request

RUNTIME = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
SOCKET = os.environ.get("Z13_SOCKET", f"{RUNTIME}/z13ctl/z13ctl.sock")
PPT_DIR = os.environ.get("Z13_PPT_DIR", "/sys/devices/platform/asus-nb-wmi")
LOW_MIN = 5


REPO = "Da2K1987/z13-command"


class DaemonError(Exception):
    pass


def latest_release():
    """Version number of the newest GitHub release, such as "1.0.1"."""
    request = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                     headers={"User-Agent": "z13-command", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        tag = json.loads(response.read(1_000_000)).get("tag_name", "")
    if not re.fullmatch(r"v\d+(\.\d+){1,3}", tag):
        raise ValueError(f"unexpected release name {tag[:40]!r}")
    return tag[1:]


def call(cmd, **fields):
    """Send one request to the z13ctl daemon and return its response."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(10)
            s.connect(SOCKET)
            s.sendall(json.dumps({"cmd": cmd, **fields}).encode() + b"\n")
            line = s.makefile("rb").readline()
    except OSError as e:
        raise DaemonError(f"Can't reach the z13ctl service ({e.strerror or e})") from e
    if not line:
        raise DaemonError("The z13ctl service closed the connection")
    resp = json.loads(line)
    if not resp.get("ok"):
        raise DaemonError(resp.get("error") or "z13ctl refused the request")
    return resp


def subscribe():
    """Yield daemon event names until the connection drops."""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5)
        s.connect(SOCKET)
        s.sendall(json.dumps({"cmd": "subscribe", "events": ["state-changed", "power-source", "gui-toggle"]}).encode() + b"\n")
        f = s.makefile("rb")
        f.readline()
        s.settimeout(None)
        for line in f:
            event = json.loads(line).get("event")
            if event:
                yield event


def write_low_limits(pl1, pl2, pl3):
    """Write limits below asus-armoury's minimum through asus-nb-wmi.

    The daemon refuses tdp-get while the embedded controller is stalled after a
    resume; writing then can lock up the machine, so ask it first.
    """
    call("tdp-get")
    values = {"ppt_pl1_spl": pl1, "ppt_pl2_sppt": pl2, "ppt_fppt": pl3,
              "ppt_apu_sppt": pl2, "ppt_platform_sppt": pl2}
    for name, watts in values.items():
        if not LOW_MIN <= watts <= 93:
            raise DaemonError(f"{watts} W is outside the supported range")
        with open(f"{PPT_DIR}/{name}", "w") as f:
            f.write(str(watts))


def anchored(points):
    """The curve with its first point moved below any temperature the chip reaches.

    Under its first point the controller ignores a curve and holds the fans at
    whatever speed they had, even full speed.
    """
    return [[20, points[0][1]], *points[1:]] if points else []


def write_low_curve(points):
    """Set both fans' curve ([temperature, fan %] x 8) directly; no points means automatic.

    The daemon only applies curves together with its own power limits. Any firmware
    profile write turns the curve off, so this has to be repeated after one.
    """
    call("tdp-get")  # same stall check as write_low_limits
    fan = hwmon("asus_custom_fan_curve")
    if not fan:
        raise DaemonError("This kernel exposes no fan curve controls")
    values = [(f"pwm{n}_auto_point{i}_{k}", v) for n in (1, 2) for i, (t, p) in enumerate(anchored(points), 1)
              for k, v in (("temp", t), ("pwm", round(p * 255 / 100)))]
    for n in (1, 2):
        # Going back to automatic also resets the power limits, so only do it when needed.
        if points or read(f"{fan}/pwm{n}_enable") == "1":
            values.append((f"pwm{n}_enable", 1 if points else 2))
    for name, value in values:
        with open(f"{fan}/{name}", "w") as f:
            f.write(str(value))


def read(path, default=None):
    try:
        with open(path) as f:
            return f.read().strip()
    except (OSError, TypeError):
        return default


def num(path, scale=1, default=0):
    try:
        return int(read(path)) / scale
    except (TypeError, ValueError):
        return default


def hwmon(name):
    for d in glob.glob("/sys/class/hwmon/hwmon*"):
        if read(d + "/name") == name:
            return d


def on_usb_c():
    """True when powered through USB-C (at most about 100 W) rather than the ASUS adapter."""
    return any(read(f"{d}/online") == "1" for d in glob.glob("/sys/class/power_supply/ucsi-source-psy-*"))


class GpuMetrics(C.Structure):
    """Leading part of the kernel's gpu_metrics_v3_0 (Strix Halo). All ones means not reported."""
    _fields_ = [
        ("size", C.c_uint16), ("format", C.c_uint8), ("content", C.c_uint8),
        ("t_gfx", C.c_uint16), ("t_soc", C.c_uint16), ("t_core", C.c_uint16 * 16), ("t_skin", C.c_uint16),
        ("gfx_activity", C.c_uint16), ("vcn_activity", C.c_uint16), ("ipu_activity", C.c_uint16 * 8),
        ("core_c0", C.c_uint16 * 16), ("bandwidth", C.c_uint16 * 4), ("clock_counter", C.c_uint64),
        ("socket_power", C.c_uint32), ("ipu_power", C.c_uint16), ("apu_power", C.c_uint32),
        ("gfx_power", C.c_uint32), ("dgpu_power", C.c_uint32), ("cores_power", C.c_uint32),
        ("core_power", C.c_uint16 * 16), ("sys_power", C.c_uint16), ("stapm_limit", C.c_uint16), ("stapm_now", C.c_uint16),
        ("gfxclk", C.c_uint16), ("socclk", C.c_uint16), ("vpeclk", C.c_uint16), ("ipuclk", C.c_uint16), ("fclk", C.c_uint16),
        ("vclk", C.c_uint16), ("uclk", C.c_uint16), ("mpipuclk", C.c_uint16), ("coreclk", C.c_uint16 * 16),
        ("core_max", C.c_uint16), ("gfx_max", C.c_uint16),
    ]


SMU = "/sys/kernel/ryzen_smu_drv/"  # the optional ryzen_smu driver
SMU_TABLE = 0x64020C  # Strix Halo. Offsets are from RyzenAdj, and were checked by loading one core at a time.


def smu_table():
    """Readings only the ryzen_smu driver offers, or None without it or with an unknown layout."""
    try:
        with open(SMU + "pm_table_version", "rb") as f:
            if struct.unpack("<I", f.read(4))[0] != SMU_TABLE:
                return None
        with open(SMU + "pm_table", "rb") as f:
            data = f.read()
        at = lambda offset, n: struct.unpack_from(f"<{n}f", data, offset)
        return {"limits": at(0, 6), "gfx_volts": at(0x54C, 1)[0], "watts": at(0xB90, 16), "volts": at(0xBD0, 16), "temps": at(0xC10, 16)}
    except (OSError, struct.error):
        return None


def core_slots(volts, cores):
    """Which of the table's 16 places hold a core: chips with fewer leave some at 0 V. Empty if unclear."""
    used = [i for i, v in enumerate(volts) if v > 0]
    return used if len(used) == cores else []


class Sensors:
    def __init__(self):
        self.threads = os.cpu_count()
        self.k10 = hwmon("k10temp")
        self.gpu_hw = hwmon("amdgpu")
        self.fans = hwmon("asus")
        self.nvme = hwmon("nvme")
        gpus = glob.glob("/sys/class/drm/card*/device/gpu_busy_percent")
        self.gpu = os.path.dirname(gpus[0]) if gpus else None
        bats = glob.glob("/sys/class/power_supply/BAT*")
        self.bat = bats[0] if bats else None
        self.cores = len({read(p) for p in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/topology/core_cpus_list")})
        self.slots = []
        self.energy = []
        self.prev = self._stat()
        self.cpu_name = next((l.split(":")[1].strip() for l in read("/proc/cpuinfo", "").splitlines()
                              if l.startswith("model name")), "CPU")

    @staticmethod
    def _stat():
        out = []
        for line in read("/proc/stat", "").splitlines():
            if not line.startswith("cpu"):
                break
            v = [int(x) for x in line.split()[1:9]]
            out.append((sum(v), v[3] + v[4]))
        return out

    def _battery_rate(self):
        """Watts into (+) or out of (-) the battery, from stored energy over the last 45 s.

        The firmware can keep reporting "Charging" while a weak charger lets the
        battery drain, so its status and unsigned power_now can't be used.
        """
        now, energy = time.monotonic(), num(f"{self.bat}/energy_now", 1e6)
        if self.energy and now - self.energy[-1][0] > 5:
            self.energy.clear()
        self.energy.append((now, energy))
        while now - self.energy[0][0] > 45:
            self.energy.pop(0)
        span = now - self.energy[0][0]
        return (energy - self.energy[0][1]) * 3600 / span if span >= 20 else None

    def _metrics(self):
        try:
            with open(f"{self.gpu}/gpu_metrics", "rb") as f:
                m = GpuMetrics.from_buffer_copy(f.read())
            return m if (m.format, m.content) == (3, 0) else None
        except (OSError, ValueError):
            return None

    def _core_temps(self):
        table = smu_table()
        if not table:
            return []
        self.slots = core_slots(table["volts"], self.cores) or self.slots
        return [table["temps"][i] for i in self.slots]

    def sample(self):
        now = self._stat()
        loads = [100 * (1 - (i2 - i1) / (t2 - t1)) if t2 > t1 else 0
                 for (t1, i1), (t2, i2) in zip(self.prev, now)]
        self.prev = now
        loads = [max(0, min(100, x)) for x in loads] or [0]
        freqs = [num(f"/sys/devices/system/cpu/cpu{i}/cpufreq/scaling_cur_freq", 1e6) for i in range(self.threads)]
        mem = {k: int(v.split()[0]) / 1048576 for k, v in
               (l.split(":") for l in read("/proc/meminfo", "").splitlines())}
        m = self._metrics()
        g = self.gpu
        return {
            "cpu": loads[0], "cores": loads[1:], "freqs": freqs, "freq": max(freqs, default=0),
            "freqAvg": sum(freqs) / max(1, len(freqs)),
            "coreTemps": self._core_temps(),
            "cpuTemp": num(f"{self.k10}/temp1_input", 1000),
            "power": num(f"{self.gpu_hw}/power1_average", 1e6),
            "cpuPower": m.cores_power / 1000 if m else -1,
            "gpuPower": m.gfx_power / 1000 if m else -1,
            "gpu": num(f"{g}/gpu_busy_percent"), "gpuClock": num(f"{self.gpu_hw}/freq1_input", 1e6),
            "gpuTemp": num(f"{self.gpu_hw}/temp1_input", 1000),
            "vram": num(f"{g}/mem_info_vram_used", 2**30), "vramTotal": num(f"{g}/mem_info_vram_total", 2**30),
            "gtt": num(f"{g}/mem_info_gtt_used", 2**30),
            "mem": mem.get("MemTotal", 0) - mem.get("MemAvailable", 0), "memTotal": mem.get("MemTotal", 0),
            "swap": mem.get("SwapTotal", 0) - mem.get("SwapFree", 0),
            "fan1": num(f"{self.fans}/fan1_input"), "fan2": num(f"{self.fans}/fan2_input"),
            "ssdTemp": num(f"{self.nvme}/temp1_input", 1000),
            "battery": num(f"{self.bat}/capacity"), "batteryRate": self._battery_rate(),
        }


def gpu_name(device):
    """Marketing name from libdrm's table, keyed by PCI device and revision."""
    dev, rev = (read(f"{device}/{n}", "0x0")[2:].upper() for n in ("device", "revision"))
    for line in read("/usr/share/libdrm/amdgpu.ids", "").splitlines():
        parts = [p.strip() for p in line.split(",", 2)]
        if len(parts) == 3 and parts[0].upper() == dev and parts[1].upper() == rev:
            return parts[2]
    return f"AMD GPU {dev}"


def system_info(sensors, gl_version=""):
    """Sections of [label, value] rows. No serial numbers or host names."""
    release = dict(l.split("=", 1) for l in read("/etc/os-release", "").splitlines() if "=" in l)
    cpu = re.sub(r"\s+w/ .*", "", sensors.cpu_name)
    cores = len({read(p) for p in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/topology/core_cpus_list")})
    mesa = re.search(r"Mesa (\S+)", gl_version)
    try:
        plasma = subprocess.run(["plasmashell", "--version"], capture_output=True, text=True, timeout=3).stdout.split()[-1]
        desktop = f"KDE Plasma {plasma}"
    except (OSError, IndexError, subprocess.TimeoutExpired):
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "Unknown")
    session = os.environ.get("XDG_SESSION_TYPE", "").capitalize()
    gib = lambda n: f"{num(f'{sensors.gpu}/{n}', 2**30):.0f} GB"
    ram = next((int(l.split()[1]) / 1048576 for l in read("/proc/meminfo", "").splitlines() if l.startswith("MemTotal")), 0)
    dmi = "/sys/class/dmi/id/"
    return [
        ["Processor", [["CPU", cpu], ["Cores", f"{cores} cores, {sensors.threads} threads"],
                       ["Memory for the system", f"{ram:.0f} GB"]]],
        ["Graphics", [["GPU", gpu_name(sensors.gpu)], ["Video memory set aside", gib("mem_info_vram_total")],
                      ["Extra it can borrow", gib("mem_info_gtt_total")],
                      ["Driver", f"amdgpu, Mesa {mesa[1].split('-')[0]}" if mesa else "amdgpu"],
                      ["GPU firmware", read(f"{sensors.gpu}/vbios_version", "Unknown")]]],
        ["Operating system", [["System", release.get("PRETTY_NAME", "Linux").strip('"')], ["Kernel", platform.release()],
                              ["Desktop", f"{desktop} ({session})" if session else desktop]]],
        ["Device", [["Model", read(dmi + "product_name", "Unknown").split("_")[0]],
                    ["BIOS", f"{read(dmi + 'bios_version', 'Unknown')} ({read(dmi + 'bios_date', 'date unknown')})"]]],
    ]


def size_label(n):
    """Decimal units, as printed on the drive."""
    if n >= 999.5e9:
        return f"{n / 1e12:.1f}".removesuffix(".0") + " TB"
    return f"{n / 1e9:.0f} GB" if n >= 9.95e9 else f"{n / 1e9:.1f} GB"


def drives():
    """Physical drives and SD cards with their free space. No serial numbers."""
    out = subprocess.run(["lsblk", "-J", "-b", "-o", "NAME,MODEL,SIZE,TYPE,TRAN,ROTA,MOUNTPOINTS,FSAVAIL,FSSIZE"],
                         capture_output=True, text=True, timeout=10, check=True).stdout

    def mounted(node):
        """(size, free) of each file system in use, looking inside encrypted partitions too."""
        points = [p for p in node.get("mountpoints") or [] if p and p.startswith("/")]
        if points and node.get("fssize") and not all(p.startswith(("/boot", "/efi")) for p in points):
            yield int(node["fssize"]), int(node["fsavail"] or 0)
        for child in node.get("children") or []:
            yield from mounted(child)

    found = []
    for disk in json.loads(out)["blockdevices"]:
        name = disk["name"]
        if disk["type"] != "disk" or not int(disk["size"] or 0) or re.match(r"zram|ram|loop|nbd|mmcblk\d+(boot|rpmb)", name):
            continue
        model = (disk.get("model") or "").strip()
        if name.startswith("mmcblk"):
            card = read(f"/sys/block/{name}/device/type") != "MMC"
            kind = "SD card" if card else "Internal storage"
            model = model or read(f"/sys/block/{name}/device/name", "")
        elif disk.get("tran") == "usb":
            kind = "USB drive"
        else:
            kind = "Hard drive" if disk.get("rota") else "SSD"
        systems = list(mounted(disk))
        total, free = sum(s for s, _ in systems), sum(f for _, f in systems)
        found.append({"name": model or kind, "kind": kind, "size": size_label(int(disk["size"])),
                      "free": size_label(free) if systems else "", "used": 1 - free / total if total else 0.0})
    order = ["SSD", "Internal storage", "Hard drive", "SD card", "USB drive"]
    return sorted(found, key=lambda d: order.index(d["kind"]))


MIN_SYSTEM_GB = 8


def vram_info():
    """Video memory split now, and the sizes the BIOS lets the amdgpu driver request.

    The driver only accepts sizes on the BIOS's list, which can be shorter than the
    BIOS setup menu: on the 64 GB GZ302EA it stops at 32 GB although setup offers 48 GB.
    """
    path = next(iter(glob.glob("/sys/class/drm/card*/device/uma/carveout")), "")
    device = os.path.dirname(os.path.dirname(path))
    offered = [{"index": int(i), "gb": int(n) if unit == "GB" else int(n) / 1024} for i, n, unit in
               re.findall(r"^(\d+):.*\((\d+) (GB|MB)\)", read(path + "_options", ""), re.M)]
    active = num(f"{device}/mem_info_vram_total", 2**30) if path else 0
    active = round(active) if active >= 0.9 else round(active, 1)
    ram = next((int(l.split()[1]) / 1048576 for l in read("/proc/meminfo", "").splitlines() if l.startswith("MemTotal")), 0)
    installed = 8 * round((active + ram + 0.5) / 8)
    chosen = next((o["gb"] for o in offered if o["index"] == num(path, default=-1)), active)
    # A split that starves the system may not boot, whatever the BIOS lists.
    options = [o for o in offered if (o["gb"] >= 2 or o["gb"] in (active, chosen)) and installed - o["gb"] >= MIN_SYSTEM_GB]
    return {"supported": bool(options), "path": path, "options": options, "active": active,
            "next": chosen, "installed": installed}


def request_vram(index):
    """Ask the BIOS for another split on the next boot. Prompts for the password."""
    info = vram_info()
    size = next((o["gb"] for o in info["options"] if o["index"] == index), None)
    if size is None:
        raise DaemonError("The BIOS doesn't offer that size")
    r = subprocess.run(["pkexec", "/usr/bin/tee", info["path"]], input=str(index), capture_output=True, text=True)
    if r.returncode in (126, 127):
        raise DaemonError("Video memory wasn't changed: permission wasn't given")
    if r.returncode or num(info["path"], default=-1) != index:
        raise DaemonError("The BIOS didn't accept the new video memory size")
    return size


def suspend_offset():
    """Seconds spent suspended since boot; it jumps when the machine resumes."""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()
