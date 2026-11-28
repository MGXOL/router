"""
升级与扩展 —— ISO 只是安装介质，装好后的代码在硬盘上，可以单独升级。
设计原则：
  1. 代码和配置分离：升级只覆盖代码白名单，data/ 和 /etc/softrouter 永不覆盖
  2. 覆盖前自动备份，失败可回滚
  3. 新增配置字段由 ConfigManager._deep_merge 补默认值，旧配置自动兼容
  4. 升级包只接受约定白名单文件，拒绝路径穿越和超大包
"""

import json
import os
import shutil
import tarfile
import time

from . import system

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION_FILE = os.path.join(BASE, "VERSION")
MANIFEST_FILE = os.path.join(BASE, "manifest.json")

# 升级包允许覆盖的路径（相对项目根目录）
ALLOWED = (
    "main.py", "VERSION", "manifest.json",
    "router_core/", "webui/",
)

# 绝不允许被升级包碰到的路径
FORBIDDEN = ("data/", "etc/", "build/", ".workbuddy/")

MAX_PACKAGE_SIZE = 50 * 1024 * 1024


def _backup_root():
    if system.DEMO_MODE:
        return os.path.join(BASE, "data", "backups")
    return "/opt/softrouter-backups"


def _incoming_root():
    if system.DEMO_MODE:
        return os.path.join(BASE, "data", "incoming")
    return "/var/lib/softrouter/incoming"


def current_version():
    try:
        with open(VERSION_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "1.0.0"


def _allowed(name):
    clean = name.replace("\\", "/").lstrip("./")
    if not clean or clean.startswith("/") or ".." in clean.split("/"):
        return False
    if any(clean.startswith(p) for p in FORBIDDEN):
        return False
    return any(clean == p or clean.startswith(p) for p in ALLOWED)


def list_backups():
    root = _backup_root()
    if not os.path.isdir(root):
        return []
    out = []
    for name in sorted(os.listdir(root), reverse=True):
        full = os.path.join(root, name)
        if not os.path.isdir(full):
            continue
        version_file = os.path.join(full, "VERSION")
        version = ""
        if os.path.exists(version_file):
            try:
                with open(version_file, "r", encoding="utf-8") as f:
                    version = f.read().strip()
            except OSError:
                pass
        out.append({"tag": name, "version": version or "未知",
                    "time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(full)))})
    return out


def list_addons():
    """插件目录约定：addons/*.py 或 addons/*.json 描述文件。"""
    addon_dir = os.path.join(BASE, "addons")
    if not os.path.isdir(addon_dir):
        return []
    out = []
    for name in sorted(os.listdir(addon_dir)):
        if not (name.endswith(".py") or name.endswith(".json")):
            continue
        full = os.path.join(addon_dir, name)
        desc = ""
        if name.endswith(".json"):
            try:
                with open(full, "r", encoding="utf-8") as f:
                    desc = str(json.load(f).get("description", ""))
            except (OSError, ValueError):
                desc = "描述文件读取失败"
        out.append({"name": name, "description": desc})
    return out


def status():
    return {
        "ok": True,
        "version": current_version(),
        "code_dir": BASE,
        "demo": system.DEMO_MODE,
        "backups": list_backups(),
        "addons": list_addons(),
        "addon_dir": os.path.join(BASE, "addons"),
        "incoming_dir": _incoming_root(),
        "upgrade_steps": [
            "把升级包放进上面 incoming 目录，或在页面填本地路径",
            "系统会先备份当前代码，再覆盖白名单文件",
            "配置和已装插件不会被覆盖",
            "升级后点「重启服务」生效；有问题可用备份回滚",
        ],
    }


def inspect_package(path):
    """校验升级包，返回包内版本和将要覆盖的文件列表。不改动任何东西。"""
    path = os.path.abspath(path or "")
    if not os.path.isfile(path):
        return {"ok": False, "message": "找不到升级包: %s" % path}
    if os.path.getsize(path) > MAX_PACKAGE_SIZE:
        return {"ok": False, "message": "升级包超过 50MB，拒绝处理"}
    try:
        with tarfile.open(path, "r:gz") as tar:
            names = tar.getnames()
            if not names:
                return {"ok": False, "message": "升级包是空的"}
            bad = [n for n in names if not _allowed(n)]
            if bad:
                return {"ok": False, "message": "升级包含不允许的文件: %s" % bad[:5]}
            version = ""
            if "VERSION" in names:
                version = tar.extractfile("VERSION").read().decode("utf-8", "replace").strip()
            files = [n for n in names if not n.endswith("/")]
    except (tarfile.TarError, OSError, ValueError) as exc:
        return {"ok": False, "message": "升级包无法读取: %s" % exc}
    return {"ok": True, "version": version or "未知", "files": files,
            "message": "校验通过：%d 个文件，目标版本 %s" % (len(files), version or "未知")}


def create_package(output_path):
    """把当前代码打成升级包，用于测试或分发给另一台机器。"""
    output_path = os.path.abspath(output_path or "")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with tarfile.open(output_path, "w:gz") as tar:
        for root, dirs, files in os.walk(BASE):
            rel = os.path.relpath(root, BASE).replace("\\", "/")
            if rel == ".":
                rel = ""
            dirs[:] = [d for d in dirs if d != "__pycache__" and _allowed((rel + "/" + d if rel else d) + "/")]
            for name in files:
                if name.endswith(".pyc"):
                    continue
                rel_file = (rel + "/" + name if rel else name)
                if _allowed(rel_file):
                    tar.add(os.path.join(root, name), arcname=rel_file)
    return {"ok": True, "path": output_path,
            "message": "升级包已生成: %s" % output_path}


def _backup_current(tag):
    root = _backup_root()
    os.makedirs(root, exist_ok=True)
    target = os.path.join(root, tag)
    if os.path.exists(target):
        shutil.rmtree(target)
    os.makedirs(target)
    for item in ("main.py", "VERSION", "manifest.json", "router_core", "webui"):
        src = os.path.join(BASE, item)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(target, item), ignore=shutil.ignore_patterns("__pycache__"))
        elif os.path.isfile(src):
            shutil.copy2(src, os.path.join(target, item))
    return target


def install_from_path(path):
    """校验 → 备份 → 覆盖代码 → 返回。配置永远不动。"""
    checked = inspect_package(path)
    if not checked["ok"]:
        return checked
    if system.DEMO_MODE:
        return {"ok": True, "demo": True, "version": checked["version"],
                "files": len(checked["files"]),
                "message": "[演示模式] 升级包校验通过，%d 个文件；真机将自动备份后覆盖代码，配置保持不变。" % len(checked["files"])}

    tag = time.strftime("%Y%m%d-%H%M%S")
    backup = _backup_current(tag)
    tmp = os.path.join(_incoming_root(), "extract-" + tag)
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    os.makedirs(tmp, exist_ok=True)
    try:
        with tarfile.open(os.path.abspath(path), "r:gz") as tar:
            for member in tar.getmembers():
                if not _allowed(member.name):
                    continue
                tar.extract(member, tmp)
        for rel in checked["files"]:
            src = os.path.join(tmp, rel)
            dst = os.path.join(BASE, rel)
            if not os.path.isfile(src):
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
        return {"ok": True, "backup": tag, "version": checked["version"],
                "message": "已升级到 %s，旧代码备份在 %s。请点「重启服务」生效。" % (checked["version"], backup)}
    except Exception as exc:
        # 覆盖失败就回滚
        for item in ("main.py", "VERSION", "manifest.json", "router_core", "webui"):
            src = os.path.join(backup, item)
            dst = os.path.join(BASE, item)
            if os.path.isdir(src):
                if os.path.isdir(dst):
                    shutil.rmtree(dst)
                shutil.copytree(src, dst)
            elif os.path.isfile(src):
                shutil.copy2(src, dst)
        return {"ok": False, "message": "升级失败已自动回滚: %s" % exc}


def rollback(tag):
    root = _backup_root()
    backup = os.path.join(root, os.path.basename(tag or ""))
    if not os.path.isdir(backup):
        return {"ok": False, "message": "找不到备份: %s" % tag}
    for item in ("main.py", "VERSION", "manifest.json", "router_core", "webui"):
        src = os.path.join(backup, item)
        dst = os.path.join(BASE, item)
        if os.path.isdir(src):
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
        elif os.path.isfile(src):
            shutil.copy2(src, dst)
    return {"ok": True, "message": "已回滚到备份 %s，请点「重启服务」生效。" % os.path.basename(backup)}
