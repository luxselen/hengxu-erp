/* ============================================================
   ERP 系统 - 前端核心模块（P10 第一阶段拆分自 app.js）
   加载顺序：core.js → dashboard.js → stock_orders.js → app.js
   包含：通用工具、主题/晕开动画、全局 AI 助手、错误边界/空状态、
        全局搜索/AI 开单入口、全局状态与 CSRF、Toast/统一文案、
        API 封装、弹窗/确认框、图标与导航菜单配置、启动/登录、
        导航渲染/navigate/全局「+ 新建」、状态徽章、列表公共 helper
        （分页条/密度/sticky/详情抽屉）、移动端侧栏抽屉开关
   普通脚本全局函数，不引入 ES module / 构建工具
   ============================================================ */

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

/* ==================== 通用工具 ==================== */
function escapeHtml(s) {
  if (s === null || s === undefined) return '';
  return String(s).replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[c]));
}
function fenToYuan(f) { return (Number(f) || 0) / 100; }
function yuanToFen(y) { return Math.round((Number(y) || 0) * 100); }
function fmtMoney(fen) {
  // P16-B：敏感字段被后端置 null（无权限查看成本/毛利等）→ 显示“—”，不显示 ¥0.00
  if (fen === null || fen === undefined) return '—';
  return '¥' + fenToYuan(fen).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
}
function dashField(v) {
  // P16-B：敏感文本字段被后端置 null（无权限查看联系方式）→ 显示“—”；空串仍按 “-” 展示
  return (v === null || v === undefined) ? '—' : (v === '' ? '-' : v);
}
function fmtNum(n) {
  const v = Number(n || 0);
  return Number.isInteger(v) ? String(v) : v.toFixed(2);
}
function todayStr() {
  const d = new Date(), p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}
function shortTime(s) { return s ? String(s).replace('T', ' ').slice(0, 16) : '-'; }

/* ==================== 通用下载（弹出原生另存为对话框） ==================== */
async function downloadWithDialog(url, filename) {
  try {
    const res = await fetch(url, { credentials: 'same-origin' });
    if (!res.ok) {
      toast('下载失败：HTTP ' + res.status, 'error');
      return;
    }
    const blob = await res.blob();

    const b64 = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(',')[1]);
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });

    if (window.pywebview && window.pywebview.api && window.pywebview.api.save_file) {
      const path = await window.pywebview.api.save_file(filename, b64);
      if (path === null) {
        toast('已取消下载');
        return;
      }
      if (typeof path === 'string' && path.startsWith('ERROR:')) {
        toast('保存失败：' + path.slice(6), 'error');
        return;
      }
      toast('已保存到：' + path, 'success');
    } else {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      setTimeout(() => {
        document.body.removeChild(a);
        URL.revokeObjectURL(a.href);
      }, 100);
      toast('已开始下载：' + filename, 'success');
    }
  } catch (e) {
    toast('下载失败：' + (e.message || e), 'error');
  }
}

/* ==================== 主题（Claude 明暗双主题） ==================== */
function initTheme() {
  let theme = 'light';
  try { theme = localStorage.getItem('erp-theme') || 'light'; } catch (e) {}
  if (theme !== 'dark' && theme !== 'light') {
    theme = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches
      ? 'dark' : 'light';
  }
  document.documentElement.dataset.theme = theme;
}
function toggleTheme() {
  const cur = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = cur;
  try { localStorage.setItem('erp-theme', cur); } catch (e) {}
  toast(cur === 'dark' ? '已切换到暗色模式' : '已切换到亮色模式');
}

/* ==================== 逐字晕开动画（Claude 式：每字 45ms 模糊→清晰，更快更利落） ==================== */
function revealText(el, text, delay) {
  const d = delay || 45;
  const frag = document.createDocumentFragment();
  for (const ch of String(text)) {
    const span = document.createElement('span');
    span.className = ch === ' ' ? 'reveal-char space' : 'reveal-char';
    span.textContent = ch === ' ' ? '\u00A0' : ch;
    span.style.animationDelay = (el._revealCount || 0) * d + 'ms';
    frag.appendChild(span);
    el._revealCount = (el._revealCount || 0) + 1;
  }
  el.innerHTML = '';
  el.appendChild(frag);
}

/* ==================== 全局 AI 助手（浮动对话面板，Text-to-Insight） ==================== */
function initAIAssistant() {
  // 浮动按钮
  const fab = document.createElement('div');
  fab.id = 'aiFab';
  fab.className = 'ai-fab';
  fab.innerHTML = ICONS.ai;
  fab.title = 'AI 经营助手';
  document.body.appendChild(fab);

  // 对话面板
  const panel = document.createElement('div');
  panel.id = 'aiPanel';
  panel.className = 'ai-panel';
  panel.innerHTML = `
    <div class="ai-panel-head">
      <span class="ai-panel-title">AI 经营助手</span>
      <button class="ai-panel-close">×</button>
    </div>
    <div class="ai-panel-body" id="aiChatBody">
      <div class="ai-msg ai-msg-bot">
        <div class="ai-msg-bubble">你好！我可以帮你查询经营数据。试试问：<br>
          · 本月销售额多少？<br>
          · 哪个客户买最多？<br>
          · 哪些商品库存不足？<br>
          · 今天有什么待办？</div>
      </div>
    </div>
    <div class="ai-panel-input">
      <input type="text" id="aiChatInput" placeholder="输入问题，回车发送..." autocomplete="off">
      <button id="aiChatSend" class="btn btn-primary btn-sm">发送</button>
    </div>`;
  document.body.appendChild(panel);

  let open = false;
  const toggle = () => {
    open = !open;
    panel.classList.toggle('show', open);
    if (open) setTimeout(() => $('#aiChatInput').focus(), 200);
  };
  fab.addEventListener('click', toggle);
  panel.querySelector('.ai-panel-close').addEventListener('click', toggle);

  const send = async () => {
    const input = $('#aiChatInput');
    const q = input.value.trim();
    if (!q) return;
    input.value = '';
    const body = $('#aiChatBody');
    body.innerHTML += `<div class="ai-msg ai-msg-user"><div class="ai-msg-bubble">${escapeHtml(q)}</div></div>`;
    body.scrollTop = body.scrollHeight;
    const ans = document.createElement('div');
    ans.className = 'ai-msg ai-msg-bot';
    ans.innerHTML = '<div class="ai-msg-bubble ai-stream-text"></div>';
    body.appendChild(ans);
    const bubble = ans.querySelector('.ai-msg-bubble');
    bubble.textContent = '思考中...';
    body.scrollTop = body.scrollHeight;

    try {
      const data = await api('/api/ai/query', 'POST', { question: q });
      bubble.textContent = '';
      // 逐字晕开模拟流式输出（LLM 接入后切换真实 SSE）
      const text = data.answer || '';
      await revealText(bubble, text, 25);
      if (data.nav) {
        bubble.innerHTML += `<br><button class="ai-msg-nav" data-nav="${data.nav}">查看详情 →</button>`;
        const nb = bubble.querySelector('.ai-msg-nav');
        if (nb) nb.addEventListener('click', () => { navigate(nb.dataset.nav); toggle(); });
      }
    } catch (e) {
      bubble.classList.add('ai-msg-error');
      bubble.textContent = '查询失败：' + (e.message || e);
    }
    body.scrollTop = body.scrollHeight;
  };
  $('#aiChatSend').addEventListener('click', send);
  $('#aiChatInput').addEventListener('keydown', e => { if (e.key === 'Enter') send(); });
}

/* ==================== 前端错误边界 ==================== */
function showErrorBoundary(msg) {
  let bar = $('#errorBoundary');
  if (!bar) {
    bar = document.createElement('div');
    bar.id = 'errorBoundary';
    bar.className = 'error-boundary';
    bar.innerHTML = `
      <span class="eb-icon">!</span>
      <span class="eb-msg"></span>
      <button class="eb-close">×</button>
      <button class="eb-reload">刷新恢复</button>`;
    document.body.appendChild(bar);
    bar.querySelector('.eb-close').addEventListener('click', () => bar.remove());
    bar.querySelector('.eb-reload').addEventListener('click', () => location.reload());
  }
  bar.querySelector('.eb-msg').textContent = msg;
  bar.classList.add('show');
  clearTimeout(bar._t);
  bar._t = setTimeout(() => bar.classList.remove('show'), 8000);
}

/* ==================== 引导式空状态（解决"不知道该干什么"） ==================== */
function emptyGuide(icon, title, desc, btnText, btnId) {
  return `<div class="empty-guide">
    <div class="empty-guide-icon">${icon}</div>
    <div class="empty-guide-title">${title}</div>
    <div class="empty-guide-desc">${desc}</div>
    ${btnText ? `<button class="btn btn-primary" id="${btnId}">${btnText}</button>` : ''}
  </div>`;
}

/* ==================== 全局搜索（金蝶/用友式快捷入口） ==================== */
let searchCache = null;      // 已加载的基础数据缓存
let searchTimer = null;
let searchItems = [];        // 当前面板条目
let searchFocus = -1;

async function loadSearchCache() {
  if (searchCache) return searchCache;
  // P15-A：按当前角色可见菜单决定搜索数据源（无权限接口不请求，避免细分角色反复 403 提示）
  const can = (key) => { const m = MENUS.find(x => x.key === key); return !!m && navAllowed(m); };
  const safe = (key, url) => (can(key) ? api(url).catch(() => []) : Promise.resolve([]));
  const [products, customers, suppliers, sales, purchase] = await Promise.all([
    safe('products', '/api/products'), safe('customers', '/api/customers'), safe('suppliers', '/api/suppliers'),
    safe('sales', '/api/sales_orders'), safe('purchase', '/api/purchase_orders')
  ]);
  searchCache = { products, customers, suppliers, sales, purchase };
  return searchCache;
}

function searchNavItems() {
  const groups = [];
  MENUS.forEach(m => {
    if (!navAllowed(m)) return;
    if (['dashboard', 'data_import'].includes(m.key)) return;
    groups.push({
      icon: m.icon, title: m.name, sub: '菜单：' + m.group, nav: m.key, tag: '菜单'
    });
  });
  return groups;
}

function runSearch(q) {
  q = (q || '').trim().toLowerCase();
  const panel = $('#searchPanel');
  if (!q) { panel.classList.add('hidden'); return; }
  loadSearchCache().then(cache => {
    const res = [];
    // AI 智能开单入口（Text-to-Action 雏形；仅 admin/staff 有 AI 接口权限）
    if (/开单|开一张|销售单|下单|卖|售/.test(q) && ['admin', 'staff'].includes((currentUser && currentUser.role) || '')) {
      res.push({
        icon: ICONS.spark, title: 'AI 智能开单：' + q,
        sub: '解析并预填一张销售订单，确认后提交',
        nav: 'ai_open_order', tag: 'AI', orderText: q
      });
    }
    // 菜单
    searchNavItems().forEach(m => {
      if ((m.title + m.sub).toLowerCase().includes(q)) res.push(m);
    });
    const push = (list, icon, titleFn, subFn, nav) => {
      (list || []).slice(0, 6).forEach(it => {
        const title = titleFn(it), sub = subFn(it);
        if ((title + sub).toLowerCase().includes(q)) res.push({ icon, title, sub, nav, tag: nav });
      });
    };
    push(cache.products, ICONS.box, p => `${p.name}`, p => `编码 ${p.code} · 库存 ${fmtNum(p.stock)}`, 'products');
    push(cache.customers, ICONS.users, c => c.name, c => c.contact ? `联系人 ${c.contact}` : `电话 ${c.phone || '-'}`, 'customers');
    push(cache.suppliers, ICONS.truck, s => s.name, s => `联系人 ${s.contact || '-'}`, 'suppliers');
    push(cache.sales, ICONS.file, o => `${o.order_no}`, o => `${o.customer_name || '-'} · ${fmtMoney(o.final_amount)} · ${o.status}`, 'sales');
    push(cache.purchase, ICONS.download, o => `${o.order_no}`, o => `${o.supplier_name || '-'} · ${fmtMoney(o.final_amount)} · ${o.status}`, 'purchase');
    searchItems = res.slice(0, 12);
    searchFocus = -1;
    if (!searchItems.length) {
      panel.innerHTML = `<div class="search-empty">没有找到与「${escapeHtml(q)}」相关的内容</div>
        <div class="search-tip">试试「开单 客户A A4纸 50包 8折」可用 AI 智能开单</div>`;
      panel.classList.remove('hidden');
      return;
    }
    panel.innerHTML = searchItems.map((it, i) =>
      `<div class="search-item" data-i="${i}">
        <span class="si-icon">${it.icon}</span>
        <span class="si-main">
          <div class="si-title">${escapeHtml(it.title)}</div>
          <div class="si-sub">${escapeHtml(it.sub)}</div>
        </span>
        <span class="si-tag">${escapeHtml(it.tag)}</span>
      </div>`).join('') +
      `<div class="search-tip">按 / 打开搜索 · ↑↓ 选择 · Enter 跳转 · Esc 关闭</div>`;
    panel.classList.remove('hidden');
    $$('.search-item', panel).forEach(el => {
      el.addEventListener('mousedown', e => {
        e.preventDefault();
        closeSearch();
        const it = searchItems[Number(el.dataset.i)];
        if (!it) return;
        if (it.nav === 'ai_open_order') { doAIOpenOrder(it.orderText || q); return; }
        navigate(it.nav);
      });
    });
  }).catch(() => {});
}

/* AI 智能开单：解析自然语言 -> 预填建单弹窗 */
async function doAIOpenOrder(text) {
  try {
    toast('AI 正在解析开单指令...');
    const parsed = await api('/api/ai/parse_order', 'POST', { text });
    if (!parsed.items || !parsed.items.length) {
      toast('未能识别商品明细，请按示例描述：客户A A4纸 50包 8折', 'error');
      return;
    }
    if (!parsed.customer_id) {
      toast('未能识别客户，请带上客户名称', 'error');
      return;
    }
    const whs = await api('/api/warehouses');
    if (!whs.length) { toast('请先添加仓库', 'error'); return; }
    openSOCreateModal(whs, {
      customer_id: parsed.customer_id,
      discount: fenToYuan(parsed.discount),
      items: parsed.items.map(it => ({
        product_id: it.product_id, price: fenToYuan(it.price), qty: it.qty
      })),
      sourceTip: parsed.source === 'ai' ? 'AI 解析' : '规则解析'
    });
  } catch (e) {}
}

function closeSearch() {
  $('#searchPanel').classList.add('hidden');
  $('#globalSearch').blur();
  searchItems = [];
  searchFocus = -1;
}

function focusSearch() {
  const input = $('#globalSearch');
  input.focus();
  input.select();
}

function openSearchPanel() {
  const q = $('#globalSearch').value;
  if (!q.trim()) return;
  runSearch(q);
}


/* ==================== 全局状态 ==================== */
let currentUser = null;
let csrfToken = '';

/* ==================== Toast ==================== */
let toastTimer = null;
function toast(msg, type = 'success') {
  const el = $('#toast');
  el.textContent = msg;
  el.className = 'toast show ' + type;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = 'toast'; }, 2600);
}

/* ==================== 统一加载/空状态文案（P8；全站复用，文案与既有保持一致） ==================== */
const UI_TEXT = { loading: '加载中...', empty: '暂无数据', loadFail: '加载失败', netErr: '网络异常，请稍后重试' };
function loadingBlock() { return `<div class="loading">${UI_TEXT.loading}</div>`; }
function loadingRow(cols) { return `<tr><td colspan="${cols}" class="empty">${UI_TEXT.loading}</td></tr>`; }
function emptyRow(cols, text) { return `<tr><td colspan="${cols}" class="empty">${escapeHtml(text || UI_TEXT.empty)}</td></tr>`; }

/* ==================== API 封装 ==================== */
async function api(url, method = 'GET', data = null) {
  const opt = {
    method,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' }
  };
  if (csrfToken) opt.headers['X-CSRF-Token'] = csrfToken;
  if (data !== null) opt.body = JSON.stringify(data);

  let json;
  try {
    const res = await fetch(url, opt);
    json = await res.json();
  } catch (e) {
    json = { code: 1, msg: UI_TEXT.netErr };
  }
  if (json.code === 401) {
    currentUser = null;
    showLogin();
    throw new Error(json.msg);
  }
  if (json.code === 2) {
    const err = new Error(json.msg);
    err.creditWarning = true;
    throw err;
  }
  if (json.code === 403) {
    toast(/CSRF/i.test(json.msg || '') ? json.msg : '无权限访问该页面', 'error');
    throw new Error(json.msg || '无权限访问该页面');
  }
  if (json.code !== 0) {
    toast(json.msg || '操作失败', 'error');
    throw new Error(json.msg);
  }
  return json.data;
}

/* ==================== 弹窗 ==================== */
function openModal(title, body, foot, width) {
  $('#modalTitle').textContent = title;
  $('#modalBody').innerHTML = body;
  $('#modalFoot').innerHTML = foot || '';
  $('#modalBox').style.maxWidth = width || '640px';
  $('#modalMask').classList.remove('hidden');
}
function closeModal() {
  $('#modalMask').classList.add('hidden');
  $('#modalBody').innerHTML = '';
  $('#modalBody').onkeydown = null;
  $('#modalFoot').innerHTML = '';
}
function confirmDialog(message, onOk) {
  openModal('操作确认',
    `<p class="confirm-text">${escapeHtml(message)}</p>`,
    `<button class="btn" id="dlgCancel">取消</button>
     <button class="btn btn-danger" id="dlgOk">确定</button>`, '420px');
  $('#dlgCancel').addEventListener('click', closeModal);
  $('#dlgOk').addEventListener('click', async () => {
    closeModal();
    try { await onOk(); } catch (e) {}
  });
}

/* ==================== 图标库（SVG，线性风格，替代 emoji） ==================== */
const svg = p => '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + p + '</svg>';
const ICONS = {
  dashboard: svg('<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>'),
  box: svg('<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/>'),
  folder: svg('<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>'),
  warehouse: svg('<rect x="4" y="2" width="16" height="20" rx="2"/><path d="M9 22v-4h6v4"/><path d="M8 6h.01"/><path d="M16 6h.01"/><path d="M12 6h.01"/><path d="M12 10h.01"/><path d="M12 14h.01"/><path d="M16 10h.01"/><path d="M16 14h.01"/><path d="M8 10h.01"/><path d="M8 14h.01"/>'),
  users: svg('<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>'),
  truck: svg('<rect x="1" y="3" width="15" height="13" rx="1"/><path d="M16 8h4l3 3v5h-7V8z"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/>'),
  briefcase: svg('<rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/>'),
  file: svg('<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/>'),
  download: svg('<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>'),
  list: svg('<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>'),
  credit: svg('<rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/>'),
  wallet: svg('<path d="M21 12V7H5a2 2 0 0 1 0-4h14v4"/><path d="M3 5v14a2 2 0 0 0 2 2h16v-5"/><path d="M18 12a2 2 0 0 0 0 4h4v-4z"/>'),
  arrowDown: svg('<circle cx="12" cy="12" r="10"/><polyline points="8 12 12 16 16 12"/><line x1="12" y1="8" x2="12" y2="16"/>'),
  arrowUp: svg('<circle cx="12" cy="12" r="10"/><polyline points="16 12 12 8 8 12"/><line x1="12" y1="16" x2="12" y2="8"/>'),
  ai: svg('<path d="M12 2l1.9 5.8L20 9.7l-4.5 3.8 1.5 6-5-3.5-5 3.5 1.5-6L4 9.7l6.1-1.9z"/>'),
  landmark: svg('<line x1="3" y1="22" x2="21" y2="22"/><line x1="6" y1="18" x2="6" y2="11"/><line x1="10" y1="18" x2="10" y2="11"/><line x1="14" y1="18" x2="14" y2="11"/><line x1="18" y1="18" x2="18" y2="11"/><polygon points="12 2 20 7 4 7"/>'),
  receipt: svg('<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1z"/><line x1="8" y1="7" x2="16" y2="7"/><line x1="8" y1="11" x2="16" y2="11"/><line x1="8" y1="15" x2="12" y2="15"/>'),
  book: svg('<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>'),
  clipboard: svg('<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M12 11h4"/><path d="M12 16h4"/><path d="M8 11h.01"/><path d="M8 16h.01"/>'),
  trend: svg('<polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/>'),
  upload: svg('<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>'),
  database: svg('<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>'),
  printer: svg('<polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/>'),
  key: svg('<path d="m21 2-9.6 9.6"/><circle cx="7.5" cy="15.5" r="5.5"/><path d="m15.5 7.5 3 3L22 7l-3-3"/>'),
  banknote: svg('<rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="12" cy="12" r="2"/><path d="M6 12h.01"/><path d="M18 12h.01"/>'),
  alert: svg('<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>'),
  clock: svg('<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>'),
  check: svg('<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>'),
  bell: svg('<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>'),
  spark: svg('<path d="M12 3l1.9 5.6L19.5 10.5l-5.6 1.9L12 18l-1.9-5.6L4.5 10.5l5.6-1.9z"/><path d="M19 15l.9 2.6L22.5 18.5l-2.6.9L19 22l-.9-2.6-2.6-.9 2.6-.9z"/>'),
  refresh: svg('<polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>'),
  plug: svg('<path d="M12 22v-5"/><path d="M9 8V2"/><path d="M15 8V2"/><path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8z"/>'),
  boxFill: svg('<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/>'),
  api: svg('<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>'),
  search2: svg('<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>')
};

/* ==================== 菜单配置（分组） ==================== */
/* P8：保留现有 5 分组与全部页面 key，仅按业务主线（开单 → 履约 → 资金 → 核算 → 系统）调整子项顺序与命名 */
/* P12-B：保留 30 个 key 与全部分组；新增 roles 元数据（['admin','staff'] / ['admin']），前端按当前角色过滤渲染 */
/* P15-A：roles 元数据扩展 5 个细分预设角色（sales/purchase/warehouse/finance/viewer）；admin 全部可见、staff 与既有 P12-B 一致（隐藏 admin 专属页） */
const ADMIN_ONLY = ['admin'];
const ALL_ROLES = ['admin', 'staff'];
const NEW_ROLES = ['sales', 'purchase', 'warehouse', 'finance', 'viewer'];
const ROLE_LABELS = { admin: '管理员', staff: '普通员工', sales: '销售', purchase: '采购', warehouse: '仓管', finance: '财务', viewer: '只读' };
function roleLabel(r) { return ROLE_LABELS[r] || r || '-'; }
const R_ALL = ['admin', 'staff', 'sales', 'purchase', 'warehouse', 'finance', 'viewer'];
const NAV_GROUPS = [
  { title: '总览', items: [
    { key: 'dashboard', name: '工作台', icon: 'dashboard', roles: R_ALL },
    { key: 'analytics', name: '经营分析', icon: 'trend', roles: ['admin', 'staff', 'finance', 'sales', 'purchase', 'viewer'] }
  ]},
  { title: '基础资料', items: [
    { key: 'products',    name: '商品管理',   icon: 'box',       roles: R_ALL },
    { key: 'warehouses',  name: '仓库管理',   icon: 'warehouse', roles: ['admin', 'staff', 'purchase', 'warehouse', 'viewer'] },
    { key: 'categories',  name: '商品分类',   icon: 'folder',    roles: ['admin', 'staff', 'viewer'] },
    { key: 'customers',   name: '客户管理',   icon: 'users',     roles: ['admin', 'staff', 'sales', 'finance', 'viewer'] },
    { key: 'suppliers',   name: '供应商管理', icon: 'truck',     roles: ['admin', 'staff', 'purchase', 'finance', 'viewer'] },
    { key: 'employees',   name: '员工管理',   icon: 'briefcase', roles: ALL_ROLES }
  ]},
  { title: '业务单据', items: [
    { key: 'sales',           name: '销售管理', icon: 'file',      roles: ['admin', 'staff', 'sales', 'finance', 'viewer'] },
    { key: 'purchase',        name: '采购管理', icon: 'download',  roles: ['admin', 'staff', 'purchase', 'finance', 'viewer'] },
    { key: 'stock_transfers', name: '库存调拨', icon: 'truck',     roles: ['admin', 'staff', 'warehouse', 'viewer'] },
    { key: 'stock_check',     name: '库存盘点', icon: 'clipboard', roles: ['admin', 'staff', 'warehouse', 'viewer'] },
    { key: 'stock',           name: '库存流水', icon: 'list',      roles: ['admin', 'staff', 'sales', 'purchase', 'warehouse', 'viewer'] }
  ]},
  { title: '财务', items: [
    { key: 'receivables',  name: '应收管理',  icon: 'credit',    roles: ['admin', 'staff', 'sales', 'finance', 'viewer'] },
    { key: 'payables',     name: '应付管理',  icon: 'wallet',    roles: ['admin', 'staff', 'purchase', 'finance', 'viewer'] },
    { key: 'receipts',     name: '回款单',    icon: 'arrowDown', roles: ['admin', 'staff', 'sales', 'finance', 'viewer'] },
    { key: 'payments',     name: '付款单',    icon: 'arrowUp',   roles: ['admin', 'staff', 'purchase', 'finance', 'viewer'] },
    { key: 'fund',         name: '资金账户',  icon: 'landmark',  roles: ['admin', 'staff', 'finance', 'viewer'] },
    { key: 'statements',   name: '客户对账单', icon: 'clipboard', roles: ['admin', 'staff', 'finance', 'viewer'] },
    { key: 'profit',       name: '利润分析',  icon: 'trend',     roles: ['admin', 'staff', 'finance', 'viewer'] },
    { key: 'invoices_out', name: '销项发票',  icon: 'receipt',   roles: ['admin', 'staff', 'finance', 'viewer'] },
    { key: 'invoices_in',  name: '进项发票',  icon: 'receipt',   roles: ['admin', 'staff', 'finance', 'viewer'] },
    { key: 'vouchers',     name: '会计凭证',  icon: 'book',      roles: ['admin', 'staff', 'finance', 'viewer'] }
  ]},
  { title: '系统', items: [
    { key: 'op_logs',     name: '操作日志', icon: 'list',     roles: ADMIN_ONLY },
    { key: 'data_import', name: '数据导入', icon: 'upload',   roles: ADMIN_ONLY },
    { key: 'openapi',     name: '开放接口', icon: 'api',      roles: R_ALL },
    { key: 'print_tpl',   name: '打印模板', icon: 'printer',  roles: ADMIN_ONLY },
    { key: 'backup',      name: '备份恢复', icon: 'database', roles: ADMIN_ONLY },
    { key: 'users',       name: '用户管理', icon: 'key',      roles: ADMIN_ONLY },
    { key: 'ai_settings', name: 'AI 设置',  icon: 'plug',     roles: ADMIN_ONLY },
    { key: 'demo',        name: '演示数据', icon: 'spark',    roles: ADMIN_ONLY }
  ]}
];

const MENUS = NAV_GROUPS.reduce((acc, g) =>
  acc.concat(g.items.map(m => ({ ...m, group: g.title, icon: ICONS[m.icon] }))), []);

// 角色是否可访问某菜单/页面（P12-B：统一入口，无权限不渲染且不可 navigate）
function navAllowed(m) {
  if (!m || !currentUser) return false;
  const role = currentUser.role || 'staff';
  const roles = Array.isArray(m.roles) ? m.roles : (m.adminOnly ? ADMIN_ONLY : ALL_ROLES);
  return roles.includes(role);
}
function isAdminRole() { return !!(currentUser && currentUser.role === 'admin'); }

/* P15-A：细分角色「按钮级」能力位（仅用于隐藏明显不可用的新建/确认入口，最终权限以后端白名单为准） */
const ROLE_CAPS = {
  admin: '*', staff: '*',
  sales: ['sales.create', 'sales.confirm', 'sales.cancel', 'customers.create', 'customers.edit', 'follows.create',
          'receipts.create'],
  purchase: ['purchase.create', 'purchase.confirm', 'purchase.cancel', 'suppliers.create', 'suppliers.edit',
             'payments.create'],
  warehouse: ['transfers.create', 'transfers.confirm', 'transfers.cancel', 'checks.create', 'checks.confirm', 'checks.cancel'],
  finance: ['receipts.create', 'payments.create', 'invoices.create', 'invoices.edit'],
  viewer: []
};
function roleCan(cap) {
  const role = (currentUser && currentUser.role) || '';
  const caps = ROLE_CAPS[role];
  if (caps === '*') return true;
  return Array.isArray(caps) && caps.indexOf(cap) >= 0;
}
/* P16-A：CSV 导出按角色可见性（后端 /api/export/<kind> 仍兜底 403；admin/staff/finance 全量 8 类） */
const EXPORT_KINDS_BY_ROLE = {
  admin: '*', staff: '*',
  sales: ['products', 'customers', 'sales_orders', 'receivables', 'analytics'],
  purchase: ['products', 'suppliers', 'purchase_orders', 'payables', 'analytics'],
  warehouse: ['products', 'stock_logs', 'analytics'],
  finance: ['products', 'customers', 'suppliers', 'sales_orders', 'purchase_orders', 'receivables', 'payables', 'analytics'],
  viewer: ['analytics']
};
function exportAllowed(kind) {
  if (!currentUser) return false;
  const list = EXPORT_KINDS_BY_ROLE[currentUser.role || ''];
  if (list === '*') return true;
  return Array.isArray(list) && list.indexOf(kind) >= 0;
}
const CREATE_CAPS = { sales: 'sales.create', purchase: 'purchase.create', receipt: 'receipts.create',
  payment: 'payments.create', product: 'products.create', customer: 'customers.create', supplier: 'suppliers.create' };
function createAllowed(kind) {
  if (!currentUser) return false;
  const role = currentUser.role || '';
  if (role === 'admin' || role === 'staff') return true;
  const cap = CREATE_CAPS[kind];
  return !!(cap && roleCan(cap));
}
/* 登录后按角色调整全局 UI：顶栏「+ 新建」菜单项、AI 浮动助手（细分角色无 AI 接口权限）、通知铃铛（P15-B） */
function applyRoleUi() {
  const qc = $('#quickCreate'), qcMenu = $('#quickCreateMenu');
  if (qc && qcMenu) {
    const items = $$('[data-create]', qcMenu);
    const vis = items.map(el => createAllowed(el.dataset.create));
    items.forEach((el, i) => el.classList.toggle('hidden', !vis[i]));
    const kids = Array.from(qcMenu.children);
    $$('.qc-sep', qcMenu).forEach(sep => {
      const idx = kids.indexOf(sep);
      const hasBefore = kids.slice(0, idx).some(c => c.matches('[data-create]') && !c.classList.contains('hidden'));
      const hasAfter = kids.slice(idx + 1).some(c => c.matches('[data-create]') && !c.classList.contains('hidden'));
      sep.classList.toggle('hidden', !(hasBefore && hasAfter));
    });
    qc.classList.toggle('hidden', !vis.some(Boolean));
  }
  const aiOk = ['admin', 'staff'].includes((currentUser && currentUser.role) || '');
  const fab = $('#aiFab'), panel = $('#aiPanel');
  if (fab) fab.classList.toggle('hidden', !aiOk);
  if (panel && !aiOk) panel.classList.remove('show');
  if (typeof refreshNotifyCenter === 'function') refreshNotifyCenter();
}

/* ==================== 启动 ==================== */
document.addEventListener('DOMContentLoaded', () => {
  bindGlobal();
  tickClock();
  setInterval(tickClock, 1000);
  checkLogin();
});

function bindGlobal() {
  initTheme();
  applyTableDensity();

  // ---- 前端错误边界（S 级标准：不白屏，友好提示+恢复） ----
  window.addEventListener('error', e => {
    console.error('[GlobalError]', e.message, e.filename, e.lineno);
    showErrorBoundary(e.message || '未知错误');
  });
  window.addEventListener('unhandledrejection', e => {
    console.error('[UnhandledRejection]', e.reason);
    const msg = e.reason && e.reason.message ? e.reason.message : String(e.reason || 'Promise 异常');
    if (!msg.includes('Failed to fetch') && !msg.includes('NetworkError')) {
      showErrorBoundary(msg);
    }
  });

  // ---- 全局 AI 助手（浮动按钮 + 对话面板） ----
  initAIAssistant();

  $('#loginBtn').addEventListener('click', doLogin);
  $('#loginPwd').addEventListener('keydown', e => { if (e.key === 'Enter') doLogin(); });
  $('#logoutBtn').addEventListener('click', doLogout);
  $('#modalClose').addEventListener('click', closeModal);
  $('#modalMask').addEventListener('click', e => {
    if (e.target === $('#modalMask')) closeModal();
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') { closeModal(); closeDrawer(); } });

  // ---- 主题切换 ----
  $('#themeToggle').addEventListener('click', toggleTheme);

  // ---- 移动端侧栏抽屉（P10 ≤768px：顶栏按钮开合 / 遮罩关闭 / 导航后收起 / Esc / 回桌面自动收起） ----
  const layoutEl = $('#layout'), sidebarToggle = $('#sidebarToggle'), sidebarMask = $('#sidebarMask');
  const closeSidebar = () => {
    if (!layoutEl) return;
    layoutEl.classList.remove('sidebar-open');
    if (sidebarToggle) sidebarToggle.setAttribute('aria-expanded', 'false');
  };
  const openSidebar = () => {
    if (!layoutEl) return;
    layoutEl.classList.add('sidebar-open');
    if (sidebarToggle) sidebarToggle.setAttribute('aria-expanded', 'true');
  };
  if (layoutEl && sidebarToggle) {
    sidebarToggle.addEventListener('click', (e) => {
      e.stopPropagation();
      if (layoutEl.classList.contains('sidebar-open')) closeSidebar(); else openSidebar();
    });
    if (sidebarMask) sidebarMask.addEventListener('click', closeSidebar);
    const navEl = $('#nav');
    if (navEl) navEl.addEventListener('click', (e) => { if (e.target.closest('.nav-item')) closeSidebar(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeSidebar(); });
    window.addEventListener('resize', () => { if (window.innerWidth > 768) closeSidebar(); });
  }

  // ---- 全局「+ 新建」（P8：复用现有开单弹窗/页面，不新增路由）----
  const qcBtn = $('#quickCreateBtn'), qcMenu = $('#quickCreateMenu');
  if (qcBtn && qcMenu) {
    const closeQC = () => { qcMenu.classList.add('hidden'); qcBtn.setAttribute('aria-expanded', 'false'); };
    const toggleQC = () => {
      const nowHidden = qcMenu.classList.toggle('hidden');
      qcBtn.setAttribute('aria-expanded', nowHidden ? 'false' : 'true');
    };
    qcBtn.addEventListener('click', (e) => { e.stopPropagation(); toggleQC(); });
    qcMenu.addEventListener('click', (e) => {
      const it = e.target.closest('[data-create]');
      if (!it) return;
      e.stopPropagation();
      closeQC();
      globalCreate(it.dataset.create);
    });
    document.addEventListener('click', (e) => { if (!e.target.closest('#quickCreate')) closeQC(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeQC(); });
  }

  // ---- 全局搜索 ----
  const searchInput = $('#globalSearch');
  searchInput.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(openSearchPanel, 220);
  });
  searchInput.addEventListener('keydown', e => {
    if (e.key === 'Escape') { closeSearch(); return; }
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      const items = $$('.search-item', $('#searchPanel'));
      if (!items.length) return;
      searchFocus = (searchFocus + 1) % items.length;
      items.forEach((el, i) => el.classList.toggle('focused', i === searchFocus));
      items[searchFocus].scrollIntoView({ block: 'nearest' });
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      const items = $$('.search-item', $('#searchPanel'));
      if (!items.length) return;
      searchFocus = searchFocus <= 0 ? items.length - 1 : searchFocus - 1;
      items.forEach((el, i) => el.classList.toggle('focused', i === searchFocus));
      items[searchFocus].scrollIntoView({ block: 'nearest' });
    } else if (e.key === 'Enter') {
      const items = $$('.search-item', $('#searchPanel'));
      if (searchFocus >= 0 && items[searchFocus]) {
        const it = searchItems[searchFocus];
        closeSearch();
        if (it) navigate(it.nav);
      } else if (items.length === 1) {
        const it = searchItems[0];
        closeSearch();
        if (it) navigate(it.nav);
      }
    }
  });

  // ---- 快捷键：/ 或 Ctrl+K 聚焦搜索 ----
  document.addEventListener('keydown', e => {
    const tag = (e.target && e.target.tagName) || '';
    const isTyping = tag === 'INPUT' || tag === 'TEXTAREA' || (e.target && e.target.isContentEditable);
    if (e.key === '/' && !isTyping) {
      e.preventDefault();
      focusSearch();
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      focusSearch();
    }
  });
  document.addEventListener('click', e => {
    if (!e.target.closest('.search-box') && !e.target.closest('#searchPanel')) {
      $('#searchPanel').classList.add('hidden');
    }
  });
}

function tickClock() {
  const d = new Date(), p = n => String(n).padStart(2, '0');
  const w = ['日','一','二','三','四','五','六'][d.getDay()];
  $('#clock').textContent =
    `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} 周${w} ` +
    `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

async function checkLogin() {
  try {
    const res = await fetch('/api/current_user', { credentials: 'same-origin' });
    const json = await res.json();
    if (json.code === 0 && json.data) {
      currentUser = json.data;
      const tRes = await fetch('/api/csrf_token', { credentials: 'same-origin' });
      const tJson = await tRes.json();
      csrfToken = tJson.data || '';
      showMain();
      return;
    }
  } catch (e) {}
  showLogin();
}

async function doLogin() {
  const username = $('#loginUser').value.trim();
  const password = $('#loginPwd').value;
  if (!username || !password) { toast('请输入账号和密码', 'error'); return; }
  try {
    const data = await api('/api/login', 'POST', { username, password });
    currentUser = data;
    csrfToken = data.csrf_token || '';
    toast('登录成功');
    showMain();
  } catch (e) {}
}

async function doLogout() {
  confirmDialog('确定要退出登录吗？', async () => {
    try { await api('/api/logout', 'POST'); } catch (e) {}
    currentUser = null;
    csrfToken = '';
    showLogin();
  });
}

function showLogin() {
  $('#loginPage').classList.remove('hidden');
  $('#layout').classList.add('hidden');
  const pwd = $('#loginPwd'); if (pwd) pwd.value = '';  // 退出/回到登录页时清空密码框，避免残留
  searchCache = null;   // 退出后清空搜索缓存（含上一账号可见数据）
  if (typeof resetNotifyCenter === 'function') resetNotifyCenter();
  closeModal();
  closeDrawer();
}

function showMain() {
  $('#loginPage').classList.add('hidden');
  $('#layout').classList.remove('hidden');
  renderNav();
  const n = currentUser.real_name || currentUser.username;
  $('#userName').textContent = n;
  $('#userRole').textContent = roleLabel(currentUser.role);
  $('#avatar').textContent = n.charAt(0).toUpperCase();
  searchCache = null;   // 换账号后清空搜索缓存，避免沿用上一账号的数据可见范围
  applyRoleUi();
  navigate('dashboard');
}

function renderNav() {
  const nav = $('#nav');
  nav.innerHTML = NAV_GROUPS.map(g => {
    const visible = g.items.filter(m => navAllowed(m));
    if (!visible.length) return '';
    return `<div class="nav-group">
      <div class="nav-group-title">${g.title}</div>
      ${visible.map(m => `<a class="nav-item" data-key="${m.key}">
        <span class="nav-icon">${ICONS[m.icon]}</span><span>${m.name}</span></a>`).join('')}
    </div>`;
  }).join('');
  $$('.nav-item', nav).forEach(el => {
    el.addEventListener('click', () => navigate(el.dataset.key));
  });
}


// 页面跳转时可携带一次性筛选参数（如 {status:'待确认'} / {overdue:1} / {lowStock:1}），
// 由目标页面在渲染开头通过 _navQuery 读取并套用到现有筛选控件，不新增路由。
let _navQuery = {};
function _parseNavParams(el) {
  const raw = el && el.dataset ? el.dataset.navParams : '';
  if (!raw) return undefined;
  try { return JSON.parse(raw); } catch (e) { return undefined; }
}
// 生成 data-nav / data-nav-params 属性（参数用单引号 JSON，避免转义引号冲突）
function navAttrs(nav, params) {
  if (!nav) return '';
  return `data-nav="${nav}"` + (params ? ` data-nav-params='${JSON.stringify(params)}'` : '');
}

async function navigate(key, params) {
  const m = MENUS.find(x => x.key === key);
  if (!m) return;
  if (!navAllowed(m)) {
    toast('无权限访问该页面', 'error');
    return;
  }
  $$('.nav-item').forEach(el => el.classList.toggle('active', el.dataset.key === key));
  $('#pageTitle').textContent = m.name;
  closeDrawer(); // 切换页面时收起详情抽屉，避免残留
  $('#content').innerHTML = loadingBlock();
  // 页面入场动画（卡片逐张晕开上浮）
  const content = $('#content');
  content.classList.remove('page-anim');
  void content.offsetWidth;
  content.classList.add('page-anim');
  _navQuery = params && typeof params === 'object' ? params : {};
  try {
    await PAGES[key]();
  } catch (e) {
    $('#content').innerHTML = `<div class="empty">加载失败：${escapeHtml(e.message)}</div>`;
  } finally {
    _navQuery = {};
  }
}

/* P8：全局「+ 新建」入口（先切到对应页面再复用现有开单弹窗，保证保存后列表/标题/高亮一致） */
async function globalCreate(kind) {
  try {
    if (kind === 'sales') {
      await navigate('sales');
      const whs = await api('/api/warehouses');
      await openSOCreateModal(whs);
    } else if (kind === 'purchase') {
      await navigate('purchase');
      const whs = await api('/api/warehouses');
      await openPOCreateModal(whs);
    } else if (kind === 'receipt') {
      await navigate('receipts');
      await openReceiptModal();
    } else if (kind === 'payment') {
      await navigate('payments');
      await openPaymentModal();
    } else if (kind === 'product') {
      await navigate('products');
      const [cats, whs] = await Promise.all([api('/api/categories'), api('/api/warehouses')]);
      openProdModal(null, cats, whs);
    } else if (kind === 'customer') {
      await navigate('customers');
      openCustModal(null);
    } else if (kind === 'supplier') {
      await navigate('suppliers');
      openSupModal(null);
    }
  } catch (e) {
    toast('打开新建入口失败：' + (e.message || '请稍后重试'), 'error');
  }
}

function statusBadge(s) {
  const map = {
    '待确认': 'badge-warn', '已出库': 'badge-success', '已入库': 'badge-success',
    '已取消': 'badge-muted', '未收': 'badge-warn', '部分收款': 'badge-info',
    '已收完': 'badge-success', '未付': 'badge-warn', '部分付款': 'badge-info',
    '已付完': 'badge-success', '已调拨': 'badge-success', '已确认': 'badge-success'
  };
  return `<span class="badge ${map[s] || 'badge-info'}">${escapeHtml(s || '-')}</span>`;
}

/* ==================== 列表公共 helper（P7 Phase 2：分页条 / 密度 / 详情抽屉） ==================== */
const PAGE_SIZES = [50, 100, 200];
const PAGE_SIZE_KEY = 'erp_list_page_size';
const DENSITY_KEY = 'erp_table_density';

function getListPageSize() {
  try {
    const n = parseInt(localStorage.getItem(PAGE_SIZE_KEY) || '50', 10);
    return PAGE_SIZES.indexOf(n) >= 0 ? n : 50;
  } catch (e) { return 50; }
}
function isDenseTables() {
  try { return localStorage.getItem(DENSITY_KEY) === 'compact'; } catch (e) { return false; }
}
// 表格密度：仅切换 body class（紧凑/标准），写入 localStorage，全站列表页共享
function applyTableDensity() {
  const dense = isDenseTables();
  document.body.classList.toggle('dense-tables', dense);
  $$('[data-density]').forEach(btn => {
    btn.textContent = dense ? '密度：紧凑' : '密度：标准';
    btn.setAttribute('aria-pressed', dense ? 'true' : 'false');
  });
}
function toggleTableDensity() {
  try { localStorage.setItem(DENSITY_KEY, isDenseTables() ? 'standard' : 'compact'); } catch (e) {}
  applyTableDensity();
}

// 统一分页条（每页 50/100/200、上一页/下一页、当前范围）
function pagerHtml() {
  return `<div class="list-pager" data-pager>
    <span class="pager-range" data-range>0 条</span>
    <span class="pager-ctrl">
      <label class="pager-size">每页
        <select class="input input-sm" data-size aria-label="每页条数">
          ${PAGE_SIZES.map(n => `<option value="${n}">${n}</option>`).join('')}
        </select> 条</label>
      <button type="button" class="btn btn-sm" data-prev disabled>上一页</button>
      <button type="button" class="btn btn-sm" data-next disabled>下一页</button>
      <button type="button" class="btn btn-sm pager-density" data-density aria-pressed="false">密度：标准</button>
    </span>
  </div>`;
}

// 绑定分页：fetchRows(offset, limit) 返回数组；renderRows(rows, err) 负责渲染行（err 非空表示加载失败）。
// 内部比每页条数多取 1 条探测下一页（不要求后端返回总数，不改响应结构/数组响应）。
function bindListPager(root, fetchRows, renderRows) {
  const box = root.querySelector('[data-pager]');
  if (!box) return { reload: async () => {} };
  const rangeEl = box.querySelector('[data-range]');
  const sizeSel = box.querySelector('[data-size]');
  const prevBtn = box.querySelector('[data-prev]');
  const nextBtn = box.querySelector('[data-next]');
  const densityBtn = box.querySelector('[data-density]');
  const st = { page: 0, size: getListPageSize(), hasNext: false, loading: false };
  sizeSel.value = String(st.size);
  const ctl = {
    reload: async (reset) => {
      if (reset) st.page = 0;
      if (st.loading) return;
      st.loading = true;
      prevBtn.disabled = true; nextBtn.disabled = true;
      let rows = [], err = null;
      try {
        rows = await fetchRows(st.page * st.size, st.size + 1);
        if (!Array.isArray(rows)) rows = [];
      } catch (e) {
        err = (e && e.message) || '加载失败';
        rows = [];
      }
      st.loading = false;
      if (!box.isConnected) return; // P15-C：页面已切换（分页条已脱离 DOM），丢弃过期响应，避免空引用
      if (err) {
        st.hasNext = false;
        renderRows([], err);
        rangeEl.textContent = '加载失败';
        prevBtn.disabled = st.page === 0;
        nextBtn.disabled = true;
        return;
      }
      st.hasNext = rows.length > st.size;
      const show = rows.slice(0, st.size);
      // 当前页因删除等原因变空且不是第 1 页：自动回退一页
      if (!show.length && st.page > 0) { st.page -= 1; return ctl.reload(false); }
      renderRows(show, null);
      rangeEl.textContent = show.length ? `${st.page * st.size + 1}-${st.page * st.size + show.length} 条` : '0 条';
      prevBtn.disabled = st.page === 0;
      nextBtn.disabled = !st.hasNext;
    },
  };
  prevBtn.addEventListener('click', () => { if (st.page > 0) { st.page -= 1; ctl.reload(false); } });
  nextBtn.addEventListener('click', () => { if (st.hasNext) { st.page += 1; ctl.reload(false); } });
  sizeSel.addEventListener('change', () => {
    const n = parseInt(sizeSel.value, 10);
    st.size = PAGE_SIZES.indexOf(n) >= 0 ? n : 50;
    try { localStorage.setItem(PAGE_SIZE_KEY, String(st.size)); } catch (e) {}
    ctl.reload(true);
  });
  if (densityBtn) densityBtn.addEventListener('click', toggleTableDensity);
  applyTableDensity();
  return ctl;
}

// ---- 右侧详情抽屉（原生实现；z-index 低于弹窗，打印/弹窗预览仍显示在抽屉之上） ----
let _drawerNode = null;
let _drawerSeq = 0;
function _nextDrawerSeq() { _drawerSeq += 1; return _drawerSeq; }
function _isCurrentDrawer(seq) {
  return !!_drawerNode && _drawerNode.panel.classList.contains('open') && seq === _drawerSeq;
}
function _ensureDrawer() {
  if (_drawerNode) return _drawerNode;
  const mask = document.createElement('div');
  mask.className = 'drawer-mask';
  mask.id = 'drawerMask';
  const panel = document.createElement('aside');
  panel.className = 'drawer';
  panel.id = 'detailDrawer';
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-modal', 'true');
  panel.setAttribute('aria-hidden', 'true');
  panel.innerHTML = `<div class="drawer-head">
      <h3 id="drawerTitle">详情</h3>
      <button type="button" class="modal-close" id="drawerClose" aria-label="关闭">×</button>
    </div>
    <div class="drawer-body" id="drawerBody"></div>
    <div class="drawer-foot" id="drawerFoot"></div>`;
  document.body.appendChild(mask);
  document.body.appendChild(panel);
  mask.addEventListener('click', closeDrawer);
  panel.querySelector('#drawerClose').addEventListener('click', closeDrawer);
  _drawerNode = { mask, panel };
  return _drawerNode;
}
function openDrawer(opts) {
  const { mask, panel } = _ensureDrawer();
  panel.querySelector('#drawerTitle').textContent = opts.title || '详情';
  const body = panel.querySelector('#drawerBody');
  const foot = panel.querySelector('#drawerFoot');
  body.innerHTML = opts.body || '';
  foot.innerHTML = opts.foot || '';
  body.scrollTop = 0;
  panel.classList.toggle('drawer-wide', !!opts.wide);
  mask.classList.add('open');
  panel.classList.add('open');
  panel.setAttribute('aria-hidden', 'false');
  document.body.classList.add('drawer-open');
  const cb = panel.querySelector('#drawerClose');
  if (cb) cb.focus();
  if (typeof opts.onMount === 'function') opts.onMount(panel);
}
/* ==================== P13-B 单据全链路详情通用渲染（原生） ==================== */
function docSec(title, inner, cls) {
  return `<section class="doc-sec ${cls || ''}"><div class="doc-sec-title">${title}</div>${inner || ''}</section>`;
}
/* P16-D：仅登录后渲染商品 <img>（未登录不发起图片请求；服务端图片路由未登录返回 404） */
function imgAuthOk() {
  return typeof currentUser !== 'undefined' && !!currentUser;
}
function docThumbHtml(it) {
  if (it && it.image_url && imgAuthOk()) return `<img class="doc-thumb" src="${escapeHtml(it.image_url)}" alt="" loading="lazy">`;
  return '<span class="doc-thumb doc-thumb-ph">无图</span>';
}
function docTimelineHtml(tl) {
  const list = Array.isArray(tl) ? tl : [];
  if (!list.length) return '<div class="doc-empty">暂无时间线</div>';
  return '<ol class="doc-timeline">' + list.map(n => {
    const cls = (n.done ? 'done' : 'pending') + (n.current ? ' current' : '');
    return `<li class="${cls}"><span class="doc-tl-dot"></span>
      <div class="doc-tl-body"><div class="doc-tl-head"><strong>${escapeHtml(n.title || '')}</strong>
        <span class="doc-tl-time">${escapeHtml(n.time || '-')}</span></div>
      <div class="doc-tl-desc">${escapeHtml(n.desc || '')}</div></div></li>`;
  }).join('') + '</ol>';
}
function docLinkBtn(label, meta, navKey, q) {
  const query = q ? JSON.stringify(q) : '';
  return `<button type="button" class="doc-link" data-nav="${escapeHtml(navKey)}" data-q="${escapeHtml(query)}">
    <span>${escapeHtml(label)}</span>${meta ? `<small>${escapeHtml(meta)}</small>` : ''}</button>`;
}
function bindDocNav(root) {
  if (!root) return;
  root.querySelectorAll('[data-nav]').forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.preventDefault(); ev.stopPropagation();
      let q = {}; try { q = JSON.parse(btn.dataset.q || '{}'); } catch (e) {}
      closeDrawer(); closeModal();
      navigate(btn.dataset.nav, q);
    });
  });
}
function docPrintPreviewBtn(onClick) {
  const b = document.querySelector('#docPrintPreview');
  if (b) b.addEventListener('click', ev => { ev.preventDefault(); ev.stopPropagation(); if (typeof onClick === 'function') onClick(); });
}

function closeDrawer() {
  _drawerSeq += 1; // 使未返回的抽屉请求失效
  if (!_drawerNode) return;
  _drawerNode.mask.classList.remove('open');
  _drawerNode.panel.classList.remove('open');
  _drawerNode.panel.setAttribute('aria-hidden', 'true');
  document.body.classList.remove('drawer-open');
}

// P8：列表刷新钩子（详情抽屉确认/取消后刷新对应列表；由各列表页渲染时注册）
const _listRefreshers = {};

/* P13-C：开单商品选择器只读信息卡（缩略图/名称规格/库存安全条/历史价） */
function orderProdInfoHtml(p, kind, stock, need) {
  if (!p) return '<div class="item-prod-empty">选择商品后显示缩略图、规格、库存与历史价</div>';
  const st = Number(stock) || 0, safe = Number(p.safety_stock) || 0;
  const ratio = safe > 0 ? Math.min(100, Math.round(st / safe * 100)) : (st > 0 ? 100 : 0);
  const ok = st > safe || (safe === 0 && st > 0);
  const short = Number(need) > st;
  const lastSale = (p.last_sale_price != null ? p.last_sale_price : p.sale_price) || 0;
  const lastPur = (p.last_purchase_price != null ? p.last_purchase_price : p.purchase_price) || 0;
  const barCls = ok && !short ? 'ok' : 'low';
  return `<div class="item-prod-card${short ? ' is-short' : ''}">
      <span class="item-prod-thumb">${_p12ItemThumbHtml(p)}</span>
      <div class="item-prod-meta">
        <div class="item-prod-title"><strong>${escapeHtml(p.name || '-')}</strong>
          <small>${escapeHtml(p.code || '-')}${p.spec ? ' · ' + escapeHtml(p.spec) : ''}</small></div>
        <div class="safety-line"><span class="safety-track" title="库存 ${st} / 安全库存 ${safe}"><i class="safety-fill ${barCls}" style="width:${ratio}%"></i></span>
          <span class="safety-txt ${barCls}">库存 ${st} / 安全 ${safe}</span></div>
        <div class="prod-hist-prices">${kind === 'purchase'
          ? `最近采购价 <b>¥${fenToYuan(lastPur).toFixed(2)}</b> · 参考售价 <b>¥${fenToYuan(p.sale_price || 0).toFixed(2)}</b>`
          : `历史售价 <b>¥${fenToYuan(lastSale).toFixed(2)}</b> · 最近采购价 <b>¥${fenToYuan(lastPur).toFixed(2)}</b>`}</div>
      </div>
    </div>`;
}

/* P14-C：扫码/编码快速选品（复用 /api/products?keyword=，命中唯一自动加行） */
function _bindScanPicker(opt) {
  const input = $(opt.input), box = $(opt.cands);
  if (!input || !box) return;
  const norm = (s) => String(s == null ? '' : s).trim().toLowerCase();
  const hide = () => { box.classList.add('hidden'); box.innerHTML = ''; };
  const renderCands = (list, raw) => {
    box.innerHTML = `<div class="scan-cand-head">匹配到 ${list.length} 个商品，请选择：</div>` +
      list.slice(0, 8).map(p => `<button type="button" class="scan-cand" data-scan-pid="${p.id}">
          <span class="scan-cand-name">${escapeHtml(p.name || '')}</span>
          <span class="scan-cand-meta">${escapeHtml(p.code || '')}${p.barcode ? ' · 条码 ' + escapeHtml(p.barcode) : ''} · 库存 ${opt.stockOf(p)}</span>
        </button>`).join('');
    box.classList.remove('hidden');
    box.querySelectorAll('[data-scan-pid]').forEach(btn => btn.addEventListener('click', () => {
      const p = opt.getList().find(x => String(x.id) === btn.dataset.scanPid);
      if (p) { opt.onPick(p); input.value = ''; hide(); }
    }));
    if (raw) input.select();
  };
  const matchExact = (list, kw) => list.filter(p => norm(p.code) === kw || norm(p.barcode) === kw);
  const search = async (raw) => {
    const kw = norm(raw);
    if (!kw) return;
    let hits = matchExact(opt.getList(), kw);
    if (hits.length === 1) { opt.onPick(hits[0]); input.value = ''; hide(); return; }
    if (hits.length > 1) { renderCands(hits, raw); return; }
    let remote = [];
    try {
      const wid = opt.getWh ? opt.getWh() : '';
      remote = await api('/api/products?keyword=' + encodeURIComponent(raw.trim()) + (wid ? '&warehouse_id=' + wid : ''));
    } catch (e) { remote = []; }
    hits = matchExact(remote || [], kw);
    if (hits.length === 1) { opt.onPick(hits[0]); input.value = ''; hide(); return; }
    if (hits.length > 1) { renderCands(hits, raw); return; }
    const fuzzy = (remote || []).slice(0, 8);
    if (fuzzy.length) { renderCands(fuzzy, raw); return; }
    hide();
    toast('未找到编码/条码「' + raw.trim() + '」对应的商品', 'error');
  };
  input.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter') { ev.preventDefault(); ev.stopPropagation(); search(input.value); }
    else if (ev.key === 'Escape') { ev.stopPropagation(); hide(); }
  });
  input.addEventListener('input', () => { if (!input.value.trim()) hide(); });
  hide();
}

/* ==================== P13-D 库存分布与周转可视化（原生 HTML/CSS） ==================== */
function stockDistHtml(d) {
  const v = d || {};
  const whs = Array.isArray(v.warehouses) ? v.warehouses : [];
  const totals = v.totals || {};
  /* P16-A：warehouse 数量口径（无金额/成本/售价）兼容 */
  const qtyOnly = v.scope === 'qty_only' || typeof totals.stock_value !== 'number';
  const maxVal = Math.max(0, ...whs.map(w => qtyOnly ? (Number(w.stock_qty) || 0) : (Number(w.stock_value) || 0)));
  const hasData = whs.some(w => (Number(w.stock_value) || 0) > 0 || (Number(w.sku_count) || 0) > 0 || (Number(w.stock_qty) || 0) > 0);
  const rows = whs.map(w => {
    if (qtyOnly) {
      const qty = Number(w.stock_qty) || 0;
      const pct = maxVal > 0 ? Math.max(qty > 0 ? 3 : 0, qty / maxVal * 100) : 0;
      const tip = `${w.warehouse_name || '-'}：库存数量 ${qty} 件 · 商品 ${w.sku_count || 0} 个 · 低库存 ${w.low_stock_count || 0} 个（点击筛选该仓流水）`;
      return `<div class="dist-row" data-dist-wh="${w.warehouse_id}" role="button" tabindex="0" title="${escapeHtml(tip)}" aria-label="${escapeHtml(tip)}">
      <div class="dist-label" title="${escapeHtml(w.warehouse_name || '-')}">${escapeHtml(w.warehouse_name || '-')}</div>
      <div class="dist-track"><div class="dist-fill" style="width:${pct.toFixed(2)}%"></div></div>
      <div class="dist-val">${fmtNum(qty)} 件 <span class="dist-low ${w.low_stock_count ? 'danger' : ''}">低库存 ${w.low_stock_count || 0}</span></div>
    </div>`;
    }
    const val = Number(w.stock_value) || 0;
    const pct = maxVal > 0 ? Math.max(val > 0 ? 3 : 0, val / maxVal * 100) : 0;
    const tip = `${w.warehouse_name || '-'}：库存金额 ¥${val.toFixed(2)} · 商品 ${w.sku_count || 0} 个 · 库存数量 ${w.stock_qty || 0} · 低库存 ${w.low_stock_count || 0} 个（点击筛选该仓流水）`;
    return `<div class="dist-row" data-dist-wh="${w.warehouse_id}" role="button" tabindex="0" title="${escapeHtml(tip)}" aria-label="${escapeHtml(tip)}">
      <div class="dist-label" title="${escapeHtml(w.warehouse_name || '-')}">${escapeHtml(w.warehouse_name || '-')}</div>
      <div class="dist-track"><div class="dist-fill" style="width:${pct.toFixed(2)}%"></div></div>
      <div class="dist-val">¥${val.toFixed(2)} <span class="dist-low ${w.low_stock_count ? 'danger' : ''}">低库存 ${w.low_stock_count || 0}</span></div>
    </div>`;
  }).join('');
  const title = qtyOnly ? '仓库库存分布（数量口径）' : '仓库库存分布（估算金额）';
  const legend = qtyOnly
    ? `<span title="全仓库存数量合计与低库存计数">合计 ${fmtNum(totals.stock_qty || 0)} 件 · 商品 ${totals.sku_count || 0} 个 · 低库存 ${totals.low_stock_count || 0}</span>`
    : `<span title="全仓库存金额合计（元）与低库存计数">合计 ¥${(Number(totals.stock_value) || 0).toFixed(2)} · 低库存 ${totals.low_stock_count || 0}</span>`;
  const basis = qtyOnly
    ? '口径：仅库存数量/计数（当前角色不返回库存金额、成本、售价）；低库存=启用商品且该仓库存 ≤ 安全库存（仅统计已有分仓库存记录的商品）；点击仓库筛选该仓流水'
    : '口径：分仓库存 × 商品成本价估算（元）；低库存=启用商品且该仓库存 ≤ 安全库存（仅统计已有分仓库存记录的商品）；点击仓库筛选该仓流水';
  return `<div class="card ana-card" id="stockDistBlock">
    <div class="ana-head">
      <div class="ana-title">${title}</div>
      <div class="ana-legend">
        ${legend}
        <button type="button" class="btn-link" id="anaDistAll">查看全部 →</button>
      </div>
    </div>
    ${hasData ? `<div class="dist-list">${rows}</div>`
      : '<div class="ana-empty">暂无库存分布数据，<button type="button" class="btn-link" id="anaDistEmptyAll">查看全部流水</button></div>'}
    <div class="ana-basis">${basis}</div>
  </div>`;
}

function stockTurnoverHtml(t) {
  const v = t || {};
  const months = Array.isArray(v.months) ? v.months : [];
  const maxVal = Math.max(0, ...months.map(m => Math.max(Number(m.in_qty) || 0, Number(m.out_qty) || 0)));
  const hasData = months.some(m => (Number(m.in_qty) || 0) > 0 || (Number(m.out_qty) || 0) > 0);
  const cols = months.map(m => {
    const inQ = Number(m.in_qty) || 0, outQ = Number(m.out_qty) || 0;
    const hi = inQ > 0 ? Math.max(inQ / Math.max(1, maxVal) * 100, 2) : 0;
    const ho = outQ > 0 ? Math.max(outQ / Math.max(1, maxVal) * 100, 2) : 0;
    const tip = `${m.month}：入库 ${inQ} 件 · 出库 ${outQ} 件 · 净变动 ${Number(m.net_qty) || 0} · 流水 ${m.log_count || 0} 条（点击筛选该月流水）`;
    return `<div class="ana-col" data-stock-month="${escapeHtml(m.month || '')}" title="${escapeHtml(tip)}" tabindex="0" role="button" aria-label="${escapeHtml(tip)}">
      <div class="ana-col-bars">
        ${inQ > 0 ? `<div class="ana-bar ana-bar-in" style="height:${hi.toFixed(2)}%"></div>` : '<div class="ana-bar ana-bar-in zero" style="height:2px"></div>'}
        ${outQ > 0 ? `<div class="ana-bar ana-bar-out" style="height:${ho.toFixed(2)}%"></div>` : '<div class="ana-bar ana-bar-out zero" style="height:2px"></div>'}
      </div>
      <div class="ana-col-label">${escapeHtml(String(m.month || '').slice(5))}月</div>
    </div>`;
  }).join('');
  const to = v.turnover || {}, tot = v.totals || {};
  const days = to.days_estimate;
  const summary = `近 6 月入库 ${tot.in_qty_6m || 0} 件 · 出库 ${tot.out_qty_6m || 0} 件 · 周转估算：${days == null ? '暂无出库记录，无法估算' : '约 ' + days + ' 天'}（当前总库存 ${to.current_stock_qty || 0} 件 ÷ 近180天日均出库 ${to.avg_daily_out || 0} 件）`;
  return `<div class="card ana-card" id="stockTurnoverBlock">
    <div class="ana-head">
      <div class="ana-title">近 6 月出入库与周转估算</div>
      <div class="ana-legend">
        <span><i style="background:var(--success)"></i>入库</span>
        <span><i style="background:var(--chart-sales, #3b82f6)"></i>出库</span>
        <button type="button" class="btn-link" id="anaTurnAll">查看全部 →</button>
      </div>
    </div>
    ${hasData ? `<div class="ana-bar-chart stock-turn-chart">${cols}</div>`
      : '<div class="ana-empty">近 6 月暂无出入库流水，<button type="button" class="btn-link" id="anaTurnEmptyAll">查看全部流水</button></div>'}
    <div class="ana-overdue-line"><span title="${escapeHtml(summary)}">${escapeHtml(summary)}</span></div>
    <div class="ana-basis">口径：stock_logs.qty 正数为入库、负数为出库（含销售出库/采购入库/调拨/盘点/调整）；周转天数=当前商品总库存 ÷（近 180 天出库数量 ÷ 180），无出库时为 null；点击月份筛选该月流水</div>
  </div>`;
}
