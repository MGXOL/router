"""
设备快捷管控 —— 流量与访问页直接禁网 / 限速。

不另起一套配置：禁网写进 clients.access.rules，限速写进 clients.qos.rules，
再调用已有的 clients.apply / enterprise.apply 生成 iptables 与 tc 规则。
用 note 前缀标记，便于识别与清除，不碰用户手工添加的规则。
"""

from . import clients, enterprise

BLOCK_PREFIX = "流量页禁网:"
QOS_PREFIX = "流量页限速:"


def status(config):
    """返回每台设备当前生效的管控状态，包含手工添加的规则。

    既接受 ConfigManager（点号路径），也接受 config.all() 的普通字典。
    """
    if hasattr(config, "all"):
        config = config.all()
    c = config.get("clients", {}) or {}
    out = {}
    for r in ((c.get("access", {}) or {}).get("rules", []) or []):
        if not r.get("enabled", True) or str(r.get("target", "ip")) != "ip":
            continue
        ip = str(r.get("value", "")).strip()
        if not clients.is_valid_ip(ip):
            continue
        d = out.setdefault(ip, {})
        if str(r.get("action", "block")) == "block":
            d["blocked"] = True
        elif "blocked" not in d:
            d["blocked"] = False
    for r in ((c.get("qos", {}) or {}).get("rules", []) or []):
        if not r.get("enabled", True):
            continue
        ip = str(r.get("ip", "")).strip()
        if not clients.is_valid_ip(ip):
            continue
        d = out.setdefault(ip, {})
        d["download"] = int(r.get("download", 0) or 0)
        d["upload"] = int(r.get("upload", 0) or 0)
    return out


def set_block(config, ip, blocked):
    """一键禁止 / 恢复某设备上网。"""
    ip = str(ip or "").strip()
    if not clients.is_valid_ip(ip):
        return {"ok": False, "message": "IP 格式不对"}

    note = BLOCK_PREFIX + ip
    # 同一 IP 的规则整体替换，避免出现多条互相冲突的 ACCEPT / DROP
    rules = [r for r in (config.get("clients.access.rules", []) or [])
             if str(r.get("value", "")).strip() != ip]
    if blocked:
        # 插到最前面：优先于用户已有的 allow 规则
        rules.insert(0, {
            "target": "ip", "value": ip, "action": "block",
            "note": note, "enabled": True,
        })
    config.set("clients.access.rules", rules)
    if blocked:
        config.set("clients.access.enabled", True)

    r = clients.apply(config)
    return {
        "ok": r.ok, "ip": ip, "blocked": bool(blocked),
        "message": ("已禁止 %s 上网" % ip) if blocked else ("已恢复 %s 上网" % ip),
    }


def set_qos(config, ip, download, upload):
    """按设备限制上下行，单位 Mbps；两个 0 表示取消限速。"""
    ip = str(ip or "").strip()
    if not clients.is_valid_ip(ip):
        return {"ok": False, "message": "IP 格式不对"}

    def to_int(v):
        try:
            return max(0, min(10000, int(v)))
        except (TypeError, ValueError):
            return 0

    down, up = to_int(download), to_int(upload)
    note = QOS_PREFIX + ip
    # 同一 IP 的限速整体替换，避免 tc 里出现重复 class
    rules = [r for r in (config.get("clients.qos.rules", []) or [])
             if str(r.get("ip", "")).strip() != ip]
    if down or up:
        rules.append({
            "ip": ip, "download": down, "upload": up,
            "priority": 5, "enabled": True, "note": note,
        })
        config.set("clients.qos.enabled", True)
    config.set("clients.qos.rules", rules)

    r = enterprise.apply(config)
    if down or up:
        msg = "已限制 %s：下行 %s Mbps / 上行 %s Mbps" % (
            ip, down or "不限", up or "不限")
    else:
        msg = "已取消 %s 的限速" % ip
    return {"ok": r.ok, "ip": ip, "download": down, "upload": up, "message": msg}
