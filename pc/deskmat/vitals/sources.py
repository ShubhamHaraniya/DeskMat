"""Where PC vitals come from.

Each source reports a flat {metric key: number} dict and describes its metrics once
(label, unit, natural maximum). The phone uses the description to label and scale tiles.

Units understood by the phone: "%", "°C", "W", "MHz", "B" (bytes, auto-scaled),
"B/s" (bytes per second, auto-scaled) and "s" (duration, shown as 3d 4h).

Sources
  PsutilSource  CPU load (total and per core), RAM, swap, disks, network, battery, uptime
  NvmlSource    NVIDIA GPUs through NVML (the driver's own library): load, VRAM, temp, power, clock
  LhmSource     LibreHardwareMonitor's web server: CPU temperature, power and clock
                (Windows does not expose CPU temperatures without a kernel driver)
  FakeSource    smooth fake values, for tests and demos
"""
from __future__ import annotations

import json
import logging
import math
import re
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    unit: str
    max: float = 0.0     # natural maximum for gauges and bars; 0 = scale to recent values
    group: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


class Source:
    name = "source"

    def open(self) -> bool:
        """Prepares the source; False if it is not available on this PC."""
        return True

    def metrics(self) -> list[Metric]:
        return []

    def read(self) -> dict[str, float]:
        return {}

    def close(self) -> None:
        pass


# ---- psutil ------------------------------------------------------------------------------
# Virtual adapters carry traffic that a real adapter also counts (VPNs, Hyper-V, WSL, VMs).
_SKIP_NIC = re.compile(r"loopback|pseudo|vethernet|hyper-v|virtualbox|vmware|vmnet|wsl|docker|tap-|tun|"
                       r"wireguard|tailscale|zerotier|openvpn|wintun|npcap|teredo|isatap|6to4|bluetooth|"
                       r"miniport|kernel debug", re.I)


def _drive_key(mountpoint: str) -> str:
    """'C:\\' -> 'C', '/home' -> 'home', '/' -> 'root'."""
    k = re.sub(r"[^A-Za-z0-9]", "", mountpoint)
    return k or "root"


class PsutilSource(Source):
    name = "system"
    DISK_REFRESH = 30.0  # drive sizes change slowly

    def __init__(self):
        self._ps = None
        self._prev_io = None
        self._prev_net = None
        self._prev_t = 0.0
        self._drives: list[tuple[str, str]] = []  # (key, mountpoint)
        self._disk_cache: dict[str, float] = {}
        self._disk_total: dict[str, float] = {}
        self._disk_t = 0.0
        self._cores = 0
        self._battery = False

    def open(self) -> bool:
        try:
            import psutil
        except ImportError:
            log.warning("psutil is not installed: no CPU/RAM/disk/network vitals")
            return False
        self._ps = psutil
        self._cores = psutil.cpu_count() or 0
        psutil.cpu_percent(None, percpu=True)  # primes the counters; first real value comes next read
        psutil.swap_memory()                   # first call is slow on Windows (~0.5 s)
        self._find_drives()
        try:
            self._battery = psutil.sensors_battery() is not None
        except (AttributeError, RuntimeError, OSError):
            self._battery = False
        self._prev_io = self._disk_io()
        self._prev_net = self._net_io()
        self._prev_t = time.monotonic()
        return True

    def _find_drives(self) -> None:
        """Drives come and go (USB sticks), so this runs again with every disk-size refresh."""
        drives = []
        try:
            parts = self._ps.disk_partitions(all=False)
        except OSError:
            return
        for p in parts:
            if "cdrom" in p.opts or not p.fstype:
                continue
            key = _drive_key(p.mountpoint)
            if key not in (k for k, _ in drives):
                drives.append((key, p.mountpoint))
        self._drives = drives

    def metrics(self) -> list[Metric]:
        m = [
            Metric("cpu.usage", "CPU", "%", 100, "CPU"),
            *[Metric(f"cpu.core.{i}", f"CPU core {i + 1}", "%", 100, "CPU") for i in range(self._cores)],
            Metric("ram.usage", "RAM", "%", 100, "Memory"),
            Metric("ram.used", "RAM used", "B", float(self._ps.virtual_memory().total), "Memory"),
            Metric("swap.usage", "Page file", "%", 100, "Memory"),
            Metric("disk.read", "Disk read", "B/s", 0, "Disk"),
            Metric("disk.write", "Disk write", "B/s", 0, "Disk"),
        ]
        for key, mount in self._drives:
            label = mount.rstrip("\\/") or mount
            m.append(Metric(f"disk.{key}.usage", f"Drive {label} used", "%", 100, "Disk"))
            m.append(Metric(f"disk.{key}.free", f"Drive {label} free", "B", self._disk_total.get(key, 0.0), "Disk"))
        m += [
            Metric("net.down", "Download", "B/s", 0, "Network"),
            Metric("net.up", "Upload", "B/s", 0, "Network"),
            Metric("uptime", "Uptime", "s", 0, "System"),
        ]
        if self._battery:
            m.append(Metric("battery.level", "Battery", "%", 100, "System"))
            m.append(Metric("battery.plugged", "Charger", "", 1, "System"))
        return m

    def _disk_io(self):
        try:
            c = self._ps.disk_io_counters()
            return (c.read_bytes, c.write_bytes) if c else None
        except (RuntimeError, OSError):
            return None

    def _net_io(self):
        try:
            per = self._ps.net_io_counters(pernic=True)
        except OSError:
            return None
        down = up = 0
        for name, c in per.items():
            if not _SKIP_NIC.search(name):
                down += c.bytes_recv
                up += c.bytes_sent
        return down, up

    def read(self) -> dict[str, float]:
        ps = self._ps
        now = time.monotonic()
        dt = max(now - self._prev_t, 1e-3)
        out: dict[str, float] = {}
        cores = ps.cpu_percent(None, percpu=True)
        if cores:
            out["cpu.usage"] = sum(cores) / len(cores)
            for i, v in enumerate(cores):
                out[f"cpu.core.{i}"] = v
        vm = ps.virtual_memory()
        out["ram.usage"] = vm.percent
        out["ram.used"] = float(vm.total - vm.available)
        out["swap.usage"] = ps.swap_memory().percent

        io = self._disk_io()
        if io and self._prev_io:
            out["disk.read"] = max(0.0, (io[0] - self._prev_io[0]) / dt)
            out["disk.write"] = max(0.0, (io[1] - self._prev_io[1]) / dt)
        self._prev_io = io
        net = self._net_io()
        if net and self._prev_net:
            out["net.down"] = max(0.0, (net[0] - self._prev_net[0]) / dt)
            out["net.up"] = max(0.0, (net[1] - self._prev_net[1]) / dt)
        self._prev_net = net
        self._prev_t = now

        if now - self._disk_t > self.DISK_REFRESH or not self._disk_cache:
            if self._disk_t:
                self._find_drives()
            self._disk_cache = {}
            for key, mount in self._drives:
                try:
                    u = ps.disk_usage(mount)
                except OSError:  # removed drive, empty card reader
                    continue
                self._disk_cache[f"disk.{key}.usage"] = u.percent
                self._disk_cache[f"disk.{key}.free"] = float(u.free)
                self._disk_total[key] = float(u.total)
            self._disk_t = now
        out.update(self._disk_cache)

        out["uptime"] = time.time() - ps.boot_time()
        if self._battery:
            try:
                b = ps.sensors_battery()
            except (RuntimeError, OSError):
                b = None
            if b is not None:
                out["battery.level"] = float(b.percent)
                out["battery.plugged"] = 1.0 if b.power_plugged else 0.0
        return out


# ---- NVIDIA ------------------------------------------------------------------------------
class NvmlSource(Source):
    """NVIDIA GPUs. The first GPU is 'gpu.*'; further GPUs are 'gpu1.*', 'gpu2.*'."""
    name = "nvidia"

    def __init__(self):
        self._nv = None
        self._gpus: list[tuple[str, object, str]] = []  # (prefix, handle, name)
        self._supported: dict[str, bool] = {}

    def open(self) -> bool:
        try:
            import pynvml as nv  # provided by the nvidia-ml-py package
        except ImportError:
            log.info("nvidia-ml-py is not installed: no NVIDIA GPU vitals")
            return False
        try:
            nv.nvmlInit()
        except Exception as e:  # no NVIDIA driver, or no NVIDIA GPU
            log.info("NVML not available (%s): no NVIDIA GPU vitals", e)
            return False
        self._nv = nv
        try:
            count = nv.nvmlDeviceGetCount()
        except nv.NVMLError:
            count = 0
        for i in range(count):
            h = nv.nvmlDeviceGetHandleByIndex(i)
            name = nv.nvmlDeviceGetName(h)
            if isinstance(name, bytes):
                name = name.decode("utf-8", "replace")
            self._gpus.append(("gpu" if i == 0 else f"gpu{i}", h, name))
        if not self._gpus:
            return False
        log.info("NVIDIA GPU vitals: %s", ", ".join(n for _, _, n in self._gpus))
        # Find out once which readings the GPU supports (laptops often have no fan reading).
        for prefix, h, _ in self._gpus:
            for key, fn in self._readers(h).items():
                try:
                    fn()
                    self._supported[f"{prefix}.{key}"] = True
                except nv.NVMLError:
                    self._supported[f"{prefix}.{key}"] = False
        return True

    def _readers(self, h) -> dict:
        nv = self._nv
        return {
            "usage": lambda: nv.nvmlDeviceGetUtilizationRates(h).gpu,
            "mem.usage": lambda: (lambda m: 100.0 * m.used / m.total)(nv.nvmlDeviceGetMemoryInfo(h)),
            "mem.used": lambda: float(nv.nvmlDeviceGetMemoryInfo(h).used),
            "temp": lambda: nv.nvmlDeviceGetTemperature(h, nv.NVML_TEMPERATURE_GPU),
            "power": lambda: nv.nvmlDeviceGetPowerUsage(h) / 1000.0,
            "clock": lambda: nv.nvmlDeviceGetClockInfo(h, nv.NVML_CLOCK_GRAPHICS),
            "fan": lambda: nv.nvmlDeviceGetFanSpeed(h),
            "encoder": lambda: nv.nvmlDeviceGetEncoderUtilization(h)[0],
        }

    def metrics(self) -> list[Metric]:
        out = []
        for prefix, h, name in self._gpus:
            n = "GPU" if prefix == "gpu" else prefix.upper()
            try:
                vram = float(self._nv.nvmlDeviceGetMemoryInfo(h).total)
            except self._nv.NVMLError:
                vram = 0.0
            try:
                power_max = self._nv.nvmlDeviceGetEnforcedPowerLimit(h) / 1000.0
            except self._nv.NVMLError:
                power_max = 0.0
            try:
                clock_max = float(self._nv.nvmlDeviceGetMaxClockInfo(h, self._nv.NVML_CLOCK_GRAPHICS))
            except self._nv.NVMLError:
                clock_max = 0.0
            group = f"GPU ({name})"
            candidates = [
                Metric(f"{prefix}.usage", n, "%", 100, group),
                Metric(f"{prefix}.mem.usage", f"{n} memory", "%", 100, group),
                Metric(f"{prefix}.mem.used", f"{n} memory used", "B", vram, group),
                Metric(f"{prefix}.temp", f"{n} temp", "°C", 100, group),
                Metric(f"{prefix}.power", f"{n} power", "W", power_max, group),
                Metric(f"{prefix}.clock", f"{n} clock", "MHz", clock_max, group),
                Metric(f"{prefix}.fan", f"{n} fan", "%", 100, group),
                Metric(f"{prefix}.encoder", f"{n} video encoder", "%", 100, group),
            ]
            out += [m for m in candidates if self._supported.get(m.key)]
        return out

    def read(self) -> dict[str, float]:
        nv = self._nv
        out: dict[str, float] = {}
        for prefix, h, _ in self._gpus:
            for key, fn in self._readers(h).items():
                full = f"{prefix}.{key}"
                if not self._supported.get(full):
                    continue
                try:
                    out[full] = float(fn())
                except nv.NVMLError:
                    pass  # e.g. the GPU is asleep on a laptop; skip this reading
        return out

    def close(self) -> None:
        if self._nv:
            try:
                self._nv.nvmlShutdown()
            except Exception:
                pass


# ---- LibreHardwareMonitor ----------------------------------------------------------------
_NUMBER = re.compile(r"-?\d+(?:[.,]\d+)?")


def _value(text) -> float | None:
    if isinstance(text, (int, float)):
        return float(text)
    m = _NUMBER.search(str(text or ""))
    return float(m.group(0).replace(",", ".")) if m else None


def _lhm_gpus(data: dict) -> dict[str, float]:
    """AMD and Intel graphics from LHM (NVIDIA GPUs come from NVML, which knows more). The first GPU is
    'gpu.*', further ones 'gpu1.*'. Keys NVML already reports are not overwritten (see VitalsSampler)."""
    out: dict[str, float] = {}
    n = 0

    def kind_of(node) -> str:
        hid = str(node.get("HardwareId", node.get("SensorId", ""))).lower()
        img = str(node.get("ImageURL", "")).lower()
        if hid.startswith(("/gpu-amd", "/gpu-intel", "/atigpu")) or ("ati" in img or "amd" in img) and "cpu" not in img:
            return "gpu"
        if hid.startswith("/gpu-nvidia") or "nvidia" in img:
            return "nvidia"
        return ""

    def sensors(node):
        for ch in node.get("Children", []) or []:
            if ch.get("Children"):
                yield from sensors(ch)
            else:
                yield ch

    def walk(node):
        nonlocal n
        for ch in node.get("Children", []) or []:
            k = kind_of(ch)
            if k == "gpu":
                prefix = "gpu" if n == 0 else f"gpu{n}"
                n += 1
                for s in sensors(ch):
                    v = _value(s.get("Value"))
                    if v is None:
                        continue
                    name = str(s.get("Text", "")).lower()
                    kind = str(s.get("Type", "")).lower()
                    unit = str(s.get("Value", ""))
                    if (kind == "load" or "%" in unit) and name in ("gpu core", "d3d 3d", "gpu"):
                        out.setdefault(f"{prefix}.usage", v)
                    elif (kind == "temperature" or "°" in unit) and name in ("gpu core", "gpu temperature", "gpu"):
                        out.setdefault(f"{prefix}.temp", v)
                    elif (kind == "power" or unit.endswith("W")) and name in ("gpu package", "gpu core", "gpu power"):
                        out.setdefault(f"{prefix}.power", v)
                    elif (kind == "clock" or "mhz" in unit.lower()) and name in ("gpu core", "gpu clock"):
                        out.setdefault(f"{prefix}.clock", v)
                    elif name in ("gpu memory used", "d3d dedicated memory used") and "mb" in unit.lower():
                        out.setdefault(f"{prefix}.mem.used", v * 1024 * 1024)
                    elif (kind == "load" or "%" in unit) and name == "gpu memory":
                        out.setdefault(f"{prefix}.mem.usage", v)
            elif k != "nvidia":
                walk(ch)

    walk(data)
    return out


def parse_lhm(data: dict) -> dict[str, float]:
    """Extracts CPU temperature, package power and average core clock from LHM's data.json, and the
    main readings of AMD and Intel graphics.

    The tree is computer -> hardware -> sensor groups -> sensors. Older LHM versions have no
    SensorId/Type fields, so hardware and groups are also recognised by icon and name.
    """
    temps: dict[str, float] = {}
    powers: dict[str, float] = {}
    clocks: list[float] = []

    def is_cpu(node) -> bool:
        img = str(node.get("ImageURL", "")).lower()
        sid = str(node.get("SensorId", node.get("HardwareId", ""))).lower()
        return "cpu" in img or sid.startswith(("/amdcpu", "/intelcpu"))

    def sensors(node):
        for ch in node.get("Children", []) or []:
            if ch.get("Children"):
                yield from sensors(ch)
            else:
                yield ch

    def walk(node, in_cpu=False):
        here = in_cpu or is_cpu(node)
        for ch in node.get("Children", []) or []:
            if here and not in_cpu:
                # ch is a sensor group of a CPU, e.g. "Temperatures"
                group = str(ch.get("Text", "")).lower()
                for s in sensors(ch):
                    v = _value(s.get("Value"))
                    if v is None:
                        continue
                    kind = str(s.get("Type", "")).lower()
                    name = str(s.get("Text", ""))
                    if kind == "temperature" or "temperature" in group or "°" in str(s.get("Value", "")):
                        temps[name] = v
                    elif kind == "power" or "power" in group:
                        powers[name] = v
                    elif kind == "clock" or "clock" in group:
                        if name.lower().startswith("core") or "cpu core" in name.lower():
                            clocks.append(v)
            else:
                walk(ch, here)

    walk(data)
    out: dict[str, float] = {}
    for name in ("Core (Tctl/Tdie)", "CPU Package", "Core (Tdie)", "Core (Tctl)", "Tdie", "Tctl", "CPU Cores"):
        if name in temps:
            out["cpu.temp"] = temps[name]
            break
    else:
        if temps:
            out["cpu.temp"] = max(temps.values())
    for name in ("Package", "CPU Package", "Core (SVI2 TFN)", "CPU Cores"):
        if name in powers:
            out["cpu.power"] = powers[name]
            break
    if clocks:
        out["cpu.clock"] = sum(clocks) / len(clocks)
    out.update(_lhm_gpus(data))
    return out


class LhmSource(Source):
    """Reads http://127.0.0.1:8085/data.json from LibreHardwareMonitor's 'Remote Web Server'.

    LibreHardwareMonitor must run as administrator to read Ryzen temperatures. When it is not
    running the source keeps checking every RETRY seconds, so starting it later just works.
    """
    name = "lhm"
    RETRY = 30.0

    def __init__(self, url: str):
        self.url = url
        self._ok = False
        self._next_try = 0.0
        self._keys: set[str] = set()

    def open(self) -> bool:
        return bool(self.url)

    def _fetch(self) -> dict:
        req = urllib.request.Request(self.url, headers={"User-Agent": "DeskMat"})
        with urllib.request.urlopen(req, timeout=0.6) as r:  # noqa: S310 - local URL from config
            return json.loads(r.read().decode("utf-8", "replace"))

    def metrics(self) -> list[Metric]:
        known = {
            "cpu.temp": Metric("cpu.temp", "CPU temp", "°C", 100, "CPU"),
            "cpu.power": Metric("cpu.power", "CPU power", "W", 0, "CPU"),
            "cpu.clock": Metric("cpu.clock", "CPU clock", "MHz", 0, "CPU"),
        }
        gpu = {"usage": ("", "%", 100), "temp": (" temp", "°C", 100), "power": (" power", "W", 0),
               "clock": (" clock", "MHz", 0), "mem.used": (" memory used", "B", 0), "mem.usage": (" memory", "%", 100)}
        out = []
        for k in sorted(self._keys):
            if k in known:
                out.append(known[k])
                continue
            prefix, _, rest = k.partition(".")
            if prefix.startswith("gpu") and rest in gpu:
                label, unit, mx = gpu[rest]
                name = "GPU" if prefix == "gpu" else prefix.upper()
                out.append(Metric(k, name + label, unit, mx, "GPU"))
        return out

    def read(self) -> dict[str, float]:
        now = time.monotonic()
        if not self._ok and now < self._next_try:
            return {}
        try:
            values = parse_lhm(self._fetch())
        except (urllib.error.URLError, OSError, ValueError, TimeoutError) as e:
            if self._ok:
                log.info("LibreHardwareMonitor stopped answering (%s)", e)
            self._ok = False
            self._next_try = now + self.RETRY
            return {}
        if not self._ok:
            log.info("LibreHardwareMonitor found: %s", ", ".join(sorted(values)) or "no CPU sensors")
        self._ok = True
        self._keys = set(values)
        return values


# ---- fake ----------------------------------------------------------------------------------
class FakeSource(Source):
    """Smooth, deterministic values for tests."""
    name = "fake"

    def __init__(self):
        self._t0 = time.monotonic()

    def metrics(self) -> list[Metric]:
        return [
            Metric("cpu.usage", "CPU", "%", 100, "CPU"),
            Metric("cpu.temp", "CPU temp", "°C", 100, "CPU"),
            Metric("gpu.usage", "GPU", "%", 100, "GPU"),
            Metric("ram.usage", "RAM", "%", 100, "Memory"),
            Metric("net.down", "Download", "B/s", 0, "Network"),
        ]

    def read(self) -> dict[str, float]:
        t = time.monotonic() - self._t0
        return {
            "cpu.usage": 50 + 40 * math.sin(t / 3),
            "cpu.temp": 60 + 15 * math.sin(t / 7),
            "gpu.usage": 50 + 45 * math.sin(t / 5 + 1),
            "ram.usage": 62.5,
            "net.down": 2_000_000 * (1 + math.sin(t)),
        }
