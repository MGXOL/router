"""
实时流量采样器 —— 每秒返回当前速率和最近 60 秒曲线。
真机：读 /proc/net/dev 计数差值；演示：生成自然波动的数据。
"""

import collections
import datetime
import math
import random
import re
import subprocess
import threading
import time

from . import clients, system

MAX_POINTS = 60


def _is_lan_ip(ip):
    """私有网段判断，真机按 IP 采样时用来识别内网设备。"""
    ip = str(ip or "")
    return (ip.startswith("192.168.") or ip.startswith("10.")
            or bool(re.match(r"^172\.(1[6-9]|2\d|3[01])\.", ip)))


class TrafficSampler:
    def __init__(self):
        self._lock = threading.Lock()
        self._last = None
        self._last_ts = 0
        self._series = collections.deque(maxlen=MAX_POINTS)
        self._per_ip = collections.defaultdict(lambda: {"rx": 0, "tx": 0})
        self._per_ip_last = {}          # 真机：上一次 conntrack 计数快照
        self._per_ip_ts = 0
        self._tick = 0
        self._demo_base_rx = 3.2 * 1024 * 1024
        self._demo_base_tx = 0.9 * 1024 * 1024

    def _read_counters(self):
        """返回 (总rx, 总tx)。"""
        if system.DEMO_MODE:
            return None
        try:
            with open("/proc/net/dev", "r", encoding="ascii") as f:
                rx = tx = 0
                for line in f.readlines()[2:]:
                    p = line.split()
                    if len(p) < 17:
                        continue
                    iface = p[0].rstrip(":")
                    if iface in ("lo",) or iface.startswith(("br", "docker", "veth")):
                        continue
                    rx += int(p[1]); tx += int(p[9])
            return rx, tx
        except Exception:
            return None

    def _read_per_ip_counters(self):
        """真机：从 conntrack 按 LAN IP 聚合累计字节数。"""
        if system.DEMO_MODE:
            return None
        try:
            out = subprocess.run(["conntrack", "-L", "-b"], capture_output=True,
                                 text=True, timeout=3).stdout
            per = {}
            for line in out.splitlines():
                m_ip = re.findall(r"src=([0-9.]+).*?dst=([0-9.]+)", line)
                m_bytes = re.search(r"bytes=(\d+).*?bytes=(\d+)", line)
                if not m_ip or not m_bytes:
                    continue
                src, dst = m_ip[0]
                orig, reply = int(m_bytes.group(1)), int(m_bytes.group(2))
                if _is_lan_ip(src):
                    c = per.setdefault(src, {"rx": 0, "tx": 0})
                    c["tx"] += orig
                    c["rx"] += reply
                elif _is_lan_ip(dst):
                    c = per.setdefault(dst, {"rx": 0, "tx": 0})
                    c["rx"] += orig
                    c["tx"] += reply
            return per
        except Exception:
            return None

    def sample(self):
        with self._lock:
            now = time.monotonic()
            counters = self._read_counters()
            self._tick += 1

            if system.DEMO_MODE:
                # 自然波动：基础值 + 正弦 + 随机抖动
                wave = math.sin(self._tick / 9.0) * 0.45 + math.sin(self._tick / 23.0) * 0.25
                noise = random.uniform(-0.18, 0.18)
                rx_rate = max(0.1, self._demo_base_rx * (1 + wave + noise))
                tx_rate = max(0.05, self._demo_base_tx * (1 + wave * 0.6 + noise))
            elif counters and self._last:
                dt = max(now - self._last_ts, 0.001)
                rx_rate = max(0, (counters[0] - self._last[0]) / dt)
                tx_rate = max(0, (counters[1] - self._last[1]) / dt)
            else:
                rx_rate = tx_rate = 0

            self._last = counters
            self._last_ts = now

            point = {
                "t": datetime.datetime.now().strftime("%H:%M:%S"),
                "rx": round(rx_rate, 1),
                "tx": round(tx_rate, 1),
                "ts": int(time.time()),
            }
            self._series.append(point)

            # 每台设备速率：演示模式按比例分配，真机用 conntrack 计数差值
            snapshot = self._read_per_ip_counters()
            if system.DEMO_MODE:
                devices = ["192.168.8.103", "192.168.8.105", "192.168.8.110", "192.168.8.121"]
                weights = [0.15, 0.35, 0.4, 0.1]
                for ip, w in zip(devices, weights):
                    jitter = 1 + random.uniform(-0.25, 0.25)
                    self._per_ip[ip]["rx"] = round(rx_rate * w * jitter, 1)
                    self._per_ip[ip]["tx"] = round(tx_rate * w * jitter, 1)
            elif snapshot and self._per_ip_last:
                dt = max(now - self._per_ip_ts, 0.001)
                for ip, c in snapshot.items():
                    prev = self._per_ip_last.get(ip)
                    if prev:
                        rx_rate_ip = max(0, (c["rx"] - prev["rx"]) / dt)
                        tx_rate_ip = max(0, (c["tx"] - prev["tx"]) / dt)
                    else:
                        rx_rate_ip = tx_rate_ip = 0
                    self._per_ip[ip] = {
                        "rx": round(rx_rate_ip, 1), "tx": round(tx_rate_ip, 1)}
            self._per_ip_last = snapshot or {}
            self._per_ip_ts = now

            return {
                "time": point["t"],
                "rx": point["rx"],
                "tx": point["tx"],
                "rx_human": _human(point["rx"]) + "/s",
                "tx_human": _human(point["tx"]) + "/s",
                "series": list(self._series),
                "per_ip": dict(self._per_ip),
                "demo": system.DEMO_MODE,
            }

    def history(self):
        with self._lock:
            return list(self._series)


_sampler = None


def get_sampler():
    global _sampler
    if _sampler is None:
        _sampler = TrafficSampler()
    return _sampler


def _human(n):
    n = float(n)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024:
            return "%.1f %s" % (n, u)
        n /= 1024
    return "%.1f PB" % n
