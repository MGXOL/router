"""
硬件健康 —— CPU / 主板 / NVMe 温度，以及磁盘 SMART 温度。

真机读 sysfs thermal_zone 与 hwmon；磁盘温度走 smartctl（装了 smartmontools 才有）。
演示模式给稳定假数据，方便先看界面效果。
"""

import glob
import os
import re
import subprocess

from . import system

DEMO_SENSORS = [
    {"name": "CPU  Package", "value": 52.0, "source": "thermal"},
    {"name": "CPU  Core 0", "value": 54.0, "source": "thermal"},
    {"name": "NVMe  512G", "value": 41.0, "source": "nvme"},
    {"name": "System", "value": 38.0, "source": "thermal"},
]


def _read_first(path):
    try:
        with open(path, "r", encoding="ascii", errors="replace") as f:
            return f.read().strip()
    except Exception:
        return ""


def _sysfs_sensors():
    out = []
    seen = set()
    for base in ("thermal_zone",):
        for path in glob.glob("/sys/class/thermal/%s*/temp" % base):
            raw = _read_first(path)
            try:
                value = int(raw) / 1000.0
            except (ValueError, TypeError):
                continue
            name = _read_first(path.rsplit("/", 1)[0] + "/type") or os.path.basename(
                os.path.dirname(path))
            key = ("thermal", name, round(value, 1))
            if key in seen:
                continue
            seen.add(key)
            out.append({"name": name, "value": value, "source": "thermal"})

    for path in glob.glob("/sys/class/hwmon/hwmon*/temp*_input"):
        raw = _read_first(path)
        try:
            value = int(raw) / 1000.0
        except (ValueError, TypeError):
            continue
        if value <= 0 or value > 150:
            continue
        label_path = path.replace("_input", "_label")
        label = _read_first(label_path) or os.path.basename(path).replace("_input", "")
        key = ("hwmon", label, round(value, 1))
        if key in seen:
            continue
        seen.add(key)
        out.append({"name": label, "value": value, "source": "hwmon"})
    return out


def _disk_sensors():
    """用 smartctl 读磁盘温度，工具不存在就跳过。"""
    if not system.which("smartctl"):
        return []
    out = []
    disks = glob.glob("/dev/sd[a-z]") + glob.glob("/dev/nvme[0-9]n[0-9]")
    for disk in disks[:8]:
        try:
            p = subprocess.run(["smartctl", "-n", "standby", "-A", disk],
                               capture_output=True, text=True, timeout=4)
            text = p.stdout or ""
            m = re.search(r"Temperature(?:_Celsius)?\s+[\d\-]+\s+([\d.]+)", text)
            if not m:
                m = re.search(r"Temperature:\s+([\d.]+)\s*Celsius", text)
            if m:
                out.append({"name": os.path.basename(disk), "value": float(m.group(1)),
                            "source": "smart"})
        except Exception:
            continue
    return out


def get_status(config=None):
    """返回温度列表和告警状态。"""
    if system.DEMO_MODE:
        sensors = list(DEMO_SENSORS)
    else:
        sensors = _sysfs_sensors() + _disk_sensors()

    if config is not None and hasattr(config, "get"):
        s = config.get("system", {}) or {}
    else:
        s = {}
    try:
        warn = float(s.get("temp_warn", 75) or 75)
        critical = float(s.get("temp_critical", 85) or 85)
    except (TypeError, ValueError):
        warn, critical = 75.0, 85.0
    if critical <= warn:
        critical = warn + 10

    items = []
    for x in sensors:
        v = float(x.get("value", 0))
        level = "critical" if v >= critical else ("warn" if v >= warn else "ok")
        items.append({
            "name": str(x.get("name", "传感器")),
            "value": round(v, 1),
            "source": x.get("source", ""),
            "level": level,
        })
    items.sort(key=lambda x: x["value"], reverse=True)
    highest = items[0]["value"] if items else 0
    return {
        "ok": True,
        "sensors": items,
        "highest": highest,
        "warn": warn,
        "critical": critical,
        "level": "critical" if highest >= critical else ("warn" if highest >= warn else "ok"),
        "has_smart": bool(system.which("smartctl")),
        "demo": system.DEMO_MODE,
    }
