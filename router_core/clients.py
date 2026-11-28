"""
设备表 + 访问控制 + DHCP 静态绑定准入。
一份设备表同时驱动：DHCP 固定分配、准入控制、上网限制、流量展示。
所有配置都生成真实 dnsmasq / iptables 规则。
"""

import datetime
import re

from . import system

MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$")

# 上网时段规则: 字段名 -> iptables 参数
TIME_PARAMS = {
    "start": "--timestart", "end": "--timestop", "days": "--weekdays",
}


def normalize_mac(mac):
    m = str(mac or "").strip().replace("-", ":").lower()
    return m if MAC_RE.match(m) else None


def is_valid_ip(ip):
    parts = str(ip or "").split(".")
    return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


# ---------------------------------------------------------------- DHCP 静态绑定

def build_dhcp_hosts(config):
    """生成 dnsmasq 静态地址分配（dhcp-host 指令）。"""
    lines = ["# DHCP 静态绑定 —— 自动生成"]
    for i, d in enumerate(config.get("clients.devices", []) or []):
        mac = normalize_mac(d.get("mac"))
        ip = d.get("ip", "")
        if not d.get("enabled", True):
            continue
        if mac and is_valid_ip(ip):
            # dnsmasq 主机名只允许 ASCII；中文名转成 host-<序号>-<IP末段>
            name = re.sub(r"[^A-Za-z0-9_-]", "", str(d.get("name", "")))
            if not name:
                name = "host%d-%s" % (i + 1, ip.rsplit(".", 1)[-1])
            lines.append("dhcp-host=%s,%s,%s" % (mac, ip, name))
    return "\n".join(lines) + "\n"


def dhcp_hosts_path():
    if system.DEMO_MODE:
        import os
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "etc", "dhcp-hosts.conf")
    return "/etc/dnsmasq.d/dhcp-hosts.conf"


# ---------------------------------------------------------------- 访问控制规则

def build_access_rules(config):
    """生成访问控制 iptables 规则（只输出 SR_ 链内的规则片段）。"""
    lines = []
    lan = config.get("network.lan.interface", "eth1")
    acl = config.get("clients.access", {}) or {}
    if not acl.get("enabled", False):
        return lines

    all_rules = acl.get("rules", []) or []
    # 流量页快捷禁网必须排在「仅绑定设备」的 ACCEPT 之前，否则永远匹配不到
    quick = [r for r in all_rules if str(r.get("note", "")).startswith("流量页禁网:")]
    normal = [r for r in all_rules if not any(r is q for q in quick)]

    def emit(r):
        if not r.get("enabled", True):
            return
        target = str(r.get("value", "")).strip()
        mode = r.get("target", "ip")
        action = r.get("action", "block")
        chain_action = "ACCEPT" if action == "allow" else "DROP"
        match = ""
        if mode == "mac":
            mac = normalize_mac(target)
            if not mac:
                return
            match = "-m mac --mac-source %s" % mac
        else:
            if not is_valid_ip(target):
                return
            match = "-s %s" % target

        time_part = ""
        start = str(r.get("start", "") or "").strip()
        end = str(r.get("end", "") or "").strip()
        days = str(r.get("days", "") or "").strip()
        if start and end:
            time_part += " -m time --timestart %s --timestop %s" % (start, end)
        if days:
            time_part += " -m time --weekdays %s" % days

        note = r.get("note", "")
        if note:
            lines.append("# %s" % re.sub(r"[\r\n]", " ", note)[:80])
        lines.append("iptables -A SR_ACCESS -i %s %s%s -j %s" % (
            lan, match, time_part, chain_action))

    for r in quick:
        emit(r)

    # 准入模式：只有绑定设备能上网
    if acl.get("only_bound", False):
        lines.append("# 准入：仅已绑定设备可上网")
        for d in config.get("clients.devices", []) or []:
            if not d.get("enabled", True):
                continue
            mac = normalize_mac(d.get("mac"))
            ip = str(d.get("ip", "")).strip()
            # 有 MAC 按 MAC 放行；手动设 IP 的设备没有 MAC 就按 IP 放行
            if mac:
                lines.append("iptables -A SR_ACCESS -i %s -m mac --mac-source %s -j ACCEPT" % (lan, mac))
            elif is_valid_ip(ip):
                lines.append("iptables -A SR_ACCESS -i %s -s %s -j ACCEPT" % (lan, ip))
        lines.append("iptables -A SR_ACCESS -i %s -j DROP" % lan)

    for r in normal:
        emit(r)

    return lines


def build_access_script(config):
    """生成完整的访问控制脚本（可被防火墙主脚本调用）。"""
    return "\n".join([
        "#!/bin/sh",
        "# 访问控制规则 —— 自动生成",
        "iptables -F SR_ACCESS 2>/dev/null || true",
        "iptables -X SR_ACCESS 2>/dev/null || true",
        "iptables -N SR_ACCESS",
        "iptables -I FORWARD -j SR_ACCESS",
    ] + build_access_rules(config) + ["exit 0", ""])


def access_script_path():
    if system.DEMO_MODE:
        import os
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "etc", "access-control.sh")
    return "/etc/softrouter/access-control.sh"


def apply(config):
    import os
    system.write_file(dhcp_hosts_path(), build_dhcp_hosts(config), mode=0o644)
    system.write_file(access_script_path(), build_access_script(config), mode=0o755)
    if system.DEMO_MODE:
        return system.CommandResult(True, "[演示模式] DHCP 绑定 + 访问控制规则已生成", "", 0, True)
    r1 = system.run(["systemctl", "restart", "dnsmasq"])
    r2 = system.run(["sh", access_script_path()])
    return system.CommandResult(r1.ok and r2.ok, r1.stdout + r2.stdout, r1.stderr + r2.stderr)


# ---------------------------------------------------------------- 设备列表

def get_devices(config):
    """自动发现的设备列表，含 DHCP 关闭后手动设置的 IP。"""
    from . import discovery
    return discovery.scan_devices(config)


def _upsert_device(config, ip, name="", mac="", enabled=None):
    devices = list(config.get("clients.devices", []) or [])
    target = None
    for d in devices:
        if str(d.get("ip", "")) == ip or (mac and normalize_mac(d.get("mac")) == mac):
            target = d
            break
    if target is None:
        target = {"ip": ip}
        devices.append(target)
    target["ip"] = ip
    if name:
        target["name"] = str(name).strip()
    if mac:
        target["mac"] = mac
    if enabled is not None:
        target["enabled"] = bool(enabled)
    config.set("clients.devices", devices)
    return devices


def bind_device(config, ip, mac="", name="", enabled=True):
    """绑定设备（写静态 DHCP + 准入名单）。"""
    ip = str(ip or "").strip()
    if not is_valid_ip(ip):
        return {"ok": False, "message": "IP 格式不对"}
    mac = normalize_mac(mac)
    if str(mac or ""):
        for d in (config.get("clients.devices", []) or []):
            other = normalize_mac(d.get("mac"))
            if other == mac and str(d.get("ip", "")) != ip:
                return {"ok": False, "message": "这个 MAC 已绑定到 %s" % d.get("ip")}
    _upsert_device(config, ip, name=name, mac=mac, enabled=enabled)
    r = apply(config)
    return {"ok": r.ok, "ip": ip, "mac": mac,
            "message": ("已绑定 %s%s" % (ip, (" → " + mac) if mac else ""))}


def unbind_device(config, ip):
    """解绑设备，只从配置移除，不影响其它规则。"""
    ip = str(ip or "").strip()
    devices = [d for d in (config.get("clients.devices", []) or [])
               if str(d.get("ip", "")) != ip]
    config.set("clients.devices", devices)
    r = apply(config)
    return {"ok": r.ok, "ip": ip, "message": "已解绑 %s" % ip}


def rename_device(config, ip, name):
    """改名；未绑定的设备会先记录名字，绑定后自动带上。"""
    ip = str(ip or "").strip()
    if not is_valid_ip(ip):
        return {"ok": False, "message": "IP 格式不对"}
    name = str(name or "").strip()
    if not name:
        return {"ok": False, "message": "名字不能为空"}
    _upsert_device(config, ip, name=name)
    return {"ok": True, "ip": ip, "name": name, "message": "名称已保存为「%s」" % name}


def find_device(config, value):
    """按 IP 或 MAC 找设备。"""
    v = str(value or "").strip().lower()
    for d in config.get("clients.devices", []) or []:
        if str(d.get("ip", "")).lower() == v or normalize_mac(d.get("mac")) == v:
            return d
    return None
