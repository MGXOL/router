"""
企业功能 —— QoS 限速、访客网络、VLAN、WireGuard VPN、行为告警。
全部生成真实 tc / iptables / WireGuard 配置。
"""

import datetime
import os
import random

from . import clients, system


def _path(name):
    if system.DEMO_MODE:
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "etc", name)
    return os.path.join("/etc/softrouter", name)


# ---------------------------------------------------------------- QoS 限速

def build_qos_script(config):
    """用 tc + iptables MARK 实现按设备上下行限速。"""
    qos = config.get("clients.qos", {}) or {}
    lines = [
        "#!/bin/sh",
        "# QoS 带宽限速 —— 自动生成",
        "IF_LAN=%s" % config.get("network.lan.interface", "eth1"),
        "IF_WAN=%s" % config.get("network.wan.interface", "eth0"),
        "iptables -F SR_QOS 2>/dev/null || true",
        "iptables -X SR_QOS 2>/dev/null || true",
        "iptables -t mangle -F SR_QOS_MARK 2>/dev/null || true",
        "iptables -t mangle -X SR_QOS_MARK 2>/dev/null || true",
        "iptables -N SR_QOS",
        "iptables -t mangle -N SR_QOS_MARK",
        "iptables -I FORWARD -j SR_QOS",
        "iptables -t mangle -I PREROUTING -j SR_QOS_MARK",
    ]
    if qos.get("enabled", False):
        all_rules = qos.get("rules", []) or []
        valid = [(i, r) for i, r in enumerate(all_rules)
                 if r.get("enabled", True)
                 and clients.is_valid_ip(str(r.get("ip", "")).strip())]
        # qdisc 只能建一次。原来在循环里反复 del/add，后一条规则会把前一条的类删掉。
        if any(int(r.get("download", 0) or 0) > 0 for _, r in valid):
            lines += [
                "tc qdisc del dev $IF_LAN root 2>/dev/null || true",
                "tc qdisc add dev $IF_LAN root handle 1: htb default 999",
            ]
        if any(int(r.get("upload", 0) or 0) > 0 for _, r in valid):
            lines += [
                "tc qdisc del dev $IF_WAN root 2>/dev/null || true",
                "tc qdisc add dev $IF_WAN root handle 2: htb default 999",
            ]
        for i, r in valid:
            ip = str(r.get("ip", "")).strip()
            down = int(r.get("download", 0) or 0)
            up = int(r.get("upload", 0) or 0)
            mark = i + 1
            lines += [
                "# %s 下行 %s Mbps / 上行 %s Mbps" % (ip, down, up),
                "iptables -A SR_QOS -s %s -j ACCEPT" % ip,
                "iptables -A SR_QOS -d %s -j ACCEPT" % ip,
                "iptables -t mangle -A SR_QOS_MARK -s %s -j MARK --set-mark %d" % (ip, mark),
                "iptables -t mangle -A SR_QOS_MARK -d %s -j MARK --set-mark %d" % (ip, mark + 100),
            ]
            if down > 0:
                lines += [
                    "tc class add dev $IF_LAN parent 1: classid 1:%d htb rate %dmbit ceil %dmbit" % (mark, down, down),
                    "tc filter add dev $IF_LAN parent 1: protocol ip prio %d handle %d fw classid 1:%d" % (mark, mark, mark),
                ]
            if up > 0:
                lines += [
                    "tc class add dev $IF_WAN parent 2: classid 2:%d htb rate %dmbit ceil %dmbit" % (mark + 100, up, up),
                    "tc filter add dev $IF_WAN parent 2: protocol ip prio %d handle %d fw classid 2:%d" % (mark + 100, mark + 100, mark + 100),
                ]
    lines.append("exit 0")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- 访客网络

def build_guest_script(config):
    g = config.get("clients.guest", {}) or {}
    lines = [
        "#!/bin/sh",
        "# 访客网络隔离 —— 自动生成",
        "iptables -F SR_GUEST 2>/dev/null || true",
        "iptables -X SR_GUEST 2>/dev/null || true",
        "iptables -N SR_GUEST",
        "iptables -I FORWARD -j SR_GUEST",
    ]
    if g.get("enabled", False):
        iface = g.get("interface", "eth2")
        net = g.get("ip_range", "192.168.20.0/24")
        lines += [
            "# 访客网段 %s 接口 %s" % (net, iface),
            "iptables -A SR_GUEST -s %s -o %s -j DROP" % (net, iface) if g.get("isolate_lan", True)
            else "# 允许访客访问内网",
            "iptables -A SR_GUEST -s %s -j ACCEPT" % net,
            "iptables -A SR_GUEST -d %s -j ACCEPT" % net,
        ]
        bw = int(g.get("bandwidth", 0) or 0)
        if bw > 0:
            lines += [
                "tc qdisc del dev %s root 2>/dev/null || true" % iface,
                "tc qdisc add dev %s root handle 1: htb default 1" % iface,
                "tc class add dev %s parent 1: classid 1:1 htb rate %dmbit ceil %dmbit" % (iface, bw, bw),
            ]
    lines.append("exit 0")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- VLAN

def build_vlan_script(config):
    v = config.get("clients.vlan", {}) or {}
    lines = [
        "#!/bin/sh",
        "# VLAN 划分 —— 自动生成（需网卡支持 802.1Q）",
    ]
    if v.get("enabled", False):
        iface = config.get("network.lan.interface", "eth1")
        for entry in v.get("interfaces", []) or []:
            if not entry.get("enabled", True):
                continue
            vid = int(entry.get("id", 0) or 0)
            if not (1 <= vid <= 4094):
                continue
            name = "vlan%d" % vid
            lines += [
                "ip link del %s 2>/dev/null || true" % name,
                "ip link add link %s name %s type vlan id %d" % (iface, name, vid),
                "ip link set %s up" % name,
            ]
            ip = entry.get("ip", "")
            if clients.is_valid_ip(ip):
                lines.append("ip addr add %s/24 dev %s" % (ip, name))
    lines.append("exit 0")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- WireGuard

def build_wireguard_config(config, peers=None):
    v = config.get("clients.vpn", {}) or {}
    lines = [
        "# WireGuard 配置 —— /etc/wireguard/wg0.conf",
        "[Interface]",
        "Address = %s" % v.get("address", "10.8.0.1/24"),
        "ListenPort = %d" % int(v.get("port", 51820)),
        "PrivateKey = %s" % v.get("private_key", ""),
        "PostUp = iptables -A FORWARD -i wg0 -j ACCEPT; iptables -t nat -A POSTROUTING -o %s -j MASQUERADE" %
        config.get("network.wan.interface", "eth0"),
        "PostDown = iptables -D FORWARD -i wg0 -j ACCEPT; iptables -t nat -D POSTROUTING -o %s -j MASQUERADE" %
        config.get("network.wan.interface", "eth0"),
    ]
    for p in (peers if peers is not None else v.get("peers", [])):
        if not p.get("enabled", True):
            continue
        lines += [
            "",
            "[Peer]",
            "# %s" % p.get("name", "peer"),
            "PublicKey = %s" % p.get("public_key", ""),
            "AllowedIPs = %s" % p.get("allowed_ip", "10.8.0.2/32"),
        ]
    return "\n".join(lines) + "\n"


def generate_keypair():
    """生成 WireGuard 密钥对（优先 wg，否则用标准库模拟提示）。"""
    if system.DEMO_MODE:
        import base64
        priv = base64.b64encode(random.randbytes(32)).decode()
        pub = base64.b64encode(random.randbytes(32)).decode()
        return {"private": priv, "public": pub, "demo": True}
    r = system.run(["wg", "genkey"])
    if not r.ok:
        return {"error": "wg 命令不可用，请先安装 wireguard-tools"}
    priv = r.stdout.strip()
    pub = system.run(["wg", "pubkey"], timeout=5)
    # wg pubkey 从 stdin 读
    import subprocess
    p = subprocess.run(["wg", "pubkey"], input=priv, capture_output=True, text=True, timeout=5)
    return {"private": priv, "public": p.stdout.strip()}


# ---------------------------------------------------------------- 告警

DEMO_ALERTS = [
    {"time": "15:26:41", "type": "新设备", "message": "未知设备 AA:BB:CC:DD:EE:77 接入网络", "level": "warn"},
    {"time": "15:22:08", "type": "拦截", "message": "已阻止 192.168.8.105 访问 douyin.com", "level": "info"},
    {"time": "15:15:33", "type": "安全", "message": "检测到端口扫描来自 203.0.113.9", "level": "danger"},
    {"time": "14:58:12", "type": "DDNS", "message": "域名解析已更新至 203.0.113.42", "level": "info"},
]


def get_alerts(config):
    a = config.get("clients.alerts", {}) or {}
    custom = a.get("log", []) or []
    if system.DEMO_MODE:
        return custom + DEMO_ALERTS
    return custom


def add_alert(config, alert_type, message, level="info"):
    a = config.get("clients.alerts", {}) or {}
    logs = a.get("log", []) or []
    logs.insert(0, {
        "time": datetime.datetime.now().strftime("%H:%M:%S"),
        "type": alert_type, "message": message, "level": level,
    })
    config.set("clients.alerts.log", logs[:100])


def apply(config):
    system.write_file(_path("qos.sh"), build_qos_script(config), mode=0o755)
    system.write_file(_path("guest-network.sh"), build_guest_script(config), mode=0o755)
    system.write_file(_path("vlan.sh"), build_vlan_script(config), mode=0o755)
    v = config.get("clients.vpn", {}) or {}
    if v.get("enabled", False):
        system.write_file("/etc/wireguard/wg0.conf", build_wireguard_config(config), mode=0o600)
    if system.DEMO_MODE:
        return system.CommandResult(True, "[演示模式] 企业功能配置已生成", "", 0, True)
    results = [system.run(["sh", _path("qos.sh")]),
               system.run(["sh", _path("guest-network.sh")]),
               system.run(["sh", _path("vlan.sh")])]
    if v.get("enabled", False):
        results.append(system.run(["systemctl", "restart", "wg-quick@wg0"]))
    ok = all(r.ok for r in results)
    return system.CommandResult(ok, "\n".join(r.stdout for r in results),
                                "\n".join(r.stderr for r in results))
