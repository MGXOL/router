#!/usr/bin/env python3
"""
软路由系统主入口。
    python3 main.py web      启动管理界面
    python3 main.py init     开机初始化（应用全部配置）
    python3 main.py apply    立即应用全部配置
    python3 main.py status   输出系统状态
"""

import argparse
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from router_core import config as cfgmod          # noqa: E402
from router_core import dhcpdns, firewall, network, proxy, system  # noqa: E402
from webui.server import run_server               # noqa: E402


def default_config_path():
    """兼容旧调用，实际路径统一由系统适配层决定。"""
    return system.default_config_path()


def apply_all(cfg):
    steps = []
    steps.append(("网络", network.apply(cfg)))
    steps.append(("DHCP/DNS", dhcpdns.apply(cfg)))
    steps.append(("防火墙", firewall.apply(cfg)))
    if cfg.get("proxy.enabled", False):
        steps.append(("代理", proxy.apply(cfg)))
    for name, result in steps:
        print("%-8s %s %s" % (name, "OK" if result.ok else "FAIL", result.stdout or result.stderr), flush=True)
    return all(r.ok for _, r in steps)


def main():
    ap = argparse.ArgumentParser(description="自建软路由系统 v1.3.2")
    ap.add_argument("action", choices=["web", "init", "apply", "status"])
    ap.add_argument("--config", help="配置文件路径")
    ap.add_argument("--host", default="0.0.0.0", help="Web 监听地址")
    ap.add_argument("--port", type=int, help="Web 端口")
    args = ap.parse_args()

    path = args.config or default_config_path()
    cfg = cfgmod.ConfigManager(path)

    if args.action == "web":
        run_server(path, host=args.host, port=args.port)
    elif args.action in ("init", "apply"):
        ok = apply_all(cfg)
        sys.exit(0 if ok else 1)
    else:
        info = system.get_system_info()
        print("主机名 :", info["hostname"])
        print("系统   :", info["system"])
        print("运行   :", info["uptime"])
        print("配置   :", path)
        print("问题   :", cfg.validate() or "无")
        for iface in system.get_interfaces():
            print("网卡   : %s  %s" % (iface["name"], iface["ip"] or "未获取地址"))


if __name__ == "__main__":
    main()
