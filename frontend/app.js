// 工作站状态监测系统 - 前端应用

// 配置（自动检测 WebSocket 地址）
const WS_URL = (() => {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${location.host}/ws`;
})();
const RECONNECT_DELAY = 3000;

let ws = null;
let reconnectTimer = null;
let workstations = [];

// 初始化
document.addEventListener('DOMContentLoaded', () => {
  startClock();
  connectWebSocket();
});

// 时钟
function startClock() {
  function update() {
    const now = new Date();
    const h = String(now.getHours()).padStart(2, '0');
    const m = String(now.getMinutes()).padStart(2, '0');
    const s = String(now.getSeconds()).padStart(2, '0');
    document.getElementById('clock').textContent = `${h}:${m}:${s}`;
  }
  update();
  setInterval(update, 1000);
}

// WebSocket 连接
function connectWebSocket() {
  const dot = document.getElementById('conn-dot');
  const text = document.getElementById('conn-text');

  dot.className = 'conn-dot';
  text.textContent = '连接中…';

  ws = new WebSocket(WS_URL);

  ws.onopen = () => {
    dot.className = 'conn-dot ok';
    text.textContent = '实时连接';
    clearTimeout(reconnectTimer);
  };

  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      if (msg.type === 'snapshot' && msg.data) {
        workstations = msg.data;
        render();
      }
    } catch (e) {
      console.error('解析消息失败', e);
    }
  };

  ws.onerror = () => {
    dot.className = 'conn-dot bad';
    text.textContent = '连接失败';
  };

  ws.onclose = () => {
    dot.className = 'conn-dot bad';
    text.textContent = '已断开';
    reconnectTimer = setTimeout(connectWebSocket, RECONNECT_DELAY);
  };
}

// 渲染
function render() {
  const grid = document.getElementById('grid');
  const now = Date.now() / 1000;

  // 统计
  const counts = { busy: 0, idle: 0, offline: 0 };
  workstations.forEach(ws => counts[ws.status] = (counts[ws.status] || 0) + 1);
  document.getElementById('sum-busy').textContent = counts.busy;
  document.getElementById('sum-idle').textContent = counts.idle;
  document.getElementById('sum-offline').textContent = counts.offline;

  // 卡片
  grid.innerHTML = workstations
    .map(ws => renderCard(ws, now))
    .join('');

  // 底部更新时间
  const latest = Math.max(...workstations.map(w => w.last_report || 0), 0);
  if (latest > 0) {
    const ago = Math.floor(now - latest);
    document.getElementById('last-update').textContent = 
      `最近更新: ${ago < 2 ? '刚刚' : ago + '秒前'}`;
  }
}

function renderCard(ws, now) {
  const status = ws.status || 'offline';
  const statusClass = status;
  const statusLabel = { busy: '忙碌中', idle: '在线空闲', offline: '离线' }[status] || '未知';
  const statusBadgeClass = `badge-${status}`;

  const osType = (ws.os_type || 'unknown').toLowerCase();
  const osChipClass = osType === 'windows' ? 'os-windows' : 
                      osType === 'ubuntu' ? 'os-ubuntu' :
                      osType === 'linux' ? 'os-linux' :
                      status === 'offline' ? 'os-offline' : 'os-unknown';
  const osIcon = osType === 'windows' ? '⊞' : osType === 'ubuntu' ? '◈' : osType === 'linux' ? '▣' : '◆';
  const osLabel = osType === 'windows' ? 'Windows' :
                  osType === 'ubuntu' ? 'Ubuntu' :
                  osType === 'linux' ? 'Linux' :
                  status === 'offline' ? '—' : osType || '未知';

  const user = ws.user || '—';
  const duration = formatDuration(ws.duration || 0);
  const ip = ws.ip || '—';
  const cpu = ws.cpu || 0;
  const gpu = ws.gpu || 0;
  const mem = ws.mem || 0;

  // 配置信息（静态硬件）
  const cpuModel = ws.cpu_model || '';
  const cpuCores = ws.cpu_cores ? `${ws.cpu_cores} 核` : '';
  const cpuText = [cpuModel, cpuCores].filter(Boolean).join(' · ');
  const gpuModel = ws.gpu_model || '';
  const memTotal = ws.mem_total_gb ? `${ws.mem_total_gb} GB` : '';
  const hostname = ws.hostname || '';
  let diskText = '';
  if (ws.disk_total_gb) {
    diskText = ws.disk_free_gb != null
      ? `${ws.disk_free_gb} / ${ws.disk_total_gb} GB 可用`
      : `${ws.disk_total_gb} GB`;
  }
  const note = ws.note || '';

  const specRows = [
    ['CPU', cpuText],
    ['显卡', gpuModel],
    ['内存', memTotal],
    ['主机名', hostname],
    ['磁盘', diskText],
  ].filter(([, v]) => v);

  const specHtml = specRows.length ? `
      <div class="spec-block">
        <div class="spec-title">配置信息</div>
        ${specRows.map(([k, v]) => `
          <div class="spec-row">
            <span class="spec-k">${k}</span>
            <span class="spec-v" title="${esc(v)}">${esc(v)}</span>
          </div>`).join('')}
        ${note ? `<div class="spec-note">📌 ${esc(note)}</div>` : ''}
      </div>` : '';

  return `
    <div class="card ${statusClass}">
      <div class="card-head">
        <div>
          <div class="ws-id">${esc(ws.display_name || ws.name || ws.id)}</div>
          ${ip !== '—' ? `<div class="ws-ip">${esc(ip)}</div>` : ''}
        </div>
        <div class="status-badge ${statusBadgeClass}">
          <span class="blink"></span>
          ${statusLabel}
        </div>
      </div>

      <div class="os-row">
        <div class="os-chip ${osChipClass}">${osIcon} ${osLabel}</div>
        ${ws.os_detail ? `<div class="os-detail">${esc(ws.os_detail)}</div>` : ''}
      </div>

      <div class="info-grid">
        <div class="info-item">
          <div class="k">使用人</div>
          <div class="v">${esc(user)}</div>
        </div>
        <div class="info-item">
          <div class="k">使用时长</div>
          <div class="v">${duration}</div>
        </div>
      </div>

      <div class="meters">
        ${meter('CPU', cpu)}
        ${meter('GPU', gpu)}
        ${meter('内存', mem)}
      </div>
${specHtml}
    </div>
  `;
}

function meter(label, val) {
  const high = val >= 70;
  return `
    <div class="meter">
      <div class="meter-label">
        <span>${label}</span>
        <span class="mv">${val.toFixed(1)}%</span>
      </div>
      <div class="meter-bar">
        <div class="meter-fill ${high ? 'high' : ''}" style="width:${val}%"></div>
      </div>
    </div>
  `;
}

function formatDuration(sec) {
  if (sec < 1) return '—';
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  if (h > 0) return `${h}小时${m}分`;
  if (m > 0) return `${m}分钟`;
  return `<1分钟`;
}

function esc(s) {
  const div = document.createElement('div');
  div.textContent = s;
  return div.innerHTML;
}
