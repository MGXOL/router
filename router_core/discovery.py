"""
设备发现 —— 不依赖 DHCP 租约。

聚合四个来源：静态绑定配置、DHCP 租约、ARP 邻居表、conntrack 连接。
DHCP 关掉以后，手动设置 IP 的设备依然能从 ARP / conntrack 看到并绑定。
"""

import re
import subprocess

from . import clients, dhcpdns, system

# 演示数据：含一台手动设 IP（不走 DHCP）的设备
DEMO_DISCOVERED = [
    {"ip": "192.168.8.103", "mac": "aa:bb:cc:dd:ee:01", "name": "张三的笔记本", "source": "dhcp"},
    {"ip": "192.168.8.105", "mac": "aa:bb:cc:dd:ee:02", "name": "客厅电视", "source": "dhcp"},
    {"ip": "192.168.8.110", "mac": "aa:bb:cc:dd:ee:03", "name": "外贸工作机", "source": "static"},
    {"ip": "192.168.8.121", "mac": "aa:bb:cc:dd:ee:04", "name": "手机", "source": "arp"},
    {"ip": "192.168.8.150", "mac": "aa:bb:cc:dd:ee:05", "name": "", "source": "arp"},
]

_PRIORITY = {"static": 4, "dhcp": 3, "arp": 2, "conntrack": 1, "demo": 0}


def _arp_entries():
    """读 ARP 邻居表，拿到 IP -> MAC。"""
    if system.DEMO_MODE:
        return []
    out = []
    try:
        with open("/proc/net/arp", "r", encoding="ascii") as f:
            for line in f.readlines()[1:]:
                p = line.split()
                if len(p) < 4 or p[3] in ("0x0", "00:00:00:00:00:00"):
                    continue
                if clients.is_valid_ip(p[0]) and ":" in p[3]:
                    out.append((p[0], p[3].lower()))
    except Exception:
        pass
    return out


def _conntrack_ips(config):
    """读 conntrack，找出 LAN 网段里正在通信的 IP。"""
    if system.DEMO_MODE:
        return []
    try:
        lan_ip = config.get("network.lan.ip", "192.168.8.1")
        prefix = lan_ip.rsplit(".", 1)[0] + "."
        out = subprocess.run(["conntrack", "-L"], capture_output=True,
                             text=True, timeout=3).stdout
        ips = []
        for line in out.splitlines():
            for m in re.finditer(r"(?:src|dst)=([0-9.]+)", line):
                ip = m.group(1)
                if ip.startswith(prefix) and ip not in ips:
                    ips.append(ip)
        return ips
    except Exception:
        return []


def scan_devices(config):
    """返回发现的设备列表，静态绑定（含手动 IP）永远在列表里。"""
    found = {}

    def add(ip, mac="", name="", source="", online=False):
        ip = str(ip or "").strip()
        if not ip or not clients.is_valid_ip(ip):
            return
        mac = clients.normalize_mac(mac)
        d = found.get(ip)
        if d is None:
            d = {"ip": ip, "mac": "", "name": "", "source": source,
                 "online": False, "bound": False, "enabled": True}
            found[ip] = d
        if _PRIORITY.get(source, 0) > _PRIORITY.get(d["source"], 0):
            d["source"] = source
        if not d["mac"] and mac:
            d["mac"] = mac
        if not d["name"] and name:
            d["name"] = name
        if online:
            d["online"] = True

    # 1) 静态绑定：即使 DHCP 关闭也必须显示
    for dev in (config.get("clients.devices", []) or []):
        add(dev.get("ip"), dev.get("mac"), dev.get("name"), "static")

    # 2) DHCP 租约
    for lease in dhcpdns.get_leases():
        add(lease.get("ip"), lease.get("mac"), lease.get("host"), "dhcp", True)

    # 3) ARP 邻居表
    for ip, mac in _arp_entries():
        add(ip, mac, "", "arp", True)

    # 4) conntrack
    for ip in _conntrack_ips(config):
        add(ip, "", "", "conntrack", True)

    if system.DEMO_MODE:
        for item in DEMO_DISCOVERED:
            add(item["ip"], item["mac"], item["name"], item["source"], True)

    bound_ips = {str(d.get("ip", "")) for d in (config.get("clients.devices", []) or []) if d.get("ip")}
    bound_macs = {clients.normalize_mac(d.get("mac")) for d in (config.get("clients.devices", []) or []) if d.get("mac")}

    result = []
    for d in found.values():
        d["bound"] = d["ip"] in bound_ips or (d["mac"] and d["mac"] in bound_macs)
        for dev in (config.get("clients.devices", []) or []):
            if str(dev.get("ip", "")) == d["ip"]:
                d["enabled"] = bool(dev.get("enabled", True))
                break
        if not d["name"]:
            d["name"] = d["mac"] or d["ip"]
        result.append(d)

    def order(ip):
        try:
            return tuple(int(p) for p in ip.split("."))
        except Exception:
            return (999, 999, 999, 999)

    result.sort(key=lambda x: order(x["ip"]))
    return result
