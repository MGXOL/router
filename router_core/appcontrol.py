"""
应用控制 —— 按软件/应用限制某设备能不能用。
原理：把应用映射到它依赖的域名和端口，生成 dnsmasq 域名屏蔽 + iptables 端口规则。
对 HTTPS 应用，域名层拦截最有效；对游戏等固定端口应用，端口层拦截最有效。
"""

import os
import re

from . import clients, system

# 内置应用库: 名称 -> {suffix: 域名后缀, ports: [端口], proto: tcp/udp/both, icon: 分类}
APP_LIBRARY = {
    "wechat": {
        "name": "微信", "category": "社交",
        "suffix": ["wechat.com", "weixin.qq.com", "qq.com", "tencent.com"],
        "ports": [], "proto": "tcp",
    },
    "qq": {
        "name": "QQ", "category": "社交",
        "suffix": ["qq.com", "tencent.com"], "ports": [], "proto": "tcp",
    },
    "douyin": {
        "name": "抖音", "category": "短视频",
        "suffix": ["douyin.com", "tiktok.com", "byteimg.com", "bytedance.com", "snssdk.com"],
        "ports": [], "proto": "tcp",
    },
    "kuaishou": {
        "name": "快手", "category": "短视频",
        "suffix": ["kuaishou.com", "kuaishoucdn.com"], "ports": [], "proto": "tcp",
    },
    "bilibili": {
        "name": "B站", "category": "视频",
        "suffix": ["bilibili.com", "biliapi.net", "bilivideo.com"], "ports": [], "proto": "tcp",
    },
    "youtube": {
        "name": "YouTube", "category": "视频",
        "suffix": ["youtube.com", "ytimg.com", "googlevideo.com", "youtu.be"],
        "ports": [], "proto": "tcp",
    },
    "netflix": {
        "name": "Netflix", "category": "视频",
        "suffix": ["netflix.com", "nflxvideo.net", "nflximg.net"], "ports": [], "proto": "tcp",
    },
    "game_lol": {
        "name": "英雄联盟", "category": "游戏",
        "suffix": ["lol.qq.com", "riotgames.com"], "ports": [5000, 5010, 5222], "proto": "both",
    },
    "game_pubg": {
        "name": "绝地求生", "category": "游戏",
        "suffix": ["pubg.com", "battlenet.com.cn"], "ports": [27015, 27016], "proto": "both",
    },
    "game_minecraft": {
        "name": "我的世界", "category": "游戏",
        "suffix": ["minecraft.net", "mojang.com"], "ports": [25565], "proto": "both",
    },
    "steam": {
        "name": "Steam", "category": "游戏",
        "suffix": ["steampowered.com", "steamcommunity.com", "steamstatic.com"],
        "ports": [27000, 27030, 27036], "proto": "both",
    },
    "thunder": {
        "name": "迅雷", "category": "下载",
        "suffix": ["xunlei.com", "sandai.net"], "ports": [], "proto": "tcp",
    },
    "bt": {
        "name": "BT 下载", "category": "下载",
        "suffix": [], "ports": [6881, 6882, 6883, 6884, 6885, 6886, 6887, 6888, 6889],
        "proto": "both",
    },
    "taobao": {
        "name": "淘宝", "category": "购物",
        "suffix": ["taobao.com", "tmall.com", "alicdn.com"], "ports": [], "proto": "tcp",
    },
    "jd": {
        "name": "京东", "category": "购物",
        "suffix": ["jd.com", "jdcdn.com"], "ports": [], "proto": "tcp",
    },
    "p2p_video": {
        "name": "P2P 影视", "category": "视频",
        "suffix": [], "ports": [8000, 8001, 9000], "proto": "both",
    },
    # ---------- 社交 ----------
    "weibo": {"name": "微博", "category": "社交", "suffix": ["weibo.com", "sina.com.cn", "weibo.cn"], "ports": [], "proto": "tcp"},
    "tieba": {"name": "百度贴吧", "category": "社交", "suffix": ["tieba.baidu.com", "baidu.com"], "ports": [], "proto": "tcp"},
    "zhihu": {"name": "知乎", "category": "社交", "suffix": ["zhihu.com", "zhimg.com"], "ports": [], "proto": "tcp"},
    "xiaohongshu": {"name": "小红书", "category": "社交", "suffix": ["xiaohongshu.com", "xhscdn.com"], "ports": [], "proto": "tcp"},
    "douban": {"name": "豆瓣", "category": "社交", "suffix": ["douban.com", "doubanio.com"], "ports": [], "proto": "tcp"},
    "telegram": {"name": "Telegram", "category": "社交", "suffix": ["telegram.org", "t.me", "telegram.me"], "ports": [], "proto": "tcp"},
    "whatsapp": {"name": "WhatsApp", "category": "社交", "suffix": ["whatsapp.com", "wa.me"], "ports": [5222, 5223], "proto": "tcp"},
    "messenger": {"name": "Messenger", "category": "社交", "suffix": ["messenger.com", "facebook.com"], "ports": [], "proto": "tcp"},
    "twitter": {"name": "X / Twitter", "category": "社交", "suffix": ["twitter.com", "x.com", "twimg.com"], "ports": [], "proto": "tcp"},
    "facebook": {"name": "Facebook", "category": "社交", "suffix": ["facebook.com", "fbcdn.net"], "ports": [], "proto": "tcp"},
    "instagram": {"name": "Instagram", "category": "社交", "suffix": ["instagram.com", "cdninstagram.com"], "ports": [], "proto": "tcp"},
    "linkedin": {"name": "LinkedIn", "category": "商务", "suffix": ["linkedin.com", "licdn.com"], "ports": [], "proto": "tcp"},
    "skype": {"name": "Skype", "category": "商务", "suffix": ["skype.com", "live.com"], "ports": [], "proto": "tcp"},
    "zoom": {"name": "Zoom", "category": "商务", "suffix": ["zoom.us", "zoom.com"], "ports": [3478, 3479, 8801], "proto": "udp"},
    "teams": {"name": "Teams", "category": "商务", "suffix": ["teams.microsoft.com", "microsoft.com"], "ports": [], "proto": "tcp"},
    "slack": {"name": "Slack", "category": "商务", "suffix": ["slack.com", "slack-files.com"], "ports": [], "proto": "tcp"},
    "dingtalk": {"name": "钉钉", "category": "商务", "suffix": ["dingtalk.com", "alibaba.com"], "ports": [], "proto": "tcp"},
    "feishu": {"name": "飞书", "category": "商务", "suffix": ["feishu.cn", "larksuite.com"], "ports": [], "proto": "tcp"},
    "wecom": {"name": "企业微信", "category": "商务", "suffix": ["work.weixin.qq.com", "qq.com"], "ports": [], "proto": "tcp"},
    # ---------- 视频影音 ----------
    "iqiyi": {"name": "爱奇艺", "category": "视频", "suffix": ["iqiyi.com", "qiyipic.com"], "ports": [], "proto": "tcp"},
    "youku": {"name": "优酷", "category": "视频", "suffix": ["youku.com", "ykimg.com"], "ports": [], "proto": "tcp"},
    "mgtv": {"name": "芒果TV", "category": "视频", "suffix": ["mgtv.com", "hunantv.com"], "ports": [], "proto": "tcp"},
    "tencent_video": {"name": "腾讯视频", "category": "视频", "suffix": ["v.qq.com", "qqlive.com"], "ports": [], "proto": "tcp"},
    "kuaishou_video": {"name": "快手极速版", "category": "短视频", "suffix": ["kuaishou.com", "gifshow.com"], "ports": [], "proto": "tcp"},
    "tiktok": {"name": "TikTok", "category": "短视频", "suffix": ["tiktok.com", "tiktokcdn.com"], "ports": [], "proto": "tcp"},
    "hulu": {"name": "Hulu", "category": "视频", "suffix": ["hulu.com", "huluim.com"], "ports": [], "proto": "tcp"},
    "disney": {"name": "Disney+", "category": "视频", "suffix": ["disneyplus.com", "disney.com"], "ports": [], "proto": "tcp"},
    "hbo": {"name": "HBO Max", "category": "视频", "suffix": ["hbomax.com", "max.com", "hbo.com"], "ports": [], "proto": "tcp"},
    "prime_video": {"name": "Prime Video", "category": "视频", "suffix": ["primevideo.com", "amazon.com"], "ports": [], "proto": "tcp"},
    "spotify": {"name": "Spotify", "category": "音乐", "suffix": ["spotify.com", "spotifycdn.com"], "ports": [], "proto": "tcp"},
    "netease_music": {"name": "网易云音乐", "category": "音乐", "suffix": ["music.163.com", "netease.com"], "ports": [], "proto": "tcp"},
    "qq_music": {"name": "QQ音乐", "category": "音乐", "suffix": ["y.qq.com", "qq.com"], "ports": [], "proto": "tcp"},
    "kugou": {"name": "酷狗音乐", "category": "音乐", "suffix": ["kugou.com", "kugoucdn.com"], "ports": [], "proto": "tcp"},
    "twitch": {"name": "Twitch", "category": "直播", "suffix": ["twitch.tv", "jtwn.io"], "ports": [], "proto": "tcp"},
    "huya": {"name": "虎牙直播", "category": "直播", "suffix": ["huya.com", "huyacdn.com"], "ports": [], "proto": "tcp"},
    "douyu": {"name": "斗鱼直播", "category": "直播", "suffix": ["douyu.com", "douyucdn.cn"], "ports": [], "proto": "tcp"},
    "bilibili_live": {"name": "B站直播", "category": "直播", "suffix": ["live.bilibili.com"], "ports": [], "proto": "tcp"},
    # ---------- 游戏 ----------
    "game_dnf": {"name": "地下城与勇士", "category": "游戏", "suffix": ["dnf.qq.com"], "ports": [10000, 10100], "proto": "both"},
    "game_cf": {"name": "穿越火线", "category": "游戏", "suffix": ["cf.qq.com"], "ports": [13000, 13001], "proto": "both"},
    "game_wow": {"name": "魔兽世界", "category": "游戏", "suffix": ["blizzard.com", "battlenet.com"], "ports": [3724, 6112], "proto": "both"},
    "game_lolm": {"name": "英雄联盟手游", "category": "游戏", "suffix": ["lolm.qq.com"], "ports": [5222], "proto": "both"},
    "game_honor": {"name": "王者荣耀", "category": "游戏", "suffix": ["pvp.qq.com", "tencent.com"], "ports": [], "proto": "tcp"},
    "game_genshin": {"name": "原神", "category": "游戏", "suffix": ["genshin.hoyoverse.com", "hoyoverse.com", "mihoyo.com"], "ports": [], "proto": "tcp"},
    "game_honkai": {"name": "崩坏：星穹铁道", "category": "游戏", "suffix": ["hsr.hoyoverse.com"], "ports": [], "proto": "tcp"},
    "game_epic": {"name": "Epic Games", "category": "游戏", "suffix": ["epicgames.com", "fortnite.com"], "ports": [], "proto": "tcp"},
    "game_battle": {"name": "战网", "category": "游戏", "suffix": ["battlenet.com.cn", "blizzard.com"], "ports": [1119, 3724], "proto": "both"},
    "game_roblox": {"name": "Roblox", "category": "游戏", "suffix": ["roblox.com"], "ports": [], "proto": "tcp"},
    "game_switch": {"name": "任天堂", "category": "游戏", "suffix": ["nintendo.com", "nintendoswitch.com"], "ports": [], "proto": "udp"},
    "game_psn": {"name": "PlayStation", "category": "游戏", "suffix": ["playstation.com", "sony.com"], "ports": [3478, 3658], "proto": "udp"},
    "game_xbox": {"name": "Xbox Live", "category": "游戏", "suffix": ["xboxlive.com", "microsoft.com"], "ports": [3074, 3544], "proto": "udp"},
    # ---------- 下载 / P2P ----------
    "qbittorrent": {"name": "qBittorrent", "category": "下载", "suffix": [], "ports": [6881, 6882, 6883, 6884, 6885, 6886, 6887, 6888, 6889], "proto": "both"},
    "transmission": {"name": "Transmission", "category": "下载", "suffix": [], "ports": [51413], "proto": "both"},
    "aria2": {"name": "Aria2", "category": "下载", "suffix": [], "ports": [6800, 51413], "proto": "both"},
    # ---------- 网盘 ----------
    "baidu_netdisk": {"name": "百度网盘", "category": "网盘", "suffix": ["pan.baidu.com", "yun.baidu.com"], "ports": [], "proto": "tcp"},
    "aliyun_netdisk": {"name": "阿里云盘", "category": "网盘", "suffix": ["aliyundrive.com", "alipan.com"], "ports": [], "proto": "tcp"},
    "quark_netdisk": {"name": "夸克网盘", "category": "网盘", "suffix": ["pan.quark.cn", "quark.cn"], "ports": [], "proto": "tcp"},
    "netdisk115": {"name": "115 网盘", "category": "网盘", "suffix": ["115.com", "anxia.com"], "ports": [], "proto": "tcp"},
    "tianyi_netdisk": {"name": "天翼云盘", "category": "网盘", "suffix": ["cloud.189.cn", "189.cn"], "ports": [], "proto": "tcp"},
    "weiyun": {"name": "腾讯微云", "category": "网盘", "suffix": ["weiyun.com"], "ports": [], "proto": "tcp"},
    "xunlei_netdisk": {"name": "迅雷云盘", "category": "网盘", "suffix": ["pan.xunlei.com", "xunlei.com"], "ports": [], "proto": "tcp"},
    "uc_netdisk": {"name": "UC 网盘", "category": "网盘", "suffix": ["drive.uc.cn", "uc.cn"], "ports": [], "proto": "tcp"},
    "cmcc_netdisk": {"name": "中国移动云盘", "category": "网盘", "suffix": ["yun.139.com", "139.com"], "ports": [], "proto": "tcp"},
    "jianguoyun": {"name": "坚果云", "category": "网盘", "suffix": ["jianguoyun.com"], "ports": [], "proto": "tcp"},
    "onedrive": {"name": "OneDrive", "category": "网盘", "suffix": ["onedrive.live.com", "1drv.ms", "sharepoint.com"], "ports": [], "proto": "tcp"},
    "googledrive": {"name": "Google Drive", "category": "网盘", "suffix": ["drive.google.com", "googleusercontent.com"], "ports": [], "proto": "tcp"},
    "dropbox_app": {"name": "Dropbox", "category": "网盘", "suffix": ["dropbox.com", "dropboxusercontent.com"], "ports": [], "proto": "tcp"},
    "mega_netdisk": {"name": "MEGA", "category": "网盘", "suffix": ["mega.nz", "mega.co.nz"], "ports": [], "proto": "tcp"},
    "pcloud": {"name": "pCloud", "category": "网盘", "suffix": ["pcloud.com"], "ports": [], "proto": "tcp"},
    # ---------- 办公 / 开发 ----------
    "github_app": {"name": "GitHub", "category": "开发", "suffix": ["github.com", "githubusercontent.com", "github.io"], "ports": [], "proto": "tcp"},
    "gitlab_app": {"name": "GitLab", "category": "开发", "suffix": ["gitlab.com", "gitlab.io"], "ports": [], "proto": "tcp"},
    "stackoverflow_app": {"name": "Stack Overflow", "category": "开发", "suffix": ["stackoverflow.com", "stackexchange.com"], "ports": [], "proto": "tcp"},
    "npm_app": {"name": "npm", "category": "开发", "suffix": ["npmjs.com", "npmjs.org"], "ports": [], "proto": "tcp"},
    "pypi_app": {"name": "PyPI", "category": "开发", "suffix": ["pypi.org", "python.org"], "ports": [], "proto": "tcp"},
    "docker_app": {"name": "Docker Hub", "category": "开发", "suffix": ["docker.io", "docker.com"], "ports": [], "proto": "tcp"},
    "notion_app": {"name": "Notion", "category": "办公", "suffix": ["notion.so", "notion.site"], "ports": [], "proto": "tcp"},
    "google_docs": {"name": "Google 文档", "category": "办公", "suffix": ["docs.google.com", "sheets.google.com"], "ports": [], "proto": "tcp"},
    "office365": {"name": "Office 365", "category": "办公", "suffix": ["office.com", "outlook.office.com", "microsoft.com"], "ports": [], "proto": "tcp"},
    "wps": {"name": "WPS Office", "category": "办公", "suffix": ["wps.cn", "kingsoft.com"], "ports": [], "proto": "tcp"},
    "trello_app": {"name": "Trello", "category": "办公", "suffix": ["trello.com"], "ports": [], "proto": "tcp"},
    "jira": {"name": "Jira", "category": "办公", "suffix": ["atlassian.com", "jira.com"], "ports": [], "proto": "tcp"},
    "confluence": {"name": "Confluence", "category": "办公", "suffix": ["atlassian.com", "confluence.atlassian.com"], "ports": [], "proto": "tcp"},
    # ---------- AI ----------
    "chatgpt_app": {"name": "ChatGPT", "category": "AI", "suffix": ["chatgpt.com", "openai.com"], "ports": [], "proto": "tcp"},
    "claude_app": {"name": "Claude", "category": "AI", "suffix": ["claude.ai", "anthropic.com"], "ports": [], "proto": "tcp"},
    "gemini_app": {"name": "Gemini", "category": "AI", "suffix": ["gemini.google.com", "bard.google.com"], "ports": [], "proto": "tcp"},
    "poe_app": {"name": "Poe", "category": "AI", "suffix": ["poe.com"], "ports": [], "proto": "tcp"},
    "midjourney_app": {"name": "Midjourney", "category": "AI", "suffix": ["midjourney.com"], "ports": [], "proto": "tcp"},
    "huggingface_app": {"name": "Hugging Face", "category": "AI", "suffix": ["huggingface.co"], "ports": [], "proto": "tcp"},
    "copilot_app": {"name": "Copilot", "category": "AI", "suffix": ["copilot.microsoft.com", "githubcopilot.com"], "ports": [], "proto": "tcp"},
    "kimi": {"name": "Kimi", "category": "AI", "suffix": ["kimi.com", "moonshot.cn"], "ports": [], "proto": "tcp"},
    "doubao": {"name": "豆包", "category": "AI", "suffix": ["doubao.com", "bytedance.com"], "ports": [], "proto": "tcp"},
    "tongyi": {"name": "通义千问", "category": "AI", "suffix": ["tongyi.aliyun.com", "aliyun.com"], "ports": [], "proto": "tcp"},
    # ---------- 金融 / 购物 ----------
    "paypal_app": {"name": "PayPal", "category": "金融", "suffix": ["paypal.com", "paypalobjects.com"], "ports": [], "proto": "tcp"},
    "alipay_app": {"name": "支付宝", "category": "金融", "suffix": ["alipay.com", "antgroup.com"], "ports": [], "proto": "tcp"},
    "wechat_pay": {"name": "微信支付", "category": "金融", "suffix": ["pay.weixin.qq.com"], "ports": [], "proto": "tcp"},
    "ebay": {"name": "eBay", "category": "购物", "suffix": ["ebay.com", "ebayimg.com"], "ports": [], "proto": "tcp"},
    "amazon_shop": {"name": "Amazon", "category": "购物", "suffix": ["amazon.com", "amazon-adsystem.com"], "ports": [], "proto": "tcp"},
    "pdd": {"name": "拼多多", "category": "购物", "suffix": ["pinduoduo.com", "yangkeduo.com"], "ports": [], "proto": "tcp"},
    "douyin_shop": {"name": "抖音商城", "category": "购物", "suffix": ["haohuo.jinritemai.com"], "ports": [], "proto": "tcp"},
    "shopify_app": {"name": "Shopify", "category": "购物", "suffix": ["shopify.com", "myshopify.com"], "ports": [], "proto": "tcp"},
    "1688": {"name": "1688 批发", "category": "购物", "suffix": ["1688.com", "alibaba.com"], "ports": [], "proto": "tcp"},
    "madeinchina": {"name": "中国制造网", "category": "外贸", "suffix": ["made-in-china.com"], "ports": [], "proto": "tcp"},
    "globalsources": {"name": "环球资源", "category": "外贸", "suffix": ["globalsources.com"], "ports": [], "proto": "tcp"},
    "alibaba_intl": {"name": "阿里巴巴国际站", "category": "外贸", "suffix": ["alibaba.com", "aliexpress.com"], "ports": [], "proto": "tcp"},
}


def library_summary():
    out = []
    for key, a in APP_LIBRARY.items():
        out.append({
            "key": key, "name": a["name"], "category": a["category"],
            "domain_count": len(a["suffix"]), "ports": a["ports"], "proto": a["proto"],
        })
    return out


def build_dnsmasq_blocks(config):
    """生成全局域名屏蔽 —— 只对「所有设备」的规则生效。
    指定设备的规则走 build_app_script 里的 iptables DNS 查询拦截，避免误伤其他设备。
    """
    lines = ["# 应用域名屏蔽（仅「所有设备」规则）—— 自动生成"]
    apps = config.get("clients.apps", {}) or {}
    if not apps.get("enabled", False):
        return lines
    targets = set()
    for r in apps.get("rules", []) or []:
        if not r.get("enabled", True) or r.get("action") != "block":
            continue
        target = str(r.get("target", "") or "").strip()
        if target and target != "__all__":
            continue
        app = APP_LIBRARY.get(r.get("app", ""))
        if app:
            targets.update(app["suffix"])
    for suf in sorted(targets):
        lines.append("address=/%s/0.0.0.0" % suf)
    return "\n".join(lines) + "\n"


def _dns_hex_pattern(domain):
    """把域名转成 iptables string 模块能匹配的 DNS 查询字节串。
    DNS 里 pan.baidu.com 实际是 03pan05baidu03com，直接匹配点分字符串不会命中。
    """
    parts = [p for p in str(domain).strip(".").split(".") if p]
    if not parts:
        return None
    return "".join("|%02x|%s" % (len(p), p.lower()) for p in parts)


def build_app_script(config):
    """生成按设备拦截脚本：端口类走 FORWARD，域名类走 INPUT 的 DNS 查询拦截。"""
    lines = [
        "#!/bin/sh",
        "# 应用控制规则 —— 自动生成",
        "iptables -F SR_APP 2>/dev/null || true",
        "iptables -X SR_APP 2>/dev/null || true",
        "iptables -N SR_APP",
        "iptables -C FORWARD -j SR_APP 2>/dev/null || iptables -I FORWARD -j SR_APP",
        "iptables -F SR_APP_DNS 2>/dev/null || true",
        "iptables -X SR_APP_DNS 2>/dev/null || true",
        "iptables -N SR_APP_DNS",
        "iptables -C INPUT -j SR_APP_DNS 2>/dev/null || iptables -I INPUT -j SR_APP_DNS",
    ]
    apps = config.get("clients.apps", {}) or {}
    if apps.get("enabled", False):
        for r in apps.get("rules", []) or []:
            if not r.get("enabled", True) or r.get("action") != "block":
                continue
            app = APP_LIBRARY.get(r.get("app", ""))
            if not app:
                continue
            ip = str(r.get("target", "") or "").strip()
            note = "%s -> %s" % (ip or "所有设备", app["name"])
            lines.append("# %s" % note)
            for port in app["ports"]:
                proto_list = ["tcp", "udp"] if app["proto"] == "both" else [app["proto"]]
                for proto in proto_list:
                    if clients.is_valid_ip(ip):
                        lines.append("iptables -A SR_APP -s %s -p %s --dport %d -j DROP" % (ip, proto, port))
                    else:
                        lines.append("iptables -A SR_APP -p %s --dport %d -j DROP" % (proto, port))
            # 全局规则已由 dnsmasq 的 address= 处理，这里只补按设备的 DNS 拦截
            if not ip or ip == "__all__":
                continue
            for domain in app["suffix"]:
                pattern = _dns_hex_pattern(domain)
                if not pattern:
                    continue
                for proto in ("udp", "tcp"):
                    if clients.is_valid_ip(ip):
                        lines.append(
                            'iptables -A SR_APP_DNS -s %s -p %s --dport 53 -m string '
                            '--hex-string "%s" --algo bm -j DROP' % (ip, proto, pattern))
                    else:
                        lines.append(
                            'iptables -A SR_APP_DNS -p %s --dport 53 -m string '
                            '--hex-string "%s" --algo bm -j DROP' % (proto, pattern))
    lines.append("exit 0")
    lines.append("")
    return "\n".join(lines)


def app_dnsmasq_path():
    if system.DEMO_MODE:
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "etc", "app-block.conf")
    return "/etc/dnsmasq.d/app-block.conf"


def app_script_path():
    if system.DEMO_MODE:
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "etc", "app-control.sh")
    return "/etc/softrouter/app-control.sh"


def apply(config):
    system.write_file(app_dnsmasq_path(), build_dnsmasq_blocks(config), mode=0o644)
    system.write_file(app_script_path(), build_app_script(config), mode=0o755)
    if system.DEMO_MODE:
        return system.CommandResult(True, "[演示模式] 应用控制规则已生成", "", 0, True)
    r1 = system.run(["systemctl", "restart", "dnsmasq"])
    r2 = system.run(["sh", app_script_path()])
    return system.CommandResult(r1.ok and r2.ok, r1.stdout + r2.stdout, r1.stderr + r2.stderr)
