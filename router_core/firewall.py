"""
防火墙 / NAT / 透明代理规则 —— 纯规则生成，可预览、可应用、可回滚。
用 iptables 语法（Debian 可直接用），规则全部带 SR_ 前缀便于清理。
"""

import os

from . import system

CHAIN = "SR_FORWARD"
TPROXY_CHAIN = "SR_TPROXY"
DNS_CHAIN = "SR_DNS"

# 绕过透明代理的保留地址段（国内私网 + 组播 + 特殊用途）
RESERVED_NETS = [
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8",
    "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24",
    "192.168.0.0/16", "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24",
    "224.0.0.0/4", "240.0.0.0/4",
]


def build_rules(config):
    """根据配置生成完整 iptables 规则脚本文本。"""
    lan = config.get("network.lan.interface", "eth1")
    wan = config.get("network.wan.interface", "eth0")
    lan_ip = config.get("network.lan.ip", "192.168.8.1")
    nat_enabled = config.get("firewall.nat", True)
    block_ping = config.get("firewall.block_wan_ping", False)
    dns_enabled = config.get("dns.enabled", True)
    proxy_on = config.get("proxy.enabled", False)
    proxy_port = config.get("proxy.tproxy_port", 7895)
    bypass = config.get("proxy.bypass_reserved", True)

    lines = [
        "#!/bin/sh",
        "# 软路由防火墙规则 —— 由系统自动生成，请勿手改",
        "set -e",
        "",
        "# --- 清理旧规则（幂等） ---",
        "iptables -t filter -F %s 2>/dev/null || true" % CHAIN,
        "iptables -t filter -X %s 2>/dev/null || true" % CHAIN,
        "iptables -t mangle -F %s 2>/dev/null || true" % TPROXY_CHAIN,
        "iptables -t mangle -X %s 2>/dev/null || true" % TPROXY_CHAIN,
        "iptables -t nat -F %s 2>/dev/null || true" % DNS_CHAIN,
        "iptables -t nat -X %s 2>/dev/null || true" % DNS_CHAIN,
        "",
        "# --- 转发链 ---",
        "iptables -t filter -N %s" % CHAIN,
        "iptables -t filter -A FORWARD -j %s" % CHAIN,
        "iptables -t filter -A %s -i %s -o %s -j ACCEPT" % (CHAIN, lan, wan),
        "iptables -t filter -A %s -i %s -o %s -m state --state RELATED,ESTABLISHED -j ACCEPT" % (CHAIN, wan, lan),
        "iptables -t filter -A %s -i %s -o %s -j ACCEPT" % (CHAIN, lan, lan),
        "iptables -t filter -A %s -j DROP" % CHAIN,
    ]

    if nat_enabled:
        lines += [
            "",
            "# --- WAN 口 NAT 伪装 ---",
            "iptables -t nat -A POSTROUTING -o %s -j MASQUERADE" % wan,
        ]

    lines += [
        "",
        "# --- 允许本机 DNS 查询 ---",
        "iptables -t filter -A INPUT -i %s -p udp --dport 53 -j ACCEPT" % lan,
        "iptables -t filter -A INPUT -i %s -p tcp --dport 53 -j ACCEPT" % lan,
        "iptables -t filter -A INPUT -i %s -p tcp --dport 8080 -j ACCEPT" % lan,
        "iptables -t filter -A INPUT -i lo -j ACCEPT",
        "iptables -t filter -A INPUT -m state --state RELATED,ESTABLISHED -j ACCEPT",
    ]
    if block_ping:
        lines.append("iptables -t filter -A INPUT -i %s -p icmp -j DROP" % wan)

    if dns_enabled:
        lines += [
            "",
            "# --- LAN DNS 劫持到本地 dnsmasq ---",
            "iptables -t nat -N %s" % DNS_CHAIN,
            "iptables -t nat -A %s -i %s -p udp --dport 53 -j DNAT --to-destination %s:53" % (DNS_CHAIN, lan, lan_ip),
            "iptables -t nat -A %s -i %s -p tcp --dport 53 -j DNAT --to-destination %s:53" % (DNS_CHAIN, lan, lan_ip),
            "iptables -t nat -A PREROUTING -j %s" % DNS_CHAIN,
        ]

    mode = config.get("proxy.mode", "global")
    if proxy_on and mode in ("global", "rule", "custom"):
        lines += [
            "",
            "# --- 透明代理 TPROXY ---",
            "ip route flush table 100 2>/dev/null || true",
            "ip rule del fwmark 1 lookup 100 2>/dev/null || true",
            "ip route add local 0.0.0.0/0 dev lo table 100",
            "ip rule add fwmark 1 lookup 100",
            "iptables -t mangle -N %s" % TPROXY_CHAIN,
        ]
        if bypass:
            for net in RESERVED_NETS:
                lines.append("iptables -t mangle -A %s -d %s -j RETURN" % (TPROXY_CHAIN, net))
        lines += [
            "iptables -t mangle -A %s -p tcp -j TPROXY --on-port %d --tproxy-mark 0x1/0x1" % (TPROXY_CHAIN, proxy_port),
            "iptables -t mangle -A %s -p udp -j TPROXY --on-port %d --tproxy-mark 0x1/0x1" % (TPROXY_CHAIN, proxy_port),
            "iptables -t mangle -A PREROUTING -i %s -j %s" % (lan, TPROXY_CHAIN),
        ]

    lines += [
        "",
        "# --- 开启内核转发 ---",
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null",
        "exit 0",
        "",
    ]
    return "\n".join(lines)


def build_flush_rules():
    """回滚：清掉本系统创建的所有规则。"""
    return "\n".join([
        "#!/bin/sh",
        "iptables -t filter -F %s 2>/dev/null || true" % CHAIN,
        "iptables -t filter -X %s 2>/dev/null || true" % CHAIN,
        "iptables -t mangle -F %s 2>/dev/null || true" % TPROXY_CHAIN,
        "iptables -t mangle -X %s 2>/dev/null || true" % TPROXY_CHAIN,
        "iptables -t nat -F %s 2>/dev/null || true" % DNS_CHAIN,
        "iptables -t nat -X %s 2>/dev/null || true" % DNS_CHAIN,
        "ip rule del fwmark 1 lookup 100 2>/dev/null || true",
        "ip route flush table 100 2>/dev/null || true",
        "exit 0",
        "",
    ])


def _script_path(name):
    if system.DEMO_MODE:
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "etc", name)
    return os.path.join("/etc/softrouter", name)


def apply(config, script_path=None):
    """生成并应用规则。"""
    script_path = script_path or _script_path("firewall.sh")
    script = build_rules(config)
    system.write_file(script_path, script, mode=0o755)
    if system.DEMO_MODE:
        return system.CommandResult(True, "[演示模式] 规则已生成:" + script_path, "", 0, True)
    return system.run(["sh", script_path])


def flush(script_path=None):
    script_path = script_path or _script_path("firewall-flush.sh")
    script = build_flush_rules()
    system.write_file(script_path, script, mode=0o755)
    if system.DEMO_MODE:
        return system.CommandResult(True, "[演示模式] 回滚规则已生成", "", 0, True)
    return system.run(["sh", script_path])
