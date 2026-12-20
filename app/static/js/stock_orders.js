/* ============================================================
   ERP 系统 - 库存调拨 / 库存盘点模块（P10 第一阶段拆分自 app.js）
   包含：调拨/盘点列表（分页/密度/筛选）、新建弹窗（保存并确认）、
        详情抽屉（确认/取消/删除）、_listRefreshers 注册
   依赖：core.js（api/toast/openModal/confirmDialog/openDrawer/bindListPager 等）
   ============================================================ */

/* ==================== 库存调拨 / 库存盘点（P9） ==================== */
function _trFootHtml(status) {
  if (!status) return '<button type="button" class="btn" id="drClose">关闭</button>';
  const btns = [];
  if (status === '待确认' && roleCan('transfers.confirm')) {
    btns.push('<button type="button" class="btn btn-primary" id="drConfirm">确认调拨</button>');
  }
  if (status === '待确认' && roleCan('transfers.cancel')) {
    btns.push('<button type="button" class="btn btn-danger" id="drCancel">取消调拨</button>');
  }
  if (isAdminRole() && status !== '已调拨') btns.push('<button type="button" class="btn btn-danger" id="drDel">删除</button>');
  btns.push('<button type="button" class="btn" id="drPrint">打印预览</button>');
  btns.push('<button type="button" class="btn" id="drClose">关闭</button>');
  return btns.join('');
}
function _trDetailBodyHtml(d) {
  const o = d.order || {}, items = d.items || [];
  const total = items.reduce((s, it) => s + (Number(it.qty) || 0), 0);
  const rows = items.length ? items.map(it => `<tr>
      <td><div class="doc-prod-cell">${docThumbHtml(it)}<div class="doc-prod-name">
        <strong>${escapeHtml(it.product_name || '-')}</strong>
        <small>${escapeHtml(it.product_code || '-')}${it.unit ? ' · ' + escapeHtml(it.unit) : ''}</small>
      </div></div></td>
      <td>${escapeHtml(it.unit || '-')}</td>
      <td class="num">${fmtNum(it.qty)}</td>
    </tr>`).join('') : '<tr><td colspan="3" class="empty">暂无明细</td></tr>';
  const rel = d.related || {};
  const head = `<div class="doc-head-card">
      <div class="doc-head-main"><span class="doc-head-no">${escapeHtml(o.transfer_no || '-')}</span>
        ${statusBadge(o.status)}<span class="doc-head-sub">${escapeHtml(o.from_warehouse_name || '-')} → ${escapeHtml(o.to_warehouse_name || '-')}</span></div>
      <button type="button" class="btn btn-sm doc-print-preview" id="docPrintPreview">打印预览</button>
    </div>`;
  const info = `<div class="info-grid">
      <div><span class="text-muted">调拨单号</span><strong>${escapeHtml(o.transfer_no || '-')}</strong></div>
      <div><span class="text-muted">状态</span>${statusBadge(o.status)}</div>
      <div><span class="text-muted">源仓</span><strong>${escapeHtml(o.from_warehouse_name || '-')}</strong></div>
      <div><span class="text-muted">目标仓</span><strong>${escapeHtml(o.to_warehouse_name || '-')}</strong></div>
      <div><span class="text-muted">创建人</span><strong>${escapeHtml(o.created_by || '-')}</strong></div>
      <div><span class="text-muted">创建时间</span><strong>${escapeHtml(o.created_at || '-')}</strong></div>
      <div><span class="text-muted">确认时间</span><strong>${escapeHtml(o.confirmed_at || '-')}</strong></div>
      <div><span class="text-muted">备注</span><strong>${escapeHtml(o.remark || '-')}</strong></div>
    </div>`;
  const table = `<div class="table-wrap"><table class="detail-table">
      <thead><tr><th>商品</th><th>单位</th><th class="num">调拨数量</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
    <div class="detail-total">
      <div>明细项数：<strong>${items.length}</strong></div>
      <div style="font-size:18px">合计数量：<strong>${fmtNum(total)}</strong></div>
    </div>`;
  const links = docLinkBtn('库存流水', (rel.stock_logs_count || 0) + ' 条（按单号）', 'stock', { keyword: o.transfer_no || '' });
  return head + docSec('主表信息', info) + docSec('商品明细', table) +
    docSec('状态时间线', docTimelineHtml(d.timeline)) + docSec('关联单据', `<div class="doc-links">${links}</div>`);
}
function _bindTrDrawerFoot(panel, oid, d) {
  const foot = panel.querySelector('#drawerFoot');
  const status = d ? ((d.order && d.order.status) || d.status || null) : null;
  foot.innerHTML = _trFootHtml(status);
  const on = (id, fn) => { const el = foot.querySelector('#' + id); if (el) el.addEventListener('click', fn); };
  on('drClose', closeDrawer);
  on('drConfirm', () => confirmDialog('确定确认调拨？将从源仓扣减库存并增加到目标仓（不重算成本）。', async () => {
    try {
      await api('/api/stock_transfers/' + oid + '/confirm', 'POST');
      toast('调拨成功');
    } catch (e) {
      toast('调拨失败：' + (e.message || '请稍后重试'), 'error');
    }
    if (typeof _listRefreshers.stock_transfers === 'function') _listRefreshers.stock_transfers();
    openTransferDrawer(oid);
  }));
  on('drCancel', () => confirmDialog('确定取消调拨单？', async () => {
    try {
      await api('/api/stock_transfers/' + oid + '/cancel', 'POST');
      toast('调拨单已取消');
    } catch (e) {
      toast('取消失败：' + (e.message || '请稍后重试'), 'error');
    }
    if (typeof _listRefreshers.stock_transfers === 'function') _listRefreshers.stock_transfers();
    openTransferDrawer(oid);
  }));
  on('drPrint', () => printTransferOrder(oid));
  on('drDel', () => confirmDialog('确定删除该调拨单？删除后不可恢复。', async () => {
    try {
      await api('/api/stock_transfers/' + oid, 'DELETE');
      toast('删除成功');
      closeDrawer();
    } catch (e) {
      toast('删除失败：' + (e.message || '请稍后重试'), 'error');
      openTransferDrawer(oid);
    }
    if (typeof _listRefreshers.stock_transfers === 'function') _listRefreshers.stock_transfers();
  }));
}
async function openTransferDrawer(oid) {
  const seq = _nextDrawerSeq();
  openDrawer({
    title: '调拨单详情', wide: true,
    body: '<div class="empty">' + UI_TEXT.loading + '</div>',
    foot: '<button type="button" class="btn" id="drClose">关闭</button>',
    onMount: (panel) => {
      const b = panel.querySelector('#drClose'); if (b) b.addEventListener('click', closeDrawer);
    }
  });
  try {
    const d = await api('/api/stock_transfers/' + oid + '/full');
    if (!_isCurrentDrawer(seq)) return;
    const panel = _ensureDrawer().panel;
    const body = panel.querySelector('#drawerBody');
    body.innerHTML = _trDetailBodyHtml(d);
    body.scrollTop = 0;
    bindDocNav(body);
    docPrintPreviewBtn(() => printTransferOrder(oid));
    _bindTrDrawerFoot(panel, oid, d);
  } catch (e) {
    if (!_isCurrentDrawer(seq)) return;
    const panel = _ensureDrawer().panel;
    const body = panel.querySelector('#drawerBody');
    body.innerHTML = `<div class="empty">详情加载失败：${escapeHtml(e.message || '请稍后重试')}</div>`;
    _bindTrDrawerFoot(panel, oid, null);
  }
}

async function renderStockTransfers() {
  const q = Object.assign({}, _navQuery);
  const [probe, whs] = await Promise.all([api('/api/stock_transfers?limit=1&offset=0'), api('/api/warehouses')]);
  const renderRows = (data, err) => {
    if (err) return `<tr><td colspan="6" class="empty">加载失败：${escapeHtml(err)}</td></tr>`;
    return data.length ? data.map(o => `<tr class="row-click" data-row-id="${o.id}" tabindex="0" title="点击查看详情">
      <td>${escapeHtml(o.transfer_no)}</td>
      <td>${escapeHtml(o.from_warehouse_name || '-')}</td>
      <td>${escapeHtml(o.to_warehouse_name || '-')}</td>
      <td class="num">${fmtNum(o.total_qty)}</td>
      <td>${statusBadge(o.status)}</td>
      <td><button class="btn-link" data-act="view" data-id="${o.id}">详情</button>
        ${o.status === '待确认' && roleCan('transfers.confirm') ? `<button class="btn-link" data-act="confirm" data-id="${o.id}">确认</button>` : ''}
        ${o.status === '待确认' && roleCan('transfers.cancel') ? `<button class="btn-link danger" data-act="cancel" data-id="${o.id}">取消</button>` : ''}
        ${isAdminRole() && o.status !== '已调拨' ? `<button class="btn-link danger" data-act="del" data-id="${o.id}">删除</button>` : ''}
      </td>
    </tr>`).join('') : '<tr><td colspan="6" class="empty">暂无调拨单</td></tr>';
  };
  $('#content').innerHTML = `<div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="strSearch" placeholder="搜索调拨单号/仓库">
          <select class="input" id="strStatus">
            <option value="">全部状态</option>
            <option value="待确认">待确认</option>
            <option value="已调拨">已调拨</option>
            <option value="已取消">已取消</option>
          </select>
          <button class="btn btn-primary" id="strSearchBtn">查询</button>
        </div>
        <div class="toolbar-right"><button class="btn btn-primary${roleCan('transfers.create') ? '' : ' hidden'}" id="strAdd">+ 新建调拨单</button></div>
      </div>
      <div class="table-wrap list-scroll"><table class="table">
        <thead><tr><th>调拨单号</th><th>源仓</th><th>目标仓</th><th class="num">合计数量</th><th>状态</th><th style="width:220px">操作</th></tr></thead>
        <tbody id="strTbody">${loadingRow(6)}</tbody></table></div>
      ${pagerHtml()}
    </div>`;

  let pager = null;
  const reloadList = (reset) => { if (pager) pager.reload(reset); };
  const bind = () => {
    const tb = $('#strTbody'); if (!tb) return;
    $$('[data-act]', tb).forEach(btn => btn.addEventListener('click', async (ev) => {
      ev.stopPropagation();
      const id = Number(btn.dataset.id), act = btn.dataset.act;
      if (act === 'view') openTransferDrawer(id);
      else if (act === 'confirm') confirmDialog('确定确认调拨？将从源仓扣减库存并增加到目标仓（不重算成本）。', async () => {
        try { await api('/api/stock_transfers/' + id + '/confirm', 'POST'); toast('调拨成功'); }
        catch (e) { toast('调拨失败：' + (e.message || '请稍后重试'), 'error'); }
        reloadList(false);
      });
      else if (act === 'cancel') confirmDialog('确定取消调拨单？', async () => {
        try { await api('/api/stock_transfers/' + id + '/cancel', 'POST'); toast('调拨单已取消'); }
        catch (e) { toast('取消失败：' + (e.message || '请稍后重试'), 'error'); }
        reloadList(false);
      });
      else confirmDialog('确定删除该调拨单？删除后不可恢复。', async () => {
        try { await api('/api/stock_transfers/' + id, 'DELETE'); toast('删除成功'); }
        catch (e) { toast('删除失败：' + (e.message || '请稍后重试'), 'error'); }
        reloadList(false);
      });
    }));
    $$('tr[data-row-id]', tb).forEach(tr => {
      tr.addEventListener('click', (ev) => {
        if (ev.target.closest('[data-act]')) return;
        openTransferDrawer(Number(tr.dataset.rowId));
      });
      tr.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter' && !(ev.target.closest && ev.target.closest('[data-act]'))) {
          ev.preventDefault(); openTransferDrawer(Number(tr.dataset.rowId));
        }
      });
    });
  };
  $('#strSearchBtn').addEventListener('click', () => reloadList(true));
  $('#strSearch').addEventListener('keydown', e => { if (e.key === 'Enter') reloadList(true); });
  $('#strStatus').addEventListener('change', () => reloadList(true));
  $('#strAdd').addEventListener('click', () => openTransferCreateModal(whs));
  // P17-A：接受通知/我的待办下钻携带的 status 筛选参数
  if (q.status && $$('#strStatus option').some(o => o.value === q.status)) $('#strStatus').value = q.status;
  const fetchPage = (offset, limit) => api('/api/stock_transfers?keyword=' + encodeURIComponent($('#strSearch').value.trim()) +
    '&status=' + encodeURIComponent($('#strStatus').value) + '&limit=' + limit + '&offset=' + offset);
  pager = bindListPager($('#content'), fetchPage, (rows, err) => {
    const tb = $('#strTbody'); if (tb) { tb.innerHTML = renderRows(rows, err); bind(); }
  });
  _listRefreshers.stock_transfers = () => reloadList(false);
  pager.reload(true);
}

async function openTransferCreateModal(whs) {
  if (!whs || whs.length < 2) { toast('至少需要两个仓库才能创建调拨单', 'error'); return; }
  const defaultFrom = whs[0].id;
  const defaultTo = (whs.find(w => w.id !== defaultFrom) || whs[1]).id;
  let products = [];
  try { products = await api('/api/products?warehouse_id=' + defaultFrom); } catch (e) { return; }
  if (!products.length) { toast('请先添加商品', 'error'); return; }
  let prodMap = {};
  const setProducts = (list) => { products = list || []; prodMap = {}; products.forEach(p => { prodMap[p.id] = p; }); };
  setProducts(products);
  const stockOf = (p) => (p && p.warehouse_stock != null) ? p.warehouse_stock : ((p && p.stock) || 0);
  const productOptionsHtml = (selectedId) => products.map(p => `<option value="${p.id}" ${String(p.id) === String(selectedId) ? 'selected' : ''}>${escapeHtml(p.code)} ${escapeHtml(p.name)}（源仓库存 ${stockOf(p)}）</option>`).join('');
  openModal('新建库存调拨单', `
    <div class="form-row">
      <div class="form-group"><label>源仓 *</label>
        <select class="input" id="trFrom">${whs.map(w => `<option value="${w.id}" ${w.id === defaultFrom ? 'selected' : ''}>${escapeHtml(w.name)}</option>`).join('')}</select></div>
      <div class="form-group"><label>目标仓 *</label>
        <select class="input" id="trTo">${whs.map(w => `<option value="${w.id}" ${w.id === defaultTo ? 'selected' : ''}>${escapeHtml(w.name)}</option>`).join('')}</select></div>
    </div>
    <div class="form-group"><label>调拨商品 * <span class="text-muted" style="font-weight:400">（选择商品显示源仓库存；数量必须为大于 0 的整数；Enter 下一字段或新增行）</span></label>
      <table class="table items-table">
        <thead><tr><th>商品</th><th style="width:140px">调拨数量</th><th style="width:80px">操作</th></tr></thead>
        <tbody id="trItems"></tbody>
      </table>
      <button type="button" class="btn btn-sm" id="trAddItem">+ 添加商品</button>
    </div>
    <div class="form-hint warn-box hidden" id="trWarnings"></div>
    <div class="form-row">
      <div class="form-group"><label>调拨汇总</label>
        <div class="calc-lines">
          <div class="calc-line"><span>商品项数</span><strong id="trItemCount">0</strong></div>
          <div class="calc-line"><span>合计数量（各商品数量之和）</span><strong id="trTotalQty">0</strong></div>
        </div></div>
      <div class="form-group"><label>备注</label><input class="input" id="trRemark" placeholder="选填"></div>
    </div>`,
    `<button class="btn" id="trCancel">取消</button>
     <button class="btn" id="trSubmit">保存</button>
     <button class="btn btn-primary" id="trSubmitConfirm">保存并确认</button>`, '940px');

  const tbody = $('#trItems');
  const rowProduct = (tr) => { const sel = tr.querySelector('.item-product'); return (sel && sel.value) ? prodMap[sel.value] : null; };
  const updateRow = (tr) => {
    const p = rowProduct(tr);
    const hint = tr.querySelector('.item-stock');
    if (!hint) return;
    const qty = parseInt(tr.querySelector('.item-qty').value, 10) || 0;
    if (!p) { hint.className = 'item-stock'; hint.textContent = '选择商品后显示源仓库存'; return; }
    const st = stockOf(p);
    if (qty > st) { hint.className = 'item-stock danger'; hint.textContent = `源仓库存 ${st} · 库存不足（需 ${qty}）`; }
    else { hint.className = 'item-stock'; hint.textContent = `源仓库存 ${st}`; }
  };
  const calc = () => {
    let totalQty = 0, itemCount = 0;
    const msgs = [];
    tbody.querySelectorAll('tr').forEach(tr => {
      const p = rowProduct(tr);
      const qty = parseInt(tr.querySelector('.item-qty').value, 10) || 0;
      updateRow(tr);
      if (p) {
        itemCount += 1;
        totalQty += qty;
        const st = stockOf(p);
        if (qty > st) msgs.push(`库存不足：${p.name} 需 ${qty}，源仓可用 ${st}`);
      }
    });
    $('#trItemCount').textContent = itemCount;
    $('#trTotalQty').textContent = fmtNum(totalQty);
    const w = $('#trWarnings');
    if (msgs.length) {
      w.className = 'form-hint warn-box';
      w.innerHTML = '<div>提交前提示（最终以后端校验为准）：</div><ul>' + msgs.map(m => `<li>${escapeHtml(m)}</li>`).join('') + '</ul>';
    } else { w.className = 'form-hint warn-box hidden'; w.innerHTML = ''; }
  };
  const bindRow = (tr) => {
    tr.querySelector('.item-product').addEventListener('change', calc);
    tr.querySelector('.item-qty').addEventListener('input', calc);
    tr.querySelector('.item-del').addEventListener('click', () => { tr.remove(); calc(); });
  };
  const addRow = (focus) => {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td><select class="input item-product"><option value="">-- 选择商品 --</option>${productOptionsHtml('')}</select><div class="item-stock">选择商品后显示源仓库存</div></td>
      <td><input type="number" class="input item-qty" value="1" min="1" step="1"></td>
      <td><button type="button" class="btn btn-sm btn-danger item-del">删除</button></td>`;
    tbody.appendChild(tr);
    bindRow(tr);
    if (focus) tr.querySelector('.item-product').focus();
    calc();
  };
  addRow(true);
  $('#trAddItem').addEventListener('click', () => addRow(true));
  $('#trFrom').addEventListener('change', async () => {
    const wid = parseInt($('#trFrom').value, 10);
    if (parseInt($('#trTo').value, 10) === wid) {
      const other = whs.find(w => w.id !== wid);
      if (other) $('#trTo').value = String(other.id);
    }
    if (!wid) return;
    try {
      const list = await api('/api/products?warehouse_id=' + wid);
      setProducts(list);
      tbody.querySelectorAll('tr').forEach(tr => {
        const sel = tr.querySelector('.item-product');
        const cur = sel.value;
        sel.innerHTML = '<option value="">-- 选择商品 --</option>' + productOptionsHtml(cur);
      });
      calc();
    } catch (e) { /* api() 已提示 */ }
  });
  $('#trRemark').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); $('#trSubmitConfirm').click(); } });
  $('#modalBody').onkeydown = (e) => {
    if (e.key !== 'Enter') return;
    const t = e.target;
    if (!t || !t.tagName) return;
    if (t.tagName === 'TEXTAREA' || t.tagName === 'BUTTON') return;
    e.preventDefault();
    const tr = t.closest('tr');
    if (tr && t.classList.contains('item-qty')) {
      const rows = Array.from(tbody.querySelectorAll('tr'));
      const idx = rows.indexOf(tr);
      if (idx === rows.length - 1) addRow(true);
      else rows[idx + 1].querySelector('.item-product').focus();
      return;
    }
    const focusables = Array.from($('#modalBody').querySelectorAll('input:not([type=hidden]):not([disabled]), select:not([disabled])')).filter(el => el.offsetParent !== null);
    const i = focusables.indexOf(t);
    if (i >= 0 && i < focusables.length - 1) focusables[i + 1].focus();
    else { const b = $('#trSubmit'); if (b) b.focus(); }
  };
  const submitTransfer = async (andConfirm) => {
    const from_wid = parseInt($('#trFrom').value, 10);
    const to_wid = parseInt($('#trTo').value, 10);
    if (!from_wid || !to_wid) { toast('请选择源仓和目标仓', 'error'); return; }
    if (from_wid === to_wid) { toast('源仓和目标仓不能相同', 'error'); return; }
    const items = [];
    let errMsg = '';
    tbody.querySelectorAll('tr').forEach(tr => {
      if (errMsg) return;
      const pid = parseInt(tr.querySelector('.item-product').value, 10);
      if (!pid) return;
      const raw = tr.querySelector('.item-qty').value;
      const qty = Number(raw);
      if (raw === '' || !Number.isInteger(qty) || qty <= 0) { errMsg = '调拨数量必须为大于 0 的整数'; return; }
      items.push({ product_id: pid, qty });
    });
    if (errMsg) { toast(errMsg, 'error'); return; }
    if (!items.length) { toast('请添加调拨商品', 'error'); return; }
    let res;
    try {
      res = await api('/api/stock_transfers', 'POST', { from_warehouse_id: from_wid, to_warehouse_id: to_wid, remark: $('#trRemark').value.trim(), items });
    } catch (e) { return; }
    closeModal();
    toast('调拨单创建成功：' + res.transfer_no);
    if (andConfirm) {
      try {
        await api('/api/stock_transfers/' + res.id + '/confirm', 'POST');
        toast('调拨单已创建并调拨：' + res.transfer_no);
      } catch (e) {
        toast('订单已创建，但确认失败：' + (e.message || '请稍后重试') + '；调拨单仍为待确认', 'error');
      }
    }
    renderStockTransfers();
  };
  $('#trCancel').addEventListener('click', closeModal);
  $('#trSubmit').addEventListener('click', () => submitTransfer(false));
  $('#trSubmitConfirm').addEventListener('click', () => submitTransfer(true));
}

function _ckFootHtml(status) {
  if (!status) return '<button type="button" class="btn" id="drClose">关闭</button>';
  const btns = [];
  if (status === '待确认' && roleCan('checks.confirm')) {
    btns.push('<button type="button" class="btn btn-primary" id="drConfirm">确认盘点</button>');
  }
  if (status === '待确认' && roleCan('checks.cancel')) {
    btns.push('<button type="button" class="btn btn-danger" id="drCancel">取消盘点</button>');
  }
  if (isAdminRole() && status !== '已确认') btns.push('<button type="button" class="btn btn-danger" id="drDel">删除</button>');
  btns.push('<button type="button" class="btn" id="drPrint">打印预览</button>');
  btns.push('<button type="button" class="btn" id="drClose">关闭</button>');
  return btns.join('');
}
function _ckDetailBodyHtml(d) {
  const o = d.order || {}, items = d.items || [];
  let gain = 0, loss = 0;
  const rows = items.length ? items.map(it => {
    const diff = Number(it.diff_qty) || 0;
    if (diff > 0) gain += diff; else if (diff < 0) loss += -diff;
    const cls = diff > 0 ? 'text-success' : (diff < 0 ? 'text-danger' : 'text-muted');
    const txt = diff > 0 ? '+' + diff : String(diff);
    return `<tr>
      <td><div class="doc-prod-cell">${docThumbHtml(it)}<div class="doc-prod-name">
        <strong>${escapeHtml(it.product_name || '-')}</strong>
        <small>${escapeHtml(it.product_code || '-')}</small>
      </div></div></td>
      <td>${escapeHtml(it.unit || '-')}</td>
      <td class="num">${fmtNum(it.system_qty)}</td>
      <td class="num">${fmtNum(it.actual_qty)}</td>
      <td class="num ${cls}">${txt}</td>
    </tr>`;
  }).join('') : '<tr><td colspan="5" class="empty">暂无明细</td></tr>';
  const rel = d.related || {};
  const head = `<div class="doc-head-card">
      <div class="doc-head-main"><span class="doc-head-no">${escapeHtml(o.check_no || '-')}</span>
        ${statusBadge(o.status)}<span class="doc-head-sub">${escapeHtml(o.warehouse_name || '-')} · ${escapeHtml(o.created_at || '-')}</span></div>
      <button type="button" class="btn btn-sm doc-print-preview" id="docPrintPreview">打印预览</button>
    </div>`;
  const info = `<div class="info-grid">
      <div><span class="text-muted">盘点单号</span><strong>${escapeHtml(o.check_no || '-')}</strong></div>
      <div><span class="text-muted">状态</span>${statusBadge(o.status)}</div>
      <div><span class="text-muted">盘点仓库</span><strong>${escapeHtml(o.warehouse_name || '-')}</strong></div>
      <div><span class="text-muted">创建人</span><strong>${escapeHtml(o.created_by || '-')}</strong></div>
      <div><span class="text-muted">创建时间</span><strong>${escapeHtml(o.created_at || '-')}</strong></div>
      <div><span class="text-muted">确认时间</span><strong>${escapeHtml(o.confirmed_at || '-')}</strong></div>
      <div><span class="text-muted">备注</span><strong>${escapeHtml(o.remark || '-')}</strong></div>
    </div>`;
  const table = `<div class="table-wrap"><table class="detail-table">
      <thead><tr><th>商品</th><th>单位</th><th class="num">账面数量</th><th class="num">实盘数量</th><th class="num">差异</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
    <div class="detail-total">
      <div>盘盈合计：<strong class="text-success">+${gain}</strong></div>
      <div>盘亏合计：<strong class="text-danger">-${loss}</strong></div>
      <div style="font-size:18px">净差异：<strong>${(gain - loss) > 0 ? '+' + (gain - loss) : (gain - loss)}</strong></div>
    </div>`;
  const links = docLinkBtn('库存流水', (rel.stock_logs_count || 0) + ' 条（按单号）', 'stock', { keyword: o.check_no || '' });
  return head + docSec('主表信息', info) + docSec('商品明细', table) +
    docSec('状态时间线', docTimelineHtml(d.timeline)) + docSec('关联单据', `<div class="doc-links">${links}</div>`);
}
function _bindCkDrawerFoot(panel, oid, d) {
  const foot = panel.querySelector('#drawerFoot');
  const status = d ? ((d.order && d.order.status) || d.status || null) : null;
  foot.innerHTML = _ckFootHtml(status);
  const on = (id, fn) => { const el = foot.querySelector('#' + id); if (el) el.addEventListener('click', fn); };
  on('drClose', closeDrawer);
  on('drConfirm', () => confirmDialog('确定确认盘点？将按差异调整库存（盘盈增加、盘亏扣减），不修改成本价。', async () => {
    try {
      await api('/api/stock_check_orders/' + oid + '/confirm', 'POST');
      toast('盘点确认成功');
    } catch (e) {
      toast('盘点确认失败：' + (e.message || '请稍后重试'), 'error');
    }
    if (typeof _listRefreshers.stock_check === 'function') _listRefreshers.stock_check();
    openCheckDrawer(oid);
  }));
  on('drCancel', () => confirmDialog('确定取消盘点单？', async () => {
    try {
      await api('/api/stock_check_orders/' + oid + '/cancel', 'POST');
      toast('盘点单已取消');
    } catch (e) {
      toast('取消失败：' + (e.message || '请稍后重试'), 'error');
    }
    if (typeof _listRefreshers.stock_check === 'function') _listRefreshers.stock_check();
    openCheckDrawer(oid);
  }));
  on('drPrint', () => printCheckOrder(oid));
  on('drDel', () => confirmDialog('确定删除该盘点单？删除后不可恢复。', async () => {
    try {
      await api('/api/stock_check_orders/' + oid, 'DELETE');
      toast('删除成功');
      closeDrawer();
    } catch (e) {
      toast('删除失败：' + (e.message || '请稍后重试'), 'error');
      openCheckDrawer(oid);
    }
    if (typeof _listRefreshers.stock_check === 'function') _listRefreshers.stock_check();
  }));
}
async function openCheckDrawer(oid) {
  const seq = _nextDrawerSeq();
  openDrawer({
    title: '盘点单详情', wide: true,
    body: '<div class="empty">' + UI_TEXT.loading + '</div>',
    foot: '<button type="button" class="btn" id="drClose">关闭</button>',
    onMount: (panel) => {
      const b = panel.querySelector('#drClose'); if (b) b.addEventListener('click', closeDrawer);
    }
  });
  try {
    const d = await api('/api/stock_check_orders/' + oid + '/full');
    if (!_isCurrentDrawer(seq)) return;
    const panel = _ensureDrawer().panel;
    const body = panel.querySelector('#drawerBody');
    body.innerHTML = _ckDetailBodyHtml(d);
    body.scrollTop = 0;
    bindDocNav(body);
    docPrintPreviewBtn(() => printCheckOrder(oid));
    _bindCkDrawerFoot(panel, oid, d);
  } catch (e) {
    if (!_isCurrentDrawer(seq)) return;
    const panel = _ensureDrawer().panel;
    const body = panel.querySelector('#drawerBody');
    body.innerHTML = `<div class="empty">详情加载失败：${escapeHtml(e.message || '请稍后重试')}</div>`;
    _bindCkDrawerFoot(panel, oid, null);
  }
}

async function renderStockCheck() {
  const q = Object.assign({}, _navQuery);
  const [probe, whs] = await Promise.all([api('/api/stock_check_orders?limit=1&offset=0'), api('/api/warehouses')]);
  const renderRows = (data, err) => {
    if (err) return `<tr><td colspan="7" class="empty">加载失败：${escapeHtml(err)}</td></tr>`;
    return data.length ? data.map(o => `<tr class="row-click" data-row-id="${o.id}" tabindex="0" title="点击查看详情">
      <td>${escapeHtml(o.check_no)}</td>
      <td>${escapeHtml(o.warehouse_name || '-')}</td>
      <td class="num">${fmtNum(o.item_count)}</td>
      <td class="num">${fmtNum(o.gain_qty)}</td>
      <td class="num">${fmtNum(o.loss_qty)}</td>
      <td>${statusBadge(o.status)}</td>
      <td><button class="btn-link" data-act="view" data-id="${o.id}">详情</button>
        ${o.status === '待确认' && roleCan('checks.confirm') ? `<button class="btn-link" data-act="confirm" data-id="${o.id}">确认</button>` : ''}
        ${o.status === '待确认' && roleCan('checks.cancel') ? `<button class="btn-link danger" data-act="cancel" data-id="${o.id}">取消</button>` : ''}
        ${isAdminRole() && o.status !== '已确认' ? `<button class="btn-link danger" data-act="del" data-id="${o.id}">删除</button>` : ''}
      </td>
    </tr>`).join('') : '<tr><td colspan="7" class="empty">暂无盘点单</td></tr>';
  };
  $('#content').innerHTML = `<div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="sckSearch" placeholder="搜索盘点单号/仓库">
          <select class="input" id="sckStatus">
            <option value="">全部状态</option>
            <option value="待确认">待确认</option>
            <option value="已确认">已确认</option>
            <option value="已取消">已取消</option>
          </select>
          <select class="input" id="sckWh"><option value="">全部仓库</option>${whs.map(w => `<option value="${w.id}">${escapeHtml(w.name)}</option>`).join('')}</select>
          <button class="btn btn-primary" id="sckSearchBtn">查询</button>
        </div>
        <div class="toolbar-right"><button class="btn btn-primary${roleCan('checks.create') ? '' : ' hidden'}" id="sckAdd">+ 新建盘点单</button></div>
      </div>
      <div class="table-wrap list-scroll"><table class="table">
        <thead><tr><th>盘点单号</th><th>仓库</th><th class="num">明细数</th><th class="num">盘盈</th><th class="num">盘亏</th><th>状态</th><th style="width:220px">操作</th></tr></thead>
        <tbody id="sckTbody">${loadingRow(7)}</tbody></table></div>
      ${pagerHtml()}
    </div>`;

  let pager = null;
  const reloadList = (reset) => { if (pager) pager.reload(reset); };
  const bind = () => {
    const tb = $('#sckTbody'); if (!tb) return;
    $$('[data-act]', tb).forEach(btn => btn.addEventListener('click', async (ev) => {
      ev.stopPropagation();
      const id = Number(btn.dataset.id), act = btn.dataset.act;
      if (act === 'view') openCheckDrawer(id);
      else if (act === 'confirm') confirmDialog('确定确认盘点？将按差异调整库存（盘盈增加、盘亏扣减），不修改成本价。', async () => {
        try { await api('/api/stock_check_orders/' + id + '/confirm', 'POST'); toast('盘点确认成功'); }
        catch (e) { toast('盘点确认失败：' + (e.message || '请稍后重试'), 'error'); }
        reloadList(false);
      });
      else if (act === 'cancel') confirmDialog('确定取消盘点单？', async () => {
        try { await api('/api/stock_check_orders/' + id + '/cancel', 'POST'); toast('盘点单已取消'); }
        catch (e) { toast('取消失败：' + (e.message || '请稍后重试'), 'error'); }
        reloadList(false);
      });
      else confirmDialog('确定删除该盘点单？删除后不可恢复。', async () => {
        try { await api('/api/stock_check_orders/' + id, 'DELETE'); toast('删除成功'); }
        catch (e) { toast('删除失败：' + (e.message || '请稍后重试'), 'error'); }
        reloadList(false);
      });
    }));
    $$('tr[data-row-id]', tb).forEach(tr => {
      tr.addEventListener('click', (ev) => {
        if (ev.target.closest('[data-act]')) return;
        openCheckDrawer(Number(tr.dataset.rowId));
      });
      tr.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter' && !(ev.target.closest && ev.target.closest('[data-act]'))) {
          ev.preventDefault(); openCheckDrawer(Number(tr.dataset.rowId));
        }
      });
    });
  };
  $('#sckSearchBtn').addEventListener('click', () => reloadList(true));
  $('#sckSearch').addEventListener('keydown', e => { if (e.key === 'Enter') reloadList(true); });
  $('#sckStatus').addEventListener('change', () => reloadList(true));
  $('#sckWh').addEventListener('change', () => reloadList(true));
  $('#sckAdd').addEventListener('click', () => openCheckCreateModal(whs));
  if (q.status && $$('#sckStatus option').some(o => o.value === q.status)) $('#sckStatus').value = q.status;
  const fetchPage = (offset, limit) => api('/api/stock_check_orders?keyword=' + encodeURIComponent($('#sckSearch').value.trim()) +
    '&status=' + encodeURIComponent($('#sckStatus').value) + '&warehouse_id=' + encodeURIComponent($('#sckWh').value) +
    '&limit=' + limit + '&offset=' + offset);
  pager = bindListPager($('#content'), fetchPage, (rows, err) => {
    const tb = $('#sckTbody'); if (tb) { tb.innerHTML = renderRows(rows, err); bind(); }
  });
  _listRefreshers.stock_check = () => reloadList(false);
  pager.reload(true);
}

async function openCheckCreateModal(whs) {
  if (!whs || !whs.length) { toast('请先添加仓库', 'error'); return; }
  const wid0 = whs[0].id;
  let products = [];
  try { products = await api('/api/products?warehouse_id=' + wid0); } catch (e) { return; }
  if (!products.length) { toast('请先添加商品', 'error'); return; }
  openModal('新建库存盘点单', `
    <div class="form-row">
      <div class="form-group"><label>盘点仓库 *</label>
        <select class="input" id="ckWh">${whs.map(w => `<option value="${w.id}">${escapeHtml(w.name)}</option>`).join('')}</select></div>
      <div class="form-group"><label>备注</label><input class="input" id="ckRemark" placeholder="选填"></div>
    </div>
    <div class="form-group"><label>盘点明细 * <span class="text-muted" style="font-weight:400">（选仓后自动带出该仓商品与账面库存；录入实盘数量实时显示差异，实盘数量必须为不小于 0 的整数）</span></label>
      <div class="table-wrap" style="max-height:360px;overflow:auto">
        <table class="table items-table stock-check-table">
          <thead><tr><th>商品</th><th style="width:70px">单位</th><th class="num" style="width:100px">账面库存</th><th style="width:140px">实盘数量</th><th class="num" style="width:90px">差异</th></tr></thead>
          <tbody id="ckItems">${loadingRow(5)}</tbody>
        </table>
      </div>
    </div>
    <div class="calc-lines">
      <div class="calc-line"><span>盘点项数</span><strong id="ckItemCount">0</strong></div>
      <div class="calc-line"><span>盘盈合计（实盘 &gt; 账面）</span><strong id="ckGainQty" class="text-success">0</strong></div>
      <div class="calc-line"><span>盘亏合计（实盘 &lt; 账面）</span><strong id="ckLossQty" class="text-danger">0</strong></div>
      <div class="calc-line"><span>净差异</span><strong id="ckNetDiff">0</strong></div>
    </div>`,
    `<button class="btn" id="ckCancel">取消</button>
     <button class="btn" id="ckSubmit">保存</button>
     <button class="btn btn-primary" id="ckSubmitConfirm">保存并确认</button>`, '880px');

  const tbody = $('#ckItems');
  const calc = () => {
    let gain = 0, loss = 0, net = 0, cnt = 0;
    tbody.querySelectorAll('tr[data-pid]').forEach(tr => {
      const sys = parseInt(tr.dataset.system, 10) || 0;
      const raw = tr.querySelector('.item-actual').value;
      const actual = raw === '' ? NaN : Number(raw);
      const diffEl = tr.querySelector('.item-diff');
      if (!Number.isFinite(actual)) { diffEl.className = 'num item-diff text-danger'; diffEl.textContent = '-'; return; }
      const diff = actual - sys;
      cnt += 1; net += diff;
      if (diff > 0) gain += diff; else if (diff < 0) loss += -diff;
      diffEl.className = 'num item-diff ' + (diff > 0 ? 'text-success' : (diff < 0 ? 'text-danger' : 'text-muted'));
      diffEl.textContent = diff > 0 ? '+' + diff : String(diff);
    });
    $('#ckItemCount').textContent = cnt;
    $('#ckGainQty').textContent = '+' + gain;
    $('#ckLossQty').textContent = '-' + loss;
    $('#ckNetDiff').textContent = net > 0 ? '+' + net : String(net);
  };
  const setRows = (list) => {
    products = list || [];
    if (!products.length) { tbody.innerHTML = '<tr><td colspan="5" class="empty">该仓库暂无商品</td></tr>'; calc(); return; }
    tbody.innerHTML = products.map(p => {
      const sys = p.warehouse_stock != null ? p.warehouse_stock : (p.stock || 0);
      return `<tr data-pid="${p.id}" data-system="${sys}">
        <td>${escapeHtml(p.code)} ${escapeHtml(p.name)}</td>
        <td>${escapeHtml(p.unit || '-')}</td>
        <td class="num item-system">${fmtNum(sys)}</td>
        <td><input type="number" class="input item-actual" min="0" step="1" value="${sys}"></td>
        <td class="num item-diff text-muted">0</td></tr>`;
    }).join('');
    tbody.querySelectorAll('.item-actual').forEach(inp => {
      inp.addEventListener('input', calc);
      inp.addEventListener('keydown', e => {
        if (e.key !== 'Enter') return;
        e.preventDefault();
        const all = Array.from(tbody.querySelectorAll('.item-actual'));
        const idx = all.indexOf(inp);
        if (idx >= 0 && idx < all.length - 1) all[idx + 1].focus();
        else { const b = $('#ckSubmit'); if (b) b.focus(); }
      });
    });
    calc();
  };
  setRows(products);
  $('#ckWh').addEventListener('change', async () => {
    const wid = parseInt($('#ckWh').value, 10);
    if (!wid) return;
    try {
      const list = await api('/api/products?warehouse_id=' + wid);
      setRows(list);
    } catch (e) { /* api() 已提示 */ }
  });
  $('#ckRemark').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); $('#ckSubmitConfirm').click(); } });
  const submitCheck = async (andConfirm) => {
    const warehouse_id = parseInt($('#ckWh').value, 10);
    if (!warehouse_id) { toast('请选择盘点仓库', 'error'); return; }
    const items = [];
    let errMsg = '';
    tbody.querySelectorAll('tr[data-pid]').forEach(tr => {
      if (errMsg) return;
      const pid = parseInt(tr.dataset.pid, 10);
      const raw = tr.querySelector('.item-actual').value;
      const actual = Number(raw);
      const name = tr.children[0] ? tr.children[0].textContent.trim() : ('#' + pid);
      if (raw === '' || !Number.isInteger(actual)) { errMsg = '商品【' + name + '】实盘数量必须为整数'; return; }
      if (actual < 0) { errMsg = '商品【' + name + '】实盘数量不能小于 0'; return; }
      items.push({ product_id: pid, actual_qty: actual });
    });
    if (errMsg) { toast(errMsg, 'error'); return; }
    if (!items.length) { toast('该仓库暂无可盘点商品', 'error'); return; }
    let res;
    try {
      res = await api('/api/stock_check_orders', 'POST', { warehouse_id, remark: $('#ckRemark').value.trim(), items });
    } catch (e) { return; }
    closeModal();
    toast('盘点单创建成功：' + res.check_no);
    if (andConfirm) {
      try {
        await api('/api/stock_check_orders/' + res.id + '/confirm', 'POST');
        toast('盘点单已创建并确认：' + res.check_no);
      } catch (e) {
        toast('订单已创建，但确认失败：' + (e.message || '请稍后重试') + '；盘点单仍为待确认', 'error');
      }
    }
    renderStockCheck();
  };
  $('#ckCancel').addEventListener('click', closeModal);
  $('#ckSubmit').addEventListener('click', () => submitCheck(false));
  $('#ckSubmitConfirm').addEventListener('click', () => submitCheck(true));
}

/* ==================== P13-B 调拨/盘点打印预览（复用 buildPrintHTML/doPrint） ==================== */
async function printTransferOrder(oid) {
  const d = await api('/api/stock_transfers/' + oid + '/full');
  const o = d.order || {}, items = d.items || [];
  const html = buildPrintHTML({
    title: '库存调拨单', company: '', footer: '制单人：' + (o.created_by || ''),
    content: `<div class="info"><div><strong>单号：</strong>${escapeHtml(o.transfer_no || '')}</div>
        <div><strong>状态：</strong>${escapeHtml(o.status || '')}</div></div>
      <div class="info"><div><strong>源仓：</strong>${escapeHtml(o.from_warehouse_name || '')}</div>
        <div><strong>目标仓：</strong>${escapeHtml(o.to_warehouse_name || '')}</div></div>
      <table class="pt"><thead><tr><th style="width:50px">序号</th><th>商品编码</th><th>商品名称</th>
        <th>单位</th><th class="num">数量</th></tr></thead><tbody>
        ${items.map((it, i) => `<tr><td style="text-align:center">${i + 1}</td>
          <td>${escapeHtml(it.product_code || '')}</td><td>${escapeHtml(it.product_name || '')}</td>
          <td>${escapeHtml(it.unit || '')}</td><td class="num">${fmtNum(it.qty)}</td></tr>`).join('')}
      </tbody></table>`
  });
  doPrint(html);
}
async function printCheckOrder(oid) {
  const d = await api('/api/stock_check_orders/' + oid + '/full');
  const o = d.order || {}, items = d.items || [];
  const html = buildPrintHTML({
    title: '库存盘点单', company: '', footer: '制单人：' + (o.created_by || ''),
    content: `<div class="info"><div><strong>单号：</strong>${escapeHtml(o.check_no || '')}</div>
        <div><strong>状态：</strong>${escapeHtml(o.status || '')}</div></div>
      <div class="info"><div><strong>仓库：</strong>${escapeHtml(o.warehouse_name || '')}</div>
        <div><strong>日期：</strong>${escapeHtml(o.created_at || '')}</div></div>
      <table class="pt"><thead><tr><th style="width:50px">序号</th><th>商品</th><th class="num">账面</th>
        <th class="num">实盘</th><th class="num">差异</th></tr></thead><tbody>
        ${items.map((it, i) => `<tr><td style="text-align:center">${i + 1}</td>
          <td>${escapeHtml(it.product_code || '')} ${escapeHtml(it.product_name || '')}</td>
          <td class="num">${fmtNum(it.system_qty)}</td><td class="num">${fmtNum(it.actual_qty)}</td>
          <td class="num">${Number(it.diff_qty) > 0 ? '+' : ''}${fmtNum(it.diff_qty)}</td></tr>`).join('')}
      </tbody></table>`
  });
  doPrint(html);
}
