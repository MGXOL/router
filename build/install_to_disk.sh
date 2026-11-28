#!/bin/bash
# 从 Live ISO 启动后执行：把软路由系统正式安装到硬盘（配置持久化）。
# 用法: sudo bash /opt/softrouter/build/install_to_disk.sh /dev/sda
# 向导调用: sudo bash install_to_disk.sh --yes --wizard /dev/sda
set -euo pipefail

YES=0
WIZARD=0
while [ $# -gt 0 ]; do
    case "$1" in
        --yes)    YES=1; shift ;;
        --wizard) WIZARD=1; shift ;;
        *) break ;;
    esac
done

DISK=${1:-}
if [ -z "$DISK" ] || [ ! -b "$DISK" ]; then
    echo "用法: $0 /dev/sda  （目标磁盘）" >&2
    echo "先用 lsblk 确认盘号，写错盘会丢数据。" >&2
    exit 1
fi
if [ "$(id -u)" != "0" ]; then echo "需要 root" >&2; exit 1; fi

echo "============================================"
echo " 目标磁盘: $DISK"
lsblk "$DISK"
echo "============================================"
if [ "$YES" -eq 1 ]; then
    echo "向导已确认，目标磁盘: $DISK"
else
    read -p "确认要清空 $DISK 并安装系统吗？输入 YES 继续: " ANS
    [ "$ANS" = "YES" ] || { echo "已取消"; exit 0; }
fi

# NVMe 分区名是 nvme0n1p1，SATA 是 sda1
if [[ "$DISK" =~ [0-9]$ ]]; then P="${DISK}p"; else P="${DISK}"; fi

echo "==> 分区（GPT：bios_grub + EFI + 根分区，UEFI/BIOS 都能启动）"
parted -s "$DISK" mklabel gpt
parted -s "$DISK" mkpart primary 1MiB 2MiB
parted -s "$DISK" set 1 bios_grub on
parted -s "$DISK" mkpart ESP fat32 2MiB 514MiB
parted -s "$DISK" set 2 boot on
parted -s "$DISK" mkpart primary ext4 514MiB 100%
partprobe "$DISK" || true
sleep 1

BOOT="${P}2"
ROOT="${P}3"
[ -b "$BOOT" ] && [ -b "$ROOT" ] || { echo "分区创建失败" >&2; exit 1; }

echo "==> 格式化"
mkfs.vfat -F32 "$BOOT"
mkfs.ext4 -F "$ROOT"

echo "==> 挂载"
mount "$ROOT" /mnt
mkdir -p /mnt/boot/efi
mount "$BOOT" /mnt/boot/efi

echo "==> 安装 Debian 基础系统"
debootstrap --arch amd64 bookworm /mnt

echo "==> 写入 apt 源（debootstrap 默认不带，不写就装不了软件）"
cat > /mnt/etc/apt/sources.list <<'EOF'
deb http://deb.debian.org/debian bookworm main contrib non-free
deb http://deb.debian.org/debian bookworm-updates main contrib non-free
deb http://security.debian.org/debian-security bookworm-security main contrib non-free
EOF

echo "==> 复制自建软路由系统"
mkdir -p /mnt/opt/softrouter /mnt/etc/softrouter /mnt/opt/softrouter-backups \
         /mnt/var/lib/softrouter/incoming /mnt/opt/softrouter/addons
cp -a /opt/softrouter/. /mnt/opt/softrouter/
cp /etc/softrouter/router.json /mnt/etc/softrouter/ 2>/dev/null || true
cp /lib/systemd/system/softrouter.service /mnt/lib/systemd/system/ 2>/dev/null || true

echo "==> 写入 fstab"
ROOT_UUID=$(blkid -s UUID -o value "$ROOT")
BOOT_UUID=$(blkid -s UUID -o value "$BOOT")
cat > /mnt/etc/fstab <<EOF
UUID=$ROOT_UUID / ext4 defaults,noatime 0 1
UUID=$BOOT_UUID /boot/efi vfat defaults 0 2
EOF

echo "==> chroot 配置"
mount --bind /dev /mnt/dev
mount --bind /proc /mnt/proc
mount --bind /sys /mnt/sys
mount --bind /dev/pts /mnt/dev/pts

# 生成一个随机 root 密码，结束时会打印，避免默认弱密码
ROOTPW=$(tr -dc 'A-Za-z0-9' </dev/urandom | head -c 12)

chroot /mnt /bin/bash <<'CHROOT'
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
    python3 dnsmasq ppp rp-pppoe iptables iproute2 ethtool \
    curl ca-certificates grub-common grub-pc-bin grub-efi-amd64-bin \
    locales
echo "Asia/Shanghai" > /etc/timezone
ln -sf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime
echo "MYROUTER" > /etc/hostname
systemctl enable softrouter.service
apt-get clean
rm -rf /var/lib/apt/lists/*
CHROOT

echo "root:$ROOTPW" | chroot /mnt chpasswd

# 装到硬盘后不能再弹安装向导，只保留给 Live ISO 用
rm -f /mnt/etc/profile.d/99-softrouter-wizard.sh

echo "==> 安装 GRUB（UEFI + BIOS 双引导）"
chroot /mnt grub-install --target=x86_64-efi --efi-directory=/boot/efi --bootloader-id=SOFTROUTER
chroot /mnt grub-install --target=i386-pc "$DISK" || echo "警告：BIOS 引导安装失败，UEFI 仍可用" >&2
chroot /mnt update-grub

echo "==> 收尾"
umount /mnt/dev/pts
umount /mnt/dev
umount /mnt/proc
umount /mnt/sys
umount /mnt/boot/efi
umount /mnt

echo ""
echo "==> 安装完成。拔掉安装介质，重启后从硬盘启动。"
echo "    管理界面: http://<路由器IP>:8080  账号 admin / admin"
echo "    控制台 root 密码: $ROOTPW   （请登录后立即修改）"
echo "    以后加功能：管理界面 → 系统 → 系统升级与扩展，配置不会被覆盖。"
echo "$ROOTPW" > /tmp/softrouter-rootpw   # 向导读取用

if [ "$WIZARD" -eq 1 ]; then
    echo "==> 向导模式：安装结束，由向导接管重启。"
else
    read -p "现在重启吗？输入 reboot 重启，其它任意键稍后手动重启: " RB
    if [ "$RB" = "reboot" ]; then reboot -f; fi
fi
