"""
节点自动选路 —— 自动测速、选最快节点、故障自动切换。

工作方式：
  1) 后台定时对所有节点做 TCP 延迟探测（不切节点，不打断当前流量）
  2) 同时走本地 mixed-in 探测当前节点是否真的能上网（代理失效也能发现）
  3) 当前节点连续失败达到阈值 → 立刻切到最快可用节点
  4) 发现明显更快的节点（差距 > 抖动保护）→ 自动择优切换
  5) 可在 Web 页面开关、改间隔、手动立即检查

真机通过 Clash API 切换 sing-box 的 proxy selector；演示模式模拟全过程。
"""

import threading
import time
import urllib.request

from . import config as cfgmod
from . import speedtest, system

CLASH_API = "http://127.0.0.1:9090"
PROBE_URL = "https://www.google.com/generate_204"
PROBE_PORT = 7890                       # sing-box mixed-in（见 proxy.py）
JITTER_MS = 50                          # 抖动保护：快这么多少才值得切

_state = {
    "running": False,                   # 后台线程是否存活
    "current": None,                    # 当前选中的 node 名称
    "results": {},                      # name -> metric
    "last_check": 0,
    "switches": 0,                      # 累计切换次数
    "failures": 0,                      # 当前节点连续失败次数
    "probe_latency": None,              # 当前节点走代理的真实延迟 ms
    "last_switch": "",
    "message": "",
}
_lock = threading.RLock()
_timer = None
_stop = threading.Event()


def _config():
    return cfgmod.ConfigManager(system.default_config_path())


def status(config=None):
    cfg = config or _config()
    p = cfg.get("proxy", {}) or {}
    with _lock:
        state = dict(_state)
        results = dict(state["results"])
    return {
        "ok": True,
        "enabled": bool(p.get("auto_select", False)),
        "mode": p.get("auto_select_mode", "fastest"),
        "interval": p.get("auto_check_interval", 300),
        "fail_threshold": p.get("fail_threshold", 2),
        "running": state["running"],
        "current": state["current"] or p.get("selected_node", ""),
        "last_check": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(state["last_check"]))
        if state["last_check"] else "从未",
        "switches": state["switches"],
        "failures": state["failures"],
        "probe_latency": state["probe_latency"],
        "last_switch": state["last_switch"] or "从未",
        "results": results,
        "message": state["message"],
    }


def _switch(index, name):
    """把 sing-box proxy selector 切到 node-index。"""
    if not system.DEMO_MODE:
        req = urllib.request.Request(
            CLASH_API + "/proxies/proxy",
            data=("{\"name\":\"node-%d\"}" % index).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="PUT",
        )
        with urllib.request.urlopen(req, timeout=3) as r:
            if r.status not in (200, 204):
                raise RuntimeError("Clash API 返回 %s" % r.status)
    with _lock:
        _state["switches"] += 1
        _state["current"] = name
        _state["last_switch"] = time.strftime("%Y-%m-%d %H:%M:%S")
        _state["message"] = "已切换到 %s" % name


def _probe_current(timeout=4.0):
    """走本地 mixed-in 探测当前节点是否真的能上网。返回 (是否可用, 延迟ms)。"""
    if system.DEMO_MODE:
        return True, None
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({
            "http": "http://127.0.0.1:%d" % PROBE_PORT,
            "https": "http://127.0.0.1:%d" % PROBE_PORT,
        })
    )
    start = time.monotonic()
    try:
        with opener.open(PROBE_URL, timeout=timeout) as r:
            ok = r.status in (200, 204)
    except Exception:
        return False, None
    return ok, int((time.monotonic() - start) * 1000)


def _rank(r):
    """排序键：可用优先，延迟低优先。"""
    if not r or r.get("status") == "fail" or r.get("latency") is None:
        return (1, 999999)
    return (0, r["latency"])


def check_once(config=None, force=False):
    """测一遍所有节点，必要时切换。返回状态字典。"""
    cfg = config or _config()
    p = cfg.get("proxy", {}) or {}
    nodes = p.get("nodes", []) or []
    if not nodes:
        with _lock:
            _state["message"] = "还没有节点，先拉取订阅"
        return status(cfg)

    mode = p.get("auto_select_mode", "fastest")
    threshold = int(p.get("fail_threshold", 2) or 2)

    # 并发测速：只测节点服务器 TCP 延迟，不切节点、不干扰当前流量
    metrics = speedtest.test_all(cfg, mode="basic")
    result = {}
    for i, node in enumerate(nodes):
        name = node.get("name", "node-%d" % i)
        result[name] = metrics[i] if i < len(metrics) else {}

    # 真实可用性探测：代理开启时才做，否则 mixed-in 未启动会误判
    probe_ok, probe_ms = True, None
    if p.get("enabled", False):
        probe_ok, probe_ms = _probe_current()

    with _lock:
        _state["results"] = result
        _state["last_check"] = time.time()
        _state["probe_latency"] = probe_ms

    usable = [(i, n) for i, n in enumerate(nodes)
              if result.get(n.get("name", "node-%d" % i), {}).get("status") != "fail"]
    usable.sort(key=lambda item: _rank(
        result.get(item[1].get("name", "node-%d" % item[0]), {})))
    if not usable:
        with _lock:
            _state["failures"] += 1
            _state["message"] = "所有节点都不可用，保持当前节点"
        return status(cfg)

    best_i, best_node = usable[0]
    best_name = best_node.get("name", "node-%d" % best_i)
    selected = p.get("selected_node", "") or _state["current"]

    # 当前节点是否已失效：真实探测失败 或 TCP 测速失败
    current_metric = result.get(selected, {})
    current_dead = (not selected) or (not probe_ok) or current_metric.get("status") == "fail"

    with _lock:
        if current_dead:
            _state["failures"] += 1
        else:
            _state["failures"] = 0
        failures = _state["failures"]

    should_switch = False
    reason = ""
    if current_dead and failures >= threshold:
        should_switch, reason = True, "当前节点不可用（连续 %d 次），切换到可用节点" % failures
    elif mode == "fastest" and (force or not selected):
        should_switch, reason = True, "自动选择最快节点"
    elif mode == "fastest" and selected and not current_dead:
        # 已选节点健康：只有明显更快才切，避免来回抖动
        cur = probe_ms if probe_ms is not None else current_metric.get("latency")
        best = result.get(best_name, {}).get("latency")
        guard = max(JITTER_MS, int((cur or 0) * 0.3))
        if cur and best and best + guard < cur:
            should_switch, reason = True, "发现更快的节点（%sms → %sms）" % (cur, best)

    if should_switch:
        try:
            _switch(best_i, best_name)
            cfg.set("proxy.selected_node", best_name)
            with _lock:
                _state["message"] = "%s：%s（%sms）" % (
                    reason, best_name, result.get(best_name, {}).get("latency", "?"))
        except Exception as exc:
            with _lock:
                _state["message"] = "切换失败：%s" % str(exc)[:80]
    else:
        with _lock:
            _state["message"] = "当前节点正常：%s" % (selected or "未选择")

    return status(cfg)


def _loop(config_path):
    interval = 300
    while not _stop.is_set():
        try:
            cfg = cfgmod.ConfigManager(config_path)
            p = cfg.get("proxy", {}) or {}
            if p.get("auto_select", False) and p.get("enabled", False):
                interval = int(p.get("auto_check_interval", 300) or 300)
                check_once(cfg)
            else:
                interval = 5          # 未开启时快速轮询，打开开关能马上生效
        except Exception as exc:
            with _lock:
                _state["message"] = "自动选路异常：%s" % str(exc)[:80]
        _stop.wait(max(5, interval))


def start(config_path=None):
    """启动后台自动选路线程。"""
    global _timer
    if _timer and _timer.is_alive():
        with _lock:
            _state["running"] = True
        return {"ok": True, "message": "自动选路已在运行"}
    _stop.clear()
    path = config_path or system.default_config_path()
    _timer = threading.Thread(target=_loop, args=(path,), daemon=True, name="sr-failover")
    _timer.start()
    with _lock:
        _state["running"] = True
        _state["message"] = "自动选路已启动"
    return {"ok": True, "message": "自动选路已启动"}


def stop():
    """停止后台自动选路线程。"""
    _stop.set()
    with _lock:
        _state["running"] = False
        _state["message"] = "自动选路已停止"
    return {"ok": True, "message": "自动选路已停止"}


def sync(config, config_path=None):
    """配置变更时调用：开启且代理已启用则启动，否则停止。"""
    p = config.get("proxy", {}) or {}
    if p.get("auto_select", False) and p.get("enabled", False):
        return start(config_path)
    return stop()
