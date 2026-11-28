#!/usr/bin/env python3
"""生成默认配置文件到 /etc/softrouter/router.json。"""
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from router_core.config import DEFAULT_CONFIG  # noqa: E402

# 兼容非 Linux 环境
if not hasattr(os, "geteuid"):
    TARGET = os.path.join(BASE, "data", "default-router.json")
else:
    TARGET = "/etc/softrouter/router.json" if os.geteuid() == 0 else os.path.join(BASE, "data", "default-router.json")

os.makedirs(os.path.dirname(TARGET), exist_ok=True)
with open(TARGET, "w", encoding="utf-8") as f:
    json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
    f.write("\n")
print("默认配置已生成:", TARGET)
