#!/bin/sh
# 开机初始化：先恢复上次配置，再起 Web 界面
set -e

mkdir -p /etc/softrouter
if [ ! -f /etc/softrouter/router.json ]; then
    cp /opt/softrouter/data/default-router.json /etc/softrouter/router.json
fi

/usr/bin/python3 /opt/softrouter/main.py init || true
/usr/bin/python3 /opt/softrouter/build/gen_default_config.py >/dev/null 2>&1 || true

exit 0
