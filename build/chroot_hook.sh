#!/bin/bash
# live-build 的 chroot hook —— 安装依赖、注册服务、准备 sing-box
set -e

export DEBIAN_FRONTEND=noninteractive
apt-get update
# 核心包：缺了系统就用不了，必须装成功
apt-get install -y --no-install-recommends \
    python3 python3-minimal \
    dnsmasq ppp \
    iptables iproute2 ethtool \
    curl ca-certificates \
    whiptail dialog \
    linux-image-amd64 firmware-linux-free \
    debootstrap parted dosfstools grub-common grub-pc-bin grub-efi-amd64-bin \
    kmod net-tools smartmontools
# 辅助包：不同发行版包名不一致（rp-pppoe / pppoe / pppoeconf），装不上也不阻断构建
apt-get install -y --no-install-recommends pppoeconf || \
    apt-get install -y --no-install-recommends rp-pppoe || true

mkdir -p /etc/softrouter /var/log /var/lib/misc
cp /opt/softrouter/etc/systemd/softrouter.service /lib/systemd/system/softrouter.service
systemctl enable softrouter.service || true

# sing-box 代理内核：从官方 release 取二进制，取不到不影响系统其它功能
if command -v curl >/dev/null 2>&1; then
    URL=$(curl -fsSL --max-time 20 https://api.github.com/repos/SagerNet/sing-box/releases/latest \
          | grep -o 'https://[^"]*linux-amd64[^"]*\.tar\.gz' | head -n 1 || true)
    if [ -n "$URL" ]; then
        TMP=$(mktemp -d)
        if curl -fsSL --max-time 120 "$URL" -o "$TMP/sb.tgz"; then
            tar -xzf "$TMP/sb.tgz" -C "$TMP"
            SB=$(find "$TMP" -type f -name sing-box -perm -u+x | head -n 1 || true)
            if [ -n "$SB" ]; then
                install -m 755 "$SB" /usr/local/bin/sing-box
                echo "sing-box 已安装"
            fi
        fi
        rm -rf "$TMP"
    else
        echo "警告：未能自动获取 sing-box，代理功能需手动安装内核" >&2
    fi
fi

# 内网穿透客户端：cloudflared（Cloudflare Tunnel）与 frpc（FRP）
# 两者都从官方 release 取二进制，任一失败都不影响 ISO 其余功能。
install_tunnel_clients() {
    command -v curl >/dev/null 2>&1 || return 0
    TMP=$(mktemp -d)
    if curl -fsSL --max-time 180 \
        -o "$TMP/cloudflared" \
        https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64; then
        install -m 755 "$TMP/cloudflared" /usr/local/bin/cloudflared \
            && echo "cloudflared 已安装"
    else
        echo "警告：cloudflared 下载失败，Cloudflare 穿透需手动安装客户端" >&2
    fi

    FRP_URL=$(curl -fsSL --max-time 20 https://api.github.com/repos/fatedier/frp/releases/latest \
              | grep -o 'https://[^"]*frp_[0-9][^"/]*_linux_amd64\.tar\.gz' | head -n 1 || true)
    if [ -n "$FRP_URL" ] && curl -fsSL --max-time 180 "$FRP_URL" -o "$TMP/frp.tgz"; then
        tar -xzf "$TMP/frp.tgz" -C "$TMP" 2>/dev/null || true
        FRPC=$(find "$TMP" -type f -name frpc -perm -u+x | head -n 1 || true)
        if [ -n "$FRPC" ]; then
            install -m 755 "$FRPC" /usr/local/bin/frpc && echo "frpc 已安装"
        else
            echo "警告：frpc 解压失败，FRP 穿透需手动安装客户端" >&2
        fi
    else
        echo "警告：未能自动获取 frpc，FRP 穿透需手动安装客户端" >&2
    fi
    rm -rf "$TMP"
}
install_tunnel_clients || true

# 生成默认配置
python3 /opt/softrouter/build/gen_default_config.py || true

apt-get clean
rm -rf /var/lib/apt/lists/*
