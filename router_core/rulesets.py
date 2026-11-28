"""
自动识别规则库 —— 内置常见服务的域名/IP 分类，自动判断该走代理还是直连。
无需用户逐条填写，打开就能用。分类按优先级从高到低匹配，命中即停。

设计原则：
  - 国内服务 / 内网 / 本地       -> 直连（快，不绕远路）
  - 国外服务 / 外贸工具 / 流媒体  -> 代理
  - 广告 / 追踪                  -> 屏蔽
  - 用户自定义规则                -> 优先级最高，覆盖内置判断
"""

import ipaddress
import re

# ---------------------------------------------------------------- 内置分类库
# 每项: 名称 -> (动作, 域名后缀列表, 域名关键词列表, IP 段列表)
# 动作: direct / proxy / block

BUILTIN_SETS = {
    "local": {
        "name": "本地与内网",
        "action": "direct",
        "suffix": ["localhost", "local", "lan"],
        "keyword": [],
        "ip": ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8",
               "169.254.0.0/16", "100.64.0.0/10", "0.0.0.0/8"],
    },
    "china": {
        "name": "国内网站与服务",
        "action": "direct",
        "suffix": [
            "cn", "com.cn", "net.cn", "org.cn", "gov.cn", "edu.cn", "ac.cn",
            "baidu.com", "baidu.cn", "qq.com", "tencent.com", "weixin.qq.com",
            "taobao.com", "tmall.com", "jd.com", "alipay.com", "antgroup.com",
            "sina.com.cn", "sohu.com", "163.com", "126.com", "139.com",
            "bilibili.com", "biliapi.net", "douyin.com", "toutiao.com",
            "xiaohongshu.com", "weibo.com", "zhihu.com", "csdn.net",
            "aliyun.com", "aliyuncs.com", "tencentcloud.com", "huaweicloud.com",
            "myqcloud.com", "qcloud.com", "dingtalk.com", "feishu.cn", "larksuite.com",
            "12306.cn", "gov.cn", "edu.cn", "gov.cn", "ctrip.com", "meituan.com",
            "dianping.com", "ele.me", "gaode.com", "amap.com", "qihoo.com",
        ],
        "keyword": ["baidu", "qq.com", "weixin", "taobao", "jd.com", "alipay",
                    "bilibili", "douyin", "weibo", "zhihu", "aliyun", "163.com"],
        "ip": [
            "1.0.1.0/24", "1.0.2.0/23", "1.0.8.0/21", "1.8.0.0/21",
            "14.0.0.0/8", "27.0.0.0/8", "36.0.0.0/8", "39.0.0.0/8",
            "42.0.0.0/8", "58.0.0.0/8", "59.0.0.0/8", "60.0.0.0/8",
            "61.0.0.0/8", "110.0.0.0/8", "111.0.0.0/8", "112.0.0.0/8",
            "113.0.0.0/8", "114.0.0.0/8", "115.0.0.0/8", "116.0.0.0/8",
            "117.0.0.0/8", "118.0.0.0/8", "119.0.0.0/8", "120.0.0.0/8",
            "121.0.0.0/8", "122.0.0.0/8", "123.0.0.0/8", "124.0.0.0/8",
            "125.0.0.0/8", "183.0.0.0/8", "202.0.0.0/8", "210.0.0.0/8",
            "211.0.0.0/8", "218.0.0.0/8", "219.0.0.0/8", "220.0.0.0/8",
            "221.0.0.0/8", "222.0.0.0/8", "223.0.0.0/8",
        ],
    },
    "ads": {
        "name": "广告与追踪",
        "action": "block",
        "suffix": ["doubleclick.net", "googleadservices.com", "googlesyndication.com",
                   "adservice.google.com", "ads.google.com", "admob.com",
                   "amazon-adsystem.com", "adnxs.com", "crashlytics.com",
                   "scorecardresearch.com", "quantserve.com", "taboola.com",
                   "outbrain.com", "adcolumns.net", "umeng.com", "umengcloud.com",
                   "tanx.com", "alimama.com", "360.cn"],
        "keyword": ["ad.", "ads.", "advert", "track", "analytics", "pixel"],
        "ip": [],
    },
    "ai": {
        "name": "AI 服务",
        "action": "proxy",
        "suffix": ["openai.com", "chatgpt.com", "anthropic.com", "claude.ai",
                   "gemini.google.com", "bard.google.com", "poe.com", "perplexity.ai",
                   "copilot.microsoft.com", "githubcopilot.com", "midjourney.com",
                   "stability.ai", "huggingface.co", "replicate.com", "runwayml.com"],
        "keyword": ["chatgpt", "openai", "claude", "gemini", "midjourney"],
        "ip": [],
    },
    "media": {
        "name": "海外流媒体",
        "action": "proxy",
        "suffix": ["netflix.com", "nflxvideo.net", "youtube.com", "ytimg.com",
                   "googlevideo.com", "youtu.be", "hulu.com", "disneyplus.com",
                   "hbomax.com", "max.com", "primevideo.com", "amazon.com",
                   "spotify.com", "apple.com", "music.apple.com", "tv.apple.com",
                   "twitch.tv", "soundcloud.com", "vimeo.com"],
        "keyword": ["netflix", "youtube", "hulu", "disney", "spotify", "twitch"],
        "ip": [],
    },
    "trade": {
        "name": "外贸与办公",
        "action": "proxy",
        "suffix": ["google.com", "google.com.hk", "gmail.com", "googleusercontent.com",
                   "gstatic.com", "googleapis.com", "facebook.com", "fb.com",
                   "instagram.com", "linkedin.com", "twitter.com", "x.com",
                   "t.co", "whatsapp.com", "wa.me", "telegram.org", "t.me",
                   "skype.com", "zoom.us", "slack.com", "notion.so", "trello.com",
                   "dropbox.com", "box.com", "salesforce.com", "hubspot.com",
                   "alibaba.com", "aliexpress.com", "amazon.com", "ebay.com",
                   "paypal.com", "stripe.com", "shopify.com", "wordpress.com",
                   "wixsite.com", "squarespace.com", "godaddy.com", "cloudflare.com"],
        "keyword": ["google", "gmail", "facebook", "linkedin", "twitter",
                    "whatsapp", "telegram", "zoom", "slack", "paypal"],
        "ip": [],
    },
    "dev": {
        "name": "开发与技术",
        "action": "proxy",
        "suffix": ["github.com", "githubusercontent.com", "github.io", "gitlab.com",
                   "bitbucket.org", "stackoverflow.com", "stackexchange.com",
                   "npmjs.com", "npmjs.org", "yarnpkg.com", "pypi.org", "python.org",
                   "docker.com", "docker.io", "kubernetes.io", "golang.org",
                   "rust-lang.org", "maven.org", "apache.org", "gnu.org",
                   "sourceforge.net", "mozillazine.org", "w3.org", "ietf.org"],
        "keyword": ["github", "gitlab", "stackoverflow", "npmjs", "pypi", "docker"],
        "ip": [],
    },
    "other_foreign": {
        "name": "其它境外域名",
        "action": "proxy",
        "suffix": [],
        "keyword": [],
        "ip": [],
    },
}

# 分类优先级：屏蔽 > 国内直连 > 本地 > AI/流媒体/外贸/开发代理 > 兜底
CATEGORY_ORDER = ["ads", "local", "china", "ai", "media", "trade", "dev"]

# 国内常见顶级后缀（兜底判断用）
CN_TLD_SUFFIX = ("cn", "com.cn", "net.cn", "org.cn", "gov.cn", "edu.cn", "ac.cn")


def _normalize(value):
    v = str(value or "").strip().lower().rstrip(".")
    return v


def classify(value):
    """
    自动识别一个域名或 IP 该走代理 / 直连 / 屏蔽。
    返回 {action, category, category_name, matched, reason}
    """
    v = _normalize(value)
    if not v:
        return {"action": "direct", "category": "unknown", "category_name": "无法识别",
                "matched": "", "reason": "输入为空"}

    is_ip = False
    try:
        ipaddress.ip_address(v.split(":")[0])
        is_ip = True
    except ValueError:
        pass

    for cat in CATEGORY_ORDER:
        item = BUILTIN_SETS[cat]

        if is_ip:
            for cidr in item["ip"]:
                try:
                    if ipaddress.ip_address(v.split(":")[0]) in ipaddress.ip_network(cidr, strict=False):
                        return {"action": item["action"], "category": cat,
                                "category_name": item["name"], "matched": cidr,
                                "reason": "匹配内置 IP 段"}
                except ValueError:
                    continue
        else:
            for suf in item["suffix"]:
                if v == suf or v.endswith("." + suf):
                    return {"action": item["action"], "category": cat,
                            "category_name": item["name"], "matched": suf,
                            "reason": "匹配内置域名后缀"}
            for kw in item["keyword"]:
                if kw and kw in v:
                    return {"action": item["action"], "category": cat,
                            "category_name": item["name"], "matched": kw,
                            "reason": "匹配域名关键词"}

    if is_ip:
        return {"action": "proxy", "category": "other_foreign", "category_name": "其它境外 IP",
                "matched": v, "reason": "不在国内 IP 段，默认走代理"}

    if v.endswith(CN_TLD_SUFFIX):
        return {"action": "direct", "category": "china", "category_name": "国内网站与服务",
                "matched": v, "reason": "国内域名后缀，自动直连"}

    return {"action": "proxy", "category": "other_foreign", "category_name": "其它境外域名",
            "matched": v, "reason": "境外域名，默认走代理"}


def build_auto_rules():
    """把内置分类库转成 sing-box route rules 列表（不含用户自定义规则）。"""
    rules = []
    # 广告屏蔽优先
    rules.append({"domain_suffix": BUILTIN_SETS["ads"]["suffix"], "outbound": "block"})
    rules.append({"domain_keyword": BUILTIN_SETS["ads"]["keyword"], "outbound": "block"})
    # 本地 + 国内直连
    rules.append({"ip_cidr": BUILTIN_SETS["local"]["ip"], "outbound": "direct"})
    rules.append({"domain_suffix": BUILTIN_SETS["local"]["suffix"], "outbound": "direct"})
    rules.append({"ip_cidr": BUILTIN_SETS["china"]["ip"], "outbound": "direct"})
    rules.append({"domain_suffix": BUILTIN_SETS["china"]["suffix"], "outbound": "direct"})
    rules.append({"domain_keyword": BUILTIN_SETS["china"]["keyword"], "outbound": "direct"})
    # 境外服务代理
    for cat in ("ai", "media", "trade", "dev"):
        item = BUILTIN_SETS[cat]
        if item["suffix"]:
            rules.append({"domain_suffix": item["suffix"], "outbound": "proxy"})
        if item["keyword"]:
            rules.append({"domain_keyword": item["keyword"], "outbound": "proxy"})
    return rules


def builtin_summary():
    """给 Web 界面展示的分类摘要。"""
    out = []
    for key in CATEGORY_ORDER + ["other_foreign"]:
        item = BUILTIN_SETS[key]
        out.append({
            "key": key,
            "name": item["name"],
            "action": item["action"],
            "domain_count": len(item["suffix"]),
            "keyword_count": len(item["keyword"]),
            "ip_count": len(item["ip"]),
        })
    return out


def detect_local_networks():
    """自动探测本机私网段（真机从网卡读，演示返回默认）。"""
    from . import system
    if system.DEMO_MODE:
        return ["192.168.8.0/24"]
    nets = set()
    try:
        import subprocess
        out = subprocess.run(["ip", "-4", "route"], capture_output=True, text=True, timeout=8)
        for line in out.stdout.splitlines():
            m = re.search(r"([0-9]+(?:\.[0-9]+){3}/[0-9]+).*?\bdev\b", line)
            if m:
                try:
                    net = ipaddress.ip_network(m.group(1), strict=False)
                    if net.is_private:
                        nets.add(str(net))
                except ValueError:
                    continue
    except Exception:
        pass
    return sorted(nets) or ["192.168.8.0/24"]
