"""
DHCP + DNS 模块 —— 基于 dnsmasq 生成配置，含广告域名过滤。
"""

import os

from . import system

# 内置基础广告域名（可在 Web 界面继续追加）
BUILTIN_AD_DOMAINS = [
    "doubleclick.net", "googleadservices.com", "googlesyndication.com",
    "adservice.google.com", "pagead2.googlesyndication.com",
    "amazon-adsystem.com", "adnxs.com", "crashlytics.com",
    "umeng.com", "admob.com", "baidu.com/ad", "tanx.com",
    "alimama.com", "360.cn/ad", "sina.com.cn/ad",
]


def build_dnsmasq(config):
    lan_if = config.get("network.lan.interface", "eth1")
    lan_ip = config.get("network.lan.ip", "192.168.8.1")
    dhcp_on = config.get("dhcp.enabled", True)
    dns_on = config.get("dns.enabled", True)
    upstream = config.get("dns.upstream", []) or []
    adblock = config.get("dns.adblock", False)
    blocked = config.get("dns.blocked_domains", []) or []
    cache = config.get("dns.cache_size", 4096)

    lines = [
        "# dnsmasq.conf —— 由软路由系统自动生成",
        "interface=%s" % lan_if,
        "listen-address=%s" % lan_ip,
        "bind-interfaces",
        "domain=lan",
        "expand-hosts",
        "local-ttl=3600",
        "",
    ]

    if dns_on:
        lines += ["# 上游 DNS", "port=53", "no-resolv", "all-servers"]
        for server in upstream:
            if server:
                lines.append("server=%s" % server)
        lines += ["", "cache-size=%d" % cache, "dns-forward-max=512", ""]
        if adblock:
            lines += ["# 广告域名过滤"]
            for domain in dict.fromkeys(BUILTIN_AD_DOMAINS + blocked):
                if domain:
                    lines.append("address=/%s/0.0.0.0" % domain.strip())
            lines.append("")

    if dhcp_on:
        start = config.get("dhcp.start", "192.168.8.100")
        end = config.get("dhcp.end", "192.168.8.200")
        lease = config.get("dhcp.lease", "24h")
        lines += [
            "# DHCP 服务",
            "dhcp-range=%s,%s,%s" % (start, end, lease),
            "dhcp-option=3,%s" % lan_ip,
            "dhcp-option=6,%s" % lan_ip,
            "dhcp-leasefile=/var/lib/misc/dnsmasq.leases",
            "",
        ]

    lines += ["# 日志", "log-facility=/var/log/dnsmasq.log", "log-async=25", ""]
    return "\n".join(lines)


def _default_path():
    if system.DEMO_MODE:
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "etc", "dnsmasq.conf")
    return "/etc/dnsmasq.conf"


def build_full_dnsmasq(config):
    """主配置 + 各模块片段合并（静态绑定、应用屏蔽）。"""
    from . import appcontrol, clients
    parts = [build_dnsmasq(config)]
    hosts = clients.build_dhcp_hosts(config)
    blocks = appcontrol.build_dnsmasq_blocks(config)
    if system.DEMO_MODE:
        system.write_file(clients.dhcp_hosts_path(), hosts, mode=0o644)
        system.write_file(appcontrol.app_dnsmasq_path(), blocks, mode=0o644)
        parts += ["conf-file=%s" % clients.dhcp_hosts_path(),
                  "conf-file=%s" % appcontrol.app_dnsmasq_path()]
    else:
        parts += ["conf-dir=/etc/dnsmasq.d,*.conf"]
    return "\n".join(parts)


def apply(config, path=None):
    path = path or _default_path()
    system.write_file(path, build_full_dnsmasq(config), mode=0o644)
    if system.DEMO_MODE:
        return system.CommandResult(True, "[演示模式] dnsmasq 配置已生成", "", 0, True)
    return system.run(["systemctl", "restart", "dnsmasq"])


def get_leases():
    """读取当前 DHCP 租约。"""
    leases = []
    path = "/var/lib/misc/dnsmasq.leases" if not system.DEMO_MODE else None
    if system.DEMO_MODE:
        return [
            {"mac": "aa:bb:cc:dd:ee:01", "ip": "192.168.8.103", "host": "laptop", "expires": "2026-11-29 10:00"},
            {"mac": "aa:bb:cc:dd:ee:02", "ip": "192.168.8.105", "host": "phone", "expires": "2026-11-29 11:30"},
        ]
    try:
        with open(path, "r", encoding="ascii") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 4:
                    import datetime
                    try:
                        exp = datetime.datetime.fromtimestamp(int(parts[0])).strftime("%Y-%m-%d %H:%M")
                    except Exception:
                        exp = parts[0]
                    leases.append({"mac": parts[1], "ip": parts[2], "host": parts[3], "expires": exp})
    except Exception:
        pass
    return leases
