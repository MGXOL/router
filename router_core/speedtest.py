"""
节点测速模块 —— 延迟 / 可用性 / 下载速度。
两个层级：
  basic : TCP 连接测延迟，判断节点服务器通不通、大概多快。
  full  : 通过 sing-box 代理实际发起 HTTP 请求，测真实延迟和下载速度。
演示模式下用稳定伪数据，方便先看界面效果。
"""

import concurrent.futures
import hashlib
import socket
import time
import urllib.request

from . import system

# 测速目标（可改）
PROBE_URL = "https://www.google.com/generate_204"
DOWNLOAD_URL = "https://speed.cloudflare.com/__down?bytes=1048576"  # 1MB
CLASH_API = "http://127.0.0.1:9090"


def _fake_metric(node):
    """按节点名生成稳定的伪测速结果，刷新不会乱跳。"""
    key = (node.get("name", "") + node.get("server", "")).encode("utf-8")
    h = int(hashlib.md5(key).hexdigest()[:8], 16)
    latency = 18 + (h % 480)
    if h % 17 == 0:
        return {"latency": None, "status": "fail", "speed": None, "message": "连接失败"}
    speed = round(0.5 + (h % 900) / 100.0, 1)
    status = "good" if latency < 100 else ("ok" if latency < 300 else "slow")
    return {"latency": latency, "status": status, "speed": speed, "message": "演示数据"}


def tcp_latency(host, port, timeout=3.0):
    """TCP 握手延迟（毫秒），失败返回 None。"""
    try:
        start = time.monotonic()
        with socket.create_connection((host, int(port)), timeout=timeout):
            return int((time.monotonic() - start) * 1000)
    except (OSError, ValueError, OverflowError):
        return None


def _grade(latency):
    if latency is None:
        return "fail"
    if latency < 100:
        return "good"
    if latency < 300:
        return "ok"
    return "slow"


def test_basic(node, timeout=3.0):
    """基础测试：只看节点服务器 TCP 通不通。"""
    if system.DEMO_MODE:
        return _fake_metric(node)
    latency = tcp_latency(node.get("server", ""), node.get("port", 443), timeout)
    return {
        "latency": latency,
        "status": _grade(latency),
        "speed": None,
        "message": "TCP 连通" if latency is not None else "TCP 连接失败",
    }


def _switch_node(index, timeout=3.0):
    """通过 sing-box 的 Clash API 切换 selector 到指定节点。"""
    req = urllib.request.Request(
        CLASH_API + "/proxies/proxy",
        data=("{\"name\":\"node-%d\"}" % index).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="PUT",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status == 200 or r.status == 204


def _http_probe(proxy_port, url, timeout=6.0):
    """走本地 HTTP 代理访问目标，返回 (状态码, 耗时秒, 下载字节数)。"""
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({
            "http": "http://127.0.0.1:%d" % proxy_port,
            "https": "http://127.0.0.1:%d" % proxy_port,
        })
    )
    start = time.monotonic()
    with opener.open(url, timeout=timeout) as r:
        data = r.read()
        elapsed = time.monotonic() - start
        return r.status, elapsed, len(data)


def test_full(index, node, config, timeout=6.0):
    """完整测试：切换节点 -> 走代理测延迟 -> 测下载速度。"""
    if system.DEMO_MODE:
        m = _fake_metric(node)
        m["message"] = "演示数据（完整测速）"
        return m
    proxy_port = int(config.get("proxy.tproxy_port", 7895))
    # tproxy 端口同时开了 mixed-in 的话用 7890；这里优先尝试 7890
    http_port = 7890
    try:
        _switch_node(index, timeout=2.0)
    except Exception:
        return {"latency": None, "status": "fail", "speed": None,
                "message": "无法切换节点（检查 sing-box Clash API）"}
    try:
        code, elapsed, _ = _http_probe(http_port, PROBE_URL, timeout)
        latency = int(elapsed * 1000)
    except Exception as exc:
        return {"latency": None, "status": "fail", "speed": None,
                "message": "代理请求失败：%s" % str(exc)[:60]}
    speed = None
    try:
        _, elapsed, size = _http_probe(http_port, DOWNLOAD_URL, timeout + 4)
        speed = round(size / 1024.0 / 1024.0 / max(elapsed, 0.001), 2)
    except Exception:
        pass
    return {
        "latency": latency,
        "status": _grade(latency),
        "speed": speed,
        "message": "HTTP %s" % code,
    }


def test_all(config, mode="basic", timeout=3.0):
    """并发测所有节点，返回结果列表（顺序与 nodes 一致）。"""
    nodes = config.get("proxy.nodes", []) or []
    if not nodes:
        return []

    def one(item):
        i, node = item
        try:
            if mode == "full":
                return test_full(i, node, config, timeout)
            return test_basic(node, timeout)
        except Exception as exc:
            return {"latency": None, "status": "fail", "speed": None,
                    "message": str(exc)[:60]}

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(12, len(nodes) or 1)) as pool:
        return list(pool.map(one, enumerate(nodes)))
