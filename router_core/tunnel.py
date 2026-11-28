"""
内网穿透 —— 免公网 IP 远程访问路由器管理页。

两种模式：
  cloudflare : Cloudflare Tunnel，免费，不需要公网 IP，填 token 即可
  frp        : FRP 客户端，填自己的服务器地址与令牌

生成 systemd 服务，由systemctl托管；演示模式只生成配置文件预览。
"""

import os

from . import system

SERVICE = "sr-tunnel"
UNIT_PATH = "/etc/systemd/system/sr-tunnel.service"
ENV_PATH = "/etc/softrouter/tunnel/cloudflare.env"


def _env_quote(value):
    """systemd EnvironmentFile 里的值：转义反斜杠、双引号、美元符号。"""
    return str(value or "").replace("\\", "\\\\").replace('"', '\\"').replace("$", "$$")


def _toml_quote(value):
    """TOML 基本字符串转义。"""
    return str(value or "").replace("\\", "\\\\").replace('"', '\\"')


def _config_dir():
    if system.DEMO_MODE:
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "etc", "tunnel")
    return "/etc/softrouter/tunnel"


def _path(name):
    return os.path.join(_config_dir(), name)


def build_cloudflare_unit(config):
    """Token 放在 600 权限的 EnvironmentFile，不出现在进程命令行里。"""
    return "\n".join([
        "[Unit]",
        "Description=SoftRouter Cloudflare Tunnel",
        "After=network-online.target",
        "Wants=network-online.target",
        "",
        "[Service]",
        "Type=simple",
        "EnvironmentFile=%s" % ENV_PATH,
        "ExecStart=/usr/local/bin/cloudflared tunnel --no-autoupdate run",
        "Restart=always",
        "RestartSec=5",
        "",
        "[Install]",
        "WantedBy=multi-user.target",
        "",
    ])


def build_cloudflare_env(config):
    t = config.get("clients.tunnel", {}) or {}
    token = str(t.get("token", "") or "").strip()
    return "TUNNEL_TOKEN=\"%s\"\n" % _env_quote(token)


def build_frp_config(config):
    t = config.get("clients.tunnel", {}) or {}
    lines = [
        'serverAddr = "%s"' % _toml_quote(str(t.get("server", "") or "").strip()),
        "serverPort = %d" % int(t.get("server_port", 7000) or 7000),
    ]
    user = str(t.get("user", "") or "").strip()
    if user:
        lines.append('user = "%s"' % _toml_quote(user))
    token = str(t.get("frp_token", "") or "").strip()
    if token:
        lines.append('auth.token = "%s"' % _toml_quote(token))
    lines += [
        "",
        "[[proxies]]",
        'name = "%s"' % _toml_quote(str(t.get("remote_name", "") or "softrouter-web").strip()),
        'type = "tcp"',
        'localIP = "127.0.0.1"',
        "localPort = %d" % int(t.get("local_port", 8080) or 8080),
        "remotePort = %d" % int(t.get("remote_port", 6000) or 6000),
        "",
    ]
    return "\n".join(lines)


def build_frp_unit(config):
    return "\n".join([
        "[Unit]",
        "Description=SoftRouter FRP Client",
        "After=network-online.target",
        "Wants=network-online.target",
        "",
        "[Service]",
        "Type=simple",
        "ExecStart=/usr/local/bin/frpc -c /etc/softrouter/tunnel/frpc.toml",
        "Restart=always",
        "RestartSec=5",
        "",
        "[Install]",
        "WantedBy=multi-user.target",
        "",
    ])


def status(config=None):
    if config is None:
        from . import config as cfgmod
        config = cfgmod.ConfigManager(system.default_config_path())
    t = config.get("clients.tunnel", {}) or {}
    token = str(t.get("token", "") or "")
    frp_token = str(t.get("frp_token", "") or "")
    provider = t.get("provider", "cloudflare")
    enabled = bool(t.get("enabled", False))

    running = False
    if enabled and not system.DEMO_MODE:
        r = system.run(["systemctl", "is-active", SERVICE], timeout=5)
        running = r.ok and "active" in (r.stdout or "").lower()

    def mask(v):
        if not v:
            return "未填"
        return v[:4] + "…" + v[-4:] if len(v) > 10 else "已填"

    return {
        "ok": True,
        "enabled": enabled,
        "provider": provider,
        "running": running,
        "token_set": mask(token),
        "frp_token_set": mask(frp_token),
        "server": t.get("server", ""),
        "local_port": int(t.get("local_port", 8080) or 8080),
        "remote_port": int(t.get("remote_port", 6000) or 6000),
        "cloudflared": bool(system.which("cloudflared")),
        "frpc": bool(system.which("frpc")),
        "client_ready": bool(system.which("cloudflared" if provider == "cloudflare" else "frpc")),
        "demo": system.DEMO_MODE,
    }


def apply(config):
    t = config.get("clients.tunnel", {}) or {}
    provider = t.get("provider", "cloudflare")
    enabled = bool(t.get("enabled", False))
    os.makedirs(_config_dir(), exist_ok=True)

    if provider == "cloudflare":
        if not str(t.get("token", "") or "").strip():
            return system.CommandResult(False, "", "Cloudflare Token 还没填", 1)
        unit = build_cloudflare_unit(config)
        system.write_file(_path("cloudflared-unit.conf"), unit, mode=0o600)
        system.write_file(_path("cloudflare.env"), build_cloudflare_env(config), mode=0o600)
        system.write_file(_path("README.txt"),
                          "真机会把上面的 unit 安装到 %s，Token 单独放在 %s（600 权限）\n"
                          % (UNIT_PATH, ENV_PATH), mode=0o644)
    else:
        if not str(t.get("server", "") or "").strip():
            return system.CommandResult(False, "", "FRP 服务器地址还没填", 1)
        frpc = build_frp_config(config)
        system.write_file(_path("frpc.toml"), frpc, mode=0o600)
        system.write_file(_path("sr-tunnel-unit.conf"), build_frp_unit(config), mode=0o644)

    if system.DEMO_MODE:
        return system.CommandResult(True, "[演示模式] 内网穿透配置已生成到 %s" % _config_dir(),
                                    "", 0, True)

    if provider == "cloudflare":
        if not system.which("cloudflared"):
            return system.CommandResult(False, "", "cloudflared 客户端未安装，请先在「系统 → 升级」安装客户端包", 127)
        system.write_file(ENV_PATH, build_cloudflare_env(config), mode=0o600)
    else:
        if not system.which("frpc"):
            return system.CommandResult(False, "", "frpc 客户端未安装，请先在「系统 → 升级」安装客户端包", 127)

    system.write_file(UNIT_PATH,
                      build_cloudflare_unit(config) if provider == "cloudflare"
                      else build_frp_unit(config), mode=0o644)
    results = [system.run(["systemctl", "daemon-reload"])]
    if enabled:
        results.append(system.run(["systemctl", "enable", "--now", SERVICE]))
    else:
        results.append(system.run(["systemctl", "disable", "--now", SERVICE]))
    ok = all(r.ok for r in results)
    return system.CommandResult(ok, "\n".join(r.stdout for r in results),
                                "\n".join(r.stderr for r in results))
