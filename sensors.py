"""Every reading the machine exposes, grouped by component, with its lowest, highest and average.

Sources are discovered rather than listed, so other models show whatever they have.
Readings the machine never reports are left out.
"""
import glob
import os
import re
import struct
import threading
import time

import hardware as hw

ORDER = ["CPU", "CPU core temperatures", "CPU core voltages", "CPU core clocks", "CPU core power", "CPU thread load", "Graphics", "NPU", "Memory", "Fans", "Battery and power", "Drive", "Network", "System board", "Motion"]
DECIMALS = {"°C": 1, "V": 3, "A": 2, "W": 2, "MHz": 0, "RPM": 0, "%": 1, "MB/s": 2, "GB": 2, "Wh": 2, "dBm": 0, "m/s²": 2}
KINDS = {"temp": (1e3, "°C"), "in": (1e3, "V"), "curr": (1e3, "A"), "power": (1e6, "W"), "fan": (1, "RPM"), "freq": (1e6, "MHz"), "humidity": (1e3, "%")}
NAMES = {"Tctl": "Temperature (Tctl)", "edge": "Temperature", "PPT": "Chip power (PPT)", "sclk": "Graphics clock", "vddgfx": "Graphics voltage",
         "vddnb": "Northbridge voltage", "cpu_fan": "CPU fan", "gpu_fan": "GPU fan", "Composite": "Temperature"}
NONE = 0xFFFF
SMU = "/sys/kernel/ryzen_smu_drv/"  # the optional ryzen_smu driver
SMU_TABLE = 0x64020C  # Strix Halo. Offsets are from RyzenAdj, and were checked by loading one core at a time.
LOW, HIGH, MEAN = range(3)


def _files(path):
    try:
        return sorted(os.listdir(path), key=lambda n: [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", n)])
    except OSError:
        return []


class Rates:
    """Turns running totals into amounts per second."""

    def __init__(self):
        self.last = {}

    def __call__(self, key, total):
        now = time.monotonic()
        before, then = self.last.get(key, (None, now))
        self.last[key] = (total, now)
        # A smaller total means the counter wrapped or restarted.
        return (total - before) / (now - then) if before is not None and now > then and total >= before else None


class AllSensors:
    def __init__(self):
        self.rates = Rates()
        self.records = {}  # (group, name): [lowest, highest, sum, count]
        self.found = []  # the latest [(group, name, value, unit)]
        self.reported = set()  # rows shown so far; they stay when a value goes missing
        self.lock = threading.Lock()  # guards records and found: read on one thread, reset on another
        self.since = time.time()
        self.slots = []  # which of the chip's 16 core slots are in use
        self.cores = []  # the CPU numbers sharing each core
        for i in range(os.cpu_count() or 1):
            listed = hw.read(f"/sys/devices/system/cpu/cpu{i}/topology/thread_siblings_list", str(i))
            cpus = sorted({int(n) for part in listed.split(",") for n in range(int(part.split("-")[0]), int(part.split("-")[-1]) + 1)})
            if cpus not in self.cores:
                self.cores.append(cpus)

    def reset(self, group=None, column=None):
        """Start over from the current values: everything, or one column of one group."""
        with self.lock:
            if group is None:
                self.records.clear()
                self.since = time.time()
            for g, name, value, _ in self.found:
                if group is None:
                    self._record(g, name, value)
                elif g == group:
                    rec = self.records[g, name]
                    if column == MEAN:
                        rec[2:] = (0.0, 0) if value is None else (value, 1)
                    else:
                        rec[column] = value

    def _record(self, group, name, value):
        rec = self.records.setdefault((group, name), [None, None, 0.0, 0])
        if value is not None:
            rec[0] = value if rec[0] is None else min(rec[0], value)
            rec[1] = value if rec[1] is None else max(rec[1], value)
            rec[2] += value
            rec[3] += 1

    # Each source yields (group, name, value, unit). A value of None means "not reported".
    def _hwmon(self):
        for path in sorted(glob.glob("/sys/class/hwmon/hwmon*"), key=lambda p: int(p[len("/sys/class/hwmon/hwmon"):])):
            chip = hw.read(path + "/name", "")
            device = os.path.realpath(path + "/device")
            if "/power_supply/" in device or chip == "asus_custom_fan_curve":  # read with more detail elsewhere
                continue
            group, prefix = {"k10temp": ("CPU", ""), "amdgpu": ("Graphics", ""), "asus": ("Fans", ""), "acpi_fan": ("Fans", "ACPI fan"),
                             "acpitz": ("System board", "ACPI zone "), "spd5118": ("Memory", "Module ")}.get(chip, ("", ""))
            if chip == "nvme":
                block = next(iter(glob.glob(f"{device}/nvme*n1") + glob.glob(f"{device}/nvme*/nvme*n1")), "")
                group = self._drive_name(os.path.basename(block)) if block else "Drive: NVMe"
            elif "/ieee80211/" in device:
                group, prefix = "Network", "Wi-Fi "
            for name in _files(path):
                m = re.fullmatch(r"([a-z]+)(\d+)_(input|average)", name)
                if not m or m[1] not in KINDS or (m[3] == "average" and os.path.exists(f"{path}/{m[1]}{m[2]}_input")):
                    continue
                scale, unit = KINDS[m[1]]
                raw = hw.read(f"{path}/{name}", "")
                try:
                    value = int(raw) / scale
                except ValueError:
                    value = None
                if unit == "V" and value == 0:
                    value = None
                label = hw.read(f"{path}/{m[1]}{m[2]}_label", "")
                label = NAMES.get(label, label)
                if not label:
                    label = {"acpi_fan": "ACPI fan", "acpitz": f"ACPI zone {m[2]}"}.get(chip) or f"{prefix}{'temperature' if m[1] == 'temp' else m[1] + ' ' + m[2]}"
                yield group or f"Other: {chip}", label[0].upper() + label[1:], value, unit

    def _cpu(self):
        for i, cpus in enumerate(self.cores):
            khz = max(hw.num(f"/sys/devices/system/cpu/cpu{n}/cpufreq/scaling_cur_freq") for n in cpus)
            yield "CPU core clocks", f"Core {i + 1}", khz / 1000 if khz else None, "MHz"
        loads = {}
        for line in hw.read("/proc/stat", "").splitlines():
            m = re.match(r"cpu(\d*)\s+(.*)", line)
            if not m:
                break
            v = [int(x) for x in m[2].split()[:8]]
            total, idle = self.rates("t" + m[1], sum(v)), self.rates("i" + m[1], v[3] + v[4])
            loads[m[1]] = max(0, min(100, 100 * (1 - idle / total))) if total and idle is not None else None
        yield "CPU", "Load", loads.get(""), "%"
        for i, cpus in enumerate(self.cores):
            for t, n in enumerate(cpus):
                yield "CPU thread load", f"Core {i + 1}, thread {t + 1}", loads.get(str(n)), "%"
        for zone in sorted(glob.glob("/sys/class/powercap/intel-rapl:*")):
            energy = hw.read(zone + "/energy_uj")  # many systems let only root read this
            # AMD's "core" zone counts a single core, not all of them, so only the package is shown.
            if energy and hw.read(zone + "/name", "").startswith("package"):
                watts = self.rates(zone, int(energy))
                yield "CPU", "Package power (RAPL)", watts / 1e6 if watts is not None else None, "W"

    def _smu(self):
        try:
            with open(SMU + "pm_table_version", "rb") as f:
                if struct.unpack("<I", f.read(4))[0] != SMU_TABLE:
                    return
            with open(SMU + "pm_table", "rb") as f:
                data = f.read()
            at = lambda offset, n=1: struct.unpack_from(f"<{n}f", data, offset)
            watts, volts, temps = at(0xB90, 16), at(0xBD0, 16), at(0xC10, 16)
            limits, gfx_volts = at(0, 6), at(0x54C)[0]
        except (OSError, struct.error):
            return
        yield "CPU", "Sustained power (STAPM)", limits[1], "W"
        yield "CPU", "Sustained limit (STAPM)", limits[0], "W"
        yield "CPU", "Slow boost limit (sPPT)", limits[4], "W"
        yield "CPU", "Fast boost limit (fPPT)", limits[2], "W"
        yield "Graphics", "Voltage", gfx_volts or None, "V"
        # Chips with fewer cores leave slots at 0 V.
        used = [i for i, v in enumerate(volts) if v > 0]
        if len(used) == len(self.cores):
            self.slots = used
        for n, i in enumerate(self.slots):
            yield "CPU core temperatures", f"Core {n + 1}", temps[i] or None, "°C"
            yield "CPU core voltages", f"Core {n + 1}", volts[i] or None, "V"
            yield "CPU core power", f"Core {n + 1}", watts[i], "W"

    def _chip(self):
        gpu = next((os.path.dirname(p) for p in glob.glob("/sys/class/drm/card*/device/gpu_metrics")), "")
        try:
            with open(f"{gpu}/gpu_metrics", "rb") as f:
                m = hw.GpuMetrics.from_buffer_copy(f.read())
        except (OSError, ValueError):
            m = None
        if gpu:
            yield "Graphics", "Load", hw.num(f"{gpu}/gpu_busy_percent", default=None), "%"
            yield "Graphics", "Video engine load", hw.num(f"{gpu}/vcn_busy_percent", default=None), "%"
            for kind, name in (("vram", "Video memory used"), ("gtt", "Borrowed memory used")):
                yield "Graphics", name, hw.num(f"{gpu}/mem_info_{kind}_used", 2**30), "GB"
        if not m or (m.format, m.content) != (3, 0):
            return
        ok = lambda v, scale=1: None if v in (NONE, 0xFFFFFFFF) else v / scale
        yield "CPU", "All cores power", ok(m.cores_power, 1000), "W"
        yield "CPU", "Highest clock allowed", ok(m.core_max), "MHz"
        if len(self.cores) == 16 and not self.slots:  # with fewer cores the 16 slots may have gaps
            for i, p in enumerate(m.core_power):
                yield "CPU core power", f"Core {i + 1}", ok(p, 1000), "W"
        yield "Graphics", "Power", ok(m.gfx_power, 1000), "W"
        yield "Graphics", "Average clock", ok(m.gfxclk), "MHz"
        yield "Graphics", "Highest clock allowed", ok(m.gfx_max), "MHz"
        yield "Graphics", "Die temperature", ok(m.t_gfx, 100), "°C"
        yield "Graphics", "Video engine clock", ok(m.vclk), "MHz"
        yield "NPU", "Load", sum(m.ipu_activity) / len(m.ipu_activity), "%"
        yield "NPU", "Power", ok(m.ipu_power, 1000), "W"
        yield "NPU", "Clock", ok(m.ipuclk), "MHz"
        yield "Memory", "Memory clock", ok(m.uclk), "MHz"
        yield "Memory", "Fabric clock", ok(m.fclk), "MHz"
        yield "Memory", "Read speed", ok(m.bandwidth[0]), "MB/s"
        yield "Memory", "Write speed", ok(m.bandwidth[1]), "MB/s"
        yield "System board", "Chip SoC temperature", ok(m.t_soc, 100), "°C"
        yield "System board", "Surface temperature", ok(m.t_skin, 100), "°C"
        yield "System board", "SoC clock", ok(m.socclk), "MHz"

    def _memory(self):
        mem = {k: int(v.split()[0]) / 1048576 for k, v in (l.split(":") for l in hw.read("/proc/meminfo", "").splitlines())}
        if "MemTotal" in mem:
            yield "Memory", "Used", mem["MemTotal"] - mem["MemAvailable"], "GB"
            yield "Memory", "Available", mem["MemAvailable"], "GB"
            yield "Memory", "Cached", mem["Cached"], "GB"
            yield "Memory", "Swap used", mem["SwapTotal"] - mem["SwapFree"], "GB"

    def _power(self):
        port = 0
        for path in sorted(glob.glob("/sys/class/power_supply/*")):
            get = lambda name, scale=1e6: hw.num(f"{path}/{name}", scale, None)
            kind, usb = hw.read(path + "/type"), os.path.basename(path).startswith("ucsi")
            port += usb
            if kind == "Battery" and hw.read(path + "/scope") != "Device" and hw.read(path + "/present") == "1":
                yield "Battery and power", "Battery charge", get("capacity", 1), "%"
                yield "Battery and power", "Battery voltage", get("voltage_now"), "V"
                yield "Battery and power", "Battery power", get("power_now"), "W"
                yield "Battery and power", "Battery energy", get("energy_now"), "Wh"
                full, design = get("energy_full"), get("energy_full_design")
                if full and design:
                    yield "Battery and power", "Battery health", 100 * full / design, "%"
            elif usb:
                yield "Battery and power", f"USB-C port {port} voltage", get("voltage_now") or None, "V"
                yield "Battery and power", f"USB-C port {port} current", get("current_now"), "A"

    @staticmethod
    def _drive_name(block):
        base = f"/sys/block/{block}/device/"
        return "Drive: " + ((hw.read(base + "model") or hw.read(base + "name") or block).strip())

    def _drives(self):
        for block in _files("/sys/block"):
            if re.match(r"zram|ram|loop|nbd|sr|dm-|md|mmcblk\d+(boot|rpmb)", block) or not hw.num(f"/sys/block/{block}/size"):
                continue
            v = [int(x) for x in hw.read(f"/sys/block/{block}/stat", "").split()]
            if len(v) < 10:
                continue
            group = self._drive_name(block)
            for name, sectors in (("Reading", v[2]), ("Writing", v[6])):
                rate = self.rates(block + name, sectors)
                yield group, name, rate * 512 / 1e6 if rate is not None else None, "MB/s"
            busy = self.rates(block + "busy", v[9])
            yield group, "Busy", min(100, busy / 10) if busy is not None else None, "%"

    def _network(self):
        for name in _files("/sys/class/net"):
            path = f"/sys/class/net/{name}"
            if not os.path.exists(path + "/device"):
                continue
            title = "Wi-Fi" if os.path.isdir(path + "/wireless") else "Wired" if hw.read(path + "/type") == "1" else name
            for way, word in (("rx", "receiving"), ("tx", "sending")):
                rate = self.rates(name + way, hw.num(f"{path}/statistics/{way}_bytes"))
                yield "Network", f"{title} {word}", rate / 1e6 if rate is not None else None, "MB/s"
        for line in hw.read("/proc/net/wireless", "").splitlines()[2:]:
            v = line.split()
            if len(v) > 3:
                yield "Network", "Wi-Fi signal", float(v[3]), "dBm"

    def _motion(self):
        for path in sorted(glob.glob("/sys/bus/iio/devices/iio:device*")):
            for name in _files(path):
                m = re.fullmatch(r"in_accel_([xyz])_raw", name)
                if m:
                    try:
                        scale = float(hw.read(f"{path}/in_accel_scale") or 1)
                    except ValueError:
                        scale = 1
                    raw = hw.num(f"{path}/{name}", default=None)
                    yield "Motion", f"Acceleration {m[1].upper()}", raw * scale if raw is not None else None, "m/s²"

    def sample(self):
        """Read everything once."""
        found, seen = [], set()
        for source in (self._hwmon, self._cpu, self._smu, self._chip, self._memory, self._power, self._drives, self._network, self._motion):
            try:
                for group, name, value, unit in source():
                    n, unique = 2, name
                    while (group, unique) in seen:  # two identical drives, for example
                        unique, n = f"{name} ({n})", n + 1
                    seen.add((group, unique))
                    found.append((group, unique, value, unit))
            except (OSError, ValueError, KeyError, IndexError):
                continue  # one odd source must not hide the others
        with self.lock:
            self.found = found
            for group, name, value, _ in found:
                self._record(group, name, value)

    def report(self):
        """[(group, [(name, now, low, high, average, unit)])], components in a fixed order."""
        groups = {}
        with self.lock:
            for group, name, value, unit in self.found:
                low, high, total, count = self.records[group, name]
                if count:
                    self.reported.add((group, name))
                elif (group, name) not in self.reported:
                    continue
                groups.setdefault(group, []).append((name, value, low, high, total / count if count else None, unit))
        rank = lambda g: (next((i for i, o in enumerate(ORDER) if g == o or g.startswith(o + ":")), len(ORDER)), g)
        return [(g, groups[g]) for g in sorted(groups, key=rank)]


def text(value, unit):
    if value is None:
        return "–"
    return f"{value:.{0 if abs(value) >= 1000 else DECIMALS.get(unit, 1)}f} {unit}"
