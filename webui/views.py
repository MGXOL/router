"""页面渲染 —— 手写 HTML，无模板引擎、无前端框架。"""

import html

E = html.escape

NAV = [
    ("dashboard", "总览", "/", "◈", "概览"),
    ("network", "网络设置", "/network", "≋", "网络"),
    ("dhcp", "DHCP / DNS", "/dhcp", "⌘", "网络"),
    ("clients", "设备与上网控制", "/clients", "▣", "网络"),
    ("apps", "应用限制", "/apps", "⊘", "网络"),
    ("forward", "端口转发", "/forward", "⇄", "网络"),
    ("ddns", "动态域名 DDNS", "/ddns", "◎", "网络"),
    ("traffic", "流量总览", "/traffic", "▤", "监控"),
    ("traffic_devices", "设备流量与管控", "/traffic/devices", "▣", "监控"),
    ("traffic_visits", "访问记录", "/traffic/visits", "◎", "监控"),
    ("proxy", "代理订阅", "/proxy", "⇢", "监控"),
    ("enterprise", "企业功能", "/enterprise", "◆", "高级"),
    ("scenes", "场景模板", "/scenes", "✧", "高级"),
    ("tools", "实用工具", "/tools", "✦", "高级"),
    ("tunnel", "内网穿透", "/tunnel", "⇲", "高级"),
    ("system", "系统", "/system", "⚙", "高级"),
]


def login_page(error=False):
    err = ('<div class="notice">账号或密码不对，再试一次。</div>') if error else ""
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>登录 · 软路由管理</title>
<link rel="stylesheet" href="/static/style.css">
</head>
<body class="login-body">
<div class="login-card">
  <div class="login-brand">
    <div class="brand-mark">SR</div>
    <div><div class="brand-name">软路由</div><div class="brand-sub">SOFT ROUTER OS</div></div>
  </div>
  <h2 class="login-title">登录管理后台</h2>
  %s
  <form method="post" action="/login" class="form">
    <label class="field"><span>用户名</span>
      <input type="text" name="user" value="admin" autocomplete="username" required></label>
    <label class="field"><span>密码</span>
      <input type="password" name="password" placeholder="默认 admin" autocomplete="current-password" required></label>
    <button type="submit" class="btn login-btn">登 录</button>
  </form>
  <div class="login-foot">默认账号 admin / admin，登录后可在「系统」页修改</div>
</div>
</body>
</html>""" % err


def _shell(title, active, content):
    nav_html = ""
    last_group = None
    for key, label, href, icon, group in NAV:
        if group != last_group:
            nav_html += '<div class="nav-group">%s</div>' % E(group)
            last_group = group
        nav_html += ('<a href="%s" class="nav-item %s"><span class="ni">%s</span>'
                     '<span>%s</span></a>') % (
                         href, "active" if key == active else "", icon, E(label))
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%s · 软路由管理</title>
<link rel="stylesheet" href="/static/style.css">
</head>
<body>
<div class="layout">
  <aside class="sidebar">
    <div class="brand">
      <div class="brand-mark">SR</div>
      <div><div class="brand-name">软路由</div><div class="brand-sub">SOFT ROUTER OS</div></div>
    </div>
    <nav class="nav">%s</nav>
    <div class="sidebar-foot">自建系统 · <b>v1.2</b><br>零第三方依赖</div>
  </aside>
  <main class="main">
    <header class="topbar">
      <h1>%s</h1>
      <div class="topbar-right">
        <span class="topbar-clock" id="clock"></span>
        <span class="badge" id="modeBadge">加载中</span>
      </div>
    </header>
    <div class="content">%s</div>
  </main>
</div>
<script src="/static/app.js"></script>
</body>
</html>""" % (E(title), nav_html, E(title), content)


def _card(title, body, extra="", icon=None, desc=None):
    head = '<h2>%s%s</h2>' % (
        ('<span class="card-icon">%s</span>' % E(icon)) if icon else "",
        E(title))
    if desc:
        head += '<div class="card-desc">%s</div>' % E(desc)
    return '<section class="card %s">%s%s</section>' % (extra, head, body)


def _stat_strip(items):
    """顶部状态条: [(label, value, tone)] tone: blue/green/orange/red/gray"""
    cells = "".join(
        '<div class="stat-cell %s"><span class="stat-label">%s</span>'
        '<strong class="stat-value">%s</strong></div>' % (
            E(tone or "blue"), E(label), E(str(value)))
        for label, value, tone in items
    )
    return '<div class="stat-strip">%s</div>' % cells


def _kv(k, v):
    return '<div class="kv"><span>%s</span><strong>%s</strong></div>' % (E(k), E(str(v)))


def _field(label, name, value, placeholder="", type_="text"):
    return ('<label class="field"><span>%s</span>'
            '<input type="%s" name="%s" value="%s" placeholder="%s"></label>') % (
                E(label), type_, E(name), E(str(value or "")), E(placeholder))


def _select(label, name, options, current):
    opts = "".join(
        '<option value="%s" %s>%s</option>' % (E(v), "selected" if v == current else "", E(t))
        for v, t in options
    )
    return '<label class="field"><span>%s</span><select name="%s">%s</select></label>' % (E(label), E(name), opts)


def _toggle(label, name, checked):
    return ('<label class="toggle"><input type="checkbox" name="%s" %s>'
            '<span class="switch"></span><span>%s</span></label>') % (
                E(name), "checked" if checked else "", E(label))


def dashboard(info, config, interfaces):
    strip = _stat_strip([
        ("系统状态", "运行中", "green"),
        ("在线设备", str(len(interfaces)), "blue"),
        ("代理", "已启用" if config.get("proxy.enabled", False) else "未启用",
         "green" if config.get("proxy.enabled", False) else "gray"),
        ("运行时间", info["uptime"], "orange"),
    ])
    cards = strip
    live_card = _card("实时流量", """
        <div class="live-box"><span class="pulse"></span>
          <span class="live-rate rx" id="liveRx">--</span><span class="live-unit">下载</span>
          <span class="live-rate tx" id="liveTx">--</span><span class="live-unit">上传</span></div>
        <div class="chart-wrap"><canvas id="trafficChart"></canvas></div>
        <div class="chart-legend">
          <span><i style="background:#4f46e5"></i> 下载</span>
          <span><i style="background:#10b981"></i> 上传</span>
          <span style="margin-left:auto">最近 60 秒 · 每秒刷新</span>
        </div>""", extra="live-card", icon="▤", desc="整机实时上下行速率，每秒刷新一次。")
    cards += live_card
    cards += _card("系统", "".join([
        _kv("主机名", info["hostname"]), _kv("系统", info["system"]),
        _kv("内核", info["kernel"]), _kv("运行时间", info["uptime"]),
        _kv("CPU 核心", info["cpu_count"]),
    ]), icon="▣", desc="当前运行环境和资源概况。")
    mem_bar = '<div class="bar"><i style="width:%s%%"></i></div>' % info["mem_percent"]
    cards += _card("内存", '<div class="big">%s%%</div>%s<div class="muted">已用 %s / %s</div>' % (
        info["mem_percent"], mem_bar,
        _human(info["mem_used"]), _human(info["mem_total"])), icon="◫", desc="内存占用，长期过高建议减少代理规则或重启服务。")

    ifs = "".join(
        '<div class="iface"><span class="dot"></span><strong>%s</strong>'
        '<span class="muted">%s</span><code>%s</code></div>' % (
            E(i["name"]), E(i["ip"] or "未获取地址"), E(i["mac"]))
        for i in interfaces
    ) or '<div class="muted">未检测到网卡</div>'
    cards += _card("网络接口", ifs, icon="≋", desc="WAN 接外网，LAN 接内网，没插线的网卡不会参与转发。")

    proxy_on = config.get("proxy.enabled", False)
    node = config.get("proxy.selected_node", "") or "未选择"
    cards += _card("代理状态", "".join([
        '<div class="status %s">%s</div>' % (
            "on" if proxy_on else "off", "已启用" if proxy_on else "未启用"),
        _kv("当前节点", node),
        _kv("节点总数", len(config.get("proxy.nodes", []))),
        _kv("上次更新", config.get("proxy.last_update", "") or "从未"),
    ]), icon="⇢", desc="代理服务状态。没配订阅的话先按上面的提示走一遍。")

    notice = ('<div class="notice">这台机器刚装好系统。先去 <a href="/network">网络</a> '
              '配好 WAN 口，再去 <a href="/proxy">代理订阅</a> 填订阅地址，就能用了。</div>')
    return _shell("总览", "dashboard", notice + '<div class="grid">%s</div>' % cards)


def _human(n):
    n = float(n)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024:
            return "%.1f %s" % (n, u)
        n /= 1024
    return "%.1f PB" % n


def network_page(config, nics=None):
    wan = config.get("network.wan", {}) or {}
    lan = config.get("network.lan", {}) or {}
    fw = config.get("firewall", {}) or {}
    mode = wan.get("mode", "pppoe")
    nics = nics or []

    # 网卡选择项（自动识别）
    nic_options = [(n["name"], "%s  (%s · %s)" % (
        n["name"],
        ("已插线" if n.get("carrier") else "未插线"),
        ("%d Mbps" % n["speed"] if n.get("speed") else "无连接")
    )) for n in nics if not n.get("virtual")]
    if not nic_options:
        nic_options = [(wan.get("interface", "eth0"), "eth0（未识别到网卡）"),
                       (lan.get("interface", "eth1"), "eth1（未识别到网卡）")]

    def nic_select(name, current, label):
        return _select(label, name, nic_options, current)

    # 网口状态卡
    nic_cards = ""
    for n in nics:
        plugged = n.get("carrier")
        speed = n.get("speed", 0)
        nic_cards += (
            '<div class="nic-card %s" data-nic="%s">'
            '<div class="nic-head"><span class="nic-port">%s</span>'
            '<span class="badge-status %s"><span class="bs-dot"></span>%s</span></div>'
            '<div class="nic-line"><span>MAC</span><code>%s</code></div>'
            '<div class="nic-line"><span>速率</span><strong>%s</strong></div>'
            '<div class="nic-line"><span>IP</span><strong>%s</strong></div>'
            '<div class="nic-line"><span>类型</span><strong>%s</strong></div>'
            '<div class="nic-actions"><button type="button" class="btn ghost sm nic-wan" data-nic="%s" data-field="wan.interface">设为 WAN</button>'
            '<button type="button" class="btn ghost sm nic-lan" data-nic="%s" data-field="lan.interface">设为 LAN</button></div>'
            '</div>'
        ) % (
            "plugged" if plugged else "unplugged", E(n["name"]), E(n["name"]),
            "on" if plugged else "off", "已插线" if plugged else "未插线",
            E(n.get("mac", "")),
            ("%d Mbps" % speed) if speed else "—",
            E(n.get("ip", "") or "未分配"),
            ("USB" if n.get("bus") == "usb" else ("虚拟" if n.get("virtual") else "板载")),
            E(n["name"]), E(n["name"]),
        )
    nic_cards += '<button type="button" class="btn ghost sm" id="btnRescanNics">↻ 重新扫描网口</button>'

    body = '<form id="formNetwork" class="form">'
    body += _stat_strip([
        ("WAN 方式", {"pppoe": "PPPoE 拨号", "dhcp": "自动获取", "static": "静态 IP"}.get(mode, mode), "blue"),
        ("WAN 网口", wan.get("interface", "eth0"), "green"),
        ("LAN 地址", lan.get("ip", "192.168.8.1"), "orange"),
        ("NAT 转发", "已开启" if fw.get("nat", True) else "已关闭",
         "green" if fw.get("nat", True) else "gray"),
    ])
    body += _card("识别到的网口（%d 个）" % len(nics),
                  '<div class="nic-grid">%s</div>' % nic_cards, extra="nic-section", icon="≋",
                  desc="自动识别本机网卡。已插线的优先设为 WAN，另一个设为 LAN，不用手填网卡名。")

    # WAN / LAN 并排
    body += '<div class="two-col">'
    body += _card("WAN 口 · 外网", "".join([
        _select("上网方式", "wan.mode",
                [("pppoe", "PPPoE 拨号"), ("dhcp", "自动获取 DHCP"), ("static", "静态 IP")], mode),
        nic_select("wan.interface", wan.get("interface", "eth0"), "WAN 网卡"),
        '<div id="pppoeBox" class="subform">',
        _field("宽带账号", "wan.pppoe.username", wan.get("pppoe", {}).get("username", "")),
        _field("宽带密码", "wan.pppoe.password", wan.get("pppoe", {}).get("password", ""), type_="password"),
        '</div><div id="staticBox" class="subform">',
        _field("静态 IP", "wan.static.ip", wan.get("static", {}).get("ip", "")),
        _field("网关", "wan.static.gateway", wan.get("static", {}).get("gateway", "")),
        _field("DNS", "wan.static.dns", wan.get("static", {}).get("dns", "")),
        '</div>',
    ]), extra="wan-card", icon="↗", desc="外网接入方式。宽带拨号填运营商给的账号密码；有上级路由就选自动获取。")
    body += _card("LAN 口 · 内网", "".join([
        nic_select("lan.interface", lan.get("interface", "eth1"), "LAN 网卡"),
        _field("LAN 地址", "lan.ip", lan.get("ip", "192.168.8.1")),
        _field("子网掩码", "lan.netmask", lan.get("netmask", "255.255.255.0")),
        '<div class="notice" style="margin-top:6px;margin-bottom:0">这台路由器的管理地址就是 LAN 地址，浏览器访问它进入后台。</div>',
    ]), extra="lan-card", icon="⌂", desc="内网网段与管理地址。改完 LAN 地址后要用新地址重新登录后台。")
    body += '</div>'

    body += _card("防火墙", "".join([
        _toggle("开启 NAT 转发", "firewall.nat", fw.get("nat", True)),
        _toggle("禁止 WAN 口 Ping", "firewall.block_wan_ping", fw.get("block_wan_ping", False)),
    ]), icon="◇", desc="NAT 转发让内网设备共享外网；关闭后所有设备都上不了外网。")
    body += '<div class="actions"><button type="button" class="btn" id="btnNetwork">保存并应用</button><span class="hint" id="hintNetwork"></span></div></form>'
    return _shell("网络设置", "network", body)


def dhcp_page(config, leases):
    dhcp = config.get("dhcp", {})
    dns = config.get("dns", {})
    body = '<form id="formDhcp" class="form">'
    body += _stat_strip([
        ("DHCP", "已启用" if dhcp.get("enabled", True) else "已关闭",
         "green" if dhcp.get("enabled", True) else "gray"),
        ("DNS 转发", "已启用" if dns.get("enabled", True) else "已关闭",
         "green" if dns.get("enabled", True) else "gray"),
        ("广告过滤", "开启" if dns.get("adblock", False) else "关闭",
         "green" if dns.get("adblock", False) else "gray"),
        ("地址池", "%s ~ %s" % (dhcp.get("start", "").rsplit(".",1)[-1], dhcp.get("end", "").rsplit(".",1)[-1]), "blue"),
    ])
    body += '<div class="two-col">'
    body += _card("DHCP 服务", "".join([
        _toggle("启用 DHCP", "dhcp.enabled", dhcp.get("enabled", True)),
        _field("起始地址", "dhcp.start", dhcp.get("start", "192.168.8.100")),
        _field("结束地址", "dhcp.end", dhcp.get("end", "192.168.8.200")),
        _field("租期", "dhcp.lease", dhcp.get("lease", "24h")),
    ]), icon="⌘", desc="自动给内网设备分配地址，地址池不要和管理地址冲突。")
    body += _card("DNS 服务", "".join([
        _toggle("启用 DNS 转发", "dns.enabled", dns.get("enabled", True)),
        _toggle("过滤广告域名", "dns.adblock", dns.get("adblock", False)),
        _field("上游 DNS（逗号分隔）", "dns.upstream_text", ",".join(dns.get("upstream", [])), "223.5.5.5,119.29.29.29"),
        _field("缓存大小", "dns.cache_size", dns.get("cache_size", 4096)),
    ]), icon="◎", desc="上游 DNS 决定解析速度；广告过滤会拦掉常见广告域名。")
    body += '</div>'
    custom = "\n".join(dns.get("blocked_domains", []))
    body += _card("自定义过滤域名", '<label class="field"><span>一行一个域名</span><textarea name="dns.blocked_text" rows="4">%s</textarea></label>' % E(custom), icon="⊘",
                  desc="自己补充要拦的域名，一行一个，比如 ads.example.com。")

    rows = "".join(
        '<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            E(l["host"]), E(l["ip"]), E(l["mac"]), E(l["expires"]))
        for l in leases
    )
    body += _card("当前租约（%d 台）" % len(leases),
                  '<table class="table table-grid"><thead><tr><th>主机名</th><th>IP</th><th>MAC</th><th>到期</th></tr></thead><tbody>%s</tbody></table>' % (rows or '<tr><td colspan="4" class="muted">暂无租约</td></tr>'),
                  icon="▤", desc="当前已经拿到地址的设备，绑定后会固定分配同一个 IP。")
    body += '<div class="actions"><button type="button" class="btn" id="btnDhcp">保存并应用</button><span class="hint" id="hintDhcp"></span></div></form>'
    return _shell("DHCP / DNS", "dhcp", body)


def proxy_page(config, status, fo=None, ar=None):
    p = config.get("proxy", {})
    nodes = p.get("nodes", []) or []
    selected = p.get("selected_node", "")
    fo = fo or {}
    ar = ar or {}

    node_rows = "".join(
        '<tr data-index="%d"><td><input type="radio" name="node" value="%s" %s></td>'
        '<td>%s</td><td>%s</td><td>%s:%s</td><td>%s</td>'
        '<td class="latency" data-index="%d"><span class="muted">未测</span></td>'
        '<td class="speed" data-index="%d"><span class="muted">-</span></td>'
        '<td class="status" data-index="%d"><span class="muted">未测</span></td></tr>' % (
            i, E(n.get("name", "")), "checked" if n.get("name") == selected else "",
            E(n.get("name", "")), E(n.get("type", "")), E(n.get("server", "")),
            E(str(n.get("port", ""))), E(n.get("network", "tcp")), i, i, i)
        for i, n in enumerate(nodes)
    ) or '<tr><td colspan="8" class="muted">还没有节点，先拉取订阅</td></tr>'

    body = '<form id="formProxy" class="form">'
    body += _stat_strip([
        ("代理服务", "运行中" if status.get("running") else "未运行",
         "green" if status.get("running") else "gray"),
        ("分流模式", {"global": "全局代理", "rule": "智能分流",
                    "custom": "自定义规则", "direct": "纯直连"}.get(p.get("mode", "global"), p.get("mode", "")), "blue"),
        ("节点数量", "%d 个" % len(nodes), "green"),
        ("当前节点", p.get("selected_node", "") or "未选择", "orange"),
    ])
    notice = ('<div class="notice">填好订阅地址，点「拉取节点」，选一个节点，打开开关即可。'
              '集群/外贸用的节点由你自己提供，本系统不内置任何节点。<br>'
              '<small>请自行确认订阅来源与使用方式符合所在地法律法规。</small></div>')

    body += _card("订阅", "".join([
        _field("订阅地址", "proxy.subscription_url", p.get("subscription_url", ""), "https://..."),
        '<div class="inline"><button type="button" class="btn ghost" id="btnRefresh">拉取节点</button>'
        '<span class="hint" id="hintRefresh"></span></div>',
        _kv("上次更新", p.get("last_update", "") or "从未"),
        _kv("节点数量", len(nodes)),
    ]), icon="⇩", desc="订阅地址由你自己提供，本系统不内置任何节点。拉取后到下面选节点。")

    ar_card = _card("订阅自动刷新", "".join([
        '<div class="notice" style="margin-bottom:14px">'
        '开启后按间隔自动重新拉取订阅，节点过期不用手动管。拉取失败会保留现有节点，并把错误记在下面。</div>',
        _toggle("开启自动刷新", "proxy.auto_refresh", p.get("auto_refresh", False)),
        _field("刷新间隔（小时）", "proxy.auto_refresh_hours",
               round(int(p.get("auto_refresh_interval", 86400) or 86400) / 3600.0, 1)),
        '<div class="inline" style="margin-top:4px">'
        '<button type="button" class="btn ghost" id="btnRefreshNow">立即刷新一次</button>'
        '<span class="hint" id="hintAutoRefresh"></span></div>',
        _kv("后台状态", "运行中" if ar.get("running") else "已停止"),
        _kv("上次成功", ar.get("last_success") or "从未"),
        _kv("上次尝试", ar.get("last_attempt") or "从未"),
        _kv("累计刷新", ar.get("count", 0)),
        _kv("最近错误", ar.get("error") or "无"),
        _kv("最近消息", ar.get("message") or "-"),
    ]), icon="⟳", desc="定时自动更新节点；改完开关和间隔记得点页面底部的「保存并应用」。")
    body += ar_card

    test_bar = ('<div class="inline" style="margin-top:4px">'
                '<button type="button" class="btn ghost" id="btnTestSpeed">一键测速</button>'
                '<button type="button" class="btn ghost" id="btnTestFull">真实测速（走代理）</button>'
                '<span class="hint" id="hintTest">延迟越低越好；速度是下载 MB/s</span></div>')
    node_table = ('<table class="table table-grid" id="nodeTable"><thead><tr>'
                  '<th></th><th>名称</th><th>协议</th><th>地址</th><th>传输</th>'
                  '<th>延迟</th><th>速度</th><th>状态</th></tr></thead><tbody>%s</tbody></table>'
                  % node_rows)
    # 自动识别规则库卡片
    auto_card = _card("自动识别规则", "".join([
        '<div class="notice" style="margin-bottom:14px">'
        '内置规则库会自动判断哪些网站直连、哪些走代理、哪些是广告要屏蔽。'
        '国内网站、内网、流媒体、AI、外贸工具、开发站点都已分类好，不用你逐条填。'
        '你在下面写的规则优先级更高，可以覆盖自动判断。</div>',
        '<div class="inline"><input type="text" id="classifyInput" '
        'placeholder="输入域名或IP，如 google.com / 192.168.1.5" style="flex:1">'
        '<button type="button" class="btn ghost" id="btnClassify">测一下</button></div>',
        '<div id="classifyResult" class="classify-result"></div>',
        '<div class="muted" style="margin:14px 0 8px">内置分类：</div>',
        '<div id="categoryList" class="category-list"><span class="muted">加载中...</span></div>',
    ]), extra="auto-rules", icon="✧", desc="内置规则自动判断直连还是代理；上面输入框可以直接测某个域名走哪条路。")
    body += auto_card

    body += _card("节点", test_bar + node_table, icon="▤",
                  desc="先 TCP 测延迟，再用真实测速走代理下载，快的和不能用的一眼看清。")

    # 自动选路 / 故障切换
    fo_results = fo.get("results", {}) or {}
    fo_status_label = {"good": "可用 · 快", "ok": "可用 · 一般", "slow": "可用 · 慢",
                       "fail": "不可用"}
    fo_rows = "".join(
        '<tr><td>%s</td><td class="latency %s">%s</td>'
        '<td><span class="status %s">%s</span></td></tr>' % (
            E(name),
            E(m.get("status", "")),
            E(("%s ms" % m.get("latency")) if m.get("latency") is not None else "超时"),
            E(m.get("status", "")),
            E(fo_status_label.get(m.get("status", ""), m.get("status", ""))),
        )
        for name, m in fo_results.items()
    ) or '<tr><td colspan="3" class="muted">还没有检测结果，点「立即检查」</td></tr>'
    fo_card = _card("自动选路 / 故障切换", "".join([
        '<div class="notice" style="margin-bottom:14px">'
        '打开后系统会定时检测所有节点：节点连不上自动换，发现有明显更快的节点也会自动切过去。'
        '切换只改代理出站，不影响 DHCP / NAT。可在这里开关、改检测间隔，也可以点「立即检查」马上测一遍。</div>',
        '<div class="fo-grid">',
        _toggle("开启自动选路", "proxy.auto_select", p.get("auto_select", False)),
        _select("选路策略", "proxy.auto_select_mode", [
            ("fastest", "自动选最快（推荐）"),
            ("failover", "仅在故障时切换"),
        ], p.get("auto_select_mode", "fastest")),
        _field("检测间隔（秒）", "proxy.auto_check_interval", p.get("auto_check_interval", 300)),
        _field("失败几次后切换", "proxy.fail_threshold", p.get("fail_threshold", 2)),
        '</div>',
        '<div class="inline" style="margin-top:6px">'
        '<button type="button" class="btn ghost" id="btnFailoverCheck">立即检查</button>'
        '<button type="button" class="btn ghost" id="btnFailoverStart">启动后台</button>'
        '<button type="button" class="btn ghost" id="btnFailoverStop">停止后台</button>'
        '<span class="hint" id="hintFailover"></span></div>',
        '<div id="failoverState" class="fo-state">%s</div>' % "".join([
            _kv("后台线程", "运行中" if fo.get("running") else "已停止"),
            _kv("自动选路", "已开启" if fo.get("enabled") else "未开启"),
            _kv("当前节点", fo.get("current") or "未选择"),
            _kv("上次检测", fo.get("last_check") or "从未"),
            _kv("代理实测延迟", ("%s ms" % fo.get("probe_latency"))
                if fo.get("probe_latency") is not None else "-"),
            _kv("连续失败次数", fo.get("failures", 0)),
            _kv("累计切换", fo.get("switches", 0)),
            _kv("最近切换", fo.get("last_switch") or "从未"),
            _kv("状态消息", fo.get("message") or "-"),
        ]),
        '<div class="muted" style="margin:14px 0 8px">最近一次各节点延迟：</div>',
        '<table class="table table-grid"><thead><tr><th>节点</th><th>延迟</th><th>状态</th></tr></thead>'
        '<tbody>%s</tbody></table>' % fo_rows,
    ]), extra="failover-card", icon="⇄",
        desc="节点挂了自动换，有更快的自动切。开关和策略保存后点「保存并应用」生效。")
    body += fo_card

    body += _card("运行", "".join([
        _toggle("启用代理", "proxy.enabled", p.get("enabled", False)),
        _select("模式", "proxy.mode", [
            ("global", "全局代理 — 所有流量都走代理"),
            ("rule", "智能分流 — 国内直连 / 国外代理"),
            ("custom", "自定义规则 — 按下面的规则分流"),
            ("direct", "纯直连 — 不走代理"),
        ], p.get("mode", "global")),
        _toggle("绕过内网地址", "proxy.bypass_reserved", p.get("bypass_reserved", True)),
        _toggle("启用自动识别规则库（推荐）", "proxy.auto_rules", p.get("auto_rules", True)),
        _select("规则优先级", "proxy.auto_priority",
                [("user_first", "我的规则优先"), ("auto_first", "内置规则优先")],
                p.get("auto_priority", "user_first")),
        _field("透明代理端口", "proxy.tproxy_port", p.get("tproxy_port", 7895)),
        '<div class="status %s">%s</div>' % ("on" if status.get("running") else "off",
                                             "服务运行中" if status.get("running") else "服务未运行"),
    ]), icon="⚙", desc="选智能分流即可：国内网站直连，国外网站自动走代理。")

    # 自定义规则编辑区
    rules = p.get("rules", []) or []
    rule_rows = "".join(
        '<tr data-rule="%d">'
        '<td><select class="rule-type cell-select">%s</select></td>'
        '<td><input class="rule-value cell-input" type="text" value="%s" placeholder="多个用空格分隔"></td>'
        '<td><select class="rule-action cell-select">%s</select></td>'
        '<td><label class="switch-sm"><input class="rule-enabled" type="checkbox" %s><span class="sl"></span></label></td>'
        '<td><button type="button" class="btn-del rule-del" title="删除">×</button></td></tr>' % (
            i,
            "".join('<option value="%s" %s>%s</option>' % (
                v, "selected" if r.get("type") == v else "", t)
                for v, t in [("domain", "完整域名"), ("domain_suffix", "域名后缀"),
                             ("domain_keyword", "域名关键词"), ("ip_cidr", "IP 段"),
                             ("port", "端口")]),
            E(r.get("value", "")),
            "".join('<option value="%s" %s>%s</option>' % (
                v, "selected" if r.get("action") == v else "", t)
                for v, t in [("proxy", "走代理"), ("direct", "直连"), ("block", "屏蔽")]),
            "checked" if r.get("enabled", True) else "",
        )
        for i, r in enumerate(rules)
    )
    rule_editor = _card("自定义规则", "".join([
        '<div class="notice" style="margin-bottom:14px">'
        '规则从上到下依次匹配，命中即生效。没命中任何规则时按「默认出站」处理。'
        '自定义规则只在「自定义规则」模式下生效。</div>',
        _select("默认出站", "proxy.default_outbound",
                [("proxy", "走代理"), ("direct", "直连"), ("block", "屏蔽")],
                p.get("default_outbound", "proxy")),
        '<table class="table table-grid" id="ruleTable"><thead><tr>'
        '<th>匹配类型</th><th>值</th><th>动作</th><th>启用</th><th></th></tr></thead>'
        '<tbody>%s</tbody></table>' % (rule_rows or '<tr><td colspan="5" class="muted">还没有规则，点下面添加</td></tr>'),
        '<div class="inline" style="margin-top:10px">'
        '<button type="button" class="btn ghost" id="btnAddRule">+ 添加规则</button>'
        '<span class="hint">例：域名后缀填 google.com → 走代理</span></div>',
    ]), extra="rule-editor", icon="✎", desc="只有把上面的模式切成「自定义规则」时，这里才生效。")

    body += rule_editor
    body += '<div class="actions"><button type="button" class="btn" id="btnProxy">保存并应用</button><button type="button" class="btn ghost" id="btnPreview">预览配置</button><span class="hint" id="hintProxy"></span></div></form>'
    body += '<pre id="previewBox" class="preview" hidden></pre>'
    return _shell("代理订阅", "proxy", notice + body)


def clients_page(config, devices):
    c = config.get("clients", {})
    ac = c.get("access", {})
    rows = "".join(
        '<tr data-dev="%d">'
        '<td><div class="dev-name-cell"><span class="dev-icon">▣</span>'
        '<input class="dev-name cell-input" value="%s" placeholder="设备名"></div></td>'
        '<td><input class="dev-mac cell-input" value="%s" placeholder="AA:BB:CC:DD:EE:FF"></td>'
        '<td><input class="dev-ip cell-input" value="%s" placeholder="192.168.8.x"></td>'
        '<td><label class="switch-sm"><input class="dev-enabled" type="checkbox" %s><span class="sl"></span></label></td>'
        '<td><span class="badge-status %s"><span class="bs-dot"></span>%s</span></td>'
        '<td><button type="button" class="btn-del dev-del" title="删除">×</button></td></tr>' % (
            i, E(d.get("name", "")), E(d.get("mac", "")), E(d.get("ip", "")),
            "checked" if d.get("enabled", True) else "",
            "on" if d.get("online") else "off", "在线" if d.get("online") else "离线",
        )
        for i, d in enumerate(devices)
    ) or '<tr><td colspan="6" class="muted">还没有设备，点下面添加</td></tr>'

    rule_rows = "".join(
        '<tr data-acl="%d">'
        '<td><select class="acl-target cell-select">%s</select></td>'
        '<td><input class="acl-value cell-input" value="%s" placeholder="IP 或 MAC"></td>'
        '<td><select class="acl-action cell-select">%s</select></td>'
        '<td><input class="acl-start cell-input" value="%s" placeholder="08:00"></td>'
        '<td><input class="acl-end cell-input" value="%s" placeholder="18:00"></td>'
        '<td><input class="acl-days cell-input" value="%s" placeholder="1-5"></td>'
        '<td><input class="acl-note cell-input" value="%s" placeholder="备注"></td>'
        '<td><label class="switch-sm"><input class="acl-enabled" type="checkbox" %s><span class="sl"></span></label></td>'
        '<td><button type="button" class="btn-del acl-del" title="删除">×</button></td></tr>' % (
            i,
            "".join('<option value="%s" %s>%s</option>' % (v, "selected" if r.get("target") == v else "", t)
                    for v, t in [("ip", "按 IP"), ("mac", "按 MAC")]),
            E(r.get("value", "")),
            "".join('<option value="%s" %s>%s</option>' % (v, "selected" if r.get("action") == v else "", t)
                    for v, t in [("block", "禁止上网"), ("allow", "允许上网")]),
            E(r.get("start", "")), E(r.get("end", "")), E(r.get("days", "")), E(r.get("note", "")),
            "checked" if r.get("enabled", True) else "",
        )
        for i, r in enumerate(ac.get("rules", []) or [])
    ) or '<tr><td colspan="9" class="muted">还没有限制规则</td></tr>'

    body = '<form id="formClients" class="form">'
    body += _stat_strip([
        ("绑定设备", "%d 台" % len(devices), "blue"),
        ("在线设备", "%d 台" % sum(1 for d in devices if d.get("online")), "green"),
        ("上网控制", "已启用" if ac.get("enabled", False) else "未启用",
         "green" if ac.get("enabled", False) else "gray"),
        ("白名单", "仅绑定设备" if ac.get("only_bound", False) else "不限制",
         "orange" if ac.get("only_bound", False) else "gray"),
    ])
    body += '<div class="notice">设备表同时驱动 DHCP 静态分配、上网准入和限制。填好 MAC 和 IP 就是绑定；勾上"仅绑定设备可上网"，没登记的设备连上网也上不了外网。</div>'
    body += _card("设备列表", ''.join([
        '<table class="table table-grid" id="devTable"><thead><tr><th>名称</th><th>MAC 地址</th><th>IP 地址</th>'
        '<th>启用</th><th>状态</th><th></th></tr></thead><tbody>%s</tbody></table>' % rows,
        '<div class="inline" style="margin-top:10px"><button type="button" class="btn ghost" id="btnAddDev">+ 添加设备</button>'
        '<span class="hint">绑定后 DHCP 会固定分配这个 IP</span></div>',
    ]), icon="▣", desc="登记设备后 DHCP 会固定分配 IP，也方便后面按设备限速、限制软件。")
    body += _card("上网准入与限制", ''.join([
        _toggle("启用上网控制", "clients.access.enabled", ac.get("enabled", False)),
        _toggle("仅已绑定设备可以上网（白名单）", "clients.access.only_bound", ac.get("only_bound", False)),
        '<div class="muted" style="margin:10px 0 8px">限制规则（可按时段，如 08:00-18:00，周一到周五填 1-5）：</div>',
        '<table class="table table-grid" id="aclTable"><thead><tr><th>类型</th><th>值</th><th>动作</th>'
        '<th>开始</th><th>结束</th><th>星期</th><th>备注</th><th>启用</th><th></th></tr></thead>'
        '<tbody>%s</tbody></table>' % rule_rows,
        '<div class="inline" style="margin-top:10px"><button type="button" class="btn ghost" id="btnAddAcl">+ 添加限制</button></div>',
    ]), icon="⊘", desc="按 IP 或 MAC 禁止/允许上网，可指定生效时段和星期，适合管孩子上网和公司分组。")
    body += '<div class="actions"><button type="button" class="btn" id="btnClients">保存并应用</button><span class="hint" id="hintClients"></span></div></form>'
    return _shell("设备与上网控制", "clients", body)


def apps_page(config, library, devices=None):
    ac = config.get("clients", {}).get("apps", {})
    devices = devices or []
    target_chips = ('<label class="target-chip"><input type="checkbox" class="target-pick" '
                    'value="__all__">所有设备</label>') + "".join(
        '<label class="target-chip"><input type="checkbox" class="target-pick" value="%s">%s (%s)</label>' % (
            E(d.get("ip", "")), E(d.get("name") or d.get("ip")), E(d.get("ip", "")))
        for d in devices if d.get("ip")
    )
    target_box = (
        '<div style="width:100%%"><div class="muted" style="margin-bottom:6px">目标设备（可多选）</div>'
        '<div class="target-picker" id="batchTargets">%s</div>' % target_chips
        + '<div class="inline" style="margin-top:6px">'
        '<button type="button" class="btn ghost sm" id="btnSelectTargets">全选设备</button>'
        '<button type="button" class="btn ghost sm" id="btnClearTargets">清空设备</button>'
        '</div></div>'
    )
    rows = "".join(
        '<tr data-app="%d">'
        '<td><select class="app-name cell-input">%s</select></td>'
        '<td><input class="app-target cell-input" value="%s" placeholder="设备 IP"></td>'
        '<td><select class="app-action cell-select">%s</select></td>'
        '<td><label class="switch-sm"><input class="app-enabled" type="checkbox" %s><span class="sl"></span></label></td>'
        '<td><button type="button" class="btn-del app-del" title="删除">×</button></td></tr>' % (
            i,
            "".join('<option value="%s" %s>%s · %s</option>' % (
                k, "selected" if r.get("app") == k else "", E(a["name"]), E(a["category"]))
                for k, a in library.items()),
            E(r.get("target", "")),
            "".join('<option value="%s" %s>%s</option>' % (v, "selected" if r.get("action") == v else "", t)
                    for v, t in [("block", "禁止使用"), ("allow", "允许")]),
            "checked" if r.get("enabled", True) else "",
        )
        for i, r in enumerate(ac.get("rules", []) or [])
    ) or '<tr><td colspan="5" class="muted">还没有应用限制，点下面添加</td></tr>'

    # 分类筛选
    categories = []
    for a in library.values():
        if a["category"] not in categories:
            categories.append(a["category"])
    cat_btns = '<button type="button" class="cat-filter active" data-cat="all">全部</button>' + "".join(
        '<button type="button" class="cat-filter" data-cat="%s">%s</button>' % (E(c), E(c))
        for c in categories)

    # 应用多选卡片
    app_cards = "".join(
        '<label class="app-card" data-cat="%s" data-key="%s" data-name="%s">'
        '<input type="checkbox" class="app-pick" value="%s">'
        '<span class="app-card-name">%s</span><span class="app-card-cat">%s</span></label>' % (
            E(a["category"]), E(k), E(a["name"]), E(k), E(a["name"]), E(a["category"]))
        for k, a in library.items()
    )

    body = '<form id="formApps" class="form">'
    body += _stat_strip([
        ("内置应用", "%d 个" % len(library), "blue"),
        ("应用分类", "%d 类" % len(categories), "gray"),
        ("已设规则", "%d 条" % len(ac.get("rules", []) or []), "green"),
        ("限制功能", "已启用" if ac.get("enabled", False) else "未启用",
         "green" if ac.get("enabled", False) else "gray"),
    ])

    # 批量添加面板放在最前
    batch_panel = _card("批量添加限制", "".join([
        '<div class="notice" style="margin-bottom:14px">'
        '勾选多个应用 + 勾选多台设备，一次生成「应用 × 设备」条规则，不用一台台加。支持按分类筛选和搜索。</div>',
        '<div class="batch-toolbar">',
        '<input type="text" id="appSearch" class="cell-input" placeholder="搜索应用名，如 抖音 / 游戏 / AI" style="flex:1;min-width:200px">',
        target_box,
        _select("动作", "batchAction", [("block", "禁止使用"), ("allow", "允许")], "block"),
        '</div>',
        '<div class="cat-filters">%s</div>' % cat_btns,
        '<div class="app-grid" id="appGrid">%s</div>' % app_cards,
        '<div class="inline" style="margin-top:14px">'
        '<button type="button" class="btn ghost sm" id="btnSelectAll">全选当前</button>'
        '<button type="button" class="btn ghost sm" id="btnClearSel">清空选择</button>'
        '<button type="button" class="btn" id="btnBatchAdd">添加选中到规则 →</button>'
        '<span class="hint" id="hintBatch"></span></div>',
    ]), extra="batch-panel", icon="✚", desc="勾选多个应用，填一次设备就能一次生成多条规则，不用一条条加。")
    body += batch_panel
    body += _card("应用限制", ''.join([
        '<div class="notice">按设备限制软件能不能上网。内置常见应用库，选应用 + 填设备 IP 即可。'
        '域名类应用（微信/抖音/YouTube 等）走 DNS 拦截，游戏/P2P 类走端口拦截。</div>',
        _toggle("启用应用限制", "clients.apps.enabled", ac.get("enabled", False)),
        '<table class="table table-grid" id="appTable"><thead><tr><th>应用</th><th>设备 IP</th><th>动作</th><th>启用</th><th></th></tr></thead>'
        '<tbody>%s</tbody></table>' % rows,
        '<div class="inline" style="margin-top:10px"><button type="button" class="btn ghost" id="btnAddApp">+ 添加限制</button>'
        '<span class="hint">留空设备 IP 则对所有设备生效</span></div>',
    ]), icon="⊘", desc="域名类按设备拦截 DNS 查询，游戏/P2P 走端口拦截；设备 IP 留空表示对所有设备生效。加密 DNS（DoH）不受此限制。")
    body += '<div class="actions"><button type="button" class="btn" id="btnApps">保存并应用</button><span class="hint" id="hintApps"></span></div></form>'
    return _shell("应用限制", "apps", body)


def forward_page(config, public_ip):
    rows = "".join(
        '<tr data-fw="%d">'
        '<td><input class="fw-name cell-input" value="%s" placeholder="名称"></td>'
        '<td><select class="fw-proto cell-select">%s</select></td>'
        '<td><input class="fw-ext cell-input" value="%s" placeholder="外部端口"></td>'
        '<td><input class="fw-ip cell-input" value="%s" placeholder="内网 IP"></td>'
        '<td><input class="fw-int cell-input" value="%s" placeholder="内网端口"></td>'
        '<td><label class="switch-sm"><input class="fw-enabled" type="checkbox" %s><span class="sl"></span></label></td>'
        '<td><button type="button" class="btn-del fw-del" title="删除">×</button></td></tr>' % (
            i, E(r.get("name", "")),
            "".join('<option value="%s" %s>%s</option>' % (v, "selected" if r.get("proto") == v else "", v.upper())
                    for v in ["tcp", "udp"]),
            E(str(r.get("external_port", ""))), E(r.get("internal_ip", "")),
            E(str(r.get("internal_port", ""))),
            "checked" if r.get("enabled", True) else "",
        )
        for i, r in enumerate(config.get("clients", {}).get("port_forward", []) or [])
    ) or '<tr><td colspan="7" class="muted">还没有端口转发规则</td></tr>'
    fw_rules = config.get("clients", {}).get("port_forward", []) or []
    body = '<form id="formForward" class="form">'
    body += _stat_strip([
        ("公网 IP", public_ip, "blue"),
        ("转发规则", str(len(fw_rules)), "green"),
        ("启用中", str(sum(1 for r in fw_rules if r.get("enabled", True))), "green"),
        ("协议", "TCP / UDP", "gray"),
    ])
    body += _card("端口转发规则", ''.join([
        '<div class="notice">把外网访问转到内网服务。当前公网 IP：<strong>%s</strong>。外部端口是别人访问你公网 IP 时用的端口。</div>' % E(public_ip),
        '<table class="table table-grid" id="fwTable"><thead><tr><th>名称</th><th>协议</th><th>外部端口</th>'
        '<th>内网 IP</th><th>内网端口</th><th>启用</th><th></th></tr></thead><tbody>%s</tbody></table>' % rows,
        '<div class="inline" style="margin-top:10px"><button type="button" class="btn ghost" id="btnAddFw">+ 添加转发</button></div>',
    ]), icon="⇄", desc="把公网端口转到内网服务，比如远程桌面、NAS 管理页面。")
    body += '<div class="actions"><button type="button" class="btn" id="btnForward">保存并应用</button><span class="hint" id="hintForward"></span></div></form>'
    return _shell("端口转发", "forward", body)


def ddns_page(config, status):
    d = config.get("clients", {}).get("ddns", {})
    body = '<form id="formDdns" class="form">'
    body += _stat_strip([
        ("状态", "已启用" if d.get("enabled", False) else "未启用",
         "green" if d.get("enabled", False) else "gray"),
        ("服务商", {"cloudflare":"Cloudflare","dnspod":"DNSPod","aliyun":"阿里云"}.get(d.get("provider",""), d.get("provider","")), "blue"),
        ("域名", d.get("domain", "") or "未设置", "orange"),
        ("公网 IP", status.get("public_ip", ""), "blue"),
    ])
    body += '<div class="two-col">'
    body += _card("DDNS 设置", ''.join([
        '<div class="notice">公网 IP 变了自动更新域名解析。填好域名和密钥，点「立即更新」测试。'
        '需要域名解析服务支持 API（Cloudflare / DNSPod / 阿里云）。</div>',
        _toggle("启用 DDNS", "clients.ddns.enabled", d.get("enabled", False)),
        _select("服务商", "clients.ddns.provider",
                [("cloudflare", "Cloudflare"), ("dnspod", "DNSPod（腾讯）"), ("aliyun", "阿里云 DNS")],
                d.get("provider", "cloudflare")),
        _field("域名", "clients.ddns.domain", d.get("domain", ""), "home.example.com"),
        _field("密钥 / Token", "clients.ddns.token", d.get("token", ""), "Cloudflare 填 API Token；DNSPod 填 ID:Token；阿里云填 AK:SK"),
        _field("检查间隔（秒）", "clients.ddns.interval", d.get("interval", 600)),
    ]), icon="◎", desc="需要一个支持 API 的域名，填好密钥后点「立即更新」验证。")
    body += _card("更新状态", ''.join([
        '<div class="ddns-hero"><div class="ddns-ip">%s</div><div class="muted">当前公网 IP</div></div>' % E(status.get("public_ip", "")),
        _kv("上次更新 IP", status.get("last_ip", "") or "从未"),
        _kv("上次更新时间", status.get("last_update", "") or "从未"),
        '<div class="notice" style="margin:14px 0 0">IP 变化时自动更新域名。保存设置后点「立即更新」验证密钥是否正确。</div>',
    ]), icon="↻", desc="上次成功更新的记录，空着说明还没更新过。")
    body += '</div>'
    body += '<div class="actions"><button type="button" class="btn" id="btnDdns">保存设置</button><button type="button" class="btn ghost" id="btnDdnsUpdate">立即更新</button><span class="hint" id="hintDdns"></span></div></form>'
    return _shell("动态域名 DDNS", "ddns", body)


def _traffic_nav_links(current):
    """流量三个页面之间互相跳转，避免用户找不到。"""
    items = [
        ("traffic", "流量总览", "/traffic"),
        ("traffic_devices", "设备流量与管控", "/traffic/devices"),
        ("traffic_visits", "访问记录", "/traffic/visits"),
    ]
    links = "".join(
        '<a class="traffic-tab %s" href="%s">%s</a>'
        % ("active" if key == current else "", href, label)
        for key, label, href in items
    )
    return '<div class="traffic-tabs">%s</div>' % links


def traffic_page(config, traffic, visits, total):
    """页面一：整体流量曲线与累计统计。"""
    body = _traffic_nav_links("traffic")
    body += _stat_strip([
        ("累计下载", _human(total["rx"]), "blue"),
        ("累计上传", _human(total["tx"]), "green"),
        ("统计设备", "%d 台" % total["devices"], "orange"),
        ("访问记录", "%d 条" % len(visits), "gray"),
    ])
    body += '<div class="grid">'
    body += _card("实时速率", """
        <div class="live-box"><span class="pulse"></span>
          <span class="live-rate rx" id="liveRx">--</span><span class="live-unit">下载</span>
          <span class="live-rate tx" id="liveTx">--</span><span class="live-unit">上传</span></div>
        <div class="chart-wrap"><canvas id="trafficChart"></canvas></div>
        <div class="chart-legend"><span><i style="background:#4f46e5"></i> 下载</span>
          <span><i style="background:#10b981"></i> 上传</span>
          <span style="margin-left:auto">最近 60 秒 · 每秒刷新</span></div>""", extra="live-card", icon="▤")
    body += _card("总流量", ''.join([
        '<div class="big">%s</div>' % _human(total["rx"] + total["tx"]),
        _kv("下载", _human(total["rx"])), _kv("上传", _human(total["tx"])),
        _kv("设备数", total["devices"]),
    ]), icon="◫", desc="所有设备加起来的累计流量。")
    body += _card("数据来源", '<div class="muted" style="line-height:1.8">'
                  '流量按设备 IP 聚合，来自 conntrack 连接跟踪。'
                  '设备级实时速率、禁网与限速在「设备流量与管控」页；DNS 访问记录在「访问记录」页。'
                  '真机部署后数据实时更新，当前为演示数据。</div>', icon="ⓘ")
    body += '</div>'
    return _shell("流量总览", "traffic", body)


def _device_bind_card(config, traffic):
    """设备发现与绑定：ARP/conntrack 聚合，DHCP 关闭也能看到手动 IP 设备。"""
    source_label = {"static": "静态配置", "dhcp": "DHCP", "arp": "ARP邻居",
                    "conntrack": "连接跟踪", "demo": "演示"}
    disc_rows = ""
    for d in traffic:
        src = source_label.get(d.get("source", ""), d.get("source", ""))
        disc_rows += (
            '<tr data-ip="%s" data-mac="%s">'
            '<td><input class="cell-input dev-name-input" value="%s" style="width:130px" '
            'placeholder="给设备起个名字"></td>'
            '<td>%s</td><td class="muted">%s</td><td>%s</td>'
            '<td><span class="badge-status %s"><span class="bs-dot"></span>%s</span></td>'
            '<td><label class="switch-sm"><input class="dev-bind" type="checkbox" %s>'
            '<span class="sl"></span></label></td>'
            '<td><button type="button" class="btn ghost btn-dev-save" data-ip="%s">保存</button>'
            '<span class="hint dev-hint" data-ip="%s"></span></td></tr>'
        ) % (
            E(d["ip"]), E(d.get("mac", "")), E(d.get("name", "")),
            E(d["ip"]), E(d.get("mac", "") or "-"), E(src),
            "on" if d.get("online") else "off", "在线" if d.get("online") else "离线",
            "checked" if d.get("bound") else "",
            E(d["ip"]), E(d["ip"]),
        )
    ac = config.get("clients", {}).get("access", {}) or {}
    return _card("设备发现与绑定", "".join([
        '<div class="notice" style="margin-bottom:14px">'
        '这里列出所有识别到的设备：静态绑定、DHCP 租约、ARP 邻居和连接跟踪。'
        'DHCP 关掉后，手动设置 IP 的设备照样会出现。'
        '改好名字、打开「已绑定」点保存；再开启下面的准入开关，只有绑定的设备能上网。</div>',
        '<div class="inline">'
        '<label class="toggle"><input type="checkbox" id="onlyBound" %s>'
        '<span class="switch"></span><span>仅绑定设备可上网（白名单）</span></label>'
        '<button type="button" class="btn ghost" id="btnRescanDevices">重新扫描</button>'
        '<span class="hint" id="hintBind"></span></div>',
        '<table class="table table-grid" id="deviceBindTable"><thead><tr>'
        '<th>设备名</th><th>IP</th><th>MAC</th><th>来源</th><th>在线</th><th>已绑定</th><th>操作</th>'
        '</tr></thead><tbody>%s</tbody></table>',
    ]) % (
        "checked" if ac.get("only_bound", False) else "",
        disc_rows or '<tr><td colspan="7" class="muted">没有发现设备</td></tr>',
    ), icon="◎", desc="设备名随手改，绑定开关一点就生效；手动设 IP 的设备也能绑。")


def _device_traffic_card(config, traffic):
    """每台设备实时速率、禁网开关与上下行限速。"""
    from router_core import devicectl

    controls = devicectl.status(config)
    rows = ""
    for d in traffic:
        ctl = controls.get(d["ip"], {})
        rows += (
            '<tr data-ip="%s">'
            '<td>%s</td><td>%s</td><td class="muted">%s</td>'
            '<td class="rt-cell down" data-ip="%s"><span class="muted">--</span></td>'
            '<td class="rt-cell up" data-ip="%s"><span class="muted">--</span></td>'
            '<td>%s</td><td>%s</td><td>%s</td>'
            '<td><label class="switch-sm" title="关掉即禁止这台设备上网">'
            '<input class="dev-allow" type="checkbox" %s><span class="sl"></span></label></td>'
            '<td><input class="cell-input qos-down" type="number" min="0" max="10000" '
            'value="%s" placeholder="不限" style="width:76px"></td>'
            '<td><input class="cell-input qos-up" type="number" min="0" max="10000" '
            'value="%s" placeholder="不限" style="width:76px"></td>'
            '<td><button type="button" class="btn ghost btn-qos" data-ip="%s">限速</button>'
            '<span class="hint qos-hint" data-ip="%s"></span></td></tr>'
        ) % (
            E(d["ip"]),
            E(d["name"]), E(d["ip"]), E(d["mac"]),
            E(d["ip"]), E(d["ip"]),
            _human(d["rx"]), _human(d["tx"]), _human(d["rx"] + d["tx"]),
            "" if ctl.get("blocked") else "checked",
            E(str(ctl.get("download") or "")), E(str(ctl.get("upload") or "")),
            E(d["ip"]), E(d["ip"]),
        )
    if not rows:
        rows = '<tr><td colspan="12" class="muted">暂无数据</td></tr>'
    return _card("每台电脑流量", '<table class="table table-grid" id="deviceTrafficTable">'
                 '<thead><tr><th>设备</th><th>IP</th><th>MAC</th><th>实时下载</th><th>实时上传</th>'
                 '<th>累计下载</th><th>累计上传</th><th>合计</th><th>上网</th>'
                 '<th>下行 Mbps</th><th>上行 Mbps</th><th>操作</th></tr></thead>'
                 '<tbody>%s</tbody></table>' % rows,
                 icon="▣", desc="实时速率每秒刷新；「上网」开关关掉立刻断网；填上下行 Mbps 后点「限速」立即生效，0 或留空表示不限。限速和禁网会同步到「设备与上网控制」和「企业功能」。")


def traffic_devices_page(config, traffic):
    """页面二：设备发现、改名绑定、每台设备实时速率与快捷管控。"""
    ac = config.get("clients", {}).get("access", {}) or {}
    body = _traffic_nav_links("traffic_devices")
    body += _stat_strip([
        ("识别设备", "%d 台" % len(traffic), "blue"),
        ("在线设备", "%d 台" % sum(1 for d in traffic if d.get("online")), "green"),
        ("已绑定", "%d 台" % sum(1 for d in traffic if d.get("bound")), "orange"),
        ("白名单", "已开启" if ac.get("only_bound", False) else "未开启", "gray"),
    ])
    body += _device_bind_card(config, traffic)
    body += _device_traffic_card(config, traffic)
    return _shell("设备流量与管控", "traffic_devices", body)


def traffic_visits_page(visits, total):
    """页面三：DNS 查询记录。"""
    vrows = "".join(
        '<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            E(v["name"]), E(v["ip"]), E(v["domain"]), E(v["category"]),
            E(str(v["count"])), E(v["last"]))
        for v in visits
    ) or '<tr><td colspan="6" class="muted">暂无访问记录</td></tr>'
    domains = len(set(str(v.get("domain", "")) for v in visits if v.get("domain")))
    ips = len(set(str(v.get("ip", "")) for v in visits if v.get("ip")))
    last = max((str(v.get("last", "")) for v in visits), default="")

    body = _traffic_nav_links("traffic_visits")
    body += _stat_strip([
        ("访问记录", "%d 条" % len(visits), "blue"),
        ("涉及域名", "%d 个" % domains, "green"),
        ("涉及设备", "%d 台" % ips, "orange"),
        ("最近查询", last or "无", "gray"),
    ])
    body += _card("访问了什么", '<table class="table table-grid" id="visitTable"><thead><tr>'
                  '<th>设备</th><th>IP</th><th>域名</th><th>分类</th><th>次数</th><th>最近</th>'
                  '</tr></thead><tbody>%s</tbody></table>' % vrows,
                  icon="◎", desc="DNS 查询记录，按域名统计次数，方便发现异常访问。")
    body += _card("数据来源", '<div class="muted" style="line-height:1.8">'
                  '访问记录来自 dnsmasq 的 DNS 查询日志，按设备 IP 和域名聚合。'
                  '加密 DNS（DoH/DoT）不会出现在记录里。'
                  '累计流量到「流量总览」看，设备速率与禁网限速到「设备流量与管控」操作。</div>', icon="ⓘ")
    return _shell("访问记录", "traffic_visits", body)


def enterprise_page(config, alerts):
    q = config.get("clients", {}).get("qos", {})
    g = config.get("clients", {}).get("guest", {})
    v = config.get("clients", {}).get("vlan", {})
    vpn = config.get("clients", {}).get("vpn", {})
    al = config.get("clients", {}).get("alerts", {})

    # QoS 行
    qrows = "".join(
        '<tr data-qos="%d"><td><input class="qos-ip cell-input" value="%s" placeholder="设备 IP"></td>'
        '<td><input class="qos-down cell-input" value="%s" placeholder="Mbps"></td>'
        '<td><input class="qos-up cell-input" value="%s" placeholder="Mbps"></td>'
        '<td><input class="qos-priority cell-input" value="%s" placeholder="1-9"></td>'
        '<td><label class="switch-sm"><input class="qos-enabled" type="checkbox" %s><span class="sl"></span></label></td>'
        '<td><button type="button" class="btn-del qos-del" title="删除">×</button></td></tr>' % (
            i, E(r.get("ip", "")), E(str(r.get("download", ""))), E(str(r.get("upload", ""))),
            E(str(r.get("priority", ""))), "checked" if r.get("enabled", True) else "")
        for i, r in enumerate(q.get("rules", []) or [])
    ) or '<tr><td colspan="6" class="muted">还没有限速规则</td></tr>'

    # VLAN 行
    vrows = "".join(
        '<tr data-vlan="%d"><td><input class="vlan-id cell-input" value="%s" placeholder="VLAN ID"></td>'
        '<td><input class="vlan-name cell-input" value="%s" placeholder="名称"></td>'
        '<td><input class="vlan-ip cell-input" value="%s" placeholder="网段 IP"></td>'
        '<td><label class="switch-sm"><input class="vlan-enabled" type="checkbox" %s><span class="sl"></span></label></td>'
        '<td><button type="button" class="btn-del vlan-del" title="删除">×</button></td></tr>' % (
            i, E(str(r.get("id", ""))), E(r.get("name", "")), E(r.get("ip", "")),
            "checked" if r.get("enabled", True) else "")
        for i, r in enumerate(v.get("interfaces", []) or [])
    ) or '<tr><td colspan="5" class="muted">还没有 VLAN</td></tr>'

    # VPN peers
    prows = "".join(
        '<tr data-peer="%d"><td><input class="peer-name cell-input" value="%s" placeholder="名称"></td>'
        '<td><input class="peer-key cell-input" value="%s" placeholder="客户端公钥"></td>'
        '<td><input class="peer-ip cell-input" value="%s" placeholder="10.8.0.2/32"></td>'
        '<td><label class="switch-sm"><input class="peer-enabled" type="checkbox" %s><span class="sl"></span></label></td>'
        '<td><button type="button" class="btn-del peer-del" title="删除">×</button></td></tr>' % (
            i, E(r.get("name", "")), E(r.get("public_key", "")), E(r.get("allowed_ip", "")),
            "checked" if r.get("enabled", True) else "")
        for i, r in enumerate(vpn.get("peers", []) or [])
    ) or '<tr><td colspan="5" class="muted">还没有客户端</td></tr>'

    # 告警
    arows = "".join(
        '<div class="alert-item"><span class="alert-dot %s"></span><div class="alert-body">'
        '<div class="t">%s · %s</div><div class="m">%s</div></div></div>' % (
            E(x.get("level", "info")), E(x.get("time", "")),
            E(x.get("type", "")), E(x.get("message", "")))
        for x in alerts
    ) or '<div class="muted">暂无告警</div>'

    body = '<form id="formEnterprise" class="form">'
    body += _stat_strip([
        ("限速规则", "%d 条" % len(q.get("rules", []) or []), "blue"),
        ("访客网络", "已启用" if g.get("enabled", False) else "未启用",
         "green" if g.get("enabled", False) else "gray"),
        ("VLAN", "%d 个" % len(v.get("interfaces", []) or []), "orange"),
        ("VPN 客户端", "%d 个" % len(vpn.get("peers", []) or []), "gray"),
    ])
    qos_card = _card("带宽限速 QoS", ''.join([
        _toggle("启用 QoS 限速", "clients.qos.enabled", q.get("enabled", False)),
        '<div class="notice" style="margin:6px 0 14px">按设备限制上传/下载带宽，单位 Mbps。用 tc + iptables 实现，真实生效。</div>',
        '<table class="table table-grid" id="qosTable"><thead><tr><th>设备 IP</th><th>下载 Mbps</th>'
        '<th>上传 Mbps</th><th>优先级</th><th>启用</th><th></th></tr></thead><tbody>%s</tbody></table>' % qrows,
        '<div class="inline" style="margin-top:10px"><button type="button" class="btn ghost" id="btnAddQos">+ 添加限速</button></div>',
    ]), icon="⇅", desc="按设备限制上传/下载带宽，单位 Mbps。tc + iptables 实现，真机生效。")
    guest_card = _card("访客网络", ''.join([
        _toggle("启用访客网络", "clients.guest.enabled", g.get("enabled", False)),
        _toggle("访客与内网隔离", "clients.guest.isolate_lan", g.get("isolate_lan", True)),
        _field("访客网卡", "clients.guest.interface", g.get("interface", "eth2")),
        _field("访客网段", "clients.guest.ip_range", g.get("ip_range", "192.168.20.0/24")),
        _field("访客总带宽 Mbps", "clients.guest.bandwidth", g.get("bandwidth", 20)),
    ]), icon="⌁", desc="客人单独一个网段，和内网隔离，还能限制总带宽。")
    vlan_card = _card("VLAN 划分", ''.join([
        _toggle("启用 VLAN", "clients.vlan.enabled", v.get("enabled", False)),
        '<table class="table table-grid" id="vlanTable"><thead><tr><th>VLAN ID</th><th>名称</th>'
        '<th>IP</th><th>启用</th><th></th></tr></thead><tbody>%s</tbody></table>' % vrows,
        '<div class="inline" style="margin-top:10px"><button type="button" class="btn ghost" id="btnAddVlan">+ 添加 VLAN</button></div>',
    ]), icon="▥", desc="把不同部门或设备分到不同网段，互不影响。")
    vpn_card = _card("WireGuard VPN", ''.join([
        _toggle("启用 VPN 服务端", "clients.vpn.enabled", vpn.get("enabled", False)),
        _field("监听端口", "clients.vpn.port", vpn.get("port", 51820)),
        _field("服务端地址段", "clients.vpn.address", vpn.get("address", "10.8.0.1/24")),
        _field("服务端私钥", "clients.vpn.private_key", vpn.get("private_key", "")),
        '<div class="inline"><button type="button" class="btn ghost sm" id="btnKeygen">生成密钥对</button>'
        '<span class="hint" id="hintKeygen"></span></div>',
        '<table class="table table-grid" id="peerTable"><thead><tr><th>名称</th><th>客户端公钥</th>'
        '<th>允许 IP</th><th>启用</th><th></th></tr></thead><tbody>%s</tbody></table>' % prows,
        '<div class="inline" style="margin-top:10px"><button type="button" class="btn ghost" id="btnAddPeer">+ 添加客户端</button></div>',
    ]), icon="◈", desc="在外面也能连回内网。生成密钥对后把客户端公钥填到下面。")
    alert_card = _card("行为告警", ''.join([
        _toggle("启用告警", "clients.alerts.enabled", al.get("enabled", True)),
        _toggle("新设备接入提醒", "clients.alerts.new_device", al.get("new_device", True)),
        _toggle("拦截访问提醒", "clients.alerts.blocked_access", al.get("blocked_access", True)),
        arows,
    ]), icon="⚑", desc="新设备接入、访问被拦截时在这里留记录。")

    body += '<div class="two-col">%s%s</div>' % (qos_card, guest_card)
    body += '<div class="two-col">%s%s</div>' % (vlan_card, vpn_card)
    body += alert_card
    body += '<div class="actions"><button type="button" class="btn" id="btnEnterprise">保存并应用</button><span class="hint" id="hintEnterprise"></span></div></form>'
    return _shell("企业功能", "enterprise", body)


def tools_page(config, online_time):
    rows = "".join(
        '<tr><td>%s</td><td class="muted">%s</td><td><strong>%s</strong> 分钟</td>'
        '<td><div class="bar" style="margin:0"><i style="width:%d%%"></i></div></td>'
        '<td class="%s">%s</td></tr>' % (
            E(d["name"]), E(d["ip"]), d["minutes"],
            min(100, int(d["minutes"] / 6)),
            "ok-text" if d["trend"] >= 0 else "bad-text",
            ("+" if d["trend"] >= 0 else "") + str(d["trend"]) + "%")
        for d in online_time
    )

    body = _stat_strip([
        ("联网设备", "%d 台" % len(online_time), "blue"),
        ("累计时长", "%d 分钟" % sum(int(d["minutes"]) for d in online_time), "green"),
        ("配置备份", "支持导入导出", "orange"),
        ("快捷操作", "4 项", "gray"),
    ])
    body += '<div class="notice">日常维护用的一把梭工具：测网络、导配置、断网、重启、看时长。点一下就出结果。</div>'

    diag_card = _card("网络诊断", ''.join([
        '<div class="diag-tabs">'
        '<button type="button" class="diag-tab active" data-tab="ping">Ping 测试</button>'
        '<button type="button" class="diag-tab" data-tab="port">端口检测</button>'
        '<button type="button" class="diag-tab" data-tab="dns">DNS 解析</button></div>',
        '<div class="diag-panel" id="diag-ping">',
        '<div class="inline"><input type="text" id="pingHost" class="cell-input" value="8.8.8.8" placeholder="域名或 IP" style="flex:1">'
        '<button type="button" class="btn" id="btnPing">开始测试</button></div>',
        '</div>',
        '<div class="diag-panel" id="diag-port" hidden>',
        '<div class="inline"><input type="text" id="portHost" class="cell-input" value="127.0.0.1" placeholder="主机" style="flex:1">'
        '<input type="text" id="portNum" class="cell-input" value="80" placeholder="端口" style="width:100px">'
        '<button type="button" class="btn" id="btnPort">检测</button></div>',
        '</div>',
        '<div class="diag-panel" id="diag-dns" hidden>',
        '<div class="inline"><input type="text" id="dnsDomain" class="cell-input" value="google.com" placeholder="域名" style="flex:1">'
        '<button type="button" class="btn" id="btnDns">解析</button></div>',
        '</div>',
        '<pre id="diagResult" class="diag-result" hidden></pre>',
    ]), icon="◎", desc="Ping 看通不通，端口检测看服务开没开，DNS 解析看域名能不能解析。")

    time_card = _card("今日上网时长", '<table class="table table-grid"><thead><tr><th>设备</th><th>IP</th>'
                      '<th>时长</th><th>占比</th><th>较昨日</th></tr></thead><tbody>%s</tbody></table>' % rows,
                      icon="◷", desc="每台设备今天的累计联网时长，红色表示比昨天少。")

    backup_card = _card("配置备份", ''.join([
        '<div class="notice" style="margin-bottom:14px">导出全部配置为 JSON 文件保存好；换机器或配错了可以导回来。</div>',
        '<div class="inline"><button type="button" class="btn ghost" id="btnExport">↓ 导出配置</button>'
        '<label class="btn ghost" style="position:relative;overflow:hidden">↑ 导入配置'
        '<input type="file" id="importFile" accept=".json" style="position:absolute;left:-9999px"></label>'
        '<span class="hint" id="hintBackup"></span></div>',
    ]), icon="⇩", desc="换机器、配错参数时用它恢复，建议每次大改动前先导出一份。")

    quick_card = _card("快捷操作", ''.join([
        '<div class="quick-grid">',
        '<button type="button" class="quick-btn danger" id="btnCutNet"><span class="q-icon">⊘</span><span><b>全网断网</b><small>一键切断所有上网</small></span></button>',
        '<button type="button" class="quick-btn ok" id="btnRestoreNet"><span class="q-icon">✓</span><span><b>恢复上网</b><small>恢复全网连接</small></span></button>',
        '<button type="button" class="quick-btn" id="btnRestart"><span class="q-icon">↻</span><span><b>重启服务</b><small>重启网络相关服务</small></span></button>',
        '<button type="button" class="quick-btn" id="btnFlushDns"><span class="q-icon">⌫</span><span><b>清 DNS 缓存</b><small>解析异常时试试</small></span></button>',
        '</div><div class="hint" id="hintQuick" style="margin-top:12px"></div>',
    ]), icon="✦", desc="紧急情况下一键断网，恢复也只要点一下。")

    body += '<div class="two-col">%s%s</div>' % (diag_card, quick_card)
    body += time_card
    body += backup_card
    return _shell("实用工具", "tools", body)


def tunnel_page(config, st):
    t = config.get("clients", {}).get("tunnel", {}) or {}
    st = st or {}
    provider = t.get("provider", "cloudflare")

    def client_state(name):
        if st.get("demo"):
            return "ISO 已内置"
        return "已安装" if st.get(name) else "未安装"

    body = '<form id="formTunnel" class="form">'
    body += _stat_strip([
        ("穿透功能", "已启用" if t.get("enabled", False) else "未启用",
         "green" if t.get("enabled", False) else "gray"),
        ("方式", "Cloudflare" if provider == "cloudflare" else "FRP", "blue"),
        ("服务状态", "运行中" if st.get("running") else "未运行",
         "green" if st.get("running") else "gray"),
        ("本地端口", str(st.get("local_port", 8080)), "orange"),
    ])
    body += _card("选择方式", "".join([
        '<div class="notice" style="margin-bottom:14px">'
        '在外面访问这台路由器的管理页，不用公网 IP。'
        'Cloudflare Tunnel 免费、只要一个 token；FRP 需要你自己的中转服务器。'
        'ISO 已内置 cloudflared 和 frpc，保存后自动生成 systemd 服务并开机自启。</div>',
        _kv("cloudflared 客户端", client_state("cloudflared")),
        _kv("frpc 客户端", client_state("frpc")),
    ]), icon="⇲", desc="推荐 Cloudflare：免费、不需要买服务器。")
    body += _card("穿透配置", "".join([
        _toggle("启用内网穿透", "clients.tunnel.enabled", t.get("enabled", False)),
        _select("方式", "clients.tunnel.provider", [
            ("cloudflare", "Cloudflare Tunnel（免费，无需公网 IP）"),
            ("frp", "FRP 客户端（填自己的服务器）"),
        ], provider),
        '<div id="cfBox">',
        _field("Cloudflare Token", "clients.tunnel.token", t.get("token", ""),
               "从 Cloudflare Zero Trust → Networks → Tunnels 获取", type_="password"),
        _kv("当前 Token", st.get("token_set", "未填")),
        '</div>',
        '<div id="frpBox">',
        _field("FRP 服务器地址", "clients.tunnel.server", t.get("server", ""), "frp.example.com"),
        _field("服务器端口", "clients.tunnel.server_port", t.get("server_port", 7000)),
        _field("用户（可留空）", "clients.tunnel.user", t.get("user", "")),
        _field("FRP Token", "clients.tunnel.frp_token", t.get("frp_token", ""), type_="password"),
        _field("远程端口", "clients.tunnel.remote_port", t.get("remote_port", 6000)),
        _field("服务名", "clients.tunnel.remote_name", t.get("remote_name", "softrouter-web")),
        _kv("当前 FRP Token", st.get("frp_token_set", "未填")),
        '</div>',
        _field("本地管理端口", "clients.tunnel.local_port", t.get("local_port", 8080)),
    ]), icon="⚙", desc="token 只保存在本机配置里，不会发到任何地方。")
    body += _card("运行状态", "".join([
        _kv("服务", "运行中" if st.get("running") else "未运行"),
        _kv("当前方式", "Cloudflare Tunnel" if provider == "cloudflare" else "FRP"),
        _kv("映射", "127.0.0.1:%s → 外网" % st.get("local_port", 8080)),
        _kv("演示模式", "是" if st.get("demo") else "否"),
    ]), icon="◉", desc="真机保存后会生成 systemd 服务并自动启动，开机自启。")
    body += '<div class="actions"><button type="button" class="btn" id="btnTunnel">保存并应用</button>'
    body += '<span class="hint" id="hintTunnel"></span></div></form>'
    return _shell("内网穿透", "tunnel", body)


def system_page(config, script_preview, up=None, hw=None):
    up = up or {}
    hw = hw or {}
    backups = up.get("backups", []) or []
    addons = up.get("addons", []) or []
    backup_opts = "".join(
        '<option value="%s">%s · %s</option>' % (
            E(b["tag"]), E(b["tag"]), E(b.get("version", "")))
        for b in backups)
    if not backup_opts:
        backup_opts = '<option value="">暂无备份</option>'
    addon_html = "".join(
        '<div class="kv"><span>%s</span><strong>%s</strong></div>' % (
            E(a["name"]), E(a.get("description") or "已安装"))
        for a in addons) or '<div class="muted">addons 目录还没有插件</div>'

    body = '<form id="formSystem" class="form">'
    body += _stat_strip([
        ("管理端口", str(config.get("system.web_port", 8080)), "blue"),
        ("登录用户", config.get("system.web_user", "admin"), "green"),
        ("主机名", config.get("system.hostname", "MYROUTER"), "orange"),
        ("当前版本", up.get("version", "1.0.0"), "blue"),
        ("防火墙规则", "%d 行" % len((script_preview or "").splitlines()), "gray"),
    ])
    body += '<div class="two-col">'
    body += _card("管理入口", "".join([
        _field("管理端口", "system.web_port", config.get("system.web_port", 8080)),
        _field("用户名", "system.web_user", config.get("system.web_user", "admin")),
        _field("密码", "system.web_password", config.get("system.web_password", "admin"), type_="password"),
        _field("主机名", "system.hostname", config.get("system.hostname", "MYROUTER")),
    ]), icon="⚙", desc="改完用户名密码记得保存，下次登录就要用新的。")
    body += _card("使用提示", "".join([
        '<div class="muted" style="line-height:2">'
        '1. 第一次使用先到 <a href="/network">网络设置</a> 配 WAN 口。<br>'
        '2. 外贸上网到 <a href="/proxy">代理订阅</a> 填订阅地址，选智能分流。<br>'
        '3. 限制设备或软件分别到「设备与上网控制」「应用限制」。'
        '</div>',
        '<div class="notice" style="margin:16px 0 0">改端口后要用新端口重新访问；'
        '配置改乱了可以在「实用工具」导出备份再恢复。</div>',
    ]), icon="ⓘ", desc="按这个顺序配，基本不会漏。")
    body += '</div>'

    sys_conf = config.get("system", {}) or {}
    sensor_rows = "".join(
        '<tr><td>%s</td><td><strong class="temp-%s">%s °C</strong></td>'
        '<td class="muted">%s</td><td><span class="badge-status %s">'
        '<span class="bs-dot"></span>%s</span></td></tr>' % (
            E(s["name"]), E(s["level"]), E(str(s["value"])), E(s.get("source", "")),
            "on" if s.get("level") == "ok" else "off",
            E({"ok": "正常", "warn": "偏高", "critical": "过高"}.get(
                s.get("level", ""), s.get("level", ""))),
        )
        for s in (hw.get("sensors", []) or [])
    ) or '<tr><td colspan="4" class="muted">没有读到温度传感器</td></tr>'
    hw_card = _card("硬件温度", "".join([
        _field("告警温度（°C）", "system.temp_warn", sys_conf.get("temp_warn", 75)),
        _field("严重温度（°C）", "system.temp_critical", sys_conf.get("temp_critical", 85)),
        '<table class="table table-grid"><thead><tr><th>传感器</th><th>当前</th>'
        '<th>来源</th><th>状态</th></tr></thead><tbody>%s</tbody></table>' % sensor_rows,
        '<div class="muted" style="margin-top:8px">%s</div>' % (
            "当前为演示数据" if hw.get("demo") else
            ("smartctl 已安装，可读磁盘温度" if hw.get("has_smart")
             else "没装 smartctl，磁盘温度读不到（CPU 温度不受影响）")),
    ]), icon="◉", desc="超过告警值变橙、超过严重值变红；阈值可改，保存后生效。")
    body += hw_card

    steps = "".join('<li>%s</li>' % E(s) for s in up.get("upgrade_steps", []))
    body += _card("系统升级与扩展", "".join([
        _kv("当前版本", up.get("version", "1.0.0")),
        _kv("代码目录", up.get("code_dir", "")),
        _kv("插件目录", up.get("addon_dir", "")),
        _kv("配置保留", "升级不覆盖 data/ 和 /etc/softrouter"),
        '<label class="field"><span>升级包路径（tar.gz）</span>'
        '<input type="text" id="upgradePath" placeholder="%s"></label>' % E(up.get("incoming_dir", "")),
        '<div class="inline"><button type="button" class="btn ghost" id="btnPackage">打包当前代码</button>'
        '<button type="button" class="btn" id="btnUpgrade">校验并安装</button>'
        '<span class="hint" id="hintUpgrade"></span></div>',
        '<div class="muted" style="margin:14px 0 7px">已有备份，可一键回滚：</div>',
        '<div class="inline"><select id="backupSelect" style="max-width:300px">%s</select>'
        '<button type="button" class="btn ghost sm" id="btnRollback">回滚</button></div>' % backup_opts,
        '<ol class="steps">%s</ol>' % steps,
        '<div class="muted" style="margin-top:12px">已装插件：</div>%s' % addon_html,
    ]), icon="↻", desc="ISO 只用来装系统。以后加功能走这里：升级包只覆盖代码，配置、设备、代理节点全部保留，出问题可回滚。")
    body += _card("防火墙规则预览", '<pre class="preview">%s</pre>' % E(script_preview),
                  icon="◇", desc="当前配置实际会写进 iptables 的规则，保存前可以先看一眼。")
    body += '<div class="actions"><button type="button" class="btn" id="btnSystem">保存设置</button><button type="button" class="btn ghost" id="btnReset">恢复默认</button><span class="hint" id="hintSystem"></span></div></form>'
    return _shell("系统", "system", body)


def scenes_page(config, summary, devices):
    scenes = summary.get("scenes", [])
    usable = [d for d in devices if d.get("ip")]
    options = "".join(
        '<option value="%s">%s (%s)</option>' % (
            E(d["ip"]), E(d.get("name") or d["ip"]), E(d["ip"]))
        for d in usable)
    if not options:
        options = '<option value="">请先到设备页绑定设备</option>'

    groups = []
    for group in ("家庭", "企业"):
        cards = ""
        for s in [x for x in scenes if x["group"] == group]:
            active = s.get("active_targets", [])
            badge = ('<span class="badge-status on"><span class="bs-dot"></span>已应用 %d 台</span>' % len(active)) \
                if active else '<span class="badge-status off"><span class="bs-dot"></span>未启用</span>'
            cards += (
                '<div class="scene-card" data-key="%s">'
                '<div class="scene-head"><span class="scene-icon">%s</span>'
                '<strong>%s</strong>%s</div>'
                '<p class="scene-desc">%s</p>'
                '<div class="scene-meta">屏蔽 %d 个应用 · 时段规则 %d 条</div>'
                '<div class="scene-actions">'
                '<select class="scene-target cell-select" aria-label="目标设备">%s</select>'
                '<button type="button" class="btn ghost sm scene-apply">应用</button>'
                '<button type="button" class="btn ghost sm scene-clear">清除</button>'
                '</div></div>'
            ) % (E(s["key"]), E(s["icon"]), E(s["name"]), badge, E(s["desc"]),
                 s["app_count"], s["acl_count"], options)
        groups.append(_card(group + "场景", '<div class="scene-grid">%s</div>' % cards,
                            icon="♥" if group == "家庭" else "◆",
                            desc="选一台设备点「应用」，规则会加到应用限制和设备控制里；点「清除」只删本场景生成的规则。"))

    body = _stat_strip([
        ("已启用场景", "%d 项" % summary.get("active_count", 0), "green"),
        ("家庭模板", "%d 个" % sum(1 for s in scenes if s["group"] == "家庭"), "blue"),
        ("企业模板", "%d 个" % sum(1 for s in scenes if s["group"] == "企业"), "orange"),
        ("可绑定设备", "%d 台" % len(usable), "gray"),
    ])
    body += '<div class="notice">场景就是把常用规则一次配好。家庭管孩子、企业管员工，都在设备维度生效。' \
            '手工在「应用限制」里加的规则不会被场景清除影响。</div>'
    body += ''.join(groups)
    body += '<div class="hint" id="hintScene"></div>'
    return _shell("场景模板", "scenes", body)
