"""
代理订阅与透明代理模块 —— 填订阅地址，一键生成路由规则。
只做通用代理协议配置转换：ss / vmess / vless / trojan / Clash 订阅。
节点内容由使用者自行提供，本模块不内置任何节点，也不推荐任何服务。

>> 合规提示：请自行确认订阅来源与使用方式符合所在地法律法规。
"""

import base64
import datetime
import json
import os
import re
import urllib.parse
import urllib.request

from . import system


# ---------------------------------------------------------------- 订阅拉取

def fetch_subscription(url, timeout=25):
    """拉取订阅内容，返回原始文本。"""
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError("订阅地址必须以 http:// 或 https:// 开头")
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) SoftRouter/1.0",
        "Accept": "*/*",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    for enc in ("utf-8", "gbk", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _try_base64(text):
    """尝试把文本当 base64 解，失败返回原文。"""
    cleaned = re.sub(r"\s+", "", text)
    if len(cleaned) < 16 or not re.fullmatch(r"[A-Za-z0-9+/=_-]+", cleaned):
        return text
    try:
        data = cleaned.replace("-", "+").replace("_", "/")
        data += "=" * (-len(data) % 4)
        decoded = base64.b64decode(data, validate=True).decode("utf-8", "replace")
        if any(s in decoded for s in ("://", "proxies:", "server", "port")):
            return decoded
    except Exception:
        pass
    return text


# ---------------------------------------------------------------- 链接解析

def _split_link(link):
    """拆 'scheme://payload#name'，返回 (scheme, payload, name)。"""
    name = ""
    if "#" in link:
        link, name = link.split("#", 1)
        name = urllib.parse.unquote(name)
    if "://" not in link:
        return "", link, name
    scheme, payload = link.split("://", 1)
    return scheme.lower(), payload, name


def parse_link(link):
    """把单条分享链接解析成统一节点对象。"""
    link = link.strip()
    scheme, payload, name = _split_link(link)

    # vmess:// base64(json)
    if scheme == "vmess":
        try:
            data = payload.replace("-", "+").replace("_", "/")
            data += "=" * (-len(data) % 4)
            obj = json.loads(base64.b64decode(data).decode("utf-8"))
            node = {
                "name": obj.get("ps") or name or "vmess",
                "type": "vmess",
                "server": obj.get("add", ""),
                "port": int(obj.get("port", 443)),
                "uuid": obj.get("id", ""),
                "alter_id": int(obj.get("aid", 0)),
                "cipher": obj.get("scy", "auto"),
                "network": obj.get("net", "tcp"),
                "host": obj.get("host", ""),
                "path": obj.get("path", "/"),
                "tls": obj.get("tls", "") == "tls",
                "sni": obj.get("sni", "") or obj.get("host", ""),
            }
            return node
        except Exception:
            return None

    # vless://uuid@host:port?params
    if scheme == "vless":
        m = re.match(r"([^@]+)@([^:/]+):(\d+)(?:\?(.*))?$", payload)
        if not m:
            return None
        uuid, server, port, query = m.groups()
        params = urllib.parse.parse_qs(query or "")
        return {
            "name": name or params.get("remarks", ["vless"])[0],
            "type": "vless",
            "server": urllib.parse.unquote(server),
            "port": int(port),
            "uuid": uuid,
            "network": params.get("type", ["tcp"])[0],
            "host": params.get("host", [""])[0],
            "path": params.get("path", ["/"])[0],
            "tls": params.get("security", ["none"])[0] != "none",
            "sni": params.get("sni", [""])[0] or params.get("host", [""])[0],
            "flow": params.get("flow", [""])[0],
        }

    # trojan://password@host:port?params
    if scheme == "trojan":
        m = re.match(r"([^@]+)@([^:/]+):(\d+)(?:\?(.*))?$", payload)
        if not m:
            return None
        password, server, port, query = m.groups()
        params = urllib.parse.parse_qs(query or "")
        return {
            "name": name or "trojan",
            "type": "trojan",
            "server": urllib.parse.unquote(server),
            "port": int(port),
            "password": urllib.parse.unquote(password),
            "tls": True,
            "sni": params.get("sni", [""])[0],
            "network": params.get("type", ["tcp"])[0],
            "host": params.get("host", [""])[0],
            "path": params.get("path", ["/"])[0],
        }

    # ss:// 支持传统 base64 和 SIP002
    if scheme == "ss":
        try:
            if "@" not in payload:
                data = payload.replace("-", "+").replace("_", "/")
                data += "=" * (-len(data) % 4)
                payload = base64.b64decode(data).decode("utf-8")
            method_password, server_port = payload.rsplit("@", 1)
            method, password = method_password.split(":", 1)
            server, port = server_port.rsplit(":", 1)
            return {
                "name": name or "ss",
                "type": "ss",
                "server": server,
                "port": int(port),
                "method": method,
                "password": password,
            }
        except Exception:
            return None

    return None


# ---------------------------------------------------------------- Clash YAML

def parse_clash_yaml(text):
    """极简 Clash YAML 解析，只提取 proxies 块。"""
    nodes = []
    lines = text.splitlines()
    in_proxies = False
    current = {}

    def flush():
        if current and current.get("server") and current.get("port"):
            t = current.get("type", "ss").lower()
            node = {
                "name": current.get("name", t),
                "type": t,
                "server": str(current["server"]),
                "port": int(str(current["port"]).split("#")[0].strip()),
                "cipher": current.get("cipher", "auto"),
                "password": current.get("password", ""),
                "uuid": current.get("uuid", ""),
                "alter_id": int(current.get("alterId", 0) or 0),
                "network": current.get("network", "tcp"),
                "host": current.get("host", current.get("Host", "")),
                "path": current.get("path", "/"),
                "tls": str(current.get("tls", "false")).lower() in ("true", "yes"),
                "sni": current.get("sni", current.get("servername", "")),
            }
            nodes.append(node)

    for raw in lines:
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if re.match(r"^proxies\s*:", stripped):
            in_proxies = True
            continue
        if in_proxies and not line.startswith((" ", "-")) and ":" in stripped:
            flush()
            current = {}
            in_proxies = False
            continue
        if not in_proxies:
            continue
        if stripped.startswith("- "):
            flush()
            current = {}
            stripped = stripped[2:].strip()
            if not stripped:
                continue
        if ":" in stripped:
            k, v = stripped.split(":", 1)
            v = v.strip().strip('"').strip("'")
            current[k.strip()] = v
    flush()
    return nodes


# ---------------------------------------------------------------- 统一入口

def parse_subscription_text(text):
    """解析订阅内容 -> 节点列表。"""
    text = _try_base64(text)
    nodes = []
    if "proxies:" in text:
        nodes.extend(parse_clash_yaml(text))
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        node = parse_link(line)
        if node:
            nodes.append(node)
    # 去重：同一服务器 + 同一凭据就是同一个节点。
    # 很多订阅会把「剩余流量 / 套餐到期」这类账号信息当成节点备注重复列出，
    # 这些假节点会混进节点表和自动选路，必须合并掉，并优先保留真实节点名。
    info_words = ("剩余流量", "套餐到期", "流量", "到期", "有效期", "订阅地址", "更新时间", "余额")

    def is_info_name(name):
        return any(w in str(name) for w in info_words)

    def identity(n):
        cred = (str(n.get("uuid", "")), str(n.get("password", "")), str(n.get("method", "")))
        return (n.get("type"), str(n.get("server", "")), int(n.get("port", 0) or 0), cred)

    groups = {}
    order = []
    for n in nodes:
        ident = identity(n)
        if ident not in groups:
            groups[ident] = []
            order.append(ident)
        groups[ident].append(n)
    unique = []
    for ident in order:
        group = groups[ident]
        best = next((n for n in group if not is_info_name(n.get("name", ""))), group[0])
        unique.append(best)
    return unique


def refresh_nodes(config):
    """拉取订阅并更新配置里的节点列表。"""
    url = config.get("proxy.subscription_url", "").strip()
    if not url:
        raise ValueError("订阅地址为空")
    text = fetch_subscription(url)
    nodes = parse_subscription_text(text)
    if not nodes:
        raise ValueError("订阅内容里没解析出可用节点（可试试切换订阅类型）")
    patch = {
        "proxy": {
            "nodes": nodes,
            "selected_node": config.get("proxy.selected_node", "") if any(
                n["name"] == config.get("proxy.selected_node") for n in nodes
            ) else nodes[0]["name"],
            "last_update": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    }
    config.update(patch)
    return nodes


# ---------------------------------------------------------------- 配置生成

def node_to_outbound(node, tag):
    t = node.get("type", "ss")
    out = {
        "type": t,
        "tag": tag,
        "server": node.get("server", ""),
        "server_port": int(node.get("port", 443)),
    }
    if t == "ss":
        out["method"] = node.get("cipher") or "aes-128-gcm"
        out["password"] = node.get("password", "")
    elif t in ("vmess", "vless"):
        out["uuid"] = node.get("uuid", "")
        if t == "vmess":
            out["alter_id"] = int(node.get("alter_id", 0))
            out["security"] = node.get("cipher") or "auto"
        if node.get("tls"):
            out["tls"] = {"enabled": True, "server_name": node.get("sni") or node.get("server", "")}
        network = node.get("network", "tcp")
        if network in ("ws", "http", "grpc", "httpupgrade"):
            out["transport"] = {
                "type": network,
                "host": node.get("host", ""),
                "path": node.get("path", "/"),
            }
    elif t == "trojan":
        out["password"] = node.get("password", "")
        out["tls"] = {"enabled": True, "server_name": node.get("sni") or node.get("server", "")}
    return out


CN_DOMAINS = [
    "cn", "com.cn", "net.cn", "org.cn", "gov.cn", "edu.cn",
    "baidu.com", "qq.com", "taobao.com", "jd.com", "alipay.com",
    "weixin.qq.com", "microsoft.com.cn", "apple.com.cn",
]
CN_IP_CIDRS = [
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8",
    "100.64.0.0/10", "114.0.0.0/8", "116.0.0.0/8", "183.0.0.0/8",
    "202.0.0.0/8", "210.0.0.0/8", "211.0.0.0/8", "218.0.0.0/8",
    "221.0.0.0/8", "223.0.0.0/8",
]


def _rule_to_singbox(rule):
    """把自定义规则转成 sing-box route rule。"""
    rtype = rule.get("type", "domain_suffix")
    value = str(rule.get("value", "")).strip()
    action = rule.get("action", "proxy")
    if not value:
        return None
    key_map = {
        "domain": "domain",
        "domain_suffix": "domain_suffix",
        "domain_keyword": "domain_keyword",
        "ip_cidr": "ip_cidr",
        "process": "process_name",
        "port": "port",
    }
    key = key_map.get(rtype)
    if not key:
        return None
    vals = [v.strip() for v in value.replace(",", " ").split() if v.strip()]
    if rtype == "port":
        vals = [int(v) if v.isdigit() else v for v in vals]
    out = {key: vals}
    out["outbound"] = {"proxy": "proxy", "direct": "direct", "block": "block"}.get(action, "proxy")
    return out


def build_route_rules(config):
    """按模式生成路由规则列表 + 默认出站。"""
    from . import rulesets

    mode = config.get("proxy.mode", "global")
    rules = [{"protocol": "dns", "outbound": "dns-out"},
             {"ip_is_private": True, "outbound": "direct"}]

    auto_on = config.get("proxy.auto_rules", True)
    auto_first = config.get("proxy.auto_priority", "user_first") == "auto_first"

    def user_rules():
        out = []
        for item in config.get("proxy.rules", []) or []:
            if item.get("enabled", True):
                r = _rule_to_singbox(item)
                if r:
                    out.append(r)
        return out

    def auto_rules():
        return rulesets.build_auto_rules() if auto_on else []

    if mode == "global":
        # 全局：除内网和 DNS 外全走代理
        final = "proxy"

    elif mode == "rule":
        # 智能分流：自动识别规则库（国内直连/国外代理/广告屏蔽）
        rules += auto_rules()
        rules += user_rules()
        final = "proxy"

    elif mode == "custom":
        # 自定义：用户规则与自动规则按优先级合并
        u, a = user_rules(), auto_rules()
        rules += (a + u) if auto_first else (u + a)
        final = {"proxy": "proxy", "direct": "direct", "block": "block"}.get(
            config.get("proxy.default_outbound", "proxy"), "proxy")

    else:  # direct
        final = "direct"

    return rules, final


def build_singbox_config(config):
    """生成 sing-box 配置（透明代理 + 按模式分流）。"""
    nodes = config.get("proxy.nodes", []) or []
    tproxy_port = int(config.get("proxy.tproxy_port", 7895))
    route_rules, route_final = build_route_rules(config)

    outbounds = []
    node_tags = []
    for i, node in enumerate(nodes):
        tag = "node-%d" % i
        ob = node_to_outbound(node, tag)
        outbounds.append(ob)
        node_tags.append(tag)

    main_tag = "proxy"
    outbounds.insert(0, {
        "type": "selector",
        "tag": main_tag,
        "outbounds": node_tags + ["direct"],
        "default": "node-0" if node_tags else "direct",
    })
    outbounds += [
        {"type": "direct", "tag": "direct"},
        {"type": "dns", "tag": "dns-out"},
        {"type": "block", "tag": "block"},
    ]

    cfg = {
        "log": {"level": "info", "timestamp": True},
        "dns": {
            "servers": [
                {"tag": "local-dns", "address": "223.5.5.5", "detour": "direct"},
                {"tag": "remote-dns", "address": "https://1.1.1.1/dns-query", "detour": main_tag},
            ],
            "rules": [
                {"domain_suffix": CN_DOMAINS, "server": "local-dns"},
                {"ip_cidr": CN_IP_CIDRS, "server": "local-dns"},
            ],
            "final": "remote-dns",
            "strategy": "ipv4_only",
        },
        "inbounds": [
            {
                "type": "tproxy", "tag": "tproxy-in",
                "listen": "0.0.0.0", "listen_port": tproxy_port,
                "sniff": True, "sniff_override_destination": True,
            },
            {"type": "mixed", "tag": "mixed-in", "listen": "127.0.0.1", "listen_port": 7890},
        ],
        "outbounds": outbounds,
        "experimental": {
            "clash_api": {
                "external_controller": "127.0.0.1:9090",
                "external_ui_download_url": "",
                "secret": "",
            },
        },
        "route": {
            "rules": route_rules,
            "final": route_final,
            "auto_detect_interface": True,
        },
    }
    return json.dumps(cfg, ensure_ascii=False, indent=2)


def _config_path():
    if system.DEMO_MODE:
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "etc", "sing-box.json")
    return "/etc/softrouter/sing-box.json"


def apply(config):
    """生成 sing-box 配置并（真机上）重启服务。"""
    path = _config_path()
    system.write_file(path, build_singbox_config(config), mode=0o600)
    if system.DEMO_MODE:
        return system.CommandResult(True, "[演示模式] sing-box 配置已生成", "", 0, True)
    return system.run(["systemctl", "restart", "sing-box"])


def get_status():
    if system.DEMO_MODE:
        return {"running": False, "demo": True, "message": "演示模式"}
    r = system.run(["systemctl", "is-active", "sing-box"])
    return {"running": r.ok and r.stdout.strip() == "active", "demo": False, "message": r.stdout}
