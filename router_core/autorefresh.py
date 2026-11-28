"""
订阅自动刷新 —— 定时重新拉取订阅，避免节点过期后无人维护。

成功时更新 last_update 并清空错误；失败时记录错误，节点列表保持原样，
不会因为一次拉取失败就把现有节点清空。
"""

import datetime
import threading
import time

from . import config as cfgmod
from . import proxy, system

_state = {
    "running": False,
    "last_attempt": 0,
    "last_success": 0,
    "count": 0,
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
    last_update = p.get("last_update", "")
    error = p.get("last_refresh_error", "")
    with _lock:
        s = dict(_state)
    return {
        "ok": True,
        "enabled": bool(p.get("auto_refresh", False)),
        "interval": int(p.get("auto_refresh_interval", 86400) or 86400),
        "running": s["running"],
        "last_update": last_update or "从未",
        "last_attempt": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(s["last_attempt"]))
        if s["last_attempt"] else "从未",
        "last_success": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(s["last_success"]))
        if s["last_success"] else "从未",
        "count": s["count"],
        "error": error or "",
        "message": s["message"],
    }


def refresh_once(config=None):
    """立即刷新一次订阅。演示模式模拟，真机实际拉取。"""
    cfg = config or _config()
    p = cfg.get("proxy", {}) or {}
    url = str(p.get("subscription_url", "") or "").strip()
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with _lock:
        _state["last_attempt"] = time.time()

    if not url:
        msg = "订阅地址为空，先填地址"
        with _lock:
            _state["message"] = msg
        return status(cfg)

    try:
        if system.DEMO_MODE:
            # 演示模式不真访问网络，只更新时间，方便看界面效果
            cfg.set("proxy.last_update", now)
            cfg.set("proxy.last_refresh_error", "")
            with _lock:
                _state["count"] += 1
                _state["last_success"] = time.time()
                _state["message"] = "演示模式：已模拟刷新订阅"
        else:
            nodes = proxy.refresh_nodes(cfg)
            cfg.set("proxy.last_refresh_error", "")
            with _lock:
                _state["count"] += 1
                _state["last_success"] = time.time()
                _state["message"] = "已刷新，共 %d 个节点" % len(nodes)
    except Exception as exc:
        msg = str(exc)[:120]
        cfg.set("proxy.last_refresh_error", msg)
        with _lock:
            _state["message"] = "刷新失败：%s" % msg
    return status(cfg)


def _wait_loop(config_path):
    """按配置的间隔等待，可随时被 stop 打断。"""
    while not _stop.is_set():
        try:
            cfg = cfgmod.ConfigManager(config_path)
            p = cfg.get("proxy", {}) or {}
            interval = max(300, int(p.get("auto_refresh_interval", 86400) or 86400))
        except Exception:
            interval = 86400
        if _stop.wait(interval):
            break
        try:
            cfg = cfgmod.ConfigManager(config_path)
            if (cfg.get("proxy.auto_refresh", False)
                    and cfg.get("proxy.subscription_url", "")):
                refresh_once(cfg)
        except Exception as exc:
            with _lock:
                _state["message"] = "自动刷新异常：%s" % str(exc)[:80]


def start(config_path=None):
    global _timer
    if _timer and _timer.is_alive():
        with _lock:
            _state["running"] = True
        return {"ok": True, "message": "订阅自动刷新已在运行"}
    _stop.clear()
    path = config_path or system.default_config_path()
    _timer = threading.Thread(target=_wait_loop, args=(path,), daemon=True, name="sr-refresh")
    _timer.start()
    with _lock:
        _state["running"] = True
        _state["message"] = "订阅自动刷新已启动"
    return {"ok": True, "message": "订阅自动刷新已启动"}


def stop():
    _stop.set()
    with _lock:
        _state["running"] = False
        _state["message"] = "订阅自动刷新已停止"
    return {"ok": True, "message": "订阅自动刷新已停止"}


def sync(config, config_path=None):
    if config.get("proxy.auto_refresh", False):
        return start(config_path)
    return stop()
