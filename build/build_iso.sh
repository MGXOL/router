#!/bin/bash
# 构建可刷入硬盘的软路由 ISO —— 基于 Debian live-build
# 用法: sudo bash build_iso.sh [输出目录]
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${1:-"$ROOT/build/iso-output"}
DIST=${DIST:-bookworm}
ARCH=${ARCH:-amd64}

echo "==> 检查构建环境"
if [ "$(id -u)" != "0" ]; then
    echo "请用 sudo 运行（live-build 需要 root）" >&2
    exit 1
fi
if ! command -v lb >/dev/null 2>&1; then
    echo "正在安装 live-build ..."
    apt-get update
    apt-get install -y --no-install-recommends live-build
fi

echo "==> 准备构建目录: $OUT"
mkdir -p "$OUT"
cd "$OUT"

lb config \
    --distribution "$DIST" \
    --architecture "$ARCH" \
    --binary-images iso-hybrid \
    --archive-areas "main contrib non-free" \
    --bootappend-live "boot=live components hostname=MYROUTER username=root autologin quiet" \
    --apt-recommends false \
    --debian-installer false

echo "==> 放入自建系统文件"
# 注意：不能整个复制 build/ —— 里面的 iso-output 就是当前构建目录，会造成自我嵌套
mkdir -p config/includes.chroot/opt/softrouter/build
cp -a "$ROOT/router_core" "$ROOT/webui" "$ROOT/main.py" "$ROOT/etc" \
      config/includes.chroot/opt/softrouter/
cp "$ROOT/VERSION" "$ROOT/manifest.json" config/includes.chroot/opt/softrouter/ 2>/dev/null || true
cp "$ROOT/build/install_to_disk.sh" "$ROOT/build/install_wizard.sh" \
      "$ROOT/build/gen_default_config.py" "$ROOT/build/chroot_hook.sh" \
      config/includes.chroot/opt/softrouter/build/
chmod 755 config/includes.chroot/opt/softrouter/build/*.sh
mkdir -p config/includes.chroot/opt/softrouter/data config/includes.chroot/opt/softrouter/addons
cp "$ROOT/data"/*.json config/includes.chroot/opt/softrouter/data/ 2>/dev/null || true
mkdir -p config/includes.chroot/var/lib/softrouter/incoming config/includes.chroot/opt/softrouter-backups

# 让 Live 系统启动后自动进入安装向导（root 自动登录 + profile 触发一次）
mkdir -p config/includes.chroot/etc/profile.d
cat > config/includes.chroot/etc/profile.d/99-softrouter-wizard.sh <<'PROFILE'
if [ "$(id -u)" = "0" ] && [ -z "${SR_WIZARD_DONE:-}" ]; then
    export SR_WIZARD_DONE=1
    if [ -x /opt/softrouter/build/install_wizard.sh ]; then
        /opt/softrouter/build/install_wizard.sh
    fi
fi
PROFILE
chmod 644 config/includes.chroot/etc/profile.d/99-softrouter-wizard.sh

mkdir -p config/hooks/live
cp "$ROOT/build/chroot_hook.sh" config/hooks/live/0500-softrouter.hook.chroot
chmod 755 config/hooks/live/0500-softrouter.hook.chroot

echo "==> 开始构建 ISO（这一步会比较久）"
lb build

ISO=$(ls -1 live-image-*.hybrid.iso 2>/dev/null | head -n 1 || true)
if [ -z "$ISO" ]; then
    echo "构建失败：没有生成 ISO" >&2
    exit 1
fi
FINAL="$ROOT/soft-router-$DIST-$ARCH.iso"
mv "$ISO" "$FINAL"
echo "==> 完成: $FINAL"
echo "用 flash_router.ps1 把这个 ISO 写进硬盘即可。"
