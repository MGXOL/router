"""
DDNS 动态域名 —— 公网 IP 变了自动更新域名解析。
支持 Cloudflare / DNSPod / 阿里云，只用 Python 标准库 urllib。
"""

import datetime
import json
import urllib.parse
import urllib.request

from . import portforward

PROVIDERS = [
    ("cloudflare", "Cloudflare"),
    ("dnspod", "DNSPod（腾讯）"),
    ("aliyun", "阿里云 DNS"),
]


def _request(url, method="GET", data=None, headers=None):
    headers = headers or {}
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode("utf-8")
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read().decode("utf-8", "replace")


def _split_domain(domain):
    """拆成 主域 + 子域/主机记录。"""
    parts = str(domain or "").strip().lower().split(".")
    if len(parts) < 2:
        return "", ""
    # 简单处理：取最后两段为主域（对 com.cn 之类不完美但够用）
    root = ".".join(parts[-2:])
    record = ".".join(parts[:-2]) if len(parts) > 2 else "@"
    return root, record


def update_cloudflare(domain, token, ip):
    root, _ = _split_domain(domain)
    headers = {"Authorization": "Bearer %s" % token, "Content-Type": "application/json"}
    zones = json.loads(_request("https://api.cloudflare.com/client/v4/zones?name=%s" % root,
                                headers=headers))
    if not zones.get("success") or not zones.get("result"):
        return False, "找不到区域: %s" % root
    zone_id = zones["result"][0]["id"]
    records = json.loads(_request(
        "https://api.cloudflare.com/client/v4/zones/%s/dns_records?type=A&name=%s" %
        (zone_id, domain), headers=headers))
    payload = json.dumps({"type": "A", "name": domain, "content": ip, "ttl": 1}).encode("utf-8")
    if records.get("result"):
        rid = records["result"][0]["id"]
        req = urllib.request.Request(
            "https://api.cloudflare.com/client/v4/zones/%s/dns_records/%s" % (zone_id, rid),
            data=payload, headers=headers, method="PUT")
        with urllib.request.urlopen(req, timeout=15) as r:
            r.read()
    else:
        req = urllib.request.Request(
            "https://api.cloudflare.com/client/v4/zones/%s/dns_records" % zone_id,
            data=payload, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=15) as r:
            r.read()
    return True, "已更新 %s -> %s" % (domain, ip)


def update_dnspod(domain, token, ip):
    root, record = _split_domain(domain)
    id_, key = (token.split(":", 1) + [""])[:2]
    data = {
        "api_token": token,
        "domain": root,
        "sub_domain": record,
        "record_type": "A",
        "record_line": "默认",
        "value": ip,
        "format": "json",
    }
    # 先查记录
    r = json.loads(_request("https://dnsapi.cn/Record.List", method="POST", data=data))
    if r.get("status", {}).get("code") == "1":
        records = r.get("records", [])
        target = next((x for x in records if x.get("name") == record), None)
        if target:
            data["record_id"] = target["id"]
            r2 = json.loads(_request("https://dnsapi.cn/Record.Modify", method="POST", data=data))
            ok = r2.get("status", {}).get("code") == "1"
            return ok, (r2.get("status", {}).get("message", "") if ok else "修改失败")
    return False, "查询记录失败或记录不存在"


def update_aliyun(domain, token, ip):
    root, record = _split_domain(domain)
    ak, secret = (token.split(":", 1) + [""])[:2]
    if not ak or not secret:
        return False, "阿里云需要填 AccessKeyID:AccessKeySecret"
    # 阿里云 API 需要签名，这里给出一个可用但简化的实现（HMAC-SHA1）
    import base64
    import hashlib
    import hmac
    import time
    import uuid

    def sign(params, secret_key):
        query = "&".join("%s=%s" % (k, urllib.parse.quote(str(v), safe=""))
                         for k, v in sorted(params.items()))
        string = "GET&%s&%s" % (urllib.parse.quote("/", safe=""), urllib.parse.quote(query, safe=""))
        h = hmac.new((secret_key + "&").encode(), string.encode(), hashlib.sha1)
        return base64.b64encode(h.digest()).decode()

    params = {
        "Action": "DescribeSubDomains", "DomainName": root,
        "Format": "JSON", "Version": "2015-01-01",
        "AccessKeyId": ak, "SignatureNonce": uuid.uuid4().hex,
        "Timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "SignatureMethod": "HMAC-SHA1", "SignatureVersion": "1.0",
    }
    params["Signature"] = sign(params, secret)
    url = "https://alidns.aliyuncs.com/?" + urllib.parse.urlencode(params)
    try:
        r = json.loads(_request(url))
        records = r.get("SubDomains", {}).get("SubDomain", [])
        target = next((x for x in records if x.get("RR") == record), None)
        if not target:
            return False, "未找到主机记录 %s" % record
        params.update({
            "Action": "UpdateSubDomainRecord", "RR": record, "Value": ip,
            "RecordId": target["RecordId"], "SignatureNonce": uuid.uuid4().hex,
            "Timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        })
        params["Signature"] = sign(params, secret)
        _request("https://alidns.aliyuncs.com/?" + urllib.parse.urlencode(params))
        return True, "已更新 %s -> %s" % (domain, ip)
    except Exception as exc:
        return False, str(exc)[:100]


def update_now(config):
    """立即执行一次 DDNS 更新。"""
    cfg = config.get("clients.ddns", {}) or {}
    if not cfg.get("enabled", False):
        return {"ok": False, "message": "DDNS 未启用"}
    domain = str(cfg.get("domain", "")).strip()
    token = str(cfg.get("token", "")).strip()
    if not domain or not token:
        return {"ok": False, "message": "域名或密钥未填"}

    from . import system
    if system.DEMO_MODE:
        ip = "203.0.113.42"
    else:
        ip = portforward.get_public_ip()
    if not ip:
        return {"ok": False, "message": "获取公网 IP 失败"}

    from . import system
    if system.DEMO_MODE:
        config.update({"clients": {"ddns": {
            "last_ip": ip,
            "last_update": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }}})
        return {"ok": True, "message": "[演示模式] 已模拟更新 %s -> %s" % (domain, ip), "ip": ip}

    provider = cfg.get("provider", "cloudflare")
    try:
        if provider == "cloudflare":
            ok, msg = update_cloudflare(domain, token, ip)
        elif provider == "dnspod":
            ok, msg = update_dnspod(domain, token, ip)
        elif provider == "aliyun":
            ok, msg = update_aliyun(domain, token, ip)
        else:
            return {"ok": False, "message": "不支持的服务商"}
    except Exception as exc:
        return {"ok": False, "message": "更新失败: %s" % str(exc)[:120]}

    if ok:
        config.update({"clients": {"ddns": {
            "last_ip": ip,
            "last_update": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }}})
    return {"ok": ok, "message": msg, "ip": ip}


def status(config):
    cfg = config.get("clients.ddns", {}) or {}
    from . import system
    current = "203.0.113.42" if system.DEMO_MODE else portforward.get_public_ip()
    return {
        "enabled": cfg.get("enabled", False),
        "provider": cfg.get("provider", "cloudflare"),
        "domain": cfg.get("domain", ""),
        "public_ip": current,
        "last_ip": cfg.get("last_ip", ""),
        "last_update": cfg.get("last_update", ""),
        "changed": bool(current and cfg.get("last_ip") and current != cfg.get("last_ip")),
    }
