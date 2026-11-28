"""
Web 管理服务器 —— 只用 Python 标准库。
提供一个可实际运行的 HTTP 服务，覆盖状态查看、配置修改、服务应用。
"""

import base64
import json
import mimetypes
import os
import secrets
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from . import views
from router_core import config as cfgmod
from router_core import (appcontrol, autorefresh, clients, ddns, devicectl, dhcpdns,
                         failover, firewall, health, network, enterprise, portforward, proxy,
                         realtime, rulesets, scenes, speedtest, system, tools, traffic, tunnel, updater)

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

PREFIX_MAP = [
    ("wan.", "network.wan."),
    ("lan.", "network.lan."),
    ("firewall.", "firewall."),
    ("dhcp.", "dhcp."),
    ("dns.", "dns."),
    ("proxy.", "proxy."),
    ("system.", "system."),
]


class App:
    def __init__(self, config_path):
        self.config_path = config_path
        self.cfg = cfgmod.ConfigManager(config_path)
        self.sessions = {}   # token -> 过期时间戳

    def map_key(self, key):
        for src, dst in PREFIX_MAP:
            if key.startswith(src):
                return dst + key[len(src):]
        return key

    def apply_form(self, form):
        """把前端扁平表单转成配置更新。"""
        patch = {}
        for key, value in form.items():
            real = self.map_key(key)
            json_fields = {
                "proxy.rules_json": "proxy.rules",
                "clients.devices_json": "clients.devices",
                "clients.access_json": "clients.access.rules",
                "clients.apps_json": "clients.apps.rules",
                "clients.forward_json": "clients.port_forward",
                "clients.qos_json": "clients.qos.rules",
                "clients.vlan_json": "clients.vlan.interfaces",
                "clients.vpn_peers_json": "clients.vpn.peers",
            }
            if key in json_fields:
                try:
                    value = json.loads(value or "[]")
                except (ValueError, TypeError):
                    value = []
                real = json_fields[key]
            elif key == "proxy.auto_refresh_hours":
                try:
                    value = int(float(value) * 3600)
                except (TypeError, ValueError):
                    value = 86400
                real = "proxy.auto_refresh_interval"
            elif key == "dns.upstream_text":
                value = [s.strip() for s in str(value).split(",") if s.strip()]
                real = "dns.upstream"
            elif key == "dns.blocked_text":
                value = [s.strip() for s in str(value).splitlines() if s.strip()]
                real = "dns.blocked_domains"
            elif (key.endswith(".tproxy_port") or key.endswith(".cache_size")
                  or key.endswith(".web_port") or key.endswith(".alter_id")
                  or key.endswith(".auto_check_interval") or key.endswith(".fail_threshold")
                  or key.endswith(".server_port") or key.endswith(".remote_port")
                  or key.endswith(".local_port")):
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    pass
            self._set_nested(patch, real, value)
        self.cfg.update(patch)
        return patch

    @staticmethod
    def _set_nested(d, path, value):
        parts = path.split(".")
        node = d
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = value


class Handler(BaseHTTPRequestHandler):
    server_version = "SoftRouter/1.3.2"
    app = None  # 由 run_server 注入

    # ------------------------------------------------------------ 基础响应
    def _send(self, code, body, content_type="text/html; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def _check_auth(self):
        """从 Session Cookie 校验登录态。"""
        cookie = self.headers.get("Cookie", "")
        token = None
        for part in cookie.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "sr_session":
                token = v
                break
        if not token:
            return False
        expire = self.app.sessions.get(token)
        if expire is None:
            return False
        if expire < time.time():
            self.app.sessions.pop(token, None)
            return False
        return True

    def _require_auth(self):
        if self._check_auth():
            return True
        self.send_response(302)
        self.send_header("Location", "/login")
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def _session_token(self):
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "sr_session":
                return v
        return None

    def _login(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8") if length else ""
        form = parse_qs(raw)
        user = form.get("user", [""])[0]
        password = form.get("password", [""])[0]
        cfg = self.app.cfg
        if (user == cfg.get("system.web_user", "admin")
                and password == cfg.get("system.web_password", "admin")):
            token = secrets.token_hex(24)
            self.app.sessions[token] = time.time() + 86400  # 24 小时
            self.send_response(302)
            self.send_header("Set-Cookie", "sr_session=%s; Path=/; HttpOnly; SameSite=Lax" % token)
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        # 失败：回到登录页并带上错误
        self.send_response(302)
        self.send_header("Location", "/login?error=1")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _logout(self):
        token = self._session_token()
        if token:
            self.app.sessions.pop(token, None)
        self.send_response(302)
        self.send_header("Set-Cookie", "sr_session=; Path=/; Max-Age=0")
        self.send_header("Location", "/login")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _body_json(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            # 有些客户端会用 GBK 发中文，兜底解码，避免整个请求失败
            text = raw.decode("gbk", errors="replace")
        return json.loads(text or "{}")

    # ------------------------------------------------------------ GET
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/login":
            error = "?error=1" in self.path
            self._send(200, views.login_page(error))
            return
        if path == "/logout":
            self._logout()
            return
        if path.startswith("/static/"):
            self._static(path)
            return
        if not self._require_auth():
            return
        try:
            if path == "/":
                self._send(200, views.dashboard(
                    system.get_system_info(), self.app.cfg.all(), system.get_interfaces()))
            elif path == "/network":
                self._send(200, views.network_page(self.app.cfg.all(), system.detect_nics()))
            elif path == "/dhcp":
                self._send(200, views.dhcp_page(self.app.cfg.all(), dhcpdns.get_leases()))
            elif path == "/proxy":
                self._send(200, views.proxy_page(
                    self.app.cfg.all(), proxy.get_status(), failover.status(self.app.cfg),
                    autorefresh.status(self.app.cfg)))
            elif path == "/tunnel":
                self._send(200, views.tunnel_page(
                    self.app.cfg.all(), tunnel.status(self.app.cfg)))
            elif path == "/system":
                self._send(200, views.system_page(
                    self.app.cfg.all(), firewall.build_rules(self.app.cfg),
                    updater.status(), health.get_status(self.app.cfg)))
            elif path == "/clients":
                self._send(200, views.clients_page(
                    self.app.cfg.all(), clients.get_devices(self.app.cfg)))
            elif path == "/apps":
                from router_core.appcontrol import APP_LIBRARY
                self._send(200, views.apps_page(
                    self.app.cfg.all(), APP_LIBRARY, clients.get_devices(self.app.cfg)))
            elif path == "/forward":
                self._send(200, views.forward_page(
                    self.app.cfg.all(), portforward.get_public_ip()))
            elif path == "/ddns":
                self._send(200, views.ddns_page(
                    self.app.cfg.all(), ddns.status(self.app.cfg)))
            elif path == "/tools":
                self._send(200, views.tools_page(self.app.cfg.all(), tools.get_online_time()))
            elif path == "/api/config/export":
                self._send(200, tools.export_config(self.app.cfg), "application/json; charset=utf-8")
            elif path == "/api/tools/ping":
                from urllib.parse import parse_qs as _pq
                q = _pq(urlparse(self.path).query)
                self._json(tools.ping(q.get("host", ["8.8.8.8"])[0]))
            elif path == "/api/tools/port":
                from urllib.parse import parse_qs as _pq
                q = _pq(urlparse(self.path).query)
                self._json(tools.check_port(q.get("host", ["127.0.0.1"])[0],
                                            int(q.get("port", ["80"])[0])))
            elif path == "/api/tools/dns":
                from urllib.parse import parse_qs as _pq
                q = _pq(urlparse(self.path).query)
                self._json(tools.dns_lookup(q.get("domain", ["example.com"])[0]))
            elif path == "/enterprise":
                self._send(200, views.enterprise_page(
                    self.app.cfg.all(), enterprise.get_alerts(self.app.cfg)))
            elif path == "/scenes":
                self._send(200, views.scenes_page(
                    self.app.cfg.all(), scenes.summary(self.app.cfg),
                    clients.get_devices(self.app.cfg)))
            elif path == "/api/scenes":
                self._json(scenes.summary(self.app.cfg))
            elif path == "/api/updater/status":
                self._json(updater.status())
            elif path == "/api/system/health":
                self._json(health.get_status(self.app.cfg))
            elif path == "/api/tunnel/status":
                self._json(tunnel.status(self.app.cfg))
            elif path in ("/traffic", "/traffic/devices", "/traffic/visits"):
                cfg = self.app.cfg
                devices = traffic.get_traffic(cfg)
                if path == "/traffic/devices":
                    self._send(200, views.traffic_devices_page(cfg.all(), devices))
                elif path == "/traffic/visits":
                    self._send(200, views.traffic_visits_page(
                        traffic.get_visits(cfg), traffic.get_total()))
                else:
                    self._send(200, views.traffic_page(
                        cfg.all(), devices, traffic.get_visits(cfg), traffic.get_total()))
            elif path == "/api/status":
                self._json({
                    "system": system.get_system_info(),
                    "interfaces": system.get_interfaces(),
                    "proxy": proxy.get_status(),
                    "issues": self.app.cfg.validate(),
                    "demo": system.DEMO_MODE,
                })
            elif path == "/api/config":
                self._json({"config": self.app.cfg.all(), "demo": system.DEMO_MODE})
            elif path == "/api/preview/singbox":
                self._json({"content": proxy.build_singbox_config(self.app.cfg)})
            elif path == "/api/alerts":
                self._json({"ok": True, "alerts": enterprise.get_alerts(self.app.cfg)})
            elif path == "/api/traffic/live":
                self._json(realtime.get_sampler().sample())
            elif path == "/api/devices/discover":
                self._json({"ok": True, "devices": clients.get_devices(self.app.cfg)})
            elif path == "/api/nics":
                self._json({"ok": True, "nics": system.detect_nics()})
            elif path == "/api/rulesets":
                self._json({"ok": True, "categories": rulesets.builtin_summary(),
                            "local_networks": rulesets.detect_local_networks()})
            elif path == "/api/rulesets/classify":
                from urllib.parse import parse_qs as _pq
                q = _pq(urlparse(self.path).query)
                value = q.get("value", [""])[0]
                self._json({"ok": True, "value": value, "result": rulesets.classify(value)})
            elif path == "/api/proxy/test":
                mode = "full" if "full=1" in self.path else "basic"
                results = speedtest.test_all(self.app.cfg, mode=mode)
                self._json({"ok": True, "results": results, "mode": mode})
            elif path == "/api/proxy/failover/status":
                self._json(failover.status(self.app.cfg))
            elif path == "/api/proxy/autorefresh/status":
                self._json(autorefresh.status(self.app.cfg))
            else:
                self._send(404, "404 Not Found", "text/plain; charset=utf-8")
        except Exception:
            self._send(500, traceback.format_exc(), "text/plain; charset=utf-8")

    def _static(self, path):
        name = path[len("/static/"):]
        if "/" in name or "\\" in name:
            self._send(403, "forbidden", "text/plain")
            return
        full = os.path.join(STATIC_DIR, name)
        if not os.path.exists(full):
            self._send(404, "not found", "text/plain")
            return
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)

    # ------------------------------------------------------------ POST
    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/login":
            self._login()
            return
        if not self._require_auth():
            return
        try:
            data = self._body_json()

            if path == "/api/apply/network":
                self.app.apply_form(data)
                r = network.apply(self.app.cfg)
                firewall.apply(self.app.cfg)
                self._json({"ok": r.ok, "message": r.stdout or r.stderr})

            elif path == "/api/apply/dhcp":
                self.app.apply_form(data)
                r = dhcpdns.apply(self.app.cfg)
                self._json({"ok": r.ok, "message": r.stdout or r.stderr})

            elif path == "/api/proxy/refresh":
                self.app.apply_form(data)
                nodes = proxy.refresh_nodes(self.app.cfg)
                self._json({"ok": True, "count": len(nodes),
                            "message": "拉取到 %d 个节点" % len(nodes)})

            elif path == "/api/apply/proxy":
                self.app.apply_form(data)
                selected = data.get("selectedNode")
                if selected:
                    self.app.cfg.set("proxy.selected_node", selected)
                r = proxy.apply(self.app.cfg)
                firewall.apply(self.app.cfg)
                fo = failover.sync(self.app.cfg, self.app.config_path)
                ar = autorefresh.sync(self.app.cfg, self.app.config_path)
                self._json({"ok": r.ok, "message": (r.stdout or r.stderr)
                            + "；自动选路：" + fo.get("message", "")
                            + "；订阅刷新：" + ar.get("message", "")})

            elif path == "/api/proxy/autorefresh/refresh":
                self._json(autorefresh.refresh_once(self.app.cfg))

            elif path == "/api/proxy/failover/check":
                self._json(failover.check_once(self.app.cfg, force=True))

            elif path == "/api/proxy/failover/start":
                self._json(failover.start(self.app.config_path))

            elif path == "/api/proxy/failover/stop":
                self._json(failover.stop())

            elif path == "/api/apply/clients":
                self.app.apply_form(data)
                r = clients.apply(self.app.cfg)
                self._json({"ok": r.ok, "message": r.stdout or r.stderr})

            elif path == "/api/apply/apps":
                self.app.apply_form(data)
                r = appcontrol.apply(self.app.cfg)
                self._json({"ok": r.ok, "message": r.stdout or r.stderr})

            elif path == "/api/apply/forward":
                self.app.apply_form(data)
                r = portforward.apply(self.app.cfg)
                self._json({"ok": r.ok, "message": r.stdout or r.stderr})

            elif path == "/api/tools/master":
                self._json(tools.set_all_network(self.app.cfg, bool(data.get("enabled", True))))

            elif path == "/api/tools/restart":
                self._json(tools.restart_services())

            elif path == "/api/tools/flushdns":
                self._json(tools.flush_dns())

            elif path == "/api/config/import":
                text = data.get("content", "")
                result = tools.import_config(self.app.cfg, text)
                self._json(result)

            elif path == "/api/apply/enterprise":
                self.app.apply_form(data)
                r = enterprise.apply(self.app.cfg)
                self._json({"ok": r.ok, "message": r.stdout or r.stderr})

            elif path == "/api/apply/tunnel":
                self.app.apply_form(data)
                r = tunnel.apply(self.app.cfg)
                self._json({"ok": r.ok, "message": r.stdout or r.stderr})

            elif path == "/api/traffic/block":
                self._json(devicectl.set_block(
                    self.app.cfg, data.get("ip"), bool(data.get("blocked", False))))

            elif path == "/api/traffic/qos":
                self._json(devicectl.set_qos(
                    self.app.cfg, data.get("ip"),
                    data.get("download", 0), data.get("upload", 0)))

            elif path == "/api/devices/rename":
                self._json(clients.rename_device(
                    self.app.cfg, data.get("ip"), data.get("name")))

            elif path == "/api/devices/bind":
                self._json(clients.bind_device(
                    self.app.cfg, data.get("ip"), data.get("mac", ""),
                    data.get("name", "")))

            elif path == "/api/devices/unbind":
                self._json(clients.unbind_device(self.app.cfg, data.get("ip")))

            elif path == "/api/devices/only_bound":
                enabled = bool(data.get("enabled", False))
                self.app.cfg.set("clients.access.only_bound", enabled)
                if enabled:
                    self.app.cfg.set("clients.access.enabled", True)
                r = clients.apply(self.app.cfg)
                self._json({"ok": r.ok, "enabled": enabled,
                            "message": ("已开启：只有绑定设备能上网") if enabled
                            else ("已关闭：所有设备都能上网")})

            elif path == "/api/scenes/apply":
                r = scenes.apply_scene(self.app.cfg, data.get("key"), data.get("target"))
                if r.get("ok"):
                    appcontrol.apply(self.app.cfg)
                    clients.apply(self.app.cfg)
                self._json(r)

            elif path == "/api/scenes/clear":
                r = scenes.clear_scene(self.app.cfg, data.get("key"))
                if r.get("ok"):
                    appcontrol.apply(self.app.cfg)
                    clients.apply(self.app.cfg)
                self._json(r)

            elif path == "/api/updater/install":
                self._json(updater.install_from_path(data.get("path", "")))

            elif path == "/api/updater/rollback":
                self._json(updater.rollback(data.get("tag", "")))

            elif path == "/api/updater/package":
                self._json(updater.create_package(data.get("path", "")))

            elif path == "/api/vpn/keygen":
                self._json(enterprise.generate_keypair())

            elif path == "/api/ddns/update":
                self.app.apply_form(data)
                self._json(ddns.update_now(self.app.cfg))

            elif path == "/api/config":
                self.app.apply_form(data)
                self._json({"ok": True, "message": "已保存"})

            elif path == "/api/system/reset":
                self.app.cfg.reset()
                self._json({"ok": True, "message": "已恢复默认配置"})

            else:
                self._send(404, "404 Not Found", "text/plain; charset=utf-8")
        except Exception as exc:
            self._json({"ok": False, "message": str(exc)}, code=500)

    def log_message(self, fmt, *args):
        print("[web] %s - %s" % (self.address_string(), fmt % args), flush=True)


def run_server(config_path, host="0.0.0.0", port=None):
    app = App(config_path)
    Handler.app = app
    port = port or int(app.cfg.get("system.web_port", 8080))
    httpd = ThreadingHTTPServer((host, port), Handler)
    if app.cfg.get("proxy.auto_select", False) and app.cfg.get("proxy.enabled", False):
        failover.start(config_path)
        print("自动选路已启动（每 %s 秒检测一次）" % app.cfg.get("proxy.auto_check_interval", 300), flush=True)
    if app.cfg.get("proxy.auto_refresh", False):
        autorefresh.start(config_path)
        print("订阅自动刷新已启动（每 %s 秒一次）" % app.cfg.get("proxy.auto_refresh_interval", 86400), flush=True)
    print("软路由管理界面已启动: http://%s:%d" % ("localhost" if host == "0.0.0.0" else host, port), flush=True)
    if system.DEMO_MODE:
        print("演示模式：网络命令不会真执行，界面和配置可正常体验。", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。", flush=True)
        httpd.server_close()
