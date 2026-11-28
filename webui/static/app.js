/* 软路由管理界面前端逻辑 —— 原生 JS，无框架 */

function $(id) { return document.getElementById(id); }

function clockTick() {
  const el = $('clock');
  if (el) el.textContent = new Date().toLocaleString('zh-CN', {hour12:false});
}
setInterval(clockTick, 1000);
clockTick();

/* ---------- 实时流量曲线（原生 Canvas，无第三方库） ---------- */
let chartData = [];
function drawChart() {
  const canvas = $('trafficChart');
  if (!canvas) return;
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const ctx = canvas.getContext('2d');
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, w, h);

  // 网格
  ctx.strokeStyle = '#eef2f7'; ctx.lineWidth = 1;
  for (let i = 1; i < 4; i++) {
    const y = h * i / 4;
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
  }
  if (chartData.length < 2) return;

  const max = Math.max(...chartData.flatMap(d => [d.rx, d.tx]), 1024) * 1.15;
  function plot(key, color, fill) {
    ctx.beginPath();
    chartData.forEach((d, i) => {
      const x = i * w / (chartData.length - 1);
      const y = h - (d[key] / max) * h;
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    });
    ctx.strokeStyle = color; ctx.lineWidth = 2; ctx.lineJoin = 'round'; ctx.stroke();
    if (fill) {
      ctx.lineTo(w, h); ctx.lineTo(0, h); ctx.closePath();
      const grad = ctx.createLinearGradient(0, 0, 0, h);
      grad.addColorStop(0, fill); grad.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.fillStyle = grad; ctx.fill();
    }
  }
  plot('rx', '#4f46e5', 'rgba(79,70,229,.18)');
  plot('tx', '#10b981', null);
}

async function pollTraffic() {
  // 拆页后：总览页只有曲线，设备页只有每设备速率，任意一页存在就轮询
  const chart = $('trafficChart');
  const rtCells = document.querySelectorAll('#deviceTrafficTable .rt-cell[data-ip]');
  if (!chart && !rtCells.length) return;
  try {
    const d = await (await fetch('/api/traffic/live')).json();
    if (chart) {
      chartData = d.series || [];
      const rx = $('liveRx'), tx = $('liveTx');
      if (rx) rx.textContent = d.rx_human;
      if (tx) tx.textContent = d.tx_human;
      drawChart();
    }
    if (d.per_ip) {
      rtCells.forEach(el => {
        const m = d.per_ip[el.dataset.ip] || {rx: 0, tx: 0};
        el.textContent = humanBytes(m.rx) + '/s';
      });
    }
  } catch (e) {}
}
setInterval(pollTraffic, 1000);

function humanBytes(n) {
  n = Number(n) || 0;
  const u = ['B','KB','MB','GB','TB'];
  let i = 0;
  while (Math.abs(n) >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return n.toFixed(1) + ' ' + u[i];
}

function collect(form) {
  const out = {};
  new FormData(form).forEach((v, k) => { out[k] = v; });
  form.querySelectorAll('input[type=checkbox]').forEach(el => { out[el.name] = el.checked; });
  return out;
}

async function post(url, data) {
  const r = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data || {})
  });
  return await r.json();
}

function say(id, msg, ok) {
  const el = $(id);
  if (!el) return;
  el.textContent = msg;
  el.style.color = ok === false ? '#dc2626' : '#059669';
}

function applyFormDataToSelects() {
  const sel = document.querySelector('[name="wan.mode"]');
  if (!sel) return;
  const pppoe = $('pppoeBox'), stat = $('staticBox');
  const show = () => {
    if (pppoe) pppoe.hidden = sel.value !== 'pppoe';
    if (stat) stat.hidden = sel.value !== 'static';
  };
  sel.addEventListener('change', show);
  show();
}

async function boot() {
  applyFormDataToSelects();

  const badge = $('modeBadge');
  if (badge) {
    try {
      const s = await (await fetch('/api/status')).json();
      badge.textContent = s.demo ? '演示模式' : '真机运行';
    } catch (e) { badge.textContent = '已连接'; }
  }

  // 网口卡片：一键设为 WAN / LAN
  document.querySelectorAll('.nic-wan,.nic-lan').forEach(btn => {
    btn.onclick = () => {
      const field = btn.dataset.field;
      const sel = document.querySelector('[name="' + field + '"]');
      if (sel) {
        sel.value = btn.dataset.nic;
        sel.dispatchEvent(new Event('change'));
        sel.scrollIntoView({behavior:'smooth', block:'center'});
        sel.focus();
      }
    };
  });
  const btnRescan = $('btnRescanNics');
  if (btnRescan) btnRescan.onclick = async () => {
    btnRescan.textContent = '扫描中...';
    const r = await (await fetch('/api/nics')).json();
    if (r.ok) { location.reload(); }
  };

  // ---------- 流量页：设备快捷禁网 / 限速 ----------
  document.querySelectorAll('#deviceTrafficTable .dev-allow').forEach(el => {
    el.onchange = async () => {
      const tr = el.closest('tr');
      const ip = tr ? tr.dataset.ip : '';
      const r = await post('/api/traffic/block', {ip: ip, blocked: !el.checked});
      const hint = document.querySelector('.qos-hint[data-ip="' + ip + '"]');
      if (hint) {
        hint.textContent = r.message || '';
        hint.style.color = r.ok ? '#059669' : '#dc2626';
      }
      if (!r.ok) el.checked = !el.checked;
    };
  });
  document.querySelectorAll('#deviceTrafficTable .btn-qos').forEach(btn => {
    btn.onclick = async () => {
      const tr = btn.closest('tr');
      const ip = tr.dataset.ip;
      const down = (tr.querySelector('.qos-down') || {}).value || '';
      const up = (tr.querySelector('.qos-up') || {}).value || '';
      const hint = tr.querySelector('.qos-hint');
      if (hint) hint.textContent = '应用中...';
      const r = await post('/api/traffic/qos', {ip: ip, download: down, upload: up});
      if (hint) {
        hint.textContent = r.message || '';
        hint.style.color = r.ok ? '#059669' : '#dc2626';
      }
    };
  });

  // ---------- 流量页：设备发现、改名、绑定、白名单 ----------
  const onlyBound = $('onlyBound');
  if (onlyBound) onlyBound.onchange = async () => {
    const r = await post('/api/devices/only_bound', {enabled: onlyBound.checked});
    say('hintBind', r.message, r.ok);
  };
  const btnRescanDevices = $('btnRescanDevices');
  if (btnRescanDevices) btnRescanDevices.onclick = async () => {
    say('hintBind', '正在扫描 ARP / 连接跟踪...');
    const r = await (await fetch('/api/devices/discover')).json();
    if (r.ok) {
      say('hintBind', '发现 ' + r.devices.length + ' 台设备', true);
      location.reload();
    }
  };
  document.querySelectorAll('#deviceBindTable .btn-dev-save').forEach(btn => {
    btn.onclick = async () => {
      const tr = btn.closest('tr');
      const ip = tr.dataset.ip;
      const mac = tr.dataset.mac || '';
      const name = (tr.querySelector('.dev-name-input') || {}).value || '';
      const bound = !!(tr.querySelector('.dev-bind') || {}).checked;
      const hint = tr.querySelector('.dev-hint');
      if (hint) hint.textContent = '保存中...';
      const r1 = await post('/api/devices/rename', {ip: ip, name: name});
      const r2 = bound
        ? await post('/api/devices/bind', {ip: ip, mac: mac, name: name})
        : await post('/api/devices/unbind', {ip: ip});
      const ok = r1.ok && r2.ok;
      if (hint) {
        hint.textContent = ok ? '已保存' : ('失败：' + (r2.message || r1.message));
        hint.style.color = ok ? '#059669' : '#dc2626';
      }
    };
  });

  // ---------- 内网穿透 ----------
  const tunnelMode = document.querySelector('[name="clients.tunnel.provider"]');
  function toggleTunnelMode() {
    const cf = $('cfBox'), frp = $('frpBox');
    if (!cf || !frp) return;
    cf.hidden = !tunnelMode || tunnelMode.value !== 'cloudflare';
    frp.hidden = !tunnelMode || tunnelMode.value !== 'frp';
  }
  if (tunnelMode) { tunnelMode.addEventListener('change', toggleTunnelMode); toggleTunnelMode(); }
  const btnTunnel = $('btnTunnel');
  if (btnTunnel) btnTunnel.onclick = async () => {
    say('hintTunnel', '正在应用...');
    const r = await post('/api/apply/tunnel', collect($('formTunnel')));
    say('hintTunnel', r.ok ? ('已应用：' + r.message) : ('失败：' + r.message), r.ok);
  };

  const btnNetwork = $('btnNetwork');
  if (btnNetwork) btnNetwork.onclick = async () => {
    say('hintNetwork', '正在应用...');
    const r = await post('/api/apply/network', collect($('formNetwork')));
    say('hintNetwork', r.ok ? ('已应用：' + r.message) : ('失败：' + r.message), r.ok);
  };

  const btnDhcp = $('btnDhcp');
  if (btnDhcp) btnDhcp.onclick = async () => {
    say('hintDhcp', '正在应用...');
    const r = await post('/api/apply/dhcp', collect($('formDhcp')));
    say('hintDhcp', r.ok ? ('已应用：' + r.message) : ('失败：' + r.message), r.ok);
  };

  const btnRefresh = $('btnRefresh');
  if (btnRefresh) btnRefresh.onclick = async () => {
    say('hintRefresh', '正在拉取订阅...');
    const d = collect($('formProxy'));
    d['proxy.rules_json'] = JSON.stringify(collectRules());
    const r = await post('/api/proxy/refresh', d);
    if (r.ok) {
      say('hintRefresh', r.message, true);
      setTimeout(() => location.reload(), 800);
    } else {
      say('hintRefresh', '失败：' + r.message, false);
    }
  };

  async function runSpeed(full) {
    const hint = $('hintTest');
    if (!hint) return;
    document.querySelectorAll('.latency,.speed,.status').forEach(el => {
      el.innerHTML = '<span class="spin"></span>';
      el.className = el.className.split(' ')[0];
    });
    hint.textContent = full ? '正在走代理真实测速，逐个切换节点，请稍候...' : '正在测 TCP 延迟...';
    try {
      const r = await (await fetch('/api/proxy/test' + (full ? '?full=1' : ''))).json();
      if (!r.ok) throw new Error(r.message || '测速失败');
      r.results.forEach((m, i) => {
        const lat = $('nodeTable') && document.querySelector('.latency[data-index="' + i + '"]');
        const spd = document.querySelector('.speed[data-index="' + i + '"]');
        const st = document.querySelector('.status[data-index="' + i + '"]');
        if (lat) {
          lat.textContent = m.latency == null ? '超时' : m.latency + ' ms';
          lat.className = 'latency ' + m.status;
        }
        if (spd) spd.textContent = m.speed == null ? '-' : m.speed + ' MB/s';
        if (st) {
          const label = {good:'可用 · 快', ok:'可用 · 一般', slow:'可用 · 慢', fail:'不可用'}[m.status] || m.status;
          st.textContent = label + (m.message ? ' (' + m.message + ')' : '');
          st.className = 'status ' + m.status;
        }
      });
      hint.textContent = '测速完成 · ' + r.results.length + ' 个节点';
    } catch (e) {
      hint.textContent = '测速失败：' + e.message;
      hint.style.color = '#dc2626';
    }
  }

  // 自动识别规则库
  const btnClassify = $('btnClassify');
  if (btnClassify) {
    async function loadCategories() {
      const box = $('categoryList');
      if (!box) return;
      const r = await (await fetch('/api/rulesets')).json();
      if (!r.ok) return;
      box.innerHTML = r.categories.map(c =>
        '<span class="cat-chip ' + c.action + '"><span class="cat-dot"></span>'
        + c.name + ' <span class="muted">' + ({direct:'直连',proxy:'代理',block:'屏蔽'}[c.action])
        + ' · ' + (c.domain_count + c.keyword_count + c.ip_count) + '条</span></span>'
      ).join('');
    }
    loadCategories();
    btnClassify.onclick = async () => {
      const v = ($('classifyInput') || {}).value || '';
      if (!v.trim()) return;
      const r = await (await fetch('/api/rulesets/classify?value=' + encodeURIComponent(v.trim()))).json();
      const box = $('classifyResult');
      const res = r.result;
      const label = {direct:'直连', proxy:'走代理', block:'屏蔽'}[res.action] || res.action;
      box.innerHTML = '<div class="hit"><strong>' + label + '</strong> · ' + res.category_name
        + '<div class="detail">命中：' + res.matched + '　|　' + res.reason + '</div></div>';
    };
    $('classifyInput').addEventListener('keydown', e => { if (e.key === 'Enter') btnClassify.click(); });
  }

  // 自定义规则编辑
  const modeSel = document.querySelector('[name="proxy.mode"]');
  const ruleEditor = document.querySelector('.rule-editor');
  function toggleRuleEditor() {
    if (ruleEditor) ruleEditor.classList.toggle('show', modeSel && modeSel.value === 'custom');
  }
  if (modeSel) { modeSel.addEventListener('change', toggleRuleEditor); toggleRuleEditor(); }

  function makeRuleRow() {
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td><select class="rule-type">'
      + '<option value="domain_suffix">域名后缀</option>'
      + '<option value="domain">完整域名</option>'
      + '<option value="domain_keyword">域名关键词</option>'
      + '<option value="ip_cidr">IP 段</option>'
      + '<option value="port">端口</option>'
      + '</select></td>'
      + '<td><input class="rule-value" type="text" placeholder="多个用空格分隔"></td>'
      + '<td><select class="rule-action">'
      + '<option value="proxy">走代理</option>'
      + '<option value="direct">直连</option>'
      + '<option value="block">屏蔽</option>'
      + '</select></td>'
      + '<td><label class="switch-sm"><input class="rule-enabled" type="checkbox" checked><span class="sl"></span></label></td>'
      + '<td><button type="button" class="btn-del rule-del" title="删除">×</button></td>';
    return tr;
  }
  const btnAddRule = $('btnAddRule');
  if (btnAddRule) btnAddRule.onclick = () => {
    const tbody = document.querySelector('#ruleTable tbody');
    if (tbody.querySelector('.muted')) tbody.innerHTML = '';
    const tr = makeRuleRow();
    tbody.appendChild(tr);
    tr.querySelector('.rule-del').onclick = () => tr.remove();
  };
  document.querySelectorAll('.rule-del').forEach(btn => {
    btn.onclick = () => btn.closest('tr').remove();
  });
  function collectRules() {
    const out = [];
    document.querySelectorAll('#ruleTable tbody tr[data-rule], #ruleTable tbody tr:not(:has(.muted))').forEach(tr => {
      const value = (tr.querySelector('.rule-value') || {}).value;
      if (!value || !value.trim()) return;
      out.push({
        type: (tr.querySelector('.rule-type') || {}).value || 'domain_suffix',
        value: value.trim(),
        action: (tr.querySelector('.rule-action') || {}).value || 'proxy',
        enabled: !!(tr.querySelector('.rule-enabled') || {}).checked
      });
    });
    return out;
  }

  const btnTest = $('btnTestSpeed');
  if (btnTest) btnTest.onclick = () => runSpeed(false);
  const btnTestFull = $('btnTestFull');
  if (btnTestFull) btnTestFull.onclick = () => runSpeed(true);

  // ---------- 自动选路 / 故障切换 ----------
  function renderFailover(fo) {
    const box = $('failoverState');
    if (!box || !fo) return;
    const kv = (k, v) => '<div class="kv"><span>' + k + '</span><strong>' + v + '</strong></div>';
    box.innerHTML = kv('后台线程', fo.running ? '运行中' : '已停止')
      + kv('自动选路', fo.enabled ? '已开启' : '未开启')
      + kv('当前节点', fo.current || '未选择')
      + kv('上次检测', fo.last_check || '从未')
      + kv('代理实测延迟', fo.probe_latency == null ? '-' : fo.probe_latency + ' ms')
      + kv('连续失败次数', fo.failures)
      + kv('累计切换', fo.switches)
      + kv('最近切换', fo.last_switch || '从未')
      + kv('状态消息', fo.message || '-');
    // 同步节点表里的延迟，和后台检测结果保持一致
    if (fo.results) {
      document.querySelectorAll('#nodeTable tbody tr[data-index]').forEach(tr => {
        const tds = tr.querySelectorAll('td');
        const name = (tds[1] || {}).textContent || '';
        const m = fo.results[name];
        if (!m) return;
        const lat = tr.querySelector('.latency');
        const st = tr.querySelector('.status');
        if (lat) {
          lat.textContent = m.latency == null ? '超时' : m.latency + ' ms';
          lat.className = 'latency ' + (m.status || '');
        }
        if (st) {
          st.textContent = {good:'可用 · 快', ok:'可用 · 一般', slow:'可用 · 慢',
                            fail:'不可用'}[m.status] || m.status || '';
          st.className = 'status ' + (m.status || '');
        }
      });
    }
  }
  async function refreshFailover(silent) {
    try {
      const r = await (await fetch('/api/proxy/failover/status')).json();
      if (r.ok) renderFailover(r);
      return r;
    } catch (e) {
      if (!silent) say('hintFailover', '读取状态失败：' + e.message, false);
      return null;
    }
  }
  const btnRefreshNow = $('btnRefreshNow');
  if (btnRefreshNow) btnRefreshNow.onclick = async () => {
    say('hintAutoRefresh', '正在刷新订阅...');
    const r = await post('/api/proxy/autorefresh/refresh', {});
    say('hintAutoRefresh', r.message || (r.ok ? '已刷新' : '失败'), r.ok);
  };

  const btnFoCheck = $('btnFailoverCheck');
  if (btnFoCheck) btnFoCheck.onclick = async () => {
    say('hintFailover', '正在检测所有节点...');
    const r = await post('/api/proxy/failover/check', {});
    say('hintFailover', r.message || (r.ok ? '检查完成' : '检查失败'), r.ok);
    renderFailover(r);
  };
  const btnFoStart = $('btnFailoverStart');
  if (btnFoStart) btnFoStart.onclick = async () => {
    const r = await post('/api/proxy/failover/start', {});
    say('hintFailover', r.message, r.ok);
    refreshFailover(true);
  };
  const btnFoStop = $('btnFailoverStop');
  if (btnFoStop) btnFoStop.onclick = async () => {
    const r = await post('/api/proxy/failover/stop', {});
    say('hintFailover', r.message, r.ok);
    refreshFailover(true);
  };
  if ($('failoverState')) {
    refreshFailover(true);
    setInterval(() => refreshFailover(true), 15000);
  }

  const btnProxy = $('btnProxy');
  if (btnProxy) btnProxy.onclick = async () => {
    const data = collect($('formProxy'));
    data['proxy.rules_json'] = JSON.stringify(collectRules());
    const picked = document.querySelector('input[name=node]:checked');
    data.selectedNode = picked ? picked.value : '';
    say('hintProxy', '正在应用...');
    const r = await post('/api/apply/proxy', data);
    say('hintProxy', r.ok ? ('已应用：' + r.message) : ('失败：' + r.message), r.ok);
  };

  const btnPreview = $('btnPreview');
  if (btnPreview) btnPreview.onclick = async () => {
    const r = await (await fetch('/api/preview/singbox')).json();
    const box = $('previewBox');
    box.hidden = !box.hidden;
    box.textContent = r.content || r.message || '';
  };

  // ---------- 设备与上网控制 ----------
  function collectTable(tableId, fields) {
    const out = [];
    document.querySelectorAll('#' + tableId + ' tbody tr[data-dev],'
      + '#' + tableId + ' tbody tr[data-acl],'
      + '#' + tableId + ' tbody tr[data-app],'
      + '#' + tableId + ' tbody tr[data-fw]').forEach(tr => {
      const row = {};
      fields.forEach(f => {
        const el = tr.querySelector('.' + f.cls);
        if (!el) return;
        row[f.key] = f.bool ? !!el.checked : (el.value || '').trim();
      });
      if (Object.values(row).some(v => v !== false && v !== '')) out.push(row);
    });
    return JSON.stringify(out);
  }
  function bindDelete(tableId, cls) {
    document.querySelectorAll('#' + tableId + ' ' + cls).forEach(b => {
      b.onclick = () => b.closest('tr').remove();
    });
  }
  const devFields = [
    {cls:'dev-name',key:'name'},{cls:'dev-mac',key:'mac'},{cls:'dev-ip',key:'ip'},
    {cls:'dev-enabled',key:'enabled',bool:true},
  ];
  const aclFields = [
    {cls:'acl-target',key:'target'},{cls:'acl-value',key:'value'},{cls:'acl-action',key:'action'},
    {cls:'acl-start',key:'start'},{cls:'acl-end',key:'end'},{cls:'acl-days',key:'days'},
    {cls:'acl-note',key:'note'},{cls:'acl-enabled',key:'enabled',bool:true},
  ];
  const appFields = [
    {cls:'app-name',key:'app'},{cls:'app-target',key:'target'},{cls:'app-action',key:'action'},
    {cls:'app-enabled',key:'enabled',bool:true},
  ];
  const fwFields = [
    {cls:'fw-name',key:'name'},{cls:'fw-proto',key:'proto'},{cls:'fw-ext',key:'external_port'},
    {cls:'fw-ip',key:'internal_ip'},{cls:'fw-int',key:'internal_port'},
    {cls:'fw-enabled',key:'enabled',bool:true},
  ];
  bindDelete('devTable','.dev-del'); bindDelete('aclTable','.acl-del');
  bindDelete('appTable','.app-del'); bindDelete('fwTable','.fw-del');

  function addRow(tableId, html, delCls, fields) {
    const tbody = document.querySelector('#' + tableId + ' tbody');
    if (tbody.querySelector('.muted')) tbody.innerHTML = '';
    const tr = document.createElement('tr');
    tr.innerHTML = html;
    tbody.appendChild(tr);
    tr.querySelector('.' + delCls).onclick = () => tr.remove();
    return tr;
  }
  const btnAddDev = $('btnAddDev');
  if (btnAddDev) btnAddDev.onclick = () => addRow('devTable',
    '<td><div class="dev-name-cell"><span class="dev-icon">▣</span><input class="dev-name cell-input" placeholder="设备名"></div></td>'
    + '<td><input class="dev-mac cell-input" placeholder="AA:BB:CC:DD:EE:FF"></td>'
    + '<td><input class="dev-ip cell-input" placeholder="192.168.8.x"></td>'
    + '<td><label class="switch-sm"><label class="switch-sm"><input class="dev-enabled" type="checkbox" checked><span class="sl"></span></label><span class="sl"></span></label></td>'
    + '<td><span class="badge-status off"><span class="bs-dot"></span>离线</span></td>'
    + '<td><button type="button" class="btn-del dev-del" title="删除">×</button></td>',
    'dev-del', devFields);

  const btnAddAcl = $('btnAddAcl');
  if (btnAddAcl) btnAddAcl.onclick = () => addRow('aclTable',
    '<td><select class="acl-target cell-select"><option value="ip">按 IP</option><option value="mac">按 MAC</option></select></td>'
    + '<td><input class="acl-value cell-input" placeholder="IP 或 MAC"></td>'
    + '<td><select class="acl-action cell-select"><option value="block">禁止上网</option><option value="allow">允许上网</option></select></td>'
    + '<td><input class="acl-start cell-input" placeholder="08:00"></td><td><input class="acl-end cell-input" placeholder="18:00"></td>'
    + '<td><input class="acl-days cell-input" placeholder="1-5"></td><td><input class="acl-note cell-input" placeholder="备注"></td>'
    + '<td><label class="switch-sm"><label class="switch-sm"><input class="acl-enabled" type="checkbox" checked><span class="sl"></span></label><span class="sl"></span></label></td>'
    + '<td><button type="button" class="btn-del acl-del" title="删除">×</button></td>', 'acl-del', aclFields);

  // 批量添加应用
  const appGrid = $('appGrid');
  if (appGrid) {
    function visibleAppCards() {
      return Array.from(appGrid.querySelectorAll('.app-card')).filter(c => c.style.display !== 'none');
    }
    // 分类筛选
    document.querySelectorAll('.cat-filter').forEach(btn => {
      btn.onclick = () => {
        document.querySelectorAll('.cat-filter').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        const cat = btn.dataset.cat;
        appGrid.querySelectorAll('.app-card').forEach(c => {
          c.style.display = (cat === 'all' || c.dataset.cat === cat) ? '' : 'none';
        });
      };
    });
    // 搜索
    const search = $('appSearch');
    if (search) search.oninput = () => {
      const kw = search.value.trim().toLowerCase();
      const activeCat = (document.querySelector('.cat-filter.active') || {}).dataset?.cat || 'all';
      appGrid.querySelectorAll('.app-card').forEach(c => {
        const matchCat = activeCat === 'all' || c.dataset.cat === activeCat;
        const matchKw = !kw || c.dataset.name.toLowerCase().includes(kw) || c.dataset.key.toLowerCase().includes(kw);
        c.style.display = (matchCat && matchKw) ? '' : 'none';
      });
    };
    const btnSelectAll = $('btnSelectAll');
    if (btnSelectAll) btnSelectAll.onclick = () => visibleAppCards().forEach(c => c.querySelector('input').checked = true);
    const btnClearSel = $('btnClearSel');
    if (btnClearSel) btnClearSel.onclick = () => appGrid.querySelectorAll('input').forEach(i => i.checked = false);

    const btnSelectTargets = $('btnSelectTargets');
    if (btnSelectTargets) btnSelectTargets.onclick = () => {
      document.querySelectorAll('#batchTargets .target-pick').forEach(i => i.checked = true);
    };
    const btnClearTargets = $('btnClearTargets');
    if (btnClearTargets) btnClearTargets.onclick = () => {
      document.querySelectorAll('#batchTargets .target-pick').forEach(i => i.checked = false);
    };
    const btnBatchAdd = $('btnBatchAdd');
    if (btnBatchAdd) btnBatchAdd.onclick = () => {
      const chosen = Array.from(appGrid.querySelectorAll('.app-card')).filter(c => c.querySelector('input').checked);
      if (!chosen.length) { say('hintBatch', '先勾选几个应用', false); return; }
      const picked = Array.from(document.querySelectorAll('#batchTargets .target-pick:checked')).map(i => i.value);
      if (!picked.length) { say('hintBatch', '再勾选目标设备（可多选）', false); return; }
      const targets = picked.includes('__all__') ? ['__all__'] : picked;
      const actionSel = document.querySelector('[name="batchAction"]');
      const action = actionSel ? actionSel.value : 'block';
      const tbody = document.querySelector('#appTable tbody');
      if (tbody.querySelector('.muted')) tbody.innerHTML = '';
      let count = 0;
      chosen.forEach(c => {
        targets.forEach(t => {
        const tr = document.createElement('tr');
        const optHtml = Array.from(document.querySelector('.app-name').options).map(o =>
          '<option value="' + o.value + '"' + (o.value === c.dataset.key ? ' selected' : '') + '>' + o.textContent + '</option>').join('');
        tr.innerHTML =
          '<td><select class="app-name cell-select">' + optHtml + '</select></td>'
          + '<td><input class="app-target cell-input" value="' + (t === '__all__' ? '' : t) + '" placeholder="设备 IP"></td>'
          + '<td><select class="app-action cell-select">'
          + '<option value="block"' + (action === 'block' ? ' selected' : '') + '>禁止使用</option>'
          + '<option value="allow"' + (action === 'allow' ? ' selected' : '') + '>允许</option>'
          + '</select></td>'
          + '<td><label class="switch-sm"><input class="app-enabled" type="checkbox" checked><span class="sl"></span></label></td>'
          + '<td><button type="button" class="btn-del app-del">×</button></td>';
        tbody.appendChild(tr);
        tr.querySelector('.app-del').onclick = () => tr.remove();
        count++;
        });
      });
      say('hintBatch', '已添加 ' + count + ' 条（' + chosen.length + ' 应用 × '
        + targets.length + ' 设备），点「保存并应用」生效', true);
      appGrid.querySelectorAll('input').forEach(i => i.checked = false);
      document.querySelectorAll('#batchTargets .target-pick').forEach(i => i.checked = false);
      tbody.closest('.card').scrollIntoView({behavior:'smooth', block:'start'});
    };
  }

  const btnAddApp = $('btnAddApp');
  if (btnAddApp) btnAddApp.onclick = () => addRow('appTable',
    '<td><select class="app-name">' + document.querySelector('.app-name').innerHTML + '</select></td>'
    + '<td><input class="app-target" placeholder="设备 IP"></td>'
    + '<td><select class="app-action"><option value="block">禁止使用</option><option value="allow">允许</option></select></td>'
    + '<td><label class="switch-sm"><input class="app-enabled" type="checkbox" checked><span class="sl"></span></label></td>'
    + '<td><button type="button" class="btn-del app-del" title="删除">×</button></td>', 'app-del', appFields);

  const btnAddFw = $('btnAddFw');
  if (btnAddFw) btnAddFw.onclick = () => addRow('fwTable',
    '<td><input class="fw-name" placeholder="名称"></td>'
    + '<td><select class="fw-proto"><option value="tcp">TCP</option><option value="udp">UDP</option></select></td>'
    + '<td><input class="fw-ext" placeholder="外部端口"></td><td><input class="fw-ip" placeholder="内网 IP"></td>'
    + '<td><input class="fw-int" placeholder="内网端口"></td><td><label class="switch-sm"><input class="fw-enabled" type="checkbox" checked><span class="sl"></span></label></td>'
    + '<td><button type="button" class="btn-del fw-del" title="删除">×</button></td>', 'fw-del', fwFields);

  const btnClients = $('btnClients');
  if (btnClients) btnClients.onclick = async () => {
    const d = collect($('formClients'));
    d['clients.devices_json'] = collectTable('devTable', devFields);
    d['clients.access_json'] = collectTable('aclTable', aclFields);
    say('hintClients', '正在应用...');
    const r = await post('/api/apply/clients', d);
    say('hintClients', r.ok ? ('已应用：' + r.message) : ('失败：' + r.message), r.ok);
  };

  const btnApps = $('btnApps');
  if (btnApps) btnApps.onclick = async () => {
    const d = collect($('formApps'));
    d['clients.apps_json'] = collectTable('appTable', appFields);
    say('hintApps', '正在应用...');
    const r = await post('/api/apply/apps', d);
    say('hintApps', r.ok ? ('已应用：' + r.message) : ('失败：' + r.message), r.ok);
  };

  const btnForward = $('btnForward');
  if (btnForward) btnForward.onclick = async () => {
    const d = collect($('formForward'));
    d['clients.forward_json'] = collectTable('fwTable', fwFields);
    say('hintForward', '正在应用...');
    const r = await post('/api/apply/forward', d);
    say('hintForward', r.ok ? ('已应用：' + r.message) : ('失败：' + r.message), r.ok);
  };

  const btnDdns = $('btnDdns');
  if (btnDdns) btnDdns.onclick = async () => {
    say('hintDdns', '正在保存...');
    const r = await post('/api/config', collect($('formDdns')));
    say('hintDdns', r.ok ? '已保存' : ('失败：' + r.message), r.ok);
  };
  const btnDdnsUpdate = $('btnDdnsUpdate');
  if (btnDdnsUpdate) btnDdnsUpdate.onclick = async () => {
    say('hintDdns', '正在更新...');
    const r = await post('/api/ddns/update', collect($('formDdns')));
    say('hintDdns', r.message, r.ok);
  };

  // ---------- 企业功能 ----------
  const qosFields = [
    {cls:'qos-ip',key:'ip'},{cls:'qos-down',key:'download'},{cls:'qos-up',key:'upload'},
    {cls:'qos-priority',key:'priority'},{cls:'qos-enabled',key:'enabled',bool:true},
  ];
  const vlanFields = [
    {cls:'vlan-id',key:'id'},{cls:'vlan-name',key:'name'},{cls:'vlan-ip',key:'ip'},
    {cls:'vlan-enabled',key:'enabled',bool:true},
  ];
  const peerFields = [
    {cls:'peer-name',key:'name'},{cls:'peer-key',key:'public_key'},{cls:'peer-ip',key:'allowed_ip'},
    {cls:'peer-enabled',key:'enabled',bool:true},
  ];
  bindDelete('qosTable','.qos-del'); bindDelete('vlanTable','.vlan-del'); bindDelete('peerTable','.peer-del');

  function collectByAttr(tableId, attr, fields) {
    const out = [];
    document.querySelectorAll('#' + tableId + ' tbody tr[' + attr + ']').forEach(tr => {
      const row = {};
      fields.forEach(f => {
        const el = tr.querySelector('.' + f.cls);
        if (el) row[f.key] = f.bool ? !!el.checked : (el.value || '').trim();
      });
      if (Object.values(row).some(v => v !== false && v !== '')) out.push(row);
    });
    return JSON.stringify(out);
  }

  const btnAddQos = $('btnAddQos');
  if (btnAddQos) btnAddQos.onclick = () => addRow('qosTable',
    '<td><input class="qos-ip" placeholder="设备 IP"></td><td><input class="qos-down" placeholder="Mbps"></td>'
    + '<td><input class="qos-up" placeholder="Mbps"></td><td><input class="qos-priority" placeholder="1-9"></td>'
    + '<td><label class="switch-sm"><input class="qos-enabled" type="checkbox" checked><span class="sl"></span></label></td><td><button type="button" class="btn-del qos-del" title="删除">×</button></td>', 'qos-del');
  const btnAddVlan = $('btnAddVlan');
  if (btnAddVlan) btnAddVlan.onclick = () => addRow('vlanTable',
    '<td><input class="vlan-id" placeholder="VLAN ID"></td><td><input class="vlan-name" placeholder="名称"></td>'
    + '<td><input class="vlan-ip" placeholder="IP"></td><td><label class="switch-sm"><input class="vlan-enabled" type="checkbox" checked><span class="sl"></span></label></td>'
    + '<td><button type="button" class="btn-del vlan-del" title="删除">×</button></td>', 'vlan-del');
  const btnAddPeer = $('btnAddPeer');
  if (btnAddPeer) btnAddPeer.onclick = () => addRow('peerTable',
    '<td><input class="peer-name" placeholder="名称"></td><td><input class="peer-key" placeholder="客户端公钥"></td>'
    + '<td><input class="peer-ip" placeholder="10.8.0.2/32"></td><td><label class="switch-sm"><input class="peer-enabled" type="checkbox" checked><span class="sl"></span></label></td>'
    + '<td><button type="button" class="btn-del peer-del" title="删除">×</button></td>', 'peer-del');

  const btnKeygen = $('btnKeygen');
  if (btnKeygen) btnKeygen.onclick = async () => {
    const r = await (await fetch('/api/vpn/keygen')).json();
    const hint = $('hintKeygen');
    if (r.error) { hint.textContent = r.error; hint.style.color = '#dc2626'; return; }
    const keyInput = document.querySelector('[name="clients.vpn.private_key"]');
    if (keyInput) keyInput.value = r.private;
    hint.textContent = '已生成私钥（公钥：' + r.public.slice(0, 16) + '...）';
    hint.style.color = '#059669';
  };

  const btnEnterprise = $('btnEnterprise');
  if (btnEnterprise) btnEnterprise.onclick = async () => {
    const d = collect($('formEnterprise'));
    d['clients.qos_json'] = collectByAttr('qosTable', 'data-qos', qosFields);
    d['clients.vlan_json'] = collectByAttr('vlanTable', 'data-vlan', vlanFields);
    d['clients.vpn_peers_json'] = collectByAttr('peerTable', 'data-peer', peerFields);
    say('hintEnterprise', '正在应用...');
    const r = await post('/api/apply/enterprise', d);
    say('hintEnterprise', r.ok ? ('已应用：' + r.message) : ('失败：' + r.message), r.ok);
  };

  // ---------- 实用工具 ----------
  if ($('diagResult')) {
    document.querySelectorAll('.diag-tab').forEach(tab => {
      tab.onclick = () => {
        document.querySelectorAll('.diag-tab').forEach(t => t.classList.remove('active'));
        tab.classList.add('active');
        document.querySelectorAll('.diag-panel').forEach(p => p.hidden = true);
        const p = $('diag-' + tab.dataset.tab);
        if (p) p.hidden = false;
        $('diagResult').hidden = true;
      };
    });
    async function showDiag(url) {
      const box = $('diagResult');
      box.hidden = false; box.textContent = '正在检测...';
      try {
        const r = await (await fetch(url)).json();
        if (r.ips) box.textContent = r.domain + ' 解析到:\n' + r.ips.join('\n');
        else if (r.times) box.textContent = 'Ping ' + r.host + '\n发送 ' + r.sent + ' / 收到 ' + r.received
          + '\n最小 ' + r.min + 'ms / 平均 ' + r.avg + 'ms / 最大 ' + r.max + 'ms'
          + '\n' + r.times.map((t,i) => '第' + (i+1) + '次: ' + t + 'ms').join('\n');
        else box.textContent = (r.ok ? '✓ ' : '✗ ') + r.host + ':' + r.port + ' ' + r.message;
      } catch (e) { box.textContent = '检测失败: ' + e.message; }
    }
    const bPing = $('btnPing'); if (bPing) bPing.onclick = () => showDiag('/api/tools/ping?host=' + encodeURIComponent($('pingHost').value));
    const bPort = $('btnPort'); if (bPort) bPort.onclick = () => showDiag('/api/tools/port?host=' + encodeURIComponent($('portHost').value) + '&port=' + encodeURIComponent($('portNum').value));
    const bDns = $('btnDns'); if (bDns) bDns.onclick = () => showDiag('/api/tools/dns?domain=' + encodeURIComponent($('dnsDomain').value));
  }

  const btnExport = $('btnExport');
  if (btnExport) btnExport.onclick = async () => {
    const r = await fetch('/api/config/export');
    const blob = await r.blob();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'softrouter-config-' + new Date().toISOString().slice(0,10) + '.json';
    a.click(); URL.revokeObjectURL(a.href);
    say('hintBackup', '配置已导出', true);
  };
  const importFile = $('importFile');
  if (importFile) importFile.onchange = async () => {
    const f = importFile.files[0]; if (!f) return;
    const text = await f.text();
    const r = await post('/api/config/import', {content: text});
    say('hintBackup', r.message, r.ok);
    if (r.ok) setTimeout(() => location.reload(), 1000);
  };

  async function quick(url, data) {
    say('hintQuick', '处理中...');
    const r = await post(url, data || {});
    say('hintQuick', r.message, r.ok);
  }
  const bCut = $('btnCutNet'); if (bCut) bCut.onclick = () => { if (confirm('确定要切断全网吗？所有设备将无法上网。')) quick('/api/tools/master', {enabled:false}); };
  const bRestore = $('btnRestoreNet'); if (bRestore) bRestore.onclick = () => quick('/api/tools/master', {enabled:true});
  const bRestart = $('btnRestart'); if (bRestart) bRestart.onclick = () => { if (confirm('重启网络服务？短暂断网。')) quick('/api/tools/restart'); };
  const bFlush = $('btnFlushDns'); if (bFlush) bFlush.onclick = () => quick('/api/tools/flushdns');

  const btnSystem = $('btnSystem');
  if (btnSystem) btnSystem.onclick = async () => {
    say('hintSystem', '正在保存...');
    const r = await post('/api/config', collect($('formSystem')));
    say('hintSystem', r.ok ? '已保存' : ('失败：' + r.message), r.ok);
  };

  const btnReset = $('btnReset');
  if (btnReset) btnReset.onclick = async () => {
    if (!confirm('确定恢复默认配置？当前所有设置会丢失。')) return;
    const r = await post('/api/system/reset', {});
    say('hintSystem', r.ok ? '已恢复默认，页面即将刷新' : ('失败：' + r.message), r.ok);
    if (r.ok) setTimeout(() => location.reload(), 700);
  };

  // ---------- 场景模板 ----------
  document.querySelectorAll('.scene-card').forEach(card => {
    const key = card.dataset.key;
    const target = card.querySelector('.scene-target');
    const btnApply = card.querySelector('.scene-apply');
    const btnClear = card.querySelector('.scene-clear');
    if (btnApply) btnApply.onclick = async () => {
      if (!target || !target.value) { say('hintScene', '请先到设备页给设备绑定 IP', false); return; }
      say('hintScene', '正在应用...');
      const r = await post('/api/scenes/apply', {key: key, target: target.value});
      say('hintScene', r.message, r.ok);
      if (r.ok) setTimeout(() => location.reload(), 800);
    };
    if (btnClear) btnClear.onclick = async () => {
      const r = await post('/api/scenes/clear', {key: key});
      say('hintScene', r.message, r.ok);
      if (r.ok) setTimeout(() => location.reload(), 800);
    };
  });

  // ---------- 升级 / 回滚 ----------
  const btnUpgrade = $('btnUpgrade');
  if (btnUpgrade) btnUpgrade.onclick = async () => {
    const p = $('upgradePath') ? $('upgradePath').value.trim() : '';
    if (!p) { say('hintUpgrade', '请填升级包路径', false); return; }
    if (!confirm('确定升级？系统会自动备份当前代码，配置不会被覆盖。')) return;
    say('hintUpgrade', '正在校验并安装...');
    const r = await post('/api/updater/install', {path: p});
    say('hintUpgrade', r.message, r.ok);
  };
  const btnPackage = $('btnPackage');
  if (btnPackage) btnPackage.onclick = async () => {
    say('hintUpgrade', '正在打包当前代码...');
    const r = await post('/api/updater/package', {path: 'data/incoming/softrouter-upgrade.tar.gz'});
    say('hintUpgrade', r.message, r.ok);
  };
  const btnRollback = $('btnRollback');
  if (btnRollback) btnRollback.onclick = async () => {
    const tag = $('backupSelect') ? $('backupSelect').value : '';
    if (!tag) { say('hintUpgrade', '没有可回滚的备份', false); return; }
    if (!confirm('确定回滚到 ' + tag + '？当前代码会被覆盖。')) return;
    const r = await post('/api/updater/rollback', {tag: tag});
    say('hintUpgrade', r.message, r.ok);
  };
}

document.addEventListener('DOMContentLoaded', boot);
