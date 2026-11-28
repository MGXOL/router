"""
流量统计与访问记录。
真机：读 /proc/net/dev + conntrack -L + dnsmasq 日志；演示模式：稳定伪数据。
"""

import collections
import datetime
import os
import re
import subprocess

from . import clients, system

DEMO_DEVICES = [
    {"ip": "192.168.8.103", "name": "张三的笔记本", "mac": "aa:bb:cc:dd:ee:01",
     "rx": 1258291200, "tx": 891289600},
    {"ip": "192.168.8.105", "name": "客厅电视", "mac": "aa:bb:cc:dd:ee:02",
     "rx": 6442450944, "tx": 134217728},
    {"ip": "192.168.8.110", "name": "外贸工作机", "mac": "aa:bb:cc:dd:ee:03",
     "rx": 3221225472, "tx": 1073741824},
    {"ip": "192.168.8.121", "name": "手机", "mac": "aa:bb:cc:dd:ee:04",
     "rx": 536870912, "tx": 268435456},
]

DEMO_VISITS = [
    {"ip": "192.168.8.103", "name": "张三的笔记本", "domain": "google.com", "category": "外贸与办公", "count": 42, "last": "15:08:22"},
    {"ip": "192.168.8.103", "name": "张三的笔记本", "domain": "github.com", "category": "开发与技术", "count": 18, "last": "15:02:10"},
    {"ip": "192.168.8.105", "name": "客厅电视", "domain": "youtube.com", "category": "海外流媒体", "count": 137, "last": "15:09:51"},
    {"ip": "192.168.8.110", "name": "外贸工作机", "domain": "facebook.com", "category": "外贸与办公", "count": 63, "last": "15:10:05"},
    {"ip": "192.168.8.110", "name": "外贸工作机", "domain": "linkedin.com", "category": "外贸与办公", "count": 28, "last": "14:58:31"},
    {"ip": "192.168.8.121", "name": "手机", "domain": "douyin.com", "category": "国内网站与服务", "count": 205, "last": "15:11:12"},
]


def _device_name(config, ip, mac=""):
    for d in config.get("clients.devices", []) or []:
        if d.get("ip") == ip or (mac and clients.normalize_mac(d.get("mac")) == clients.normalize_mac(mac)):
            return d.get("name", "") or ip
    return ip


def get_traffic(config):
    """按设备返回流量统计；设备清单来自自动发现，DHCP 关闭也能看到手动 IP。"""
    from . import discovery

    devices = discovery.scan_devices(config)
    stats = {}
    if system.DEMO_MODE:
        for d in DEMO_DEVICES:
            stats[d["ip"]] = {"rx": d["rx"], "tx": d["tx"]}
        # 新发现但未预置流量的设备（如手动设 IP）给一点演示数据
        for d in devices:
            if d["ip"] not in stats:
                stats[d["ip"]] = {"rx": 12582912, "tx": 3145728}
    else:
        # 从 conntrack 聚合字节数（真机最可靠的方式）
        try:
            out = subprocess.run(["conntrack", "-L", "-b"], capture_output=True, text=True,
                                 timeout=15).stdout
            lan_net = config.get("network.lan.ip", "192.168.8.1").rsplit(".", 1)[0] + "."
            for line in out.splitlines():
                m_ip = re.findall(r"src=([0-9.]+).*?dst=([0-9.]+)", line)
                m_bytes = re.search(r"bytes=(\d+).*?bytes=(\d+)", line)
                if not m_ip or not m_bytes:
                    continue
                src, dst = m_ip[0]
                rx_b, tx_b = int(m_bytes.group(1)), int(m_bytes.group(2))
                a = src if src.startswith(lan_net) else (dst if dst.startswith(lan_net) else None)
                if a:
                    c = stats.setdefault(a, {"rx": 0, "tx": 0})
                    c["tx"] += rx_b
                    c["rx"] += tx_b
        except Exception:
            pass

    out = []
    for d in devices:
        s = stats.get(d["ip"], {"rx": 0, "tx": 0})
        out.append({
            "ip": d["ip"], "name": d["name"], "mac": d["mac"],
            "rx": s["rx"], "tx": s["tx"],
            "bound": d.get("bound", False), "source": d.get("source", ""),
        })
    return sorted(out, key=lambda x: x["rx"] + x["tx"], reverse=True)


def get_visits(config, limit=100):
    """访问记录：从 dnsmasq 日志解析查询，按 IP+域名聚合。"""
    if system.DEMO_MODE:
        return DEMO_VISITS[:limit]

    path = "/var/log/dnsmasq.log"
    counts = collections.defaultdict(lambda: {"count": 0, "last": ""})
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                m = re.search(r"query\[A\]\s+(\S+)\s+from\s+([0-9.]+)", line)
                if not m:
                    continue
                domain, ip = m.group(1), m.group(2)
                key = (ip, domain)
                counts[key]["count"] += 1
                ts = re.match(r"(\w+\s+\d+\s+\d+:\d+:\d+)", line)
                if ts:
                    counts[key]["last"] = ts.group(1)
    except OSError:
        return []

    from . import rulesets
    out = []
    for (ip, domain), info in counts.items():
        cat = rulesets.classify(domain)
        out.append({
            "ip": ip, "name": _device_name(config, ip),
            "domain": domain, "category": cat["category_name"],
            "count": info["count"], "last": info["last"],
        })
    out.sort(key=lambda x: x["count"], reverse=True)
    return out[:limit]


def get_total():
    if system.DEMO_MODE:
        return {"rx": 11534336000, "tx": 2147483648, "devices": 4}
    try:
        with open("/proc/net/dev", "r", encoding="ascii") as f:
            rx = tx = 0
            for line in f.readlines()[2:]:
                parts = line.split()
                if len(parts) >= 17:
                    iface = parts[0].rstrip(":")
                    if iface in ("lo",) or iface.startswith("br"):
                        continue
                    rx += int(parts[1]); tx += int(parts[9])
        return {"rx": rx, "tx": tx, "devices": 0}
    except Exception:
        return {"rx": 0, "tx": 0, "devices": 0}
