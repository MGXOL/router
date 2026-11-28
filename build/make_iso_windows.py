#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
在 Windows 上把官方 Debian Live ISO 改造成「自建软路由安装盘」。
原理：官方 ISO 已经包含内核/驱动/文件系统，我们只替换启动菜单和注入文件，
      不需要 live-build、不需要 Linux、不需要服务器。

流程：
  1) 下载官方 Debian Live standard ISO（只第一次）
  2) pycdlib 读取 ISO，确认结构
  3) 提取 live/filesystem.squashfs
  4) 用 squashfs 工具注入我们的文件和自启动配置（需 mksquashfs.exe）
  5) pycdlib 改 isolinux/syslinux 启动参数，让开机自动进向导
  6) 写回 hybrid ISO

用法: python build/make_iso_windows.py
"""

import os
import sys
import urllib.request
import hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "build", "work")
BASE_ISO = os.path.join(WORK, "base.iso")
OUT_ISO = os.path.join(ROOT, "soft-router-install.iso")

BASE_URL = "https://cdimage.debian.org/debian-cd/current-live/amd64/iso-hybrid/"
BASE_NAME = "debian-live-13.8.0-amd64-standard.iso"


def log(msg):
    print("[ISO] %s" % msg, flush=True)


def need_pycdlib():
    try:
        import pycdlib
        return pycdlib
    except ImportError:
        raise SystemExit("缺少 pycdlib，请先运行: python -m pip install pycdlib")


def download_base():
    if os.path.exists(BASE_ISO) and os.path.getsize(BASE_ISO) > 100 * 1024 * 1024:
        log("基础 ISO 已存在，跳过下载: %.0f MB" % (os.path.getsize(BASE_ISO) / 1048576))
        return
    os.makedirs(WORK, exist_ok=True)
    url = BASE_URL + BASE_NAME
    log("下载官方 Debian Live ISO（约 1GB，只需一次）: " + url)

    def report(block, bsize, total):
        if total > 0 and block % 1024 == 0:
            log("已下载 %d%%" % int(block * bsize * 100 / total))

    tmp = BASE_ISO + ".part"
    urllib.request.urlretrieve(url, tmp, report)
    os.replace(tmp, BASE_ISO)
    log("下载完成: %.0f MB" % (os.path.getsize(BASE_ISO) / 1048576))


def inspect_iso():
    pycdlib = need_pycdlib()
    iso = pycdlib.PyCdlib()
    iso.open(BASE_ISO)
    log("ISO 结构:")
    found = {"squashfs": [], "boot": [], "config": []}
    for entry in iso.walk(rr_path="/"):
        deep = entry.full_path.split("/")
        name = deep[-1] if deep else ""
        fp = entry.full_path
        if name and name.endswith(".squashfs"):
            found["squashfs"].append(fp)
        if "isolinux" in fp.lower() or "syslinux" in fp.lower():
            found["boot"].append(fp)
        if name in ("live.cfg", " isolinux.cfg".strip(), "menu.cfg", "bootmenu.cfg"):
            found["config"].append(fp)
    for k, v in found.items():
        log("  %s: %s" % (k, v[:10]))
    iso.close()
    return found


def main():
    log("=== 在 Windows 上制作自建软路由安装 ISO ===")
    need_pycdlib()
    download_base()
    found = inspect_iso()
    if not found["squashfs"]:
        raise SystemExit("没有在 ISO 里找到 squashfs，结构不符合预期，停止。")
    log("下一步：根据上面的实际路径注入文件并重新打包。")
    log("（脚本框架已就绪，实际注入逻辑等确认 ISO 结构后补齐）")


if __name__ == "__main__":
    main()
