"""
系统适配层 —— 屏蔽 Linux / 非 Linux 差异。
真机上执行真实命令；在 Windows 上以演示模式运行，方便先看界面。
"""

import os
import platform
import re
import shutil
import subprocess
import time

IS_LINUX = platform.system() == "Linux"
DEMO_MODE = not IS_LINUX


class CommandResult:
    def __init__(self, ok, stdout="", stderr="", code=0, simulated=False):
        self.ok = ok
        self.stdout = stdout
        self.stderr = stderr
        self.code = code
        self.simulated = simulated

    def __repr__(self):
        return "<CommandResult ok=%s simulated=%s out=%r err=%r>" % (
            self.ok, self.simulated, self.stdout[:80], self.stderr[:80]
        )


def default_config_path():
    """统一配置文件路径：环境变量 > 真机 /etc > 项目 data 目录。"""
    env = os.environ.get("SOFTROUTER_CONFIG")
    if env:
        return env
    if IS_LINUX and os.path.isdir("/etc/softrouter"):
        return "/etc/softrouter/router.json"
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "data", "router.json")


def which(name):
    return shutil.which(name)


def run(argv, timeout=30, check=False, demo_output=None):
    """执行命令。非 Linux 下不真跑，返回演示结果。"""
    if isinstance(argv, str):
        argv = argv.split()
    if DEMO_MODE:
        return CommandResult(True, demo_output or "[演示模式] " + " ".join(argv), "", 0, True)
    try:
        p = subprocess.run(
            argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=timeout
        )
        return CommandResult(
            p.returncode == 0, p.stdout.strip(), p.stderr.strip(), p.returncode
        )
    except FileNotFoundError:
        return CommandResult(False, "", "命令不存在: %s" % argv[0], 127)
    except subprocess.TimeoutExpired:
        return CommandResult(False, "", "命令超时: %s" % " ".join(argv), 124)


def systemctl(action, unit):
    return run(["systemctl", action, unit], demo_output="[演示模式] systemctl %s %s" % (action, unit))


def write_file(path, content, mode=None):
    """原子写文件，目录自动创建。"""
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    if mode is not None and IS_LINUX:
        os.chmod(path, mode)


def read_uptime():
    if DEMO_MODE:
        return "演示模式 · 未运行于 Linux"
    try:
        with open("/proc/uptime", "r", encoding="ascii") as f:
            seconds = float(f.read().split()[0])
        days = int(seconds // 86400)
        hours = int((seconds % 86400) // 3600)
        minutes = int((seconds % 3600) // 60)
        return "%d 天 %d 小时 %d 分" % (days, hours, minutes)
    except Exception:
        return "未知"


def _meminfo():
    info = {}
    if DEMO_MODE:
        return {"MemTotal": 8589934592, "MemAvailable": 5368709120}
    try:
        with open("/proc/meminfo", "r", encoding="ascii") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2 and parts[0].endswith(":"):
                    info[parts[0][:-1]] = int(parts[1]) * 1024
    except Exception:
        pass
    return info


def get_system_info():
    mem = _meminfo()
    total = mem.get("MemTotal", 0)
    avail = mem.get("MemAvailable", 0)
    used = max(total - avail, 0)
    return {
        "hostname": platform.node(),
        "system": "演示模式" if DEMO_MODE else "Linux 软路由",
        "kernel": platform.release() if IS_LINUX else platform.platform(),
        "uptime": read_uptime(),
        "cpu_count": os.cpu_count() or 1,
        "mem_total": total,
        "mem_used": used,
        "mem_percent": round(100.0 * used / total, 1) if total else 0.0,
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "version": "1.2.0",
    }


def _read_sys(path, default=""):
    try:
        with open(path, "r", encoding="ascii") as f:
            return f.read().strip()
    except Exception:
        return default


def detect_nics():
    """自动识别物理网卡：名称、MAC、速率、插线状态、 bus 类型。"""
    if DEMO_MODE:
        return [
            {"name": "eth0", "mac": "00:11:22:33:44:55", "ip": "203.0.113.10",
             "speed": 1000, "carrier": True, "operstate": "up", "bus": "pci", "virtual": False},
            {"name": "eth1", "mac": "00:11:22:33:44:56", "ip": "192.168.8.1",
             "speed": 1000, "carrier": True, "operstate": "up", "bus": "pci", "virtual": False},
            {"name": "eth2", "mac": "00:11:22:33:44:57", "ip": "",
             "speed": 0, "carrier": False, "operstate": "down", "bus": "pci", "virtual": False},
            {"name": "wlan0", "mac": "00:11:22:33:44:58", "ip": "",
             "speed": 0, "carrier": False, "operstate": "down", "bus": "usb", "virtual": False},
        ]
    result = []
    try:
        names = os.listdir("/sys/class/net")
    except Exception:
        names = []
    for name in sorted(names):
        if name == "lo" or name.startswith(("veth", "docker", "br-", "virbr")):
            continue
        base = "/sys/class/net/%s/" % name
        mac = _read_sys(base + "address")
        speed_s = _read_sys(base + "speed", "0")
        try:
            speed = int(speed_s)
        except ValueError:
            speed = 0
        carrier = _read_sys(base + "carrier", "0") == "1"
        operstate = _read_sys(base + "operstate", "unknown")
        virtual = os.path.isdir(base + "device") is False
        bus = "virtual" if virtual else ("usb" if "usb" in os.path.realpath(base + "device") else "pci")
        ip = ""
        try:
            out = subprocess.run(["ip", "-4", "-o", "addr", "show", name],
                                 capture_output=True, text=True, timeout=5)
            m = re.search(r"inet ([0-9.]+)/", out.stdout)
            if m:
                ip = m.group(1)
        except Exception:
            pass
        result.append({
            "name": name, "mac": mac, "ip": ip, "speed": speed,
            "carrier": carrier, "operstate": operstate, "bus": bus, "virtual": virtual,
        })
    return result


def get_interfaces():
    """返回网卡列表及 IP 信息（兼容旧调用）。"""
    nics = detect_nics()
    return [{
        "name": n["name"], "ip": n["ip"], "mac": n["mac"],
        "rx": 0, "tx": 0, "speed": n["speed"], "carrier": n["carrier"],
    } for n in nics]


def get_traffic(interface):
    """读取网卡累计收发字节。"""
    if DEMO_MODE:
        return {"rx": 125829120, "tx": 89128960}
    try:
        with open("/sys/class/net/%s/statistics/rx_bytes" % interface, "r", encoding="ascii") as f:
            rx = int(f.read().strip())
        with open("/sys/class/net/%s/statistics/tx_bytes" % interface, "r", encoding="ascii") as f:
            tx = int(f.read().strip())
        return {"rx": rx, "tx": tx}
    except Exception:
        return {"rx": 0, "tx": 0}


def human_bytes(num):
    num = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(num) < 1024.0:
            return "%.1f %s" % (num, unit)
        num /= 1024.0
    return "%.1f PB" % num
