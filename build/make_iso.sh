#!/bin/bash
# 一键构建 ISO —— 装依赖 + 构建 + 校验 + 输出路径
# 用法: sudo bash make_iso.sh
# 跑完得到: soft-router/soft-router-bookworm-amd64.iso（爱快式安装盘）
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
DIST=${DIST:-bookworm}
ARCH=${ARCH:-amd64}
ISO="$ROOT/soft-router-$DIST-$ARCH.iso"

echo ""
echo "============================================"
echo "  自建软路由 · 一键制作安装 ISO"
echo "  系统: Debian $DIST / $ARCH"
echo "============================================"
echo ""

if [ "$(id -u)" != "0" ]; then
    echo "请用 sudo 运行: sudo bash build/make_iso.sh" >&2
    exit 1
fi

echo "[1/5] 检查系统"
if [ ! -f /etc/os-release ]; then
    echo "这看起来不是 Debian/Ubuntu，live-build 可能不支持。" >&2
fi
. /etc/os-release 2>/dev/null || true
echo "      当前系统: ${PRETTY_NAME:-未知}"

echo "[2/5] 安装构建依赖"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y --no-install-recommends \
    live-build debootstrap dosfstools parted \
    grub-common grub-pc-bin grub-efi-amd64-bin \
    curl ca-certificates xz-utils >/dev/null
echo "      依赖就绪"

echo "[3/5] 清理上次构建缓存"
if [ -d "$ROOT/build/iso-output" ]; then
    # 只清 live-build 的生成物，保留用户文件
    rm -rf "$ROOT/build/iso-output"/{binary,chroot,image,local,tmp} 2>/dev/null || true
fi
rm -f "$ISO"

echo "[4/5] 构建 ISO（这一步比较久，请耐心等）"
bash "$ROOT/build/build_iso.sh" "$ROOT/build/iso-output"

echo "[5/5] 校验产物"
if [ ! -f "$ISO" ]; then
    echo "构建失败：没有找到 $ISO" >&2
    exit 1
fi
SIZE=$(du -h "$ISO" | cut -f1)
SUM=$(sha256sum "$ISO" | awk '{print $1}')
echo ""
echo "============================================"
echo "  ISO 制作完成"
echo "  文件: $ISO"
echo "  大小: $SIZE"
echo "  SHA256: $SUM"
echo "============================================"
echo ""
echo "下一步："
echo "  1) Windows 上以管理员打开 PowerShell"
echo "  2) .\\flash_router.ps1 -List        # 找到 U 盘盘号"
echo "  3) .\\flash_router.ps1 -Usb -Image \"$ISO\" -Disk N"
echo "  4) U 盘插到软路由机器，开机从 U 盘启动"
echo "  5) 自动进入中文安装菜单 → 选硬盘 → 装完重启"
echo ""
