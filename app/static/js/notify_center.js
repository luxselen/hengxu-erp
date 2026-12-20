/* ============================================================
   ERP 系统 - 通知中心模块（P15-B，实时只读）
   - 顶栏铃铛 + 未读数：GET /api/notifications（登录，按角色返回可见项）
   - 点击项 navigate() 到对应页面并携带一次性筛选参数（复用现有页面）
   - 不落库、不要求已读；刷新重新计算；Esc / 点击外部关闭
   ============================================================ */

let _notifyData = { items: [], total: 0 };
let _notifyOpen = false;

function _notifySev(sev) {
  if (sev === 'danger') return { cls: 'danger', label: '紧急' };
  if (sev === 'warning') return { cls: 'warn', label: '待处理' };
  return { cls: 'info', label: '提示' };
}

function _renderNotifyBadge() {
  const badge = $('#notifyBadge');
  if (!badge) return;
  const n = Number(_notifyData.total || 0);
  if (n > 0) {
    badge.textContent = n > 99 ? '99+' : String(n);
    badge.classList.remove('hidden');
  } else {
    badge.textContent = '0';
    badge.classList.add('hidden');
  }
}

function _renderNotifyPanel() {
  const panel = $('#notifyPanel');
  if (!panel) return;
  const items = _notifyData.items || [];
  const head = `<div class="notify-head"><strong>通知中心</strong>
    <span class="notify-sub">实时计算 · 共 ${Number(_notifyData.total || 0)} 项</span>
    <button type="button" class="notify-refresh" id="notifyRefresh" title="重新计算">刷新</button></div>`;
  const body = items.length ? items.map((it, i) => {
    const sev = _notifySev(it.severity);
    const showAmt = (it.type === 'overdue_receivable' || it.type === 'overdue_payable' || it.type === 'pending_sale' || it.type === 'pending_purchase'
      || it.type === 'open_receivable' || it.type === 'open_payable')
      && Number(it.amount) > 0;
    const amt = showAmt ? `<span class="notify-amt">${fmtMoney(Math.round(Number(it.amount) * 100))}</span>` : '';
    const unit = (it.type === 'pending_sale' || it.type === 'pending_purchase' || it.type === 'pending_transfer' || it.type === 'pending_stock_check') ? '张'
      : ((it.type === 'low_stock' || it.type === 'customer_follow') ? '个' : '笔');
    const cnt = it.count ? `<span class="notify-cnt">${escapeHtml(String(it.count))} ${unit}</span>` : '';
    return `<button type="button" class="notify-item sev-${sev.cls}" data-idx="${i}">
      <span class="notify-dot"></span>
      <span class="notify-main">
        <span class="notify-title">${escapeHtml(it.title || '')}</span>
        <span class="notify-meta"><span class="notify-tag">${sev.label}</span>${cnt}${amt}</span>
      </span>
      <span class="notify-go">›</span>
    </button>`;
  }).join('') : '<div class="notify-empty">暂无通知，一切正常</div>';
  // P16-C：归属口径提示（created_by 为空的历史单据记为“未归属”，不计入本人通知/待办）
  const un = _notifyData.unattributed || null;
  let unNote = '';
  if (un && typeof un === 'object') {
    const parts = Object.keys(un).filter(k => Number(un[k]) > 0).map(k => `${escapeHtml(String(k))} ${Number(un[k])}`);
    if (parts.length) {
      unNote = `<div class="notify-foot">未归属历史单据（created_by 为空，不计入本人）：${parts.join(' · ')}</div>`;
    }
  }
  panel.innerHTML = head + `<div class="notify-list">${body}</div>` + unNote;
  const rf = panel.querySelector('#notifyRefresh');
  if (rf) rf.addEventListener('click', ev => { ev.stopPropagation(); refreshNotifyCenter(); });
  $$('.notify-item', panel).forEach(btn => btn.addEventListener('click', () => {
    const it = (_notifyData.items || [])[Number(btn.dataset.idx)];
    if (!it) return;
    _closeNotifyPanel();
    if (it.link_page) navigate(it.link_page, it.link_params || {});
  }));
}

function _closeNotifyPanel() {
  _notifyOpen = false;
  const panel = $('#notifyPanel'), btn = $('#notifyBtn');
  if (panel) panel.classList.add('hidden');
  if (btn) btn.setAttribute('aria-expanded', 'false');
}

async function refreshNotifyCenter() {
  if (typeof currentUser === 'undefined' || !currentUser) {
    _notifyData = { items: [], total: 0 };
    _renderNotifyBadge();
    return;
  }
  try {
    const d = await api('/api/notifications');
    _notifyData = { items: (d && d.items) || [], total: (d && d.total) || 0, unattributed: (d && d.unattributed) || null };
  } catch (e) {
    _notifyData = { items: [], total: 0, unattributed: null };
  }
  _renderNotifyBadge();
  if (_notifyOpen) _renderNotifyPanel();
}

function resetNotifyCenter() {
  _notifyData = { items: [], total: 0, unattributed: null };
  _closeNotifyPanel();
  _renderNotifyBadge();
}

function initNotifyCenter() {
  const btn = $('#notifyBtn'), panel = $('#notifyPanel');
  if (!btn || !panel) return;
  btn.addEventListener('click', ev => {
    ev.stopPropagation();
    if (_notifyOpen) { _closeNotifyPanel(); return; }
    _notifyOpen = true;
    panel.classList.remove('hidden');
    btn.setAttribute('aria-expanded', 'true');
    _renderNotifyPanel();
    refreshNotifyCenter();
  });
  document.addEventListener('click', ev => {
    if (!_notifyOpen) return;
    if (panel.contains(ev.target) || btn.contains(ev.target)) return;
    _closeNotifyPanel();
  });
  document.addEventListener('keydown', ev => {
    if (ev.key === 'Escape' && _notifyOpen) _closeNotifyPanel();
  });
  _renderNotifyBadge();
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initNotifyCenter);
else initNotifyCenter();