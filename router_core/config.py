"""
统一配置管理 —— 整个系统只有这一份配置源。
读写 JSON，支持点号路径访问，改动自动落盘，线程安全。
"""

import copy
import json
import os
import threading


DEFAULT_CONFIG = {
    "system": {
        "hostname": "MYROUTER",
        "timezone": "Asia/Shanghai",
        "web_port": 8080,
        "web_user": "admin",
        "web_password": "admin",
        "temp_warn": 75,
        "temp_critical": 85,
    },
    "network": {
        "wan": {
            "mode": "pppoe",              # pppoe / dhcp / static
            "interface": "eth0",
            "pppoe": {"username": "", "password": ""},
            "static": {"ip": "", "gateway": "", "dns": "223.5.5.5"},
        },
        "lan": {
            "interface": "eth1",
            "ip": "192.168.8.1",
            "netmask": "255.255.255.0",
        },
    },
    "dhcp": {
        "enabled": True,
        "start": "192.168.8.100",
        "end": "192.168.8.200",
        "lease": "24h",
    },
    "dns": {
        "enabled": True,
        "upstream": ["223.5.5.5", "119.29.29.29"],
        "adblock": True,
        "blocked_domains": [],
        "cache_size": 4096,
    },
    "proxy": {
        "enabled": False,
        "subscription_url": "",
        "subscription_type": "auto",     # auto / base64 / clash
        "auto_refresh": False,           # 定时自动刷新订阅
        "auto_refresh_interval": 86400,  # 刷新间隔（秒，默认一天）
        "last_refresh_error": "",
        "mode": "global",                # direct / global / rule / custom
        "default_outbound": "proxy",     # custom 模式下未命中规则走哪：proxy / direct / block
        "auto_rules": True,              # 启用内置自动识别规则库
        "auto_priority": "user_first",   # user_first / auto_first
        "rules": [],                     # 自定义规则 [{type, value, action, enabled}]
        "nodes": [],
        "selected_node": "",
        "auto_select": False,              # 自动选路 / 故障切换总开关
        "auto_select_mode": "fastest",     # fastest = 择优；failover = 仅在故障时切换
        "auto_check_interval": 300,        # 后台检测间隔（秒）
        "fail_threshold": 2,               # 当前节点连续失败几次后切换
        "tproxy_port": 7895,
        "dns_port": 1053,
        "bypass_reserved": True,
        "last_update": "",
    },
    "firewall": {
        "nat": True,
        "block_wan_ping": False,
        "upnp": False,
    },
    "clients": {
        "devices": [],                  # [{name, mac, ip, enabled}]
        "access": {
            "enabled": False,
            "only_bound": False,        # 仅已绑定设备可上网
            "rules": [],                # [{target, value, action, start, end, days, note, enabled}]
        },
        "apps": {
            "enabled": False,
            "rules": [],                # [{app, target, action, enabled, note}]
        },
        "scenes": {
            "active": [],               # 已套用的场景 [{key, target, time}]
        },
        "port_forward": [],             # [{name, proto, external_port, internal_ip, internal_port, enabled}]
        "ddns": {
            "enabled": False,
            "provider": "cloudflare",   # cloudflare / dnspod / aliyun
            "domain": "",
            "token": "",
            "secret": "",
            "interval": 600,
            "last_ip": "",
            "last_update": "",
        },
        "qos": {
            "enabled": False,
            "rules": [],                # [{ip, download, upload, priority, enabled}] 单位 Mbps
        },
        "guest": {
            "enabled": False,
            "interface": "eth2",
            "ip_range": "192.168.20.0/24",
            "isolate_lan": True,        # 隔离内网
            "bandwidth": 20,            # Mbps
        },
        "vlan": {
            "enabled": False,
            "interfaces": [],           # [{id, name, interface, ip, dhcp, enabled}]
        },
        "tunnel": {
            "enabled": False,
            "provider": "cloudflare",    # cloudflare / frp
            "token": "",                # Cloudflare Tunnel token
            "server": "",               # FRP 服务器地址
            "server_port": 7000,
            "user": "",
            "frp_token": "",
            "remote_port": 6000,
            "local_port": 8080,
            "remote_name": "softrouter-web",
        },
        "vpn": {
            "enabled": False,
            "type": "wireguard",
            "port": 51820,
            "private_key": "",
            "public_key": "",
            "address": "10.8.0.1/24",
            "peers": [],                # [{name, public_key, allowed_ip, enabled}]
        },
        "alerts": {
            "enabled": True,
            "new_device": True,         # 新设备接入告警
            "high_traffic": False,      # 流量超阈值告警
            "threshold_mbps": 100,
            "blocked_access": True,     # 拦截访问告警
            "log": [],                  # 最近告警 [{time, type, message, level}]
        },
    },
}


def _deep_merge(base, patch):
    """把 patch 深度合并进 base，返回新对象。"""
    result = copy.deepcopy(base)
    for key, value in patch.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


class ConfigManager:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self._lock = threading.RLock()
        self._data = copy.deepcopy(DEFAULT_CONFIG)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.load()

    def load(self):
        with self._lock:
            if os.path.exists(self.path):
                try:
                    with open(self.path, "r", encoding="utf-8") as f:
                        saved = json.load(f)
                    self._data = _deep_merge(DEFAULT_CONFIG, saved)
                except (OSError, ValueError) as exc:
                    raise RuntimeError("配置文件读取失败 %s: %s" % (self.path, exc))
            else:
                self._data = copy.deepcopy(DEFAULT_CONFIG)
                self.save()
        return self._data

    def save(self):
        with self._lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)

    def get(self, key, default=None):
        """支持 get('network.wan.mode') 这种点号路径。"""
        with self._lock:
            node = self._data
            for part in key.split("."):
                if not isinstance(node, dict) or part not in node:
                    return default
                node = node[part]
            return node

    def set(self, key, value):
        with self._lock:
            parts = key.split(".")
            node = self._data
            for part in parts[:-1]:
                if part not in node or not isinstance(node[part], dict):
                    node[part] = {}
                node = node[part]
            node[parts[-1]] = value
            self.save()

    def update(self, patch):
        """深度合并一组配置并落盘。"""
        with self._lock:
            self._data = _deep_merge(self._data, patch)
            self.save()

    def replace(self, data):
        with self._lock:
            self._data = _deep_merge(DEFAULT_CONFIG, data)
            self.save()

    def reset(self):
        with self._lock:
            self._data = copy.deepcopy(DEFAULT_CONFIG)
            self.save()

    def all(self):
        with self._lock:
            return copy.deepcopy(self._data)

    def validate(self):
        """返回问题列表，空列表表示配置合法。"""
        issues = []
        c = self._data
        wan = c["network"]["wan"]
        if wan["mode"] not in ("pppoe", "dhcp", "static"):
            issues.append("WAN 模式不合法")
        if wan["mode"] == "pppoe":
            if not wan["pppoe"]["username"] or not wan["pppoe"]["password"]:
                issues.append("PPPoE 账号密码未填")
        if wan["mode"] == "static" and not wan["static"]["ip"]:
            issues.append("静态 IP 模式未填 IP 地址")
        lan_ip = c["network"]["lan"]["ip"]
        if len(lan_ip.split(".")) != 4:
            issues.append("LAN IP 格式不对")
        if c["proxy"]["enabled"] and not c["proxy"]["nodes"]:
            issues.append("代理已开启但没有可用节点")
        if c["proxy"]["mode"] not in ("direct", "global", "rule", "custom"):
            issues.append("代理模式不合法")
        for rule in c["proxy"].get("rules", []):
            if rule.get("type") not in ("domain", "domain_suffix", "domain_keyword", "ip_cidr", "process", "port"):
                issues.append("规则类型不合法: %s" % rule.get("type"))
            if rule.get("action") not in ("proxy", "direct", "block"):
                issues.append("规则动作不合法: %s" % rule.get("action"))
        return issues
