"""
网络配置生成 —— WAN / LAN / PPPoE。
只生成标准 Debian 配置文件，不依赖任何第三方工具。
"""

import os

from . import system


def build_interfaces(config):
    wan_mode = config.get("network.wan.mode", "pppoe")
    wan_if = config.get("network.wan.interface", "eth0")
    lan_if = config.get("network.lan.interface", "eth1")
    lan_ip = config.get("network.lan.ip", "192.168.8.1")
    lan_mask = config.get("network.lan.netmask", "255.255.255.0")

    lines = [
        "# /etc/network/interfaces —— 由软路由系统自动生成",
        "auto lo",
        "iface lo inet loopback",
        "",
        "# WAN 口",
        "auto %s" % wan_if,
    ]

    if wan_mode == "pppoe":
        lines += [
            "iface %s inet manual" % wan_if,
            "",
            "auto dsl-provider",
            "iface dsl-provider inet ppp",
            "    provider dsl-provider",
            "    pre-up /sbin/ip link set %s up" % wan_if,
        ]
    elif wan_mode == "dhcp":
        lines.append("iface %s inet dhcp" % wan_if)
    else:
        static = config.get("network.wan.static", {})
        lines += [
            "iface %s inet static" % wan_if,
            "    address %s" % static.get("ip", ""),
            "    netmask 255.255.255.0",
            "    gateway %s" % static.get("gateway", ""),
            "    dns-nameservers %s" % static.get("dns", "223.5.5.5"),
        ]

    lines += [
        "",
        "# LAN 口",
        "auto %s" % lan_if,
        "iface %s inet static" % lan_if,
        "    address %s" % lan_ip,
        "    netmask %s" % lan_mask,
        "",
    ]
    return "\n".join(lines)


def build_ppp_peer(config):
    wan_if = config.get("network.wan.interface", "eth0")
    username = config.get("network.wan.pppoe.username", "")
    return "\n".join([
        "# /etc/ppp/peers/dsl-provider —— 自动生成",
        "noipdefault",
        "defaultroute",
        "replacedefaultroute",
        "hide-password",
        "noauth",
        "persist",
        "maxfail 0",
        "mtu 1492",
        "plugin rp-pppoe.so %s" % wan_if,
        'user "%s"' % username,
        "usepeerdns",
        "",
    ])


def build_chap_secrets(config):
    username = config.get("network.wan.pppoe.username", "")
    password = config.get("network.wan.pppoe.password", "")
    return '"%s" *\t"%s"\t*\n' % (username, password)


def _default_root():
    if system.DEMO_MODE:
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "etc")
    return "/etc"


def apply(config, root=None):
    """生成并写入网络配置文件。"""
    root = root or _default_root()
    files = {
        os.path.join(root, "network/interfaces"): build_interfaces(config),
        os.path.join(root, "ppp/peers/dsl-provider"): build_ppp_peer(config),
        os.path.join(root, "ppp/chap-secrets"): build_chap_secrets(config),
    }
    for path, content in files.items():
        system.write_file(path, content, mode=0o600 if "chap-secrets" in path else 0o644)
    if system.DEMO_MODE:
        return system.CommandResult(True, "[演示模式] 网络配置已生成（未改真实网卡）", "", 0, True)
    results = [system.run(["systemctl", "restart", "networking"]),
               system.run(["systemctl", "restart", "pppd-dns"])]
    ok = all(r.ok for r in results)
    return system.CommandResult(
        ok, "\n".join(r.stdout for r in results),
        "\n".join(r.stderr for r in results), 0 if ok else 1
    )
