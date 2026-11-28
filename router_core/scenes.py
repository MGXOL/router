"""
场景模板 —— 一次点击套用一组家庭/企业常用策略。
只操作已有的 clients.apps / clients.access / clients.guest 配置，
用 note 字段标记来源，随时可以一键清除而不影响手工加的规则。
"""

import time

TAG_PREFIX = "场景:"

# 每个场景: apps=要屏蔽的应用 key, acl=上网时段规则, settings=全局开关
SCENES = {
    "homework": {
        "name": "作业模式", "group": "家庭", "icon": "✎",
        "desc": "屏蔽游戏、短视频、直播和视频站，孩子写作业时专心。",
        "apps": ["game_lol", "game_pubg", "game_minecraft", "game_dnf", "game_cf",
                 "game_wow", "game_lolm", "game_honor", "game_genshin", "game_honkai",
                 "game_epic", "game_battle", "game_roblox", "game_switch", "game_psn",
                 "game_xbox", "steam", "douyin", "kuaishou", "kuaishou_video", "tiktok",
                 "huya", "douyu", "bilibili_live", "twitch", "bilibili", "youtube",
                 "iqiyi", "youku", "mgtv", "tencent_video"],
        "acl": [],
        "settings": {},
    },
    "sleep": {
        "name": "睡眠断网", "group": "家庭", "icon": "☾",
        "desc": "每天 22:30 到次日 06:30 禁止设备上网，到点自动恢复。",
        "apps": [],
        "acl": [{"action": "block", "start": "22:30", "end": "06:30", "days": ""}],
        "settings": {},
    },
    "child_safe": {
        "name": "儿童保护", "group": "家庭", "icon": "♥",
        "desc": "屏蔽游戏、短视频、直播和购物，长期生效。",
        "apps": ["game_lol", "game_pubg", "game_minecraft", "steam", "game_dnf",
                 "game_cf", "game_wow", "game_honor", "game_genshin", "game_roblox",
                 "douyin", "kuaishou", "kuaishou_video", "tiktok", "huya", "douyu",
                 "bilibili_live", "taobao", "jd", "pdd", "douyin_shop", "1688"],
        "acl": [],
        "settings": {},
    },
    "guest": {
        "name": "访客隔离", "group": "家庭", "icon": "⌁",
        "desc": "打开访客网络，和内网隔离，总带宽限制 20Mbps。",
        "apps": [],
        "acl": [],
        "settings": {"guest": {"enabled": True, "isolate_lan": True, "bandwidth": 20}},
    },
    "office": {
        "name": "办公专注", "group": "企业", "icon": "▣",
        "desc": "屏蔽游戏、短视频、直播和购物，工作时间不分心。",
        "apps": ["game_lol", "game_pubg", "game_minecraft", "steam", "game_dnf",
                 "game_cf", "game_wow", "game_genshin", "game_roblox", "douyin",
                 "kuaishou", "kuaishou_video", "tiktok", "huya", "douyu",
                 "bilibili_live", "twitch", "taobao", "jd", "pdd", "douyin_shop", "1688"],
        "acl": [],
        "settings": {},
    },
    "confidential": {
        "name": "数据防泄露", "group": "企业", "icon": "◈",
        "desc": "屏蔽所有网盘、AI 工具和境外社交，文件与资料不外传。",
        "apps": ["baidu_netdisk", "aliyun_netdisk", "quark_netdisk", "netdisk115",
                 "tianyi_netdisk", "weiyun", "xunlei_netdisk", "uc_netdisk",
                 "cmcc_netdisk", "jianguoyun", "onedrive", "googledrive", "dropbox_app",
                 "mega_netdisk", "pcloud", "chatgpt_app", "claude_app", "gemini_app",
                 "poe_app", "midjourney_app", "huggingface_app", "copilot_app",
                 "kimi", "doubao", "tongyi", "telegram", "whatsapp", "twitter",
                 "facebook", "instagram"],
        "acl": [],
        "settings": {},
    },
    "meeting": {
        "name": "会议保障", "group": "企业", "icon": "◎",
        "desc": "屏蔽 P2P 下载和视频站，把带宽留给会议和外贸办公。",
        "apps": ["bt", "qbittorrent", "transmission", "aria2", "thunder",
                 "p2p_video", "youtube", "netflix", "iqiyi", "youku", "mgtv",
                 "tencent_video", "hulu", "disney", "hbo", "prime_video"],
        "acl": [],
        "settings": {},
    },
}


def _tag(key):
    return TAG_PREFIX + SCENES[key]["name"]


def library_summary():
    """给 UI 用：场景列表 + 每个场景的规则数量。"""
    out = []
    for key, s in SCENES.items():
        out.append({
            "key": key, "name": s["name"], "group": s["group"], "icon": s["icon"],
            "desc": s["desc"], "app_count": len(s["apps"]), "acl_count": len(s["acl"]),
            "has_settings": bool(s["settings"]),
        })
    return out


def active_list(config):
    return (config.get("clients.scenes", {}) or {}).get("active", []) or []


def summary(config):
    active = active_list(config)
    by_key = {}
    for item in active:
        by_key.setdefault(item.get("key"), []).append(item.get("target", ""))
    scenes = []
    for s in library_summary():
        row = dict(s)
        row["active_targets"] = by_key.get(s["key"], [])
        scenes.append(row)
    return {"scenes": scenes, "active_count": len(active)}


def _strip(config, key):
    """清掉某个场景之前生成的规则，保留手工加的。"""
    tag = _tag(key)
    apps = config.get("clients.apps", {}) or {}
    access = config.get("clients.access", {}) or {}
    apps_rules = [r for r in (apps.get("rules", []) or []) if r.get("note") != tag]
    acl_rules = [r for r in (access.get("rules", []) or []) if r.get("note") != tag]
    active = [a for a in active_list(config) if a.get("key") != key]
    return apps_rules, acl_rules, active


def apply_scene(config, key, target):
    """把场景套用到一台设备。target 必须是设备的 IP。"""
    scene = SCENES.get(key)
    if not scene:
        return {"ok": False, "message": "没有这个场景"}
    target = str(target or "").strip()
    if not target:
        return {"ok": False, "message": "请先选一台设备"}

    apps_rules, acl_rules, active = _strip(config, key)
    tag = _tag(key)
    for app_key in scene["apps"]:
        apps_rules.append({"app": app_key, "target": target, "action": "block",
                           "enabled": True, "note": tag})
    for acl in scene["acl"]:
        acl_rules.append({"target": "ip", "value": target, "action": acl["action"],
                          "start": acl["start"], "end": acl["end"], "days": acl["days"],
                          "note": tag, "enabled": True})

    patch = {
        "clients": {
            "apps": {"enabled": bool(scene["apps"]) or (config.get("clients.apps.enabled", False)),
                     "rules": apps_rules},
            "access": {"enabled": bool(scene["acl"]) or (config.get("clients.access.enabled", False)),
                       "rules": acl_rules},
            "scenes": {"active": active + [{"key": key, "target": target,
                                            "time": time.strftime("%Y-%m-%d %H:%M:%S")}]},
        }
    }
    if scene["settings"]:
        patch["clients"].update(scene["settings"])
    config.update(patch)
    return {"ok": True,
            "message": "已把「%s」应用到 %s（%d 条应用限制，%d 条时段规则）" % (
                scene["name"], target, len(scene["apps"]), len(scene["acl"])),
            "apps": len(scene["apps"]), "acl": len(scene["acl"])}


def clear_scene(config, key):
    """清除场景生成的规则，手工加的规则不受影响。"""
    if key not in SCENES:
        return {"ok": False, "message": "没有这个场景"}
    apps_rules, acl_rules, active = _strip(config, key)
    config.update({"clients": {
        "apps": {"rules": apps_rules},
        "access": {"rules": acl_rules},
        "scenes": {"active": active},
    }})
    return {"ok": True, "message": "已清除「%s」生成的规则" % SCENES[key]["name"]}
