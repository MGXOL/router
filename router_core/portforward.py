"""
端口转发 —— DNAT 把外网访问转成内网服务。生成真实 iptables 规则。
"""

import os
import re

from . import clients, system


def build_rules(config):
    lines = [
        "#!/bin/sh",
        "# 端口转发 —— 自动生成",
        "iptables -t nat -F SR_PORTFWD 2>/dev/null || true",
        "iptables -t nat -X SR_PORTFWD 2>/dev/null || true",
        "iptables -F SR_PORTFWD_FWD 2>/dev/null || true",
        "iptables -X SR_PORTFWD_FWD 2>/dev/null || true",
        "iptables -t nat -N SR_PORTFWD",
        "iptables -N SR_PORTFWD_FWD",
        "iptables -t nat -A PREROUTING -j SR_PORTFWD",
        "iptables -I FORWARD -j SR_PORTFWD_FWD",
    ]
    wan = config.get("network.wan.interface", "eth0")
    lan = config.get("network.lan.interface", "eth1")
    for r in config.get("clients.port_forward", []) or []:
        if not r.get("enabled", True):
            continue
        proto = r.get("proto", "tcp")
        if proto not in ("tcp", "udp"):
            continue
        ext = str(r.get("external_port", "")).strip()
        ip = str(r.get("internal_ip", "")).strip()
        internal = str(r.get("internal_port", "")).strip()
        if not (ext.isdigit() and internal.isdigit() and clients.is_valid_ip(ip)):
            continue
        name = re.sub(r"[\r\n]", " ", str(r.get("name", "forward")))[:40]
        lines.append("# %s" % name)
        lines.append("iptables -t nat -A SR_PORTFWD -i %s -p %s --dport %s "
                     "-j DNAT --to-destination %s:%s" % (wan, proto, ext, ip, internal))
        lines.append("iptables -A SR_PORTFWD_FWD -d %s -p %s --dport %s -j ACCEPT" % (ip, proto, internal))
    lines += ["exit 0", ""]
    return "\n".join(lines)


def script_path():
    if system.DEMO_MODE:
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "etc", "port-forward.sh")
    return "/etc/softrouter/port-forward.sh"


def apply(config):
    system.write_file(script_path(), build_rules(config), mode=0o755)
    if system.DEMO_MODE:
        return system.CommandResult(True, "[演示模式] 端口转发规则已生成", "", 0, True)
    return system.run(["sh", script_path()])


def get_public_ip():
    """从多个源获取公网 IP。"""
    import urllib.request
    sources = [
        "https://api.ipify.org",
        "https://ifconfig.me/ip",
        "https://icanhazip.com",
    ]
    for url in sources:
        try:
            with urllib.request.urlopen(url, timeout=8) as r:
                ip = r.read().decode("utf-8", "replace").strip()
                if clients.is_valid_ip(ip):
                    return ip
        except Exception:
            continue
    return "127.0.0.1" if system.DEMO_MODE else ""
