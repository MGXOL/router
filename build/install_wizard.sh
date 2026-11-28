#!/bin/bash
# 爱快风格安装向导 —— ISO 启动后自动进入
# 菜单选盘 -> 二次确认 -> 自动安装 -> 提示重启。不需要手敲任何命令。
# 只依赖 Debian 自带的 whiptail；没有就用纯文本菜单兜底。

set -u
TITLE="自建软路由 · 安装程序"
LOG="/var/log/softrouter-install.log"

# ---------------------------------------------------------------- 基础控件
has_wt() { command -v whiptail >/dev/null 2>&1; }

box() {
    if has_wt; then
        whiptail --title "$TITLE" --msgbox "$1" 18 62 3>&1 1>&2 2>&3
    else
        clear; echo "=== $TITLE ==="; echo; echo "$1"; echo
        read -r -p "按回车继续..." _
    fi
}

ask() {
    # 成功返回 0，取消返回 1
    if has_wt; then
        whiptail --title "$TITLE" --yesno "$1" 16 62 3>&1 1>&2 2>&3
    else
        clear; echo "=== $TITLE ==="; echo; echo "$1"; echo
        read -r -p "输入 y 确认，其它取消: " a
        [ "$a" = "y" ] || [ "$a" = "Y" ]
    fi
}

# menu <标题> <提示> key1 desc1 key2 desc2 ... ; 结果写到全局变量 MENU_RESULT
menu() {
    local ttl="$1" prompt="$2"; shift 2
    if has_wt; then
        MENU_RESULT=$(whiptail --title "$ttl" --menu "$prompt" 20 66 12 \
            "$@" 3>&1 1>&2 2>&3) || MENU_RESULT=""
        return
    fi
    clear; echo "=== $ttl ==="; echo; echo "$prompt"; echo
    local total=$# i=1 k
    while [ $# -gt 0 ]; do
        echo "  $1) $2"; shift 2; i=$((i+1))
    done
    read -r -p "请选择 [1-$((total/2))]: " k
    MENU_RESULT=""
    if [[ "$k" =~ ^[0-9]+$ ]] && [ "$k" -ge 1 ] && [ "$k" -le $((total/2)) ]; then
        eval "MENU_RESULT=\${MENU_KEY_$k:-}"
    fi
}

# 纯文本模式下把 key 存起来
text_keys() {
    local n=1
    while [ $# -gt 0 ]; do
        eval "MENU_KEY_$n=\"$1\""
        shift 2; n=$((n+1))
    done
}

progress() {
    if has_wt; then
        whiptail --title "$TITLE" --infobox "$1" 10 62 3>&1 1>&2 2>&3
    else
        echo ">>> $1"
    fi
}

# ---------------------------------------------------------------- 磁盘探测
root_disk() {
    local src=""
    if command -v findmnt >/dev/null 2>&1; then
        src=$(findmnt -n -o SOURCE / 2>/dev/null | awk '{print $1}')
    fi
    [ -z "$src" ] && src=$(df / 2>/dev/null | tail -1 | awk '{print $1}')
    # /dev/sda1 -> sda ; /dev/nvme0n1p2 -> nvme0n1 ; overlay -> 空
    src=$(echo "$src" | sed -E 's#^/dev/##; s#[0-9]+$##; s#p[0-9]+$##')
    echo "$src"
}

list_disks() {
    # 输出: name|size|model，排除 loop / rom
    lsblk -dn -o NAME,SIZE,MODEL -e 7,11 2>/dev/null | awk '
        NF >= 2 { gsub(/^ +| +$/, "", $3); print $1 "|" $2 "|" $3 }
    '
}

# ---------------------------------------------------------------- 主流程
main_menu() {
    menu "$TITLE" "请选择操作：" \
        1 "安装到硬盘 — 把系统写入硬盘，重启即可使用" \
        2 "进入 Live 系统 — 只体验，不写入硬盘" \
        3 "重启机器"
}

choose_disk() {
    local root; root=$(root_disk)
    local -a keys=() descs=() devs=()
    local line name size model mark i=1
    while IFS='|' read -r name size model; do
        [ -z "$name" ] && continue
        if [ "$name" = "$root" ]; then
            mark="[启动U盘 - 不能选]"
        else
            mark="[可安装]"
        fi
        keys+=("$i"); descs+=("$name  ${size}  ${model:-未知型号}  $mark")
        devs+=("/dev/$name")
        i=$((i+1))
    done < <(list_disks)

    if [ ${#keys[@]} -eq 0 ]; then
        box "没有检测到可用的硬盘。请确认硬盘已接好。"
        return 1
    fi

    local args=()
    local n=0
    while [ $n -lt ${#keys[@]} ]; do
        args+=("${keys[$n]}" "${descs[$n]}")
        n=$((n+1))
    done
    text_keys "${args[@]}"
    menu "$TITLE" "请选择要安装系统的硬盘：" "${args[@]}"

    if [ -z "$MENU_RESULT" ]; then return 1; fi
    local idx=$((MENU_RESULT))
    DISK_CHOICE="${devs[$((idx-1))]}"

    if [ "$DISK_CHOICE" = "/dev/$root" ] || [ "$root" = "$(echo "$DISK_CHOICE" | sed 's#/dev/##')" ]; then
        box "这是当前启动盘（U 盘），不能把系统装到它上面。请另选一块硬盘。"
        return 1
    fi
    return 0
}

do_install() {
    if ! choose_disk; then return 0; fi
    local disk="$DISK_CHOICE"
    if ! ask "即将把系统安装到 $disk。\n\n该硬盘上的所有数据会被永久清除，且无法恢复。\n\n确定继续吗？"; then
        return 0
    fi

    progress "正在安装到 $disk，请稍候…"
    {
        echo "=== 安装开始 $(date) ==="
        echo "目标磁盘: $disk"
    } >> "$LOG" 2>/dev/null

    # --yes 跳过脚本内的二次输入；--wizard 让脚本结束后不自动重启
    if bash /opt/softrouter/build/install_to_disk.sh --yes --wizard "$disk" >>"$LOG" 2>&1; then
        box "安装完成！\n\n请按提示重启，并拔出 U 盘，机器会从硬盘启动。\n\n管理页面：浏览器打开 http://路由器IP:8080\n默认账号 admin / 密码 admin（首次登录请修改）"
        ask "现在重启机器吗？" && reboot -f
    else
        box "安装失败。\n\n详细日志：$LOG\n\n可以返回主菜单重试，或选「进入 Live 系统」手动处理。"
    fi
}

# ---------------------------------------------------------------- 入口
clear 2>/dev/null || true
box "欢迎使用自建软路由安装程序。\n\n本程序会把系统安装到你的硬盘上，\n安装完成后重启即可当软路由使用。\n\n全程中文菜单，不需要敲命令。"

while true; do
    main_menu
    case "$MENU_RESULT" in
        1) do_install ;;
        2) box "正在进入 Live 系统命令行。\n\n如需手动安装，可执行：\nsudo bash /opt/softrouter/build/install_to_disk.sh /dev/sdX"; exit 0 ;;
        3) ask "确定现在重启吗？" && reboot -f ;;
        *) exit 0 ;;
    esac
done
