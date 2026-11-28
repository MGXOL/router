"""
实用工具 —— 网络诊断、配置备份、快捷开关、服务管理。
"""

import datetime
import json
import os
import re
import socket
import subprocess

from . import system


# ---------------------------------------------------------------- 网络诊断

def ping(host, count=4):
    """ping 测试。"""
    if system.DEMO_MODE:
        import random
        times = [round(random.uniform(8, 45), 1) for _ in range(count)]
        return {
            "ok": True, "host": host, "count": count,
            "sent": count, "received": count,
            "min": min(times), "max": max(times), "avg": round(sum(times) / len(times), 1),
            "times": times, "demo": True,
        }
    param = "-n" if system.platform.system() == "Windows" else "-c"
    r = system.run(["ping", param, str(count), str(host)], timeout=15)
    out = r.stdout + r.stderr
    sent = recv = 0
    m = re.search(r"(\d+) packets transmitted, (\d+) (?:received|packets received)", out)
    if m:
        sent, recv = int(m.group(1)), int(m.group(2))
    times = [float(x) for x in re.findall(r"time[=<]([\d.]+)\s*ms", out)]
    return {
        "ok": recv > 0, "host": host, "count": count,
        "sent": sent or count, "received": recv,
        "min": min(times) if times else 0, "max": max(times) if times else 0,
        "avg": round(sum(times) / len(times), 1) if times else 0,
        "times": times, "output": out[-500:],
    }


def check_port(host, port, timeout=3):
    """端口连通性检测。"""
    if system.DEMO_MODE:
        ok = int(port) in (80, 443, 22, 53, 8080)
        return {"ok": ok, "host": host, "port": int(port),
                "message": "端口开放" if ok else "连接失败/超时", "demo": True}
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return {"ok": True, "host": host, "port": int(port), "message": "端口开放"}
    except Exception as exc:
        return {"ok": False, "host": host, "port": int(port),
                "message": str(exc)[:100]}


def dns_lookup(domain):
    """DNS 解析。"""
    if system.DEMO_MODE:
        return {"ok": True, "domain": domain, "ips": ["93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946"], "demo": True}
    try:
        infos = socket.getaddrinfo(domain, None)
        ips = sorted(set(x[4][0] for x in infos))
        return {"ok": bool(ips), "domain": domain, "ips": ips}
    except Exception as exc:
        return {"ok": False, "domain": domain, "ips": [], "message": str(exc)[:100]}


# ---------------------------------------------------------------- 配置备份

def export_config(config):
    """导出完整配置为 JSON 文本。"""
    data = {
        "_meta": {
            "product": "自建软路由系统",
            "version": "1.0.0",
            "exported_at": datetime.datetime.now().isoformat(timespec="seconds"),
        },
        "config": config.all(),
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def import_config(config, text):
    """导入配置（校验后替换）。"""
    try:
        data = json.loads(text)
        cfg = data.get("config", data)
        if not isinstance(cfg, dict) or "network" not in cfg:
            return {"ok": False, "message": "配置文件格式不对"}
        config.replace(cfg)
        issues = config.validate()
        return {"ok": True, "message": "已导入配置" + ("（有 %d 项需注意：%s）" % (len(issues), "、".join(issues)) if issues else "")}
    except Exception as exc:
        return {"ok": False, "message": "导入失败: %s" % str(exc)[:120]}


# ---------------------------------------------------------------- 快捷开关

def set_all_network(config, enabled):
    """全网断网/恢复：通过 ACS 链控制所有转发。"""
    lines = [
        "#!/bin/sh",
        "# 全网开关 —— 自动生成",
        "iptables -F SR_MASTER 2>/dev/null || true",
        "iptables -X SR_MASTER 2>/dev/null || true",
        "iptables -N SR_MASTER",
        "iptables -I FORWARD -j SR_MASTER",
    ]
    if not enabled:
        lines.append("iptables -A SR_MASTER -j DROP")
    lines.append("exit 0")
    script = "\n".join(lines) + "\n"
    path = (os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "data", "etc", "master-switch.sh") if system.DEMO_MODE
            else "/etc/softrouter/master-switch.sh")
    system.write_file(path, script, mode=0o755)
    if system.DEMO_MODE:
        return {"ok": True, "message": "[演示模式] 全网已" + ("恢复" if enabled else "断开")}
    r = system.run(["sh", path])
    return {"ok": r.ok, "message": r.stdout or r.stderr}


def restart_services():
    units = ["dnsmasq", "networking", "sing-box", "softrouter"]
    if system.DEMO_MODE:
        return {"ok": True, "message": "[演示模式] 服务已模拟重启: " + ", ".join(units)}
    results = []
    for u in units:
        results.append(system.run(["systemctl", "restart", u]))
    ok = all(r.ok for r in results)
    return {"ok": ok, "message": "服务重启" + ("完成" if ok else "部分失败")}


def flush_dns():
    if system.DEMO_MODE:
        return {"ok": True, "message": "[演示模式] DNS 缓存已清"}
    r1 = system.run(["systemctl", "restart", "dnsmasq"])
    r2 = system.run(["rm", "-f", "/var/cache/dnsmasq.cache"])
    return {"ok": r1.ok, "message": "DNS 缓存已清理"}


# ---------------------------------------------------------------- 上网时长

def get_online_time():
    """今日各设备上网时长（从 dnsmasq 日志估算）。"""
    if system.DEMO_MODE:
        return [
            {"ip": "192.168.8.103", "name": "张三笔记本", "minutes": 245, "trend": 12},
            {"ip": "192.168.8.105", "name": "客厅电视", "minutes": 512, "trend": 35},
            {"ip": "192.168.8.110", "name": "外贸工作机", "minutes": 398, "trend": -8},
            {"ip": "192.168.8.121", "name": "手机", "minutes": 96, "trend": 5},
        ]
    # 真机：从 dnsmasq 日志按 IP 统计查询时间跨度
    result = {}
    try:
        with open("/var/log/dnsmasq.log", "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                m = re.search(r"query\[A\]\s+\S+\s+from\s+([0-9.]+)", line)
                if not m:
                    continue
                ip = m.group(1)
                ts = re.match(r"(\w+\s+\d+\s+(\d+):(\d+))", line)
                if ts:
                    result.setdefault(ip, set()).add((int(ts.group(2)), int(ts.group(3))))
    except OSError:
        pass
    return [{"ip": ip, "name": ip, "minutes": len(slots) * 5, "trend": 0}
            for ip, slots in sorted(result.items(), key=lambda x: -len(x[1]))]
