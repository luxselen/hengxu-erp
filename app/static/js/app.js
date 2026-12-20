/* ============================================================
   ERP 系统 - 前端业务模块（P10 第一阶段拆分后保留）
   加载顺序：core.js → dashboard.js → stock_orders.js → app.js
   包含：PAGES 路由表、AI 智能开单、商品/仓库/分类/客户/供应商、
        销售/采购订单、应收/应付、回款/付款、资金账户、利润分析、
        库存流水、操作日志、员工/用户、发票、凭证、数据导入、
        备份恢复、客户对账单、打印模板与打印工具、AI 设置、
        演示数据、开放接口
   ============================================================ */

/* ==================== 路由 ==================== */
const PAGES = {
  dashboard:    renderDashboard,
  analytics:    renderAnalytics,
  products:     renderProducts,
  categories:   renderCategories,
  warehouses:   renderWarehouses,
  customers:    renderCustomers,
  suppliers:    renderSuppliers,
  sales:        renderSales,
  purchase:     renderPurchase,
  receivables:  renderReceivables,
  payables:     renderPayables,
  receipts:     renderReceipts,
  payments:     renderPayments,
  fund:         renderFund,
  profit:       renderProfit,
  stock:        renderStock,
  stock_transfers: renderStockTransfers,
  stock_check:  renderStockCheck,
  employees:    renderEmployees,
  users:        renderUsers,
  invoices_in:  () => renderInvoices('进项'),
  invoices_out: () => renderInvoices('销项'),
  vouchers:     renderVouchers,
  statements:   renderStatements,
  data_import:  renderDataImport,
  backup:       renderBackup,
  print_tpl:    renderPrintTemplates,
  ai_settings:  renderAISettings,
  demo:         renderDemo,
  openapi:      renderOpenAPI,
  op_logs:      renderOpLogs
};

/* ==================== P12-D 数据可视化块（原生 HTML/CSS，可下钻，无第三方图表库） ==================== */
function anaStockHealthHtml(d) {
  const v = d || {};
  if (v.scope === 'low_stock_only') {
    return `<div class="card ana-card" id="stockHealthBlock">
    <div class="ana-head">
      <div class="ana-title">库存健康度（只读低库存计数）</div>
      <button type="button" class="btn-link" id="anaStockAll">查看全部流水 →</button>
    </div>
    <div class="ana-stock-grid">
      <div class="ana-stat" id="anaLowStock" role="button" tabindex="0" title="低库存商品数（库存 ≤ 安全库存）：${v.low_stock_count || 0} 个，点击查看商品列表">
        <div class="ana-stat-label">低库存商品</div>
        <div class="ana-stat-val ${v.low_stock_count ? 'warn' : ''}">${v.low_stock_count || 0}</div>
        <div class="ana-stat-sub">库存 ≤ 安全库存 · 点击查看商品</div>
      </div>
    </div>
    <div class="ana-basis">当前角色仅可查看低库存商品数量（不含库存金额/成本/流水明细）</div>
  </div>`;
  }
  return `<div class="card ana-card" id="stockHealthBlock">
    <div class="ana-head">
      <div class="ana-title">库存健康度</div>
      <button type="button" class="btn-link" id="anaStockAll">查看全部流水 →</button>
    </div>
    <div class="ana-stock-grid">
      <div class="ana-stat" id="anaLowStock" role="button" tabindex="0" title="低库存商品数（库存 ≤ 安全库存）：${v.low_stock_count || 0} 个，点击查看商品列表">
        <div class="ana-stat-label">低库存商品</div>
        <div class="ana-stat-val ${v.low_stock_count ? 'warn' : ''}">${v.low_stock_count || 0}</div>
        <div class="ana-stat-sub">库存 ≤ 安全库存 · 点击查看商品</div>
      </div>
      <div class="ana-stat" id="anaStockMismatch" role="button" tabindex="0" title="总库存与分仓合计不一致的商品数：${v.stock_mismatch_count || 0} 个，点击查看说明">
        <div class="ana-stat-label">库存对账异常</div>
        <div class="ana-stat-val ${v.stock_mismatch_count ? 'danger' : ''}">${v.stock_mismatch_count || 0}</div>
        <div class="ana-stat-sub">总库存 ≠ 分仓合计 · 点击查看说明</div>
      </div>
      <div class="ana-stat" id="anaStockLogs" role="button" tabindex="0" title="近 6 月库存流水 ${v.stock_logs_6m || 0} 条 / 调拨 ${v.transfers_6m || 0} 单 / 盘点 ${v.checks_6m || 0} 单，点击查看月度分布">
        <div class="ana-stat-label">近 6 月库存动态</div>
        <div class="ana-stat-val primary">${v.stock_logs_6m || 0}</div>
        <div class="ana-stat-sub">流水 ${v.stock_logs_6m || 0} · 调拨 ${v.transfers_6m || 0} · 盘点 ${v.checks_6m || 0}</div>
      </div>
    </div>
  </div>`;
}

function anaSalesHealthHtml(d) {
  const v = d || {};
  const selfScope = v.scope === 'self';
  const trend = Array.isArray(v.trend) ? v.trend : [];
  const maxVal = Math.max(0, ...trend.map(t => Math.max(Number(t.sales) || 0, selfScope ? 0 : (Number(t.profit) || 0))));
  const hasData = maxVal > 0;
  const cols = trend.map(t => {
    const sales = Number(t.sales) || 0, profit = selfScope ? 0 : (Number(t.profit) || 0);
    const hs = sales > 0 ? Math.max(sales / maxVal * 100, 2) : 0;
    const hp = profit > 0 ? Math.max(profit / maxVal * 100, 2) : 0;
    const tip = selfScope
      ? `${t.month}：销售额 ${fmtMoney(sales)} · 回款 ${fmtMoney(t.receipt || 0)} · 订单 ${t.orders || 0} 笔（点击查看该月销售单）`
      : `${t.month}：销售额 ${fmtMoney(sales)} · 毛利 ${fmtMoney(profit)} · 回款 ${fmtMoney(t.receipt || 0)} · 订单 ${t.orders || 0} 笔（点击查看该月销售单）`;
    const profitBar = selfScope ? '' : (profit > 0
      ? `<div class="ana-bar ana-bar-profit" style="height:${hp.toFixed(2)}%"></div>`
      : '<div class="ana-bar ana-bar-profit zero" style="height:2px"></div>');
    return `<div class="ana-col" data-month="${escapeHtml(t.month || '')}" title="${escapeHtml(tip)}" tabindex="0" role="button" aria-label="${escapeHtml(tip)}">
      <div class="ana-col-bars">
        ${sales > 0 ? `<div class="ana-bar ana-bar-sales" style="height:${hs.toFixed(2)}%"></div>` : '<div class="ana-bar ana-bar-sales zero" style="height:2px"></div>'}
        ${profitBar}
      </div>
      <div class="ana-col-label">${escapeHtml(String(t.month || '').slice(5))}月</div>
    </div>`;
  }).join('');
  const layers = v.customer_layers || {};
  const totals = v.totals || {};
  const legend = selfScope
    ? '<span><i style="background:var(--chart-sales)"></i>销售额</span>'
    : '<span><i style="background:var(--chart-sales)"></i>销售额</span><span><i style="background:var(--chart-profit)"></i>毛利</span>';
  const bottom = selfScope
    ? `<div class="ana-overdue-line">
      <span title="本人近 6 月合计销售额 / 回款 / 订单数">6 月合计：销售额 ${fmtMoney(totals.sales_6m || 0)} · 回款 ${fmtMoney(totals.receipt_6m || 0)} · 订单 ${totals.orders_6m || 0} 笔</span>
      <span>口径：仅本人 created_by 销售单/回款，不含毛利与全局数据</span>
    </div>`
    : `<div class="ana-overdue-line">
      <span title="客户 ABC 分层计数（与智能分析同口径，不含客户名）">客户分层：A ${layers.A || 0} 家 · B ${layers.B || 0} 家 · C ${layers.C || 0} 家</span>
      <span title="近 6 月合计销售额 / 毛利 / 回款">6 月合计：销售额 ${fmtMoney(totals.sales_6m || 0)} · 毛利 ${fmtMoney(totals.profit_6m || 0)} · 回款 ${fmtMoney(totals.receipt_6m || 0)}</span>
    </div>`;
  return `<div class="card ana-card" id="salesHealthBlock">
    <div class="ana-head">
      <div class="ana-title">${selfScope ? '近 6 月我的销售' : '近 6 月销售健康度'}</div>
      <div class="ana-legend">
        ${legend}
        <button type="button" class="btn-link" id="anaSalesAll">查看全部订单 →</button>
      </div>
    </div>
    ${hasData ? `<div class="ana-bar-chart">${cols}</div>`
      : '<div class="ana-empty">近 6 月暂无销售数据，<button type="button" class="btn-link" id="anaSalesEmptyAll">查看全部订单</button></div>'}
    ${bottom}
  </div>`;
}

function anaFinanceHealthHtml(d) {
  const v = d || {};
  const buckets = Array.isArray(v.buckets) ? v.buckets : ['0-30', '31-60', '61-90', '90+'];
  const hasRec = v.receivables !== undefined && v.receivables !== null;
  const hasPay = v.payables !== undefined && v.payables !== null;
  const renderSide = (side, label) => {
    const sec = v[side] || { buckets: [], total_count: 0, total_amount: 0 };
    const list = Array.isArray(sec.buckets) ? sec.buckets : [];
    const total = Math.max(1, sec.total_amount || 0);
    const hasData = (sec.total_count || 0) > 0;
    const segs = hasData ? buckets.map((b, i) => {
      const row = list.find(x => x.bucket === b) || { count: 0, amount: 0 };
      if (!row.count) return '';
      const pct = (row.amount || 0) / total * 100;
      const tip = `${label}账龄 ${b} 天：${row.count} 笔 · ${fmtMoney(row.amount)}（点击筛选）`;
      return `<div class="ana-fin-seg s${i}" style="width:${pct.toFixed(2)}%" role="button" tabindex="0"
        data-fin-side="${side}" data-aging="${b}" title="${escapeHtml(tip)}" aria-label="${escapeHtml(tip)}"></div>`;
    }).join('') : '';
    return `<div class="ana-fin-row">
      <div class="ana-fin-label">${label}</div>
      <div class="ana-fin-track">${hasData && segs ? segs : '<div class="ana-fin-seg empty" style="width:100%"></div>'}</div>
      <div class="ana-fin-summary" title="${label}合计：${sec.total_count || 0} 笔 · ${fmtMoney(sec.total_amount || 0)}">${hasData ? `${sec.total_count} 笔 · ${fmtMoney(sec.total_amount)}` : '暂无未结清'}</div>
    </div>`;
  };
  const od = v.overdue || {};
  const navOk = k => { try { return navAllowed(MENUS.find(m => m.key === k)); } catch (e) { return false; } };
  const links = (hasRec && navOk('receivables') ? '<button type="button" class="btn-link" id="anaRecAll">查看全部应收 →</button>' : '') +
    (hasPay && navOk('payables') ? '<button type="button" class="btn-link" id="anaPayAll">查看全部应付 →</button>' : '');
  const odSpans = (hasRec ? `<span title="已过到期日且尚有余额的应收笔数与金额">逾期应收：${od.receivable_count || 0} 笔 · ${fmtMoney(od.receivable_amount || 0)}</span>` : '') +
    (hasPay ? `<span title="已过到期日且尚有余额的应付笔数与金额">逾期应付：${od.payable_count || 0} 笔 · ${fmtMoney(od.payable_amount || 0)}</span>` : '');
  const title = v.scope === 'self' ? (hasRec ? '我的应收账龄健康度' : '我的应付账龄健康度') : '应收 / 应付账龄健康度';
  return `<div class="card ana-card" id="financeHealthBlock">
    <div class="ana-head">
      <div class="ana-title">${title}</div>
      <div class="ana-legend">
        ${links}
      </div>
    </div>
    ${hasRec ? renderSide('receivables', '应收') : ''}
    ${hasPay ? renderSide('payables', '应付') : ''}
    <div class="ana-overdue-line">
      ${odSpans}
      <span>分段口径：按创建日期距今天数（0-30 / 31-60 / 61-90 / 90+）</span>
    </div>
  </div>`;
}

function anaBindFinanceHealth() {
  $$('#financeHealthBlock [data-aging]').forEach(el => {
    const go = () => navigate(el.dataset.finSide === 'payables' ? 'payables' : 'receivables', { aging: el.dataset.aging });
    el.addEventListener('click', go);
    el.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
  });
  const recAll = $('#anaRecAll'); if (recAll) recAll.addEventListener('click', () => navigate('receivables'));
  const payAll = $('#anaPayAll'); if (payAll) payAll.addEventListener('click', () => navigate('payables'));
}

/* ==================== AI 智能开单（Text-to-Action 对话式入口） ==================== */
async function openAIOrderDialog() {
  openModal('AI 智能开单',
    `<div class="ai-order-input">
       <div class="ai-order-hint">用自然语言描述开单需求，AI 自动解析并预填表单</div>
       <textarea class="input" id="aiOrderText" rows="3"
         placeholder="例如：给客户广州启航办公用品开一张销售单，A4复印纸 50包，中性笔 100支，85折，备注：加急发货"></textarea>
       <div class="ai-order-examples">
         <span class="ai-example" data-text="给客户张三开一张销售单，A4纸 50包，8折">A4纸 50包 8折</span>
         <span class="ai-example" data-text="给客户李四开单，中性笔 100支 笔记本 30本">多商品</span>
         <span class="ai-example" data-text="50包A4纸给客户王五，备注：下午送达">数量前置+备注</span>
       </div>
     </div>
     <div id="aiOrderResult" class="hidden"></div>`,
    `<button class="btn" id="aiOrderClose">关闭</button>
     <button class="btn btn-primary" id="aiOrderParse">解析并预填</button>`, '640px');

  $('#aiOrderClose').addEventListener('click', closeModal);
  $$('.ai-example').forEach(el => el.addEventListener('click', () => {
    $('#aiOrderText').value = el.dataset.text;
  }));

  $('#aiOrderParse').addEventListener('click', async () => {
    const text = $('#aiOrderText').value.trim();
    if (!text) { toast('请输入开单描述', 'error'); return; }
    const btn = $('#aiOrderParse');
    btn.disabled = true; btn.textContent = '解析中...';
    try {
      const r = await api('/api/ai/parse_order', 'POST', { text });
      _renderAIOrderResult(r);
    } catch (e) {
      toast('解析失败：' + (e.message || ''), 'error');
    } finally {
      btn.disabled = false; btn.textContent = '解析并预填';
    }
  });
}

function _renderAIOrderResult(r) {
  const box = $('#aiOrderResult');
  const items = r.items || [];
  const total = items.reduce((s, it) => s + (it.amount || 0), 0);
  const final = Math.max(total - (r.discount || 0), 0);
  const custOk = !!r.customer_id;
  const itemsOk = items.length > 0;

  box.classList.remove('hidden');
  box.innerHTML = `
    <div class="ai-result-card">
      <div class="ai-result-head">
        <span class="ai-badge ${r.source === 'ai' ? 'ai-on' : 'ai-off'}">${r.source === 'ai' ? 'AI 解析' : '规则解析'}</span>
        ${r.tip ? `<span class="text-muted" style="font-size:12px">${escapeHtml(r.tip)}</span>` : ''}
      </div>
      <div class="ai-result-row">
        <span class="ai-result-label">客户</span>
        <span class="${custOk ? '' : 'text-danger'}">${escapeHtml(r.customer_name || '未识别，请手动选择')}</span>
      </div>
      <div class="ai-result-row">
        <span class="ai-result-label">商品明细</span>
        <div style="flex:1">
          ${items.length ? items.map(it => `<div class="ai-result-item">
            <span>${escapeHtml(it.name)}</span>
            <span class="text-muted">× ${it.qty}</span>
            <span>${fmtMoney(it.amount)}</span>
          </div>`).join('') : '<span class="text-danger">未识别商品</span>'}
        </div>
      </div>
      ${r.discount ? `<div class="ai-result-row">
        <span class="ai-result-label">优惠</span>
        <span>${fmtMoney(r.discount)}（${(r.discount_rate * 100).toFixed(0)}折）</span>
      </div>` : ''}
      ${r.remark ? `<div class="ai-result-row">
        <span class="ai-result-label">备注</span>
        <span>${escapeHtml(r.remark)}</span>
      </div>` : ''}
      <div class="ai-result-row ai-result-total">
        <span class="ai-result-label">实收合计</span>
        <span class="text-danger" style="font-size:16px;font-weight:600">${fmtMoney(final)}</span>
      </div>
      <div class="ai-result-actions">
        <button class="btn" id="aiOrderRetry">重新输入</button>
        <button class="btn btn-primary" id="aiOrderConfirm" ${(!custOk || !itemsOk) ? 'disabled' : ''}>
          ${(!custOk || !itemsOk) ? '信息不完整' : '确认并打开建单'}
        </button>
      </div>
    </div>`;

  $('#aiOrderRetry').addEventListener('click', () => {
    box.classList.add('hidden');
    $('#aiOrderText').focus();
  });
  const confirmBtn = $('#aiOrderConfirm');
  if (confirmBtn && !confirmBtn.disabled) {
    confirmBtn.addEventListener('click', async () => {
      closeModal();
      const whs = await api('/api/warehouses');
      if (whs.length) {
        openSOCreateModal(whs, {
          customer_id: r.customer_id,
          items: items,
          discount: r.discount || 0,
          remark: r.remark || '',
          sourceTip: r.source === 'ai' ? 'AI 解析' : '规则解析',
        });
      } else {
        toast('请先添加仓库', 'error');
      }
    });
  }
}

/* ==================== 商品分类 ==================== */
async function renderCategories() {
  const list = await api('/api/categories');
  const rows = list.length ? list.map(c => `<tr>
      <td>${c.id}</td><td>${escapeHtml(c.name)}</td>
      <td>${escapeHtml(c.remark || '-')}</td>
      <td class="num">${c.product_count}</td>
      <td>${roleCan('categories.edit') ? `<button class="btn-link" data-act="edit" data-id="${c.id}">编辑</button>` : ''}
        ${isAdminRole() ? `<button class="btn-link danger" data-act="del" data-id="${c.id}">删除</button>` : ''}</td>
    </tr>`).join('') : '<tr><td colspan="5" class="empty">暂无分类</td></tr>';

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left"><strong>商品分类</strong></div>
        <div class="toolbar-right"><button class="btn btn-primary${roleCan('categories.create') ? '' : ' hidden'}" id="catAdd">+ 新增分类</button></div>
      </div>
      <div class="table-wrap"><table class="table">
        <thead><tr><th style="width:60px">ID</th><th>名称</th><th>备注</th>
          <th class="num" style="width:100px">商品数</th>
          <th style="width:140px">操作</th></tr></thead>
        <tbody>${rows}</tbody></table></div>
    </div>`;

  const cache = {}; list.forEach(c => cache[c.id] = c);
  $('#catAdd').addEventListener('click', () => openCatModal(null));
  $$('#content [data-act]').forEach(btn => btn.addEventListener('click', () => {
    const id = Number(btn.dataset.id);
    if (btn.dataset.act === 'edit') openCatModal(cache[id]);
    else confirmDialog(`删除分类「${cache[id].name}」？`, async () => {
      await api('/api/categories/' + id, 'DELETE');
      toast('已删除'); renderCategories();
    });
  }));
}

function openCatModal(c) {
  const isEdit = !!c;
  openModal(isEdit ? '编辑分类' : '新增分类',
    `<div class="form-group"><label>名称 *</label>
       <input class="input" id="catName" value="${isEdit ? escapeHtml(c.name) : ''}"></div>
     <div class="form-group"><label>备注</label>
       <textarea class="input" id="catRemark">${isEdit ? escapeHtml(c.remark || '') : ''}</textarea></div>`,
    `<button class="btn" id="catCancel">取消</button>
     <button class="btn btn-primary" id="catSave">保存</button>`, '460px');
  $('#catCancel').addEventListener('click', closeModal);
  $('#catSave').addEventListener('click', async () => {
    const name = $('#catName').value.trim();
    if (!name) { toast('请输入名称', 'error'); return; }
    try {
      if (isEdit) await api('/api/categories/' + c.id, 'PUT', { name, remark: $('#catRemark').value.trim() });
      else await api('/api/categories', 'POST', { name, remark: $('#catRemark').value.trim() });
      closeModal(); toast('已保存'); renderCategories();
    } catch (e) {}
  });
}

/* ==================== 仓库 ==================== */
async function renderWarehouses() {
  const list = await api('/api/warehouses');
  const rows = list.map(w => `<tr>
      <td>${escapeHtml(w.code)}</td><td>${escapeHtml(w.name)}</td>
      <td>${escapeHtml(w.wtype || '-')}</td>
      <td>${escapeHtml(w.address || '-')}</td>
      <td>${roleCan('warehouses.edit') ? `<button class="btn-link" data-act="edit" data-id="${w.id}">编辑</button>` : ''}
        ${isAdminRole() ? `<button class="btn-link danger" data-act="del" data-id="${w.id}">删除</button>` : ''}</td>
    </tr>`).join('');

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left"><strong>仓库档案</strong></div>
        <div class="toolbar-right"><button class="btn btn-primary${roleCan('warehouses.create') ? '' : ' hidden'}" id="whAdd">+ 新增仓库</button></div>
      </div>
      <div class="table-wrap"><table class="table">
        <thead><tr><th>编码</th><th>名称</th><th>类型</th><th>地址</th><th>操作</th></tr></thead>
        <tbody>${rows}</tbody></table></div>
    </div>`;

  const cache = {}; list.forEach(w => cache[w.id] = w);
  $('#whAdd').addEventListener('click', () => openWhModal(null));
  $$('#content [data-act]').forEach(btn => btn.addEventListener('click', () => {
    const id = Number(btn.dataset.id);
    if (btn.dataset.act === 'edit') openWhModal(cache[id]);
    else confirmDialog(`删除仓库「${cache[id].name}」？`, async () => {
      await api('/api/warehouses/' + id, 'DELETE');
      toast('已删除'); renderWarehouses();
    });
  }));
}

function openWhModal(w) {
  const isEdit = !!w;
  openModal(isEdit ? '编辑仓库' : '新增仓库',
    `<div class="form-row">
       <div class="form-group"><label>编码 *</label>
         <input class="input" id="wCode" value="${isEdit ? escapeHtml(w.code) : ''}"></div>
       <div class="form-group"><label>名称 *</label>
         <input class="input" id="wName" value="${isEdit ? escapeHtml(w.name) : ''}"></div>
     </div>
     <div class="form-group"><label>类型</label>
       <select class="input" id="wType">
         <option value="正常仓" ${!isEdit || w.wtype === '正常仓' ? 'selected' : ''}>正常仓</option>
         <option value="次品仓" ${isEdit && w.wtype === '次品仓' ? 'selected' : ''}>次品仓</option>
         <option value="在途仓" ${isEdit && w.wtype === '在途仓' ? 'selected' : ''}>在途仓</option>
       </select></div>
     <div class="form-group"><label>地址</label>
       <input class="input" id="wAddress" value="${isEdit ? escapeHtml(w.address || '') : ''}"></div>
     <div class="form-group"><label>备注</label>
       <input class="input" id="wRemark" value="${isEdit ? escapeHtml(w.remark || '') : ''}"></div>`,
    `<button class="btn" id="whCancel">取消</button>
     <button class="btn btn-primary" id="whSave">保存</button>`);
  $('#whCancel').addEventListener('click', closeModal);
  $('#whSave').addEventListener('click', async () => {
    const code = $('#wCode').value.trim(), name = $('#wName').value.trim();
    if (!code || !name) { toast('编码和名称不能为空', 'error'); return; }
    const payload = {
      code, name,
      wtype: $('#wType').value,
      address: $('#wAddress').value.trim(),
      remark: $('#wRemark').value.trim()
    };
    try {
      if (isEdit) await api('/api/warehouses/' + w.id, 'PUT', payload);
      else await api('/api/warehouses', 'POST', payload);
      closeModal(); toast('已保存'); renderWarehouses();
    } catch (e) {}
  });
}

/* ==================== 商品图片（P12-C：最小闭环，原生实现，无第三方库） ==================== */
function _p12ProdImgInnerHtml(p) {
  if (p && p.image_url && imgAuthOk()) {
    return `<img src="${escapeHtml(p.image_url)}" class="prod-img-large" alt="${escapeHtml(p.name || '商品图片')}">`;
  }
  return '<div class="prod-thumb-ph large">暂无图片</div>';
}
function _p12ItemThumbHtml(p) {
  if (p && p.image_url && imgAuthOk()) return `<img src="${escapeHtml(p.image_url)}" alt="">`;
  return '无图';
}
async function _p12UploadProductImage(pid, file) {
  const fd = new FormData();
  fd.append('file', file);
  let res;
  try {
    res = await fetch('/api/products/' + pid + '/image', {
      method: 'POST', credentials: 'same-origin',
      headers: csrfToken ? { 'X-CSRF-Token': csrfToken } : {},
      body: fd
    });
  } catch (e) {
    toast(UI_TEXT.netErr, 'error');
    throw new Error(UI_TEXT.netErr);
  }
  let json;
  try { json = await res.json(); } catch (e) { json = { code: 1, msg: '上传失败' }; }
  if (json.code === 401) { currentUser = null; showLogin(); throw new Error(json.msg || '未登录'); }
  if (json.code !== 0) { toast(json.msg || '上传失败', 'error'); throw new Error(json.msg || '上传失败'); }
  return json.data;
}
function openProductImagePreview(p) {
  if (!imgAuthOk()) { toast('请先登录', 'error'); return; }
  if (!p || !p.image_url) { toast('该商品暂无图片', 'error'); return; }
  openModal('商品图片 · ' + (p.name || ''),
    `<div class="prod-preview-wrap"><img class="prod-preview-img" src="${escapeHtml(p.image_url)}" alt="${escapeHtml(p.name || '商品图片')}"></div>`,
    '<button class="btn" id="pPreviewClose">关闭</button>', '720px');
  $('#pPreviewClose').addEventListener('click', closeModal);
}

/* ==================== 商品 ==================== */
async function renderProducts() {
  const q = Object.assign({}, _navQuery); // 工作台待办跳转携带的筛选（lowStock:1）
  const [list, cats, whs] = await Promise.all([
    api('/api/products'), api('/api/categories'), api('/api/warehouses')
  ]);
  const renderRows = (data) => data.length ? data.map(p => {
    const low = (p.stock || 0) <= (p.safety_stock || 0);
    const thumb = (p.image_url && imgAuthOk())
      ? `<img src="${escapeHtml(p.image_url)}" alt="${escapeHtml(p.name || '商品图片')}" loading="lazy">`
      : '<span class="prod-thumb-ph">无图</span>';
    return `<tr>
      <td><button type="button" class="prod-thumb-btn" data-act="preview" data-id="${p.id}" title="${p.image_url ? '查看大图' : '暂无图片'}">${thumb}</button></td>
      <td>${escapeHtml(p.code)}</td>
      <td>${escapeHtml(p.name)}</td>
      <td>${escapeHtml(p.category_name || '-')}</td>
      <td>${escapeHtml(p.unit || '-')}</td>
      <td class="num">${fmtMoney(p.purchase_price)}</td>
      <td class="num">${fmtMoney(p.sale_price)}</td>
      <td class="num">${fmtMoney(p.cost_price)}</td>
      <td class="num ${low ? 'text-danger' : ''}">${fmtNum(p.stock)}</td>
      <td class="num">${fmtNum(p.safety_stock)}</td>
      <td>${roleCan('products.edit') ? `<button class="btn-link" data-act="edit" data-id="${p.id}">编辑</button>` : ''}
        ${isAdminRole() ? `<button class="btn-link danger" data-act="del" data-id="${p.id}">删除</button>` : ''}</td>
    </tr>`;
  }).join('') : '<tr><td colspan="11" class="empty">暂无商品</td></tr>';

  const tableArea = list.length
    ? `<div class="table-wrap"><table class="table">
        <thead><tr><th style="width:56px">图片</th><th>编码</th><th>名称</th><th>分类</th><th>单位</th>
          <th class="num">进价</th><th class="num">售价</th><th class="num">成本价</th>
          <th class="num">库存</th><th class="num">安全库存</th>
          <th style="width:140px">操作</th></tr></thead>
        <tbody id="pTbody">${renderRows(list)}</tbody></table></div>`
    : emptyGuide(ICONS.box, '还没有商品', '商品是进销存的基础，先录入商品才能开销售单和采购单。支持 Excel 批量导入。', '', 'pAddEmpty');

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="pSearch" placeholder="搜索编码/名称">
          <select class="input" id="pCat"><option value="">全部分类</option>
            ${cats.map(c => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join('')}
          </select>
          <select class="input" id="pStock" title="库存筛选">
            <option value="">全部库存</option>
            <option value="1">仅看低库存</option>
          </select>
          <button class="btn btn-primary" id="pSearchBtn">查询</button>
          ${exportAllowed('products') ? `<button class="btn" onclick="downloadWithDialog('/api/export/products', 'products_' + Date.now() + '.csv')">导出CSV</button>` : ''}
        </div>
        <div class="toolbar-right"><button class="btn btn-primary${roleCan('products.create') ? '' : ' hidden'}" id="pAdd">+ 新增商品</button></div>
      </div>
      ${tableArea}
    </div>`;

  const cache = {}; list.forEach(p => cache[p.id] = p);
  const bind = () => {
    $$('#pTbody [data-act]').forEach(btn => btn.addEventListener('click', () => {
      const id = Number(btn.dataset.id);
      if (btn.dataset.act === 'preview') { openProductImagePreview(cache[id]); return; }
      if (btn.dataset.act === 'edit') openProdModal(cache[id], cats, whs);
      else confirmDialog(`删除商品「${cache[id].name}」？`, async () => {
        await api('/api/products/' + id, 'DELETE');
        toast('已删除'); refresh();
      });
    }));
  };
  const refresh = async () => {
    const kw = $('#pSearch').value.trim(), cid = $('#pCat').value, low = $('#pStock').value;
    const data = await api('/api/products?keyword=' + encodeURIComponent(kw) +
      '&category_id=' + encodeURIComponent(cid) + '&low_stock=' + encodeURIComponent(low));
    data.forEach(p => cache[p.id] = p);
    const tb = $('#pTbody');
    if (tb) { tb.innerHTML = renderRows(data); bind(); }
  };
  _listRefreshers.products = refresh;
  $('#pSearchBtn').addEventListener('click', refresh);
  $('#pStock').addEventListener('change', refresh);
  $('#pAdd').addEventListener('click', () => openProdModal(null, cats, whs));
  const pAddEmpty = $('#pAddEmpty'); if (pAddEmpty) pAddEmpty.addEventListener('click', () => openProdModal(null, cats, whs));
  bind();
  if (q.lowStock) { $('#pStock').value = '1'; refresh(); }
}

function openProdModal(p, cats, whs) {
  const isEdit = !!p;
  const isAdmin = !!(currentUser && currentUser.role === 'admin');
  const catOpts = cats.map(c =>
    `<option value="${c.id}" ${isEdit && p.category_id === c.id ? 'selected' : ''}>${escapeHtml(c.name)}</option>`
  ).join('');
  const whOpts = whs.map(w => `<option value="${w.id}">${escapeHtml(w.name)}</option>`).join('');
  const imgBlock = isEdit ? `<div class="form-group"><label>商品图片
       <span class="text-muted" style="font-weight:400">（jpg/jpeg/png/webp，≤2MB；运行时保存在数据目录 uploads/products）</span></label>
       <div class="prod-img-edit">
         <div class="prod-img-preview" id="pImgPreview">${_p12ProdImgInnerHtml(p)}</div>
         <div class="prod-img-actions">
           <input type="file" id="pImgFile" accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" style="display:none">
           <button type="button" class="btn btn-sm" id="pImgPick">${p.image_url ? '替换图片' : '上传图片'}</button>
           ${isAdmin ? `<button type="button" class="btn btn-sm btn-danger${p.image_url ? '' : ' hidden'}" id="pImgDel">删除图片</button>` : ''}
           <span class="text-muted" id="pImgStatus" style="font-size:12px"></span>
         </div>
       </div></div>`
    : '<div class="form-group"><label>商品图片</label><div class="form-hint">保存商品后可在「编辑」弹窗上传图片（jpg/jpeg/png/webp，≤2MB）</div></div>';

  openModal(isEdit ? '编辑商品' : '新增商品',
    `<div class="form-row">
       <div class="form-group"><label>编码 *</label>
         <input class="input" id="pCode" value="${isEdit ? escapeHtml(p.code) : ''}"></div>
       <div class="form-group"><label>名称 *</label>
         <input class="input" id="pName" value="${isEdit ? escapeHtml(p.name) : ''}"></div>
     </div>
     ${imgBlock}
     <div class="form-row">
       <div class="form-group"><label>分类</label>
         <select class="input" id="pCat2"><option value="">未分类</option>${catOpts}</select></div>
       <div class="form-group"><label>单位</label>
         <input class="input" id="pUnit" value="${isEdit ? escapeHtml(p.unit || '个') : '个'}"></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>进价（元）</label>
         <input type="number" step="0.01" class="input" id="pPurchase"
                value="${isEdit ? fenToYuan(p.purchase_price) : 0}"></div>
       <div class="form-group"><label>售价（元）</label>
         <input type="number" step="0.01" class="input" id="pSale"
                value="${isEdit ? fenToYuan(p.sale_price) : 0}"></div>
     </div>
     ${isEdit ? '' : `<div class="form-row">
       <div class="form-group"><label>初始库存</label>
         <input type="number" class="input" id="pStock" value="0"></div>
       <div class="form-group"><label>入库仓库</label>
         <select class="input" id="pWh">${whOpts}</select></div>
     </div>`}
     <div class="form-row">
       <div class="form-group"><label>安全库存</label>
         <input type="number" class="input" id="pSafety"
                value="${isEdit ? (p.safety_stock || 0) : 0}"></div>
       <div class="form-group"><label>备注</label>
         <input class="input" id="pRemark"
                value="${isEdit ? escapeHtml(p.remark || '') : ''}"></div>
     </div>`,
    `<button class="btn" id="pCancel">取消</button>
     <button class="btn btn-primary" id="pSave">保存</button>`, '700px');

  if (isEdit) {
    const fileInput = $('#pImgFile'), pick = $('#pImgPick'), del = $('#pImgDel'), status = $('#pImgStatus');
    const refreshList = () => { if (typeof _listRefreshers.products === 'function') _listRefreshers.products(); };
    if (pick && fileInput) {
      pick.addEventListener('click', () => fileInput.click());
      fileInput.addEventListener('change', async () => {
        const file = fileInput.files && fileInput.files[0];
        if (!file) return;
        const ext = (file.name.split('.').pop() || '').toLowerCase();
        if (!['jpg', 'jpeg', 'png', 'webp'].includes(ext)) {
          toast('仅支持 jpg/jpeg/png/webp 格式的图片', 'error'); fileInput.value = ''; return;
        }
        if (file.size > 2 * 1024 * 1024) {
          toast('图片不能超过 2MB', 'error'); fileInput.value = ''; return;
        }
        status.textContent = '上传中...';
        try {
          const res = await _p12UploadProductImage(p.id, file);
          p.image_url = res.image_url || '';
          p.image_path = res.image_path || '';
          const prev = $('#pImgPreview');
          if (prev) prev.innerHTML = _p12ProdImgInnerHtml(p);
          pick.textContent = '替换图片';
          if (del) del.classList.remove('hidden');
          status.textContent = '已上传';
          toast('图片已上传');
          refreshList();
        } catch (e) {
          status.textContent = '';
        } finally {
          fileInput.value = '';
        }
      });
    }
    if (del) del.addEventListener('click', () => confirmDialog('确定删除该商品图片？', async () => {
      try {
        await api('/api/products/' + p.id + '/image', 'DELETE');
        p.image_url = ''; p.image_path = '';
        toast('图片已删除');
        refreshList();
      } catch (e) {}
    }));
  }

  $('#pCancel').addEventListener('click', closeModal);
  $('#pSave').addEventListener('click', async () => {
    const code = $('#pCode').value.trim(), name = $('#pName').value.trim();
    if (!code || !name) { toast('编码和名称不能为空', 'error'); return; }
    const payload = {
      code, name,
      category_id: $('#pCat2').value || null,
      unit: $('#pUnit').value.trim() || '个',
      purchase_price: parseFloat($('#pPurchase').value) || 0,
      sale_price: parseFloat($('#pSale').value) || 0,
      safety_stock: parseInt($('#pSafety').value) || 0,
      remark: $('#pRemark').value.trim()
    };
    if (!isEdit) {
      payload.stock = parseInt($('#pStock').value) || 0;
      payload.warehouse_id = parseInt($('#pWh').value) || 1;
    }
    try {
      if (isEdit) await api('/api/products/' + p.id, 'PUT', payload);
      else await api('/api/products', 'POST', payload);
      closeModal(); toast('已保存'); renderProducts();
    } catch (e) {}
  });
}

/* ==================== 客户 ==================== */
function _followCell(c) {
  if (!c.latest_follow_date) return '<span class="text-muted">—</span>';
  const next = c.latest_next_date
    ? `<div class="text-muted" style="font-size:12px">下次 ${escapeHtml(c.latest_next_date)}</div>` : '';
  return `${escapeHtml(c.latest_follow_date)}${next}`;
}

async function renderCustomers() {
  const q = Object.assign({}, _navQuery); // P15-B 通知下钻：follow:'1' 仅看待跟进
  const list = await api('/api/customers');
  const cache = {}; list.forEach(c => cache[c.id] = c);
  const applyFollowFilter = (arr) => {
    const box = $('#cFollowOnly');
    if (!box || !box.checked) return arr;
    const td = todayStr();
    return arr.filter(c => c.latest_next_date && c.latest_next_date <= td);
  };
  const renderRows = (data) => data.length ? data.map(c => `<tr data-row-id="${c.id}" tabindex="0" style="cursor:pointer">
      <td>${escapeHtml(c.code)}</td><td>${escapeHtml(c.name)}</td>
      <td>${escapeHtml(dashField(c.contact))}</td>
      <td>${escapeHtml(dashField(c.phone))}</td>
      <td class="num">${fmtMoney(c.credit_limit)}</td>
      <td><span class="badge badge-info">${escapeHtml(c.level || '普通')}</span></td>
      <td class="num">${fmtMoney(c.total_sales)}</td>
      <td class="num ${c.ar_balance > 0 ? 'text-danger' : ''}">${fmtMoney(c.ar_balance)}</td>
      <td>${_followCell(c)}</td>
      <td><button class="btn-link" data-act="detail" data-id="${c.id}">详情</button>
        ${roleCan('customers.edit') ? `<button class="btn-link" data-act="edit" data-id="${c.id}">编辑</button>` : ''}
        ${isAdminRole() ? `<button class="btn-link danger" data-act="del" data-id="${c.id}">删除</button>` : ''}</td>
    </tr>`).join('') : '<tr><td colspan="10" class="empty">暂无客户</td></tr>';

  const tableArea = list.length
    ? `<div class="table-wrap"><table class="table">
        <thead><tr><th>编码</th><th>名称</th><th>联系人</th><th>电话</th>
          <th class="num">信用额度</th><th>等级</th><th class="num">累计销售</th>
          <th class="num">应收余额</th><th>最近跟进</th><th style="width:170px">操作</th></tr></thead>
        <tbody id="cTbody">${renderRows(list)}</tbody></table></div>${pagerHtml()}`
    : emptyGuide(ICONS.users, '还没有客户', '客户是销售的起点，先录入客户信息才能开销售单和管理应收。', roleCan('customers.create') ? '+ 新增客户' : '', 'cAddEmpty');

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="cSearch" placeholder="搜索编码/名称/联系人">
          <button class="btn btn-primary" id="cSearchBtn">查询</button>
          ${exportAllowed('customers') ? `<button class="btn" onclick="downloadWithDialog('/api/export/customers', 'customers_' + Date.now() + '.csv')">导出CSV</button>` : ''}
          <label class="flt-check" title="仅显示下次跟进日期已到（含逾期）的客户">
            <input type="checkbox" id="cFollowOnly"> 仅看待跟进
          </label>
        </div>
        <div class="toolbar-right"><button class="btn btn-primary${roleCan('customers.create') ? '' : ' hidden'}" id="cAdd">+ 新增客户</button></div>
      </div>
      ${tableArea}
    </div>`;

  const bindRows = () => {
    $$('#cTbody [data-act]').forEach(btn => btn.addEventListener('click', (ev) => {
      ev.stopPropagation();
      const id = Number(btn.dataset.id);
      if (btn.dataset.act === 'detail') openCustomerDrawer(id);
      else if (btn.dataset.act === 'edit') openCustModal(cache[id]);
      else confirmDialog(`删除客户「${cache[id].name}」？`, async () => {
        await api('/api/customers/' + id, 'DELETE');
        toast('已删除'); refresh();
      });
    }));
    $$('#cTbody tr[data-row-id]').forEach(tr => {
      tr.addEventListener('click', (ev) => {
        if (ev.target.closest('[data-act]')) return;
        openCustomerDrawer(Number(tr.dataset.rowId));
      });
      tr.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter' && !(ev.target.closest && ev.target.closest('[data-act]'))) {
          ev.preventDefault(); openCustomerDrawer(Number(tr.dataset.rowId));
        }
      });
    });
  };
  let ctl = null;
  if (list.length) {
    ctl = bindListPager($('#content'), async (offset, limit) => {
      const kw = $('#cSearch').value.trim();
      const data = applyFollowFilter(await api('/api/customers?keyword=' + encodeURIComponent(kw)));
      data.forEach(c => cache[c.id] = c);
      return data.slice(offset, offset + limit);
    }, (rows, err) => {
      $('#cTbody').innerHTML = err ? `<tr><td colspan="10" class="empty">${escapeHtml(err)}</td></tr>` : renderRows(rows);
      bindRows();
    });
    const fbox = $('#cFollowOnly');
    if (fbox) fbox.addEventListener('change', () => ctl.reload(true));
    if (q.follow && q.follow !== '0' && q.follow !== 'false' && fbox) { fbox.checked = true; ctl.reload(true); }
  }
  const refresh = async () => {
    if (ctl) { await ctl.reload(true); return; }
    // 空态下新增后重新进入渲染时兜底刷新
    const kw = $('#cSearch').value.trim();
    const data = applyFollowFilter(await api('/api/customers?keyword=' + encodeURIComponent(kw)));
    data.forEach(c => cache[c.id] = c);
    const tb = $('#cTbody'); if (tb) { tb.innerHTML = renderRows(data); bindRows(); }
  };
  _listRefreshers.customers = refresh;
  $('#cSearchBtn').addEventListener('click', refresh);
  $('#cAdd').addEventListener('click', () => openCustModal(null));
  const cAddEmpty = $('#cAddEmpty'); if (cAddEmpty) cAddEmpty.addEventListener('click', () => openCustModal(null));
  if (ctl) await refresh(); else bindRows();
}

function _localToday() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function openCustModal(c) {
  const isEdit = !!c;
  openModal(isEdit ? '编辑客户' : '新增客户',
    `<div class="form-row">
       <div class="form-group"><label>编码 *</label>
         <input class="input" id="cCode" value="${isEdit ? escapeHtml(c.code) : ''}"></div>
       <div class="form-group"><label>名称 *</label>
         <input class="input" id="cName" value="${isEdit ? escapeHtml(c.name) : ''}"></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>联系人</label>
         <input class="input" id="cContact" value="${isEdit ? escapeHtml(c.contact || '') : ''}"></div>
       <div class="form-group"><label>电话</label>
         <input class="input" id="cPhone" value="${isEdit ? escapeHtml(c.phone || '') : ''}"></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>信用额度（元）</label>
         <input type="number" step="0.01" class="input" id="cCredit"
                value="${isEdit ? fenToYuan(c.credit_limit) : 0}"></div>
       <div class="form-group"><label>等级</label>
         <select class="input" id="cLevel">
           ${['普通','银牌','金牌','钻石'].map(l =>
             `<option value="${l}" ${isEdit && c.level === l ? 'selected' : ''}>${l}</option>`
           ).join('')}
         </select></div>
     </div>
     <div class="form-group"><label>地址</label>
       <input class="input" id="cAddress" value="${isEdit ? escapeHtml(c.address || '') : ''}"></div>
     <div class="form-group"><label>备注</label>
       <input class="input" id="cRemark" value="${isEdit ? escapeHtml(c.remark || '') : ''}"></div>`,
    `<button class="btn" id="cCancel">取消</button>
     <button class="btn btn-primary" id="cSave">保存</button>`);
  $('#cCancel').addEventListener('click', closeModal);
  $('#cSave').addEventListener('click', async () => {
    const code = $('#cCode').value.trim(), name = $('#cName').value.trim();
    if (!code || !name) { toast('编码和名称不能为空', 'error'); return; }
    const payload = {
      code, name,
      contact: $('#cContact').value.trim(),
      phone: $('#cPhone').value.trim(),
      address: $('#cAddress').value.trim(),
      credit_limit: parseFloat($('#cCredit').value) || 0,
      level: $('#cLevel').value,
      remark: $('#cRemark').value.trim()
    };
    try {
      if (isEdit) await api('/api/customers/' + c.id, 'PUT', payload);
      else await api('/api/customers', 'POST', payload);
      closeModal(); toast('已保存'); renderCustomers();
    } catch (e) {}
  });
}

/* ==================== 供应商 ==================== */
async function renderSuppliers() {
  const list = await api('/api/suppliers');
  const renderRows = (data) => data.length ? data.map(s => `<tr>
      <td>${escapeHtml(s.code)}</td><td>${escapeHtml(s.name)}</td>
      <td>${escapeHtml(dashField(s.contact))}</td>
      <td>${escapeHtml(dashField(s.phone))}</td>
      <td><button class="btn-link" data-act="detail" data-id="${s.id}">详情</button>
        ${roleCan('suppliers.edit') ? `<button class="btn-link" data-act="edit" data-id="${s.id}">编辑</button>` : ''}
        ${isAdminRole() ? `<button class="btn-link danger" data-act="del" data-id="${s.id}">删除</button>` : ''}</td>
    </tr>`).join('') : '<tr><td colspan="5" class="empty">暂无供应商</td></tr>';

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="sSearch" placeholder="搜索编码/名称">
          <button class="btn btn-primary" id="sSearchBtn">查询</button>
          ${exportAllowed('suppliers') ? `<button class="btn" onclick="downloadWithDialog('/api/export/suppliers', 'suppliers_' + Date.now() + '.csv')">导出CSV</button>` : ''}
        </div>
        <div class="toolbar-right"><button class="btn btn-primary${roleCan('suppliers.create') ? '' : ' hidden'}" id="sAdd">+ 新增供应商</button></div>
      </div>
      <div class="table-wrap"><table class="table">
        <thead><tr><th>编码</th><th>名称</th><th>联系人</th><th>电话</th>
          <th style="width:140px">操作</th></tr></thead>
        <tbody id="sTbody">${renderRows(list)}</tbody></table></div>
    </div>`;

  const cache = {}; list.forEach(s => cache[s.id] = s);
  const bind = () => {
    $$('#sTbody [data-act]').forEach(btn => btn.addEventListener('click', () => {
      const id = Number(btn.dataset.id);
      if (btn.dataset.act === 'detail') openSupplierDrawer(id);
      else if (btn.dataset.act === 'edit') openSupModal(cache[id]);
      else confirmDialog(`删除供应商「${cache[id].name}」？`, async () => {
        await api('/api/suppliers/' + id, 'DELETE');
        toast('已删除'); refresh();
      });
    }));
  };
  const refresh = async () => {
    const kw = $('#sSearch').value.trim();
    const data = await api('/api/suppliers?keyword=' + encodeURIComponent(kw));
    data.forEach(s => cache[s.id] = s);
    $('#sTbody').innerHTML = renderRows(data); bind();
  };
  $('#sSearchBtn').addEventListener('click', refresh);
  $('#sAdd').addEventListener('click', () => openSupModal(null));
  bind();
}

function openSupModal(s) {
  const isEdit = !!s;
  openModal(isEdit ? '编辑供应商' : '新增供应商',
    `<div class="form-row">
       <div class="form-group"><label>编码 *</label>
         <input class="input" id="sCode" value="${isEdit ? escapeHtml(s.code) : ''}"></div>
       <div class="form-group"><label>名称 *</label>
         <input class="input" id="sName" value="${isEdit ? escapeHtml(s.name) : ''}"></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>联系人</label>
         <input class="input" id="sContact" value="${isEdit ? escapeHtml(s.contact || '') : ''}"></div>
       <div class="form-group"><label>电话</label>
         <input class="input" id="sPhone" value="${isEdit ? escapeHtml(s.phone || '') : ''}"></div>
     </div>
     <div class="form-group"><label>地址</label>
       <input class="input" id="sAddress" value="${isEdit ? escapeHtml(s.address || '') : ''}"></div>
     <div class="form-group"><label>备注</label>
       <input class="input" id="sRemark" value="${isEdit ? escapeHtml(s.remark || '') : ''}"></div>`,
    `<button class="btn" id="sCancel">取消</button>
     <button class="btn btn-primary" id="sSave">保存</button>`);
  $('#sCancel').addEventListener('click', closeModal);
  $('#sSave').addEventListener('click', async () => {
    const code = $('#sCode').value.trim(), name = $('#sName').value.trim();
    if (!code || !name) { toast('编码和名称不能为空', 'error'); return; }
    const payload = {
      code, name,
      contact: $('#sContact').value.trim(),
      phone: $('#sPhone').value.trim(),
      address: $('#sAddress').value.trim(),
      remark: $('#sRemark').value.trim()
    };
    try {
      if (isEdit) await api('/api/suppliers/' + s.id, 'PUT', payload);
      else await api('/api/suppliers', 'POST', payload);
      closeModal(); toast('已保存'); renderSuppliers();
    } catch (e) {}
  });
}

/* ==================== 销售订单 ==================== */
async function renderSales() {
  const q = Object.assign({}, _navQuery); // 工作台待办跳转携带的筛选（status:'待确认'）/ P12-D 月份下钻 month:'YYYY-MM'
  const [probe, whs, salesHealth] = await Promise.all([
    api('/api/sales_orders?limit=1&offset=0'), api('/api/warehouses'),
    api('/api/analytics/sales-health').catch(() => null)
  ]);
  const renderRows = (data, err) => {
    if (err) return `<tr><td colspan="7" class="empty">加载失败：${escapeHtml(err)}</td></tr>`;
    return data.length ? data.map(o => `<tr class="row-click" data-row-id="${o.id}" tabindex="0" title="点击查看详情">
      <td>${escapeHtml(o.order_no)}</td>
      <td>${escapeHtml(o.customer_name || '-')}</td>
      <td>${escapeHtml(o.order_date || '-')}</td>
      <td class="num">${fmtMoney(o.final_amount)}</td>
      <td class="num ${(o.gross_profit || 0) >= 0 ? 'text-success' : 'text-danger'}">${fmtMoney(o.gross_profit)}</td>
      <td>${statusBadge(o.status)}</td>
      <td><button class="btn-link" data-act="view" data-id="${o.id}">详情</button>
        ${o.status === '待确认' && roleCan('sales.confirm') ? `<button class="btn-link" data-act="confirm" data-id="${o.id}">出库</button>` : ''}
        ${o.status !== '已取消' && roleCan('sales.cancel') ? `<button class="btn-link danger" data-act="cancel" data-id="${o.id}">取消</button>` : ''}
        ${o.status !== '已出库' && roleCan('sales.delete') ? `<button class="btn-link danger" data-act="del" data-id="${o.id}">删除</button>` : ''}
      </td>
    </tr>`).join('') : '<tr><td colspan="7" class="empty">暂无销售订单</td></tr>';
  };

  const hasAny = probe.length > 0;
  const tableArea = hasAny
    ? `<div class="table-wrap list-scroll"><table class="table">
        <thead><tr><th>订单号</th><th>客户</th><th>日期</th><th class="num">实收</th>
          <th class="num">毛利</th><th>状态</th><th style="width:220px">操作</th></tr></thead>
        <tbody id="soTbody">${loadingRow(7)}</tbody></table></div>
      ${pagerHtml()}`
    : emptyGuide(ICONS.file, '还没有销售订单', '销售订单是核心收入流。需要先有商品和客户，然后新建销售单完成出库。', roleCan('sales.create') ? '+ 新建销售订单' : '', 'soAddEmpty');

  $('#content').innerHTML = `
    ${salesHealth ? anaSalesHealthHtml(salesHealth) : '<div class="card ana-card"><div class="ana-empty">销售健康度暂无数据</div></div>'}
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="soSearch" placeholder="搜索订单号/客户">
          <select class="input" id="soStatus">
            <option value="">全部状态</option>
            <option value="待确认">待确认</option>
            <option value="已出库">已出库</option>
            <option value="已取消">已取消</option>
          </select>
          <input type="month" class="input" id="soMonth" title="按月份筛选（点击顶部销售柱状图下钻）" style="width:150px">
          <button class="btn btn-primary" id="soSearchBtn">查询</button>
          ${exportAllowed('sales_orders') ? `<button class="btn" onclick="downloadWithDialog('/api/export/sales_orders', 'sales_orders_' + Date.now() + '.csv')">导出CSV</button>` : ''}
        </div>
        <div class="toolbar-right"><button class="btn btn-primary${roleCan('sales.create') ? '' : ' hidden'}" id="soAdd">+ 新建销售订单</button></div>
      </div>
      ${tableArea}
    </div>`;

  let pager = null;
  const reloadList = (reset) => { if (pager) pager.reload(reset); };
  const bind = () => {
    const tb = $('#soTbody'); if (!tb) return;
    $$('[data-act]', tb).forEach(btn => btn.addEventListener('click', async (ev) => {
      ev.stopPropagation();
      const id = Number(btn.dataset.id), act = btn.dataset.act;
      if (act === 'view') showSODetail(id);
      else if (act === 'confirm') confirmDialog('确定出库？将扣减库存并生成应收。', async () => {
        await api('/api/sales_orders/' + id + '/confirm', 'POST');
        toast('出库成功'); reloadList(false);
      });
      else if (act === 'cancel') confirmDialog('确定取消订单？', async () => {
        await api('/api/sales_orders/' + id + '/cancel', 'POST');
        toast('已取消'); reloadList(false);
      });
      else confirmDialog('确定删除？', async () => {
        await api('/api/sales_orders/' + id, 'DELETE');
        toast('已删除'); reloadList(false);
      });
    }));
    $$('tr[data-row-id]', tb).forEach(tr => {
      tr.addEventListener('click', (ev) => {
        if (ev.target.closest('[data-act]')) return;
        openSODrawer(Number(tr.dataset.rowId));
      });
      tr.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter' && !(ev.target.closest && ev.target.closest('[data-act]'))) {
          ev.preventDefault(); openSODrawer(Number(tr.dataset.rowId));
        }
      });
    });
  };
  $('#soSearchBtn').addEventListener('click', () => reloadList(true));
  $('#soSearch').addEventListener('keydown', e => { if (e.key === 'Enter') reloadList(true); });
  $('#soStatus').addEventListener('change', () => reloadList(true));
  $('#soMonth').addEventListener('change', () => reloadList(true));
  // P12-D：销售健康度迷你柱状图下钻（点击月份 → 销售列表按该月筛选）
  $$('#salesHealthBlock .ana-col').forEach(el => {
    const go = () => navigate('sales', { month: el.dataset.month });
    el.addEventListener('click', go);
    el.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
  });
  const sAll = $('#anaSalesAll'); if (sAll) sAll.addEventListener('click', () => navigate('sales'));
  const sEmpty = $('#anaSalesEmptyAll'); if (sEmpty) sEmpty.addEventListener('click', () => navigate('sales'));
  $('#soAdd').addEventListener('click', () => openSOCreateModal(whs));
  const soAddEmpty = $('#soAddEmpty'); if (soAddEmpty) soAddEmpty.addEventListener('click', () => openSOCreateModal(whs));
  if (q.status && $$('#soStatus option').some(o => o.value === q.status)) $('#soStatus').value = q.status;
  if (q.month && /^\d{4}-\d{2}$/.test(q.month)) $('#soMonth').value = q.month;
  if (hasAny) {
    const fetchPage = (offset, limit) => api('/api/sales_orders?keyword=' + encodeURIComponent($('#soSearch').value.trim()) +
      '&status=' + encodeURIComponent($('#soStatus').value) +
      '&month=' + encodeURIComponent($('#soMonth').value || '') +
      '&limit=' + limit + '&offset=' + offset);
    pager = bindListPager($('#content'), fetchPage, (rows, err) => {
      const tb = $('#soTbody'); if (tb) { tb.innerHTML = renderRows(rows, err); bind(); }
    });
    _listRefreshers.sales = () => reloadList(false);
    pager.reload(true);
  }
}

function _soDetailBodyHtml(d) {
  const items = d.items || [];
  const itemRows = items.length ? items.map(it => `<tr>
      <td><div class="doc-prod-cell">${docThumbHtml(it)}<div class="doc-prod-name">
        <strong>${escapeHtml(it.product_name || '-')}</strong>
        <small>${escapeHtml(it.product_code || '-')}${it.unit ? ' · ' + escapeHtml(it.unit) : ''}</small>
      </div></div></td>
      <td class="num">${fmtMoney(it.price)}</td>
      <td class="num text-muted">${fmtMoney(it.cost_price)}</td>
      <td class="num">${fmtNum(it.qty)}</td>
      <td class="num">${fmtMoney(it.amount)}</td>
    </tr>`).join('') : '<tr><td colspan="5" class="empty">暂无明细</td></tr>';
  const r = d.related || {};
  const rel = [];
  if (r.receivable) rel.push(docLinkBtn('应收单 ' + (r.receivable.order_no || ''), '余额 ' + fmtMoney((r.receivable.amount || 0) - (r.receivable.received || 0)) + ' · ' + (r.receivable.status || ''), 'receivables'));
  (r.receipts || []).forEach(x => rel.push(docLinkBtn('回款单 ' + x.receipt_no, fmtMoney(x.amount) + ' · ' + (x.receipt_date || ''), 'receipts')));
  rel.push(docLinkBtn('库存流水', (r.stock_logs_count || 0) + ' 条（按单号）', 'stock', { keyword: d.order_no || '' }));
  (r.invoices || []).forEach(x => rel.push(docLinkBtn('销项发票 ' + x.invoice_no, fmtMoney(x.total_amount) + ' · ' + (x.status || ''), 'invoices_out')));
  const head = `<div class="doc-head-card">
      <div class="doc-head-main"><span class="doc-head-no">${escapeHtml(d.order_no || '-')}</span>
        ${statusBadge(d.status)}<span class="doc-head-sub">${escapeHtml(d.customer_name || '-')} · ${escapeHtml(d.order_date || '-')}</span></div>
      <button type="button" class="btn btn-sm doc-print-preview" id="docPrintPreview">打印预览</button>
    </div>`;
  const info = `<div class="info-grid">
       <div><span class="info-label">客户：</span>${escapeHtml(d.customer_name || '-')}</div>
       <div><span class="info-label">联系人：</span>${escapeHtml(d.contact || '-')} ${escapeHtml(d.phone || '')}</div>
       <div><span class="info-label">仓库：</span>${escapeHtml(d.warehouse_name || '-')}</div>
       <div><span class="info-label">日期：</span>${escapeHtml(d.order_date || '-')}</div>
       <div><span class="info-label">状态：</span>${statusBadge(d.status)}</div>
       <div><span class="info-label">创建人：</span>${escapeHtml(d.created_by || '-')}</div>
       <div><span class="info-label">备注：</span>${escapeHtml(d.remark || '-')}</div>
     </div>`;
  const table = `<div class="table-wrap"><table class="detail-table">
       <thead><tr><th>商品</th><th class="num">售价</th>
         <th class="num">成本价</th><th class="num">数量</th><th class="num">金额</th></tr></thead>
       <tbody>${itemRows}</tbody></table></div>
     <div class="detail-total">
       <div>总额：<strong>${fmtMoney(d.total_amount)}</strong></div>
       <div>优惠：<strong>${fmtMoney(d.discount)}</strong></div>
       <div>成本：<strong>${fmtMoney(d.total_cost)}</strong></div>
       <div>毛利：<strong class="${(d.gross_profit || 0) >= 0 ? 'text-success' : 'text-danger'}">${fmtMoney(d.gross_profit)}</strong></div>
       <div style="font-size:18px">实收：<strong class="text-danger">${fmtMoney(d.final_amount)}</strong></div>
     </div>`;
  return head + docSec('主表信息', info) + docSec('商品明细', table) +
    docSec('状态时间线', docTimelineHtml(d.timeline)) + docSec('关联单据', `<div class="doc-links">${rel.join('')}</div>`);
}

async function showSODetail(oid) {
  const d = await api('/api/sales_orders/' + oid + '/full');
  openModal('销售订单详情', _soDetailBodyHtml(d),
    `<button class="btn" id="soPrint">打印送货单</button>
     <button class="btn" id="soClose">关闭</button>`, '880px');
  bindDocNav($('#modalBody'));
  docPrintPreviewBtn(() => printSalesOrder(oid));
  $('#soClose').addEventListener('click', closeModal);
  $('#soPrint').addEventListener('click', () => printSalesOrder(oid));
}

// 销售订单详情抽屉（P7 滑出；P8 动作：确认出库 / 取消订单 / 打印送货单，操作前二次确认，成功后刷新列表与抽屉）
function _soDrawerFootHtml(status) {
  if (!status) return '<button type="button" class="btn" id="drClose">关闭</button>';
  const btns = [];
  if (status === '待确认' && roleCan('sales.confirm')) btns.push('<button type="button" class="btn btn-primary" id="drConfirm">确认出库</button>');
  if (status !== '已取消' && roleCan('sales.cancel')) btns.push('<button type="button" class="btn btn-danger" id="drCancel">取消订单</button>');
  btns.push('<button type="button" class="btn" id="drPrint">打印送货单</button>');
  btns.push('<button type="button" class="btn" id="drModal">弹窗查看</button>');
  btns.push('<button type="button" class="btn" id="drClose">关闭</button>');
  return btns.join('');
}
function _bindSODrawerFoot(panel, oid, d) {
  const foot = panel.querySelector('#drawerFoot');
  const status = d ? d.status : null;
  foot.innerHTML = _soDrawerFootHtml(status);
  const on = (id, fn) => { const el = foot.querySelector('#' + id); if (el) el.addEventListener('click', fn); };
  on('drClose', closeDrawer);
  on('drModal', () => { closeDrawer(); showSODetail(oid); });
  on('drPrint', () => printSalesOrder(oid));
  on('drConfirm', () => confirmDialog('确定出库？将扣减库存并生成应收。', async () => {
    try {
      await api('/api/sales_orders/' + oid + '/confirm', 'POST');
      toast('出库成功');
    } catch (e) {
      toast('出库失败：' + (e.message || '请稍后重试'), 'error');
    }
    if (typeof _listRefreshers.sales === 'function') _listRefreshers.sales();
    openSODrawer(oid);
  }));
  on('drCancel', () => confirmDialog('确定取消订单？' + (status === '已出库' ? '已出库订单将退回库存并删除对应应收。' : ''), async () => {
    try {
      await api('/api/sales_orders/' + oid + '/cancel', 'POST');
      toast('订单已取消');
    } catch (e) {
      toast('取消失败：' + (e.message || '请稍后重试'), 'error');
    }
    if (typeof _listRefreshers.sales === 'function') _listRefreshers.sales();
    openSODrawer(oid);
  }));
}
async function openSODrawer(oid) {
  const seq = _nextDrawerSeq();
  openDrawer({
    title: '销售订单详情', wide: true,
    body: '<div class="empty">' + UI_TEXT.loading + '</div>',
    foot: '<button type="button" class="btn" id="drClose">关闭</button>',
    onMount: (panel) => {
      const b = panel.querySelector('#drClose'); if (b) b.addEventListener('click', closeDrawer);
    }
  });
  try {
    const d = await api('/api/sales_orders/' + oid + '/full');
    if (!_isCurrentDrawer(seq)) return;
    const panel = _ensureDrawer().panel;
    const body = panel.querySelector('#drawerBody');
    body.innerHTML = _soDetailBodyHtml(d);
    body.scrollTop = 0;
    bindDocNav(body);
    docPrintPreviewBtn(() => printSalesOrder(oid));
    _bindSODrawerFoot(panel, oid, d);
  } catch (e) {
    if (!_isCurrentDrawer(seq)) return;
    const panel = _ensureDrawer().panel;
    const body = panel.querySelector('#drawerBody');
    body.innerHTML = `<div class="empty">详情加载失败：${escapeHtml(e.message || '请稍后重试')}</div>`;
    _bindSODrawerFoot(panel, oid, null);
  }
}

async function openSOCreateModal(whs, prefill) {
  const defaultWh = (whs && whs[0]) ? whs[0].id : '';
  const [customers, products, categories] = await Promise.all([
    api('/api/customers'),
    api('/api/products' + (defaultWh ? ('?warehouse_id=' + defaultWh) : '')),
    api('/api/categories').catch(() => [])
  ]);
  if (!customers.length) { toast('请先添加客户', 'error'); return; }
  if (!products.length) { toast('请先添加商品', 'error'); return; }
  if (!whs.length) { toast('请先添加仓库', 'error'); return; }

  let prodMap = {}, prodList = [];
  const setProducts = (list) => { prodMap = {}; prodList = (list || []).slice(); prodList.forEach(p => { prodMap[p.id] = p; }); };
  setProducts(products);
  const stockOf = (p) => (p && p.warehouse_stock != null) ? p.warehouse_stock : ((p && p.stock) || 0);
  const custMap = {};
  customers.forEach(c => { custMap[c.id] = c; });

  openModal(prefill
      ? `智能开单（${prefill.sourceTip || '解析'}）· 确认后提交`
      : '新建销售订单',
    `<div class="form-row">
       <div class="form-group"><label>客户 *</label>
         <select class="input" id="soCust"><option value="">-- 选择客户 --</option>
           ${customers.map(c => `<option value="${c.id}" data-credit="${c.credit_limit || 0}" data-ar="${c.ar_balance || 0}">${escapeHtml(c.code)} ${escapeHtml(c.name)}</option>`).join('')}
         </select></div>
       <div class="form-group"><label>仓库 *</label>
         <select class="input" id="soWh">${whs.map(w => `<option value="${w.id}">${escapeHtml(w.name)}</option>`).join('')}</select></div>
       <div class="form-group"><label>日期</label>
         <input type="date" class="input" id="soDate" value="${todayStr()}"></div>
     </div>
     <div class="form-hint warn-box hidden" id="soWarnings"></div>
     <div class="form-group"><label>商品明细 * <span class="text-muted" style="font-weight:400">（搜索/分类筛选商品；选中自动带出售价与本仓库存；Enter 下一字段或新增行）</span></label>
       <div class="picker-bar">
         <input class="input picker-scan" id="soScan" placeholder="扫码/输入编码或条码，回车加入" autocomplete="off">
         <input class="input picker-search" id="soProdSearch" placeholder="搜索商品名称 / 编码">
         <select class="input picker-cat" id="soProdCat"><option value="">全部分类</option>
           ${(categories || []).map(c => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join('')}</select>
         <span class="text-muted picker-count" id="soProdCount"></span>
       </div>
       <div class="scan-cands hidden" id="soScanCands"></div>
       <div class="items-table-wrap">
       <table class="table items-table">
         <thead><tr><th style="width:44%">商品</th><th style="width:16%">单价（元）</th>
           <th style="width:12%">数量</th><th>金额</th><th style="width:64px">操作</th></tr></thead>
         <tbody id="soItems"></tbody></table></div>
       <button type="button" class="btn btn-sm" id="soAddItem">+ 添加商品</button></div>
     <div class="form-row">
       <div class="form-group"><label>优惠金额（元）</label>
         <input type="number" class="input" id="soDiscount" value="0" step="0.01" min="0"></div>
       <div class="form-group"><label>应收合计</label>
         <div class="calc-lines">
           <div class="calc-line"><span>商品合计</span><strong id="soSubTotal">¥0.00</strong></div>
           <div class="calc-line"><span>优惠</span><strong id="soDiscountView">¥0.00</strong></div>
           <div class="total-amount" id="soTotal">¥0.00</div>
         </div></div>
     </div>
     <div class="form-group"><label>备注</label>
       <input class="input" id="soRemark"></div>`,
    `<button class="btn" id="soCancel">取消</button>
     <button class="btn" id="soSubmit">保存</button>
     <button class="btn btn-primary" id="soSubmitConfirm">保存并确认</button>`, '880px');

  const tbody = $('#soItems');
  const filterProducts = (selectedId) => {
    const kw = (($('#soProdSearch') || {}).value || '').trim().toLowerCase();
    const cid = (($('#soProdCat') || {}).value || '');
    return prodList.filter(p => {
      if (String(p.id) === String(selectedId)) return true;
      if (cid && String(p.category_id) !== String(cid)) return false;
      if (kw) {
        const hay = ((p.code || '') + ' ' + (p.name || '') + ' ' + (p.spec || '') + ' ' + (p.barcode || '')).toLowerCase();
        if (!hay.includes(kw)) return false;
      }
      return true;
    });
  };
  const productOptionsHtml = (selectedId) => {
    const list = filterProducts(selectedId);
    const cnt = $('#soProdCount'); if (cnt) cnt.textContent = `显示 ${list.length} / ${prodList.length} 个商品`;
    return list.map(p =>
      `<option value="${p.id}" data-price="${fenToYuan(p.sale_price)}" data-stock="${stockOf(p)}" ${String(p.id) === String(selectedId) ? 'selected' : ''}>${escapeHtml(p.code)} ${escapeHtml(p.name)}${p.spec ? ' ' + escapeHtml(p.spec) : ''}（库存 ${stockOf(p)}）</option>`).join('');
  };
  const refreshProductOptions = () => {
    tbody.querySelectorAll('tr').forEach(tr => {
      const sel = tr.querySelector('.item-product'); if (!sel) return;
      const cur = sel.value;
      sel.innerHTML = `<option value="">-- 选择商品 --</option>` + productOptionsHtml(cur);
      sel.value = cur;
      updateRowHint(tr);
    });
  };
  const rowProduct = (tr) => {
    const sel = tr.querySelector('.item-product');
    return sel && sel.value ? prodMap[sel.value] : null;
  };
  const updateRowHint = (tr) => {
    const hint = tr.querySelector('.item-stock'); if (!hint) return;
    const p = rowProduct(tr);
    const need = parseInt(tr.querySelector('.item-qty').value, 10) || 0;
    const info = tr.querySelector('.item-prod-info');
    if (info) info.innerHTML = orderProdInfoHtml(p, 'sale', p ? stockOf(p) : 0, need);
    if (!p) { hint.className = 'item-stock'; hint.textContent = '选择商品后显示库存与安全库存'; return; }
    const st = stockOf(p), safe = p.safety_stock || 0;
    let cls = 'item-stock';
    let txt = `本仓库存 ${st} · 安全库存 ${safe}`;
    if (st <= safe) { cls += ' warn'; txt += ' · 低于安全库存'; }
    if (need > st) { cls += ' danger'; txt += ` · 库存不足（需 ${need}）`; }
    hint.className = cls; hint.textContent = txt;
  };
  const calc = () => {
    let total = 0;
    const needByProduct = {};
    tbody.querySelectorAll('tr').forEach(tr => {
      const price = parseFloat(tr.querySelector('.item-price').value) || 0;
      const qty = parseInt(tr.querySelector('.item-qty').value, 10) || 0;
      const amt = yuanToFen(price) * qty;
      tr.querySelector('.item-amount').textContent = fmtMoney(amt);
      total += amt;
      const p = rowProduct(tr);
      if (p && qty > 0) needByProduct[p.id] = (needByProduct[p.id] || 0) + qty;
      updateRowHint(tr);
    });
    const disc = yuanToFen(parseFloat($('#soDiscount').value) || 0);
    const finalFen = Math.max(total - disc, 0);
    $('#soSubTotal').textContent = fmtMoney(total);
    $('#soDiscountView').textContent = (disc > 0 ? '-¥' : '¥') + fenToYuan(disc).toFixed(2);
    $('#soTotal').textContent = fmtMoney(finalFen);
    // 前端预提示（最终以后端校验为准）：库存不足 / 信用超额
    const warns = [];
    Object.keys(needByProduct).forEach(pid => {
      const p = prodMap[pid]; const need = needByProduct[pid]; const st = stockOf(p);
      if (need > st) warns.push(`库存不足：${p.name} 需 ${need}，本仓可用 ${st}`);
    });
    const cust = custMap[$('#soCust').value];
    if (cust && (cust.credit_limit || 0) > 0) {
      const bal = cust.ar_balance || 0;
      if (bal + finalFen > cust.credit_limit) {
        warns.push(`信用额度预警：应收余额 ${fmtMoney(bal)} + 本单 ${fmtMoney(finalFen)} > 额度 ${fmtMoney(cust.credit_limit)}`);
      }
    }
    const box = $('#soWarnings');
    if (warns.length) {
      box.className = 'form-hint warn-box';
      box.innerHTML = '<div>提交前提示（最终以后端校验为准）：</div><ul>' + warns.map(w => `<li>${escapeHtml(w)}</li>`).join('') + '</ul>';
    } else {
      box.className = 'form-hint warn-box hidden'; box.innerHTML = '';
    }
  };
  const addRow = () => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><select class="input item-product">
        <option value="">-- 选择商品 --</option>
        ${productOptionsHtml('')}
      </select><div class="item-prod-info"></div><div class="item-stock">选择商品后显示库存与安全库存</div></td>
      <td><input type="number" step="0.01" class="input item-price" value="0"></td>
      <td><input type="number" class="input item-qty" value="1" min="1"></td>
      <td class="item-amount">¥0.00</td>
      <td><button type="button" class="btn btn-sm btn-danger item-del">删除</button></td>`;
    tbody.appendChild(tr);
    tr.querySelector('.item-product').addEventListener('change', ev => {
      const opt = ev.target.selectedOptions[0];
      tr.querySelector('.item-price').value = opt && opt.dataset.price ? opt.dataset.price : 0;
      calc();
    });
    tr.querySelector('.item-price').addEventListener('input', calc);
    tr.querySelector('.item-qty').addEventListener('input', calc);
    tr.querySelector('.item-del').addEventListener('click', () => { tr.remove(); calc(); });
    calc();
  };
  $('#soProdSearch').addEventListener('input', refreshProductOptions);
  $('#soProdCat').addEventListener('change', refreshProductOptions);
  // P14-C：扫码/编码回车 → 命中唯一自动加行（已存在则数量+1），并聚焦数量
  const addProductFromScan = (p) => {
    if (!prodMap[p.id]) { prodList.push(p); prodMap[p.id] = p; refreshProductOptions(); }
    let row = null;
    tbody.querySelectorAll('tr').forEach(tr => {
      const sel = tr.querySelector('.item-product');
      if (sel && sel.value && String(sel.value) === String(p.id)) row = tr;
    });
    if (row) {
      const q = row.querySelector('.item-qty');
      q.value = (parseInt(q.value, 10) || 0) + 1;
      calc();
      q.focus(); q.select();
      toast('已在明细中，数量 +1', 'success');
      return;
    }
    tbody.querySelectorAll('tr').forEach(tr => {
      const sel = tr.querySelector('.item-product');
      if (!row && sel && !sel.value) row = tr;
    });
    if (!row) { addRow(); row = tbody.lastElementChild; }
    const sel = row.querySelector('.item-product');
    if (!Array.from(sel.options).some(o => o.value === String(p.id))) {
      if ($('#soProdSearch').value) $('#soProdSearch').value = '';
      if ($('#soProdCat').value) $('#soProdCat').value = '';
      refreshProductOptions();
    }
    sel.value = String(p.id);
    row.querySelector('.item-price').value = fenToYuan(p.sale_price);
    const q = row.querySelector('.item-qty');
    q.value = 1;
    calc();
    q.focus(); q.select();
  };
  _bindScanPicker({
    input: '#soScan', cands: '#soScanCands',
    getList: () => prodList, stockOf,
    getWh: () => $('#soWh').value,
    onPick: addProductFromScan
  });
  $('#soAddItem').addEventListener('click', addRow);
  $('#soDiscount').addEventListener('input', calc);
  $('#soCust').addEventListener('change', calc);
  $('#soWh').addEventListener('change', async () => {
    const wid = parseInt($('#soWh').value, 10);
    if (!wid) return;
    try {
      const list = await api('/api/products?warehouse_id=' + wid);
      setProducts(list);
      refreshProductOptions();
      calc();
    } catch (e) {}
  });
  addRow();

  // 键盘流（P8）：Enter 下一字段；数量回车到末行则新增一行并聚焦商品；Esc 由全局监听关闭弹窗
  $('#modalBody').onkeydown = (e) => {
    if (e.key !== 'Enter' || e.isComposing) return;
    const t = e.target;
    if (!t || t.tagName !== 'INPUT' || t.type === 'checkbox' || t.type === 'radio') return;
    e.preventDefault();
    const rows = $$('#soItems tr');
    const curTr = t.closest('#soItems tr');
    if (curTr && t.classList.contains('item-qty')) {
      const idx = rows.indexOf(curTr);
      if (idx === rows.length - 1) {
        addRow();
        const nr = $$('#soItems tr');
        const sel = nr[nr.length - 1].querySelector('.item-product'); if (sel) sel.focus();
        return;
      }
      const nextSel = rows[idx + 1].querySelector('.item-product'); if (nextSel) nextSel.focus();
      return;
    }
    const focusables = $$('#modalBody input, #modalBody select').filter(el => !el.disabled && el.offsetParent !== null);
    const submitBtn = $('#soSubmitConfirm') || $('#soSubmit');
    if (submitBtn) focusables.push(submitBtn);
    const i = focusables.indexOf(t);
    if (i >= 0 && i < focusables.length - 1) focusables[i + 1].focus();
  };

  // 智能开单预填（Text-to-Action）
  if (prefill) {
    if (prefill.customer_id) $('#soCust').value = String(prefill.customer_id);
    if (typeof prefill.discount === 'number') $('#soDiscount').value = fenToYuan(prefill.discount);
    if (prefill.remark) $('#soRemark').value = prefill.remark;
    if (prefill.items && prefill.items.length) {
      $$('#soItems tr').forEach(tr => tr.remove());
      prefill.items.forEach(it => {
        addRow();
        const trs = $$('#soItems tr');
        const tr = trs[trs.length - 1];
        tr.querySelector('.item-product').value = String(it.product_id);
        tr.querySelector('.item-product').dispatchEvent(new Event('change'));
        tr.querySelector('.item-price').value = fenToYuan(it.price);
        tr.querySelector('.item-qty').value = it.qty;
      });
    }
    calc();
    toast('已按指令预填，请核对后提交', 'success');
  }

  $('#soCancel').addEventListener('click', closeModal);
  const submitOrder = async (andConfirm) => {
    const customer_id = parseInt($('#soCust').value, 10);
    if (!customer_id) { toast('请选择客户', 'error'); return; }
    const items = [];
    tbody.querySelectorAll('tr').forEach(tr => {
      const pid = parseInt(tr.querySelector('.item-product').value, 10);
      const price = parseFloat(tr.querySelector('.item-price').value) || 0;
      const qty = parseInt(tr.querySelector('.item-qty').value, 10) || 0;
      if (pid && qty > 0) items.push({ product_id: pid, price, qty });
    });
    if (!items.length) { toast('请添加商品明细', 'error'); return; }
    const basePayload = {
      customer_id,
      warehouse_id: parseInt($('#soWh').value, 10),
      order_date: $('#soDate').value || todayStr(),
      discount: parseFloat($('#soDiscount').value) || 0,
      remark: $('#soRemark').value.trim(),
      items
    };
    const afterCreated = async (res) => {
      closeModal();
      toast('订单创建成功：' + res.order_no);
      if (andConfirm) {
        try {
          await api('/api/sales_orders/' + res.id + '/confirm', 'POST');
          toast('订单已创建并出库：' + res.order_no);
        } catch (e) {
          toast('订单已创建（' + res.order_no + '），但确认出库失败：' + (e.message || '请稍后重试') + '；订单仍为待确认', 'error');
        }
      }
      renderSales();
    };
    let res;
    try {
      res = await api('/api/sales_orders', 'POST', basePayload);
    } catch (e) {
      if (e.creditWarning) {
        confirmDialog(e.message + '\n\n是否强制下单？', async () => {
          try {
            const r2 = await api('/api/sales_orders', 'POST', Object.assign({}, basePayload, { force: 1 }));
            await afterCreated(r2);
          } catch (e2) {}
        });
      }
      return;
    }
    await afterCreated(res);
  };
  $('#soSubmit').addEventListener('click', () => submitOrder(false));
  $('#soSubmitConfirm').addEventListener('click', () => submitOrder(true));
}

/* ==================== 采购订单 ==================== */
async function renderPurchase() {
  const q = Object.assign({}, _navQuery); // 工作台待办跳转携带的筛选（status:'待确认'）
  const [probe, whs] = await Promise.all([api('/api/purchase_orders?limit=1&offset=0'), api('/api/warehouses')]);
  const renderRows = (data, err) => {
    if (err) return `<tr><td colspan="6" class="empty">加载失败：${escapeHtml(err)}</td></tr>`;
    return data.length ? data.map(o => `<tr class="row-click" data-row-id="${o.id}" tabindex="0" title="点击查看详情">
      <td>${escapeHtml(o.order_no)}</td>
      <td>${escapeHtml(o.supplier_name || '-')}</td>
      <td>${escapeHtml(o.order_date || '-')}</td>
      <td class="num">${fmtMoney(o.final_amount)}</td>
      <td>${statusBadge(o.status)}</td>
      <td><button class="btn-link" data-act="view" data-id="${o.id}">详情</button>
        ${o.status === '待确认' && roleCan('purchase.confirm') ? `<button class="btn-link" data-act="confirm" data-id="${o.id}">入库</button>` : ''}
        ${o.status !== '已取消' && roleCan('purchase.cancel') ? `<button class="btn-link danger" data-act="cancel" data-id="${o.id}">取消</button>` : ''}
        ${o.status !== '已入库' && roleCan('purchase.delete') ? `<button class="btn-link danger" data-act="del" data-id="${o.id}">删除</button>` : ''}
      </td>
    </tr>`).join('') : '<tr><td colspan="6" class="empty">暂无采购订单</td></tr>';
  };

  const hasAny = probe.length > 0;
  const tableArea = hasAny
    ? `<div class="table-wrap list-scroll"><table class="table">
        <thead><tr><th>订单号</th><th>供应商</th><th>日期</th><th class="num">实付</th>
          <th>状态</th><th style="width:220px">操作</th></tr></thead>
        <tbody id="poTbody">${loadingRow(6)}</tbody></table></div>
      ${pagerHtml()}`
    : emptyGuide(ICONS.download, '还没有采购订单', '采购订单用于补货入库，更新库存和成本。需要先有商品和供应商。', roleCan('purchase.create') ? '+ 新建采购订单' : '', 'poAddEmpty');

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="poSearch" placeholder="搜索订单号/供应商">
          <select class="input" id="poStatus">
            <option value="">全部状态</option>
            <option value="待确认">待确认</option>
            <option value="已入库">已入库</option>
            <option value="已取消">已取消</option>
          </select>
          <button class="btn btn-primary" id="poSearchBtn">查询</button>
          ${exportAllowed('purchase_orders') ? `<button class="btn" onclick="downloadWithDialog('/api/export/purchase_orders', 'purchase_orders_' + Date.now() + '.csv')">导出CSV</button>` : ''}
        </div>
        <div class="toolbar-right"><button class="btn btn-primary${roleCan('purchase.create') ? '' : ' hidden'}" id="poAdd">+ 新建采购订单</button></div>
      </div>
      ${tableArea}
    </div>`;

  let pager = null;
  const reloadList = (reset) => { if (pager) pager.reload(reset); };
  const bind = () => {
    const tb = $('#poTbody'); if (!tb) return;
    $$('[data-act]', tb).forEach(btn => btn.addEventListener('click', async (ev) => {
      ev.stopPropagation();
      const id = Number(btn.dataset.id), act = btn.dataset.act;
      if (act === 'view') showPODetail(id);
      else if (act === 'confirm') confirmDialog('确定入库？将增加库存、更新成本价、生成应付。', async () => {
        await api('/api/purchase_orders/' + id + '/confirm', 'POST');
        toast('入库成功'); reloadList(false);
      });
      else if (act === 'cancel') confirmDialog('确定取消订单？', async () => {
        await api('/api/purchase_orders/' + id + '/cancel', 'POST');
        toast('已取消'); reloadList(false);
      });
      else confirmDialog('确定删除？', async () => {
        await api('/api/purchase_orders/' + id, 'DELETE');
        toast('已删除'); reloadList(false);
      });
    }));
    $$('tr[data-row-id]', tb).forEach(tr => {
      tr.addEventListener('click', (ev) => {
        if (ev.target.closest('[data-act]')) return;
        openPODrawer(Number(tr.dataset.rowId));
      });
      tr.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter' && !(ev.target.closest && ev.target.closest('[data-act]'))) {
          ev.preventDefault(); openPODrawer(Number(tr.dataset.rowId));
        }
      });
    });
  };
  $('#poSearchBtn').addEventListener('click', () => reloadList(true));
  $('#poSearch').addEventListener('keydown', e => { if (e.key === 'Enter') reloadList(true); });
  $('#poStatus').addEventListener('change', () => reloadList(true));
  $('#poAdd').addEventListener('click', () => openPOCreateModal(whs));
  const poAddEmpty = $('#poAddEmpty'); if (poAddEmpty) poAddEmpty.addEventListener('click', () => openPOCreateModal(whs));
  if (q.status && $$('#poStatus option').some(o => o.value === q.status)) $('#poStatus').value = q.status;
  if (hasAny) {
    const fetchPage = (offset, limit) => api('/api/purchase_orders?keyword=' + encodeURIComponent($('#poSearch').value.trim()) +
      '&status=' + encodeURIComponent($('#poStatus').value) + '&limit=' + limit + '&offset=' + offset);
    pager = bindListPager($('#content'), fetchPage, (rows, err) => {
      const tb = $('#poTbody'); if (tb) { tb.innerHTML = renderRows(rows, err); bind(); }
    });
    _listRefreshers.purchase = () => reloadList(false);
    pager.reload(true);
  }
}

function _poDetailBodyHtml(d) {
  const items = d.items || [];
  const itemRows = items.length ? items.map(it => `<tr>
      <td><div class="doc-prod-cell">${docThumbHtml(it)}<div class="doc-prod-name">
        <strong>${escapeHtml(it.product_name || '-')}</strong>
        <small>${escapeHtml(it.product_code || '-')}${it.unit ? ' · ' + escapeHtml(it.unit) : ''}</small>
      </div></div></td>
      <td class="num">${fmtMoney(it.price)}</td>
      <td class="num">${fmtNum(it.qty)}</td>
      <td class="num">${fmtMoney(it.amount)}</td>
      <td>${escapeHtml(it.batch_no || '-')}</td>
      <td>${escapeHtml(it.expire_date || '-')}</td>
    </tr>`).join('') : '<tr><td colspan="6" class="empty">暂无明细</td></tr>';
  const r = d.related || {};
  const rel = [];
  if (r.payable) rel.push(docLinkBtn('应付单 ' + (r.payable.order_no || ''), '余额 ' + fmtMoney((r.payable.amount || 0) - (r.payable.paid || 0)) + ' · ' + (r.payable.status || ''), 'payables'));
  (r.payments || []).forEach(x => rel.push(docLinkBtn('付款单 ' + x.payment_no, fmtMoney(x.amount) + ' · ' + (x.payment_date || ''), 'payments')));
  rel.push(docLinkBtn('库存流水', (r.stock_logs_count || 0) + ' 条（按单号）', 'stock', { keyword: d.order_no || '' }));
  (r.invoices || []).forEach(x => rel.push(docLinkBtn('进项发票 ' + x.invoice_no, fmtMoney(x.total_amount) + ' · ' + (x.status || ''), 'invoices_in')));
  const head = `<div class="doc-head-card">
      <div class="doc-head-main"><span class="doc-head-no">${escapeHtml(d.order_no || '-')}</span>
        ${statusBadge(d.status)}<span class="doc-head-sub">${escapeHtml(d.supplier_name || '-')} · ${escapeHtml(d.order_date || '-')}</span></div>
      <button type="button" class="btn btn-sm doc-print-preview" id="docPrintPreview">打印预览</button>
    </div>`;
  const info = `<div class="info-grid">
       <div><span class="info-label">供应商：</span>${escapeHtml(d.supplier_name || '-')}</div>
       <div><span class="info-label">联系人：</span>${escapeHtml(d.contact || '-')} ${escapeHtml(d.phone || '')}</div>
       <div><span class="info-label">仓库：</span>${escapeHtml(d.warehouse_name || '-')}</div>
       <div><span class="info-label">日期：</span>${escapeHtml(d.order_date || '-')}</div>
       <div><span class="info-label">状态：</span>${statusBadge(d.status)}</div>
       <div><span class="info-label">创建人：</span>${escapeHtml(d.created_by || '-')}</div>
       <div><span class="info-label">备注：</span>${escapeHtml(d.remark || '-')}</div>
     </div>`;
  const table = `<div class="table-wrap"><table class="detail-table">
       <thead><tr><th>商品</th><th class="num">进价</th><th class="num">数量</th>
         <th class="num">金额</th><th>批次</th><th>有效期</th></tr></thead>
       <tbody>${itemRows}</tbody></table></div>
     <div class="detail-total">
       <div>总额：<strong>${fmtMoney(d.total_amount)}</strong></div>
       <div>优惠：<strong>${fmtMoney(d.discount)}</strong></div>
       <div style="font-size:18px">实付：<strong class="text-danger">${fmtMoney(d.final_amount)}</strong></div>
     </div>`;
  return head + docSec('主表信息', info) + docSec('商品明细', table) +
    docSec('状态时间线', docTimelineHtml(d.timeline)) + docSec('关联单据', `<div class="doc-links">${rel.join('')}</div>`);
}

async function showPODetail(oid) {
  const d = await api('/api/purchase_orders/' + oid + '/full');
  openModal('采购订单详情', _poDetailBodyHtml(d),
    `<button class="btn" id="poPrint">打印入库单</button>
     <button class="btn" id="poClose">关闭</button>`, '880px');
  bindDocNav($('#modalBody'));
  docPrintPreviewBtn(() => printPurchaseOrder(oid));
  $('#poClose').addEventListener('click', closeModal);
  $('#poPrint').addEventListener('click', () => printPurchaseOrder(oid));
}

// 采购订单详情抽屉（P7 滑出；P8 动作：确认入库 / 取消订单 / 打印采购单，操作前二次确认，成功后刷新列表与抽屉）
function _poDrawerFootHtml(status) {
  if (!status) return '<button type="button" class="btn" id="drClose">关闭</button>';
  const btns = [];
  if (status === '待确认' && roleCan('purchase.confirm')) btns.push('<button type="button" class="btn btn-primary" id="drConfirm">确认入库</button>');
  if (status !== '已取消' && roleCan('purchase.cancel')) btns.push('<button type="button" class="btn btn-danger" id="drCancel">取消订单</button>');
  btns.push('<button type="button" class="btn" id="drPrint">打印采购单</button>');
  btns.push('<button type="button" class="btn" id="drModal">弹窗查看</button>');
  btns.push('<button type="button" class="btn" id="drClose">关闭</button>');
  return btns.join('');
}
function _bindPODrawerFoot(panel, oid, d) {
  const foot = panel.querySelector('#drawerFoot');
  const status = d ? d.status : null;
  foot.innerHTML = _poDrawerFootHtml(status);
  const on = (id, fn) => { const el = foot.querySelector('#' + id); if (el) el.addEventListener('click', fn); };
  on('drClose', closeDrawer);
  on('drModal', () => { closeDrawer(); showPODetail(oid); });
  on('drPrint', () => printPurchaseOrder(oid));
  on('drConfirm', () => confirmDialog('确定入库？将增加库存、更新成本价并生成应付。', async () => {
    try {
      await api('/api/purchase_orders/' + oid + '/confirm', 'POST');
      toast('入库成功');
    } catch (e) {
      toast('入库失败：' + (e.message || '请稍后重试'), 'error');
    }
    if (typeof _listRefreshers.purchase === 'function') _listRefreshers.purchase();
    openPODrawer(oid);
  }));
  on('drCancel', () => confirmDialog('确定取消订单？' + (status === '已入库' ? '已入库订单将退回库存、恢复成本并删除对应应付。' : ''), async () => {
    try {
      await api('/api/purchase_orders/' + oid + '/cancel', 'POST');
      toast('订单已取消');
    } catch (e) {
      toast('取消失败：' + (e.message || '请稍后重试'), 'error');
    }
    if (typeof _listRefreshers.purchase === 'function') _listRefreshers.purchase();
    openPODrawer(oid);
  }));
}
async function openPODrawer(oid) {
  const seq = _nextDrawerSeq();
  openDrawer({
    title: '采购订单详情', wide: true,
    body: '<div class="empty">' + UI_TEXT.loading + '</div>',
    foot: '<button type="button" class="btn" id="drClose">关闭</button>',
    onMount: (panel) => {
      const b = panel.querySelector('#drClose'); if (b) b.addEventListener('click', closeDrawer);
    }
  });
  try {
    const d = await api('/api/purchase_orders/' + oid + '/full');
    if (!_isCurrentDrawer(seq)) return;
    const panel = _ensureDrawer().panel;
    const body = panel.querySelector('#drawerBody');
    body.innerHTML = _poDetailBodyHtml(d);
    body.scrollTop = 0;
    bindDocNav(body);
    docPrintPreviewBtn(() => printPurchaseOrder(oid));
    _bindPODrawerFoot(panel, oid, d);
  } catch (e) {
    if (!_isCurrentDrawer(seq)) return;
    const panel = _ensureDrawer().panel;
    const body = panel.querySelector('#drawerBody');
    body.innerHTML = `<div class="empty">详情加载失败：${escapeHtml(e.message || '请稍后重试')}</div>`;
    _bindPODrawerFoot(panel, oid, null);
  }
}

async function openPOCreateModal(whs) {
  const defaultWh = (whs && whs[0]) ? whs[0].id : '';
  const [suppliers, products, categories] = await Promise.all([
    api('/api/suppliers'),
    api('/api/products' + (defaultWh ? ('?warehouse_id=' + defaultWh) : '')),
    api('/api/categories').catch(() => [])
  ]);
  if (!suppliers.length) { toast('请先添加供应商', 'error'); return; }
  if (!products.length) { toast('请先添加商品', 'error'); return; }
  if (!whs.length) { toast('请先添加仓库', 'error'); return; }
  let prodMap = {}, prodList = [];
  const setProducts = (list) => { prodMap = {}; prodList = (list || []).slice(); prodList.forEach(p => { prodMap[p.id] = p; }); };
  setProducts(products);
  const stockOf = (p) => (p && p.warehouse_stock != null) ? p.warehouse_stock : ((p && p.stock) || 0);

  openModal('新建采购订单',
    `<div class="form-row">
       <div class="form-group"><label>供应商 *</label>
         <select class="input" id="poSup"><option value="">-- 选择供应商 --</option>
           ${suppliers.map(s => `<option value="${s.id}">${escapeHtml(s.code)} ${escapeHtml(s.name)}</option>`).join('')}
         </select></div>
       <div class="form-group"><label>仓库 *</label>
         <select class="input" id="poWh">${whs.map(w => `<option value="${w.id}">${escapeHtml(w.name)}</option>`).join('')}</select></div>
       <div class="form-group"><label>日期</label>
         <input type="date" class="input" id="poDate" value="${todayStr()}"></div>
     </div>
     <div class="form-group"><label>商品明细 * <span class="text-muted" style="font-weight:400">（搜索/分类筛选商品；选中自动带出进价与本仓库存；Enter 下一字段或新增行）</span></label>
       <div class="picker-bar">
         <input class="input picker-scan" id="poScan" placeholder="扫码/输入编码或条码，回车加入" autocomplete="off">
         <input class="input picker-search" id="poProdSearch" placeholder="搜索商品名称 / 编码">
         <select class="input picker-cat" id="poProdCat"><option value="">全部分类</option>
           ${(categories || []).map(c => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join('')}</select>
         <span class="text-muted picker-count" id="poProdCount"></span>
       </div>
       <div class="scan-cands hidden" id="poScanCands"></div>
       <div class="items-table-wrap">
       <table class="table items-table">
         <thead><tr><th style="width:36%">商品</th><th style="width:14%">进价（元）</th>
           <th style="width:11%">数量</th><th style="width:15%">批次</th>
           <th>金额</th><th style="width:64px">操作</th></tr></thead>
         <tbody id="poItems"></tbody></table></div>
       <button type="button" class="btn btn-sm" id="poAddItem">+ 添加商品</button></div>
     <div class="form-row">
       <div class="form-group"><label>优惠金额（元）</label>
         <input type="number" class="input" id="poDiscount" value="0" step="0.01" min="0"></div>
       <div class="form-group"><label>应付合计</label>
         <div class="calc-lines">
           <div class="calc-line"><span>商品合计</span><strong id="poSubTotal">¥0.00</strong></div>
           <div class="calc-line"><span>优惠</span><strong id="poDiscountView">¥0.00</strong></div>
           <div class="total-amount" id="poTotal">¥0.00</div>
         </div></div>
     </div>
     <div class="form-group"><label>备注</label>
       <input class="input" id="poRemark"></div>`,
    `<button class="btn" id="poCancel">取消</button>
     <button class="btn" id="poSubmit">保存</button>
     <button class="btn btn-primary" id="poSubmitConfirm">保存并确认</button>`, '940px');

  const tbody = $('#poItems');
  const filterProducts = (selectedId) => {
    const kw = (($('#poProdSearch') || {}).value || '').trim().toLowerCase();
    const cid = (($('#poProdCat') || {}).value || '');
    return prodList.filter(p => {
      if (String(p.id) === String(selectedId)) return true;
      if (cid && String(p.category_id) !== String(cid)) return false;
      if (kw) {
        const hay = ((p.code || '') + ' ' + (p.name || '') + ' ' + (p.spec || '') + ' ' + (p.barcode || '')).toLowerCase();
        if (!hay.includes(kw)) return false;
      }
      return true;
    });
  };
  const productOptionsHtml = (selectedId) => {
    const list = filterProducts(selectedId);
    const cnt = $('#poProdCount'); if (cnt) cnt.textContent = `显示 ${list.length} / ${prodList.length} 个商品`;
    return list.map(p =>
      `<option value="${p.id}" data-price="${fenToYuan(p.purchase_price)}" data-stock="${stockOf(p)}" ${String(p.id) === String(selectedId) ? 'selected' : ''}>${escapeHtml(p.code)} ${escapeHtml(p.name)}${p.spec ? ' ' + escapeHtml(p.spec) : ''}（库存 ${stockOf(p)}）</option>`).join('');
  };
  const refreshProductOptions = () => {
    tbody.querySelectorAll('tr').forEach(tr => {
      const sel = tr.querySelector('.item-product'); if (!sel) return;
      const cur = sel.value;
      sel.innerHTML = `<option value="">-- 选择商品 --</option>` + productOptionsHtml(cur);
      sel.value = cur;
      updateRowHint(tr);
    });
  };
  const rowProduct = (tr) => {
    const sel = tr.querySelector('.item-product');
    return sel && sel.value ? prodMap[sel.value] : null;
  };
  const updateRowHint = (tr) => {
    const hint = tr.querySelector('.item-stock'); if (!hint) return;
    const p = rowProduct(tr);
    const need = parseInt(tr.querySelector('.item-qty').value, 10) || 0;
    const info = tr.querySelector('.item-prod-info');
    if (info) info.innerHTML = orderProdInfoHtml(p, 'purchase', p ? stockOf(p) : 0, need);
    if (!p) { hint.className = 'item-stock'; hint.textContent = '选择商品后显示库存与安全库存'; return; }
    const st = stockOf(p), safe = p.safety_stock || 0;
    let cls = 'item-stock';
    let txt = `本仓库存 ${st} · 安全库存 ${safe}`;
    if (st <= safe) { cls += ' warn'; txt += ' · 低于安全库存，建议补货'; }
    if (need > st) { cls += ' danger'; txt += ` · 库存不足（需 ${need}，到货入库后增加库存）`; }
    hint.className = cls; hint.textContent = txt;
  };
  const calc = () => {
    let total = 0;
    tbody.querySelectorAll('tr').forEach(tr => {
      const price = parseFloat(tr.querySelector('.item-price').value) || 0;
      const qty = parseInt(tr.querySelector('.item-qty').value, 10) || 0;
      const amt = yuanToFen(price) * qty;
      tr.querySelector('.item-amount').textContent = fmtMoney(amt);
      total += amt;
      updateRowHint(tr);
    });
    const disc = yuanToFen(parseFloat($('#poDiscount').value) || 0);
    $('#poSubTotal').textContent = fmtMoney(total);
    $('#poDiscountView').textContent = (disc > 0 ? '-¥' : '¥') + fenToYuan(disc).toFixed(2);
    $('#poTotal').textContent = fmtMoney(Math.max(total - disc, 0));
  };
  const addRow = () => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><select class="input item-product">
        <option value="">-- 选择商品 --</option>
        ${productOptionsHtml('')}
      </select><div class="item-prod-info"></div><div class="item-stock">选择商品后显示库存与安全库存</div></td>
      <td><input type="number" step="0.01" class="input item-price" value="0"></td>
      <td><input type="number" class="input item-qty" value="1" min="1"></td>
      <td><input class="input item-batch"></td>
      <td class="item-amount">¥0.00</td>
      <td><button type="button" class="btn btn-sm btn-danger item-del">删除</button></td>`;
    tbody.appendChild(tr);
    tr.querySelector('.item-product').addEventListener('change', ev => {
      const opt = ev.target.selectedOptions[0];
      tr.querySelector('.item-price').value = opt && opt.dataset.price ? opt.dataset.price : 0;
      calc();
    });
    tr.querySelector('.item-price').addEventListener('input', calc);
    tr.querySelector('.item-qty').addEventListener('input', calc);
    tr.querySelector('.item-del').addEventListener('click', () => { tr.remove(); calc(); });
    calc();
  };
  $('#poProdSearch').addEventListener('input', refreshProductOptions);
  $('#poProdCat').addEventListener('change', refreshProductOptions);
  // P14-C：扫码/编码回车 → 命中唯一自动加行（已存在则数量+1），并聚焦数量
  const addProductFromScan = (p) => {
    if (!prodMap[p.id]) { prodList.push(p); prodMap[p.id] = p; refreshProductOptions(); }
    let row = null;
    tbody.querySelectorAll('tr').forEach(tr => {
      const sel = tr.querySelector('.item-product');
      if (sel && sel.value && String(sel.value) === String(p.id)) row = tr;
    });
    if (row) {
      const q = row.querySelector('.item-qty');
      q.value = (parseInt(q.value, 10) || 0) + 1;
      calc();
      q.focus(); q.select();
      toast('已在明细中，数量 +1', 'success');
      return;
    }
    tbody.querySelectorAll('tr').forEach(tr => {
      const sel = tr.querySelector('.item-product');
      if (!row && sel && !sel.value) row = tr;
    });
    if (!row) { addRow(); row = tbody.lastElementChild; }
    const sel = row.querySelector('.item-product');
    if (!Array.from(sel.options).some(o => o.value === String(p.id))) {
      if ($('#poProdSearch').value) $('#poProdSearch').value = '';
      if ($('#poProdCat').value) $('#poProdCat').value = '';
      refreshProductOptions();
    }
    sel.value = String(p.id);
    row.querySelector('.item-price').value = fenToYuan(p.purchase_price);
    const q = row.querySelector('.item-qty');
    q.value = 1;
    calc();
    q.focus(); q.select();
  };
  _bindScanPicker({
    input: '#poScan', cands: '#poScanCands',
    getList: () => prodList, stockOf,
    getWh: () => $('#poWh').value,
    onPick: addProductFromScan
  });
  $('#poAddItem').addEventListener('click', addRow);
  $('#poDiscount').addEventListener('input', calc);
  $('#poWh').addEventListener('change', async () => {
    const wid = parseInt($('#poWh').value, 10);
    if (!wid) return;
    try {
      const list = await api('/api/products?warehouse_id=' + wid);
      setProducts(list);
      refreshProductOptions();
      calc();
    } catch (e) {}
  });
  addRow();

  // 键盘流（P8）：Enter 下一字段；数量回车到末行则新增一行并聚焦商品；Esc 由全局监听关闭弹窗
  $('#modalBody').onkeydown = (e) => {
    if (e.key !== 'Enter' || e.isComposing) return;
    const t = e.target;
    if (!t || t.tagName !== 'INPUT' || t.type === 'checkbox' || t.type === 'radio') return;
    e.preventDefault();
    const rows = $$('#poItems tr');
    const curTr = t.closest('#poItems tr');
    if (curTr && t.classList.contains('item-qty')) {
      const idx = rows.indexOf(curTr);
      if (idx === rows.length - 1) {
        addRow();
        const nr = $$('#poItems tr');
        const sel = nr[nr.length - 1].querySelector('.item-product'); if (sel) sel.focus();
        return;
      }
      const nextSel = rows[idx + 1].querySelector('.item-product'); if (nextSel) nextSel.focus();
      return;
    }
    const focusables = $$('#modalBody input, #modalBody select').filter(el => !el.disabled && el.offsetParent !== null);
    const submitBtn = $('#poSubmitConfirm') || $('#poSubmit');
    if (submitBtn) focusables.push(submitBtn);
    const i = focusables.indexOf(t);
    if (i >= 0 && i < focusables.length - 1) focusables[i + 1].focus();
  };

  $('#poCancel').addEventListener('click', closeModal);
  const submitOrder = async (andConfirm) => {
    const supplier_id = parseInt($('#poSup').value, 10);
    if (!supplier_id) { toast('请选择供应商', 'error'); return; }
    const items = [];
    tbody.querySelectorAll('tr').forEach(tr => {
      const pid = parseInt(tr.querySelector('.item-product').value, 10);
      const price = parseFloat(tr.querySelector('.item-price').value) || 0;
      const qty = parseInt(tr.querySelector('.item-qty').value, 10) || 0;
      if (pid && qty > 0) items.push({
        product_id: pid, price, qty,
        batch_no: tr.querySelector('.item-batch').value.trim()
      });
    });
    if (!items.length) { toast('请添加商品明细', 'error'); return; }
    const payload = {
      supplier_id,
      warehouse_id: parseInt($('#poWh').value, 10),
      order_date: $('#poDate').value || todayStr(),
      discount: parseFloat($('#poDiscount').value) || 0,
      remark: $('#poRemark').value.trim(),
      items
    };
    let res;
    try {
      res = await api('/api/purchase_orders', 'POST', payload);
    } catch (e) { return; }
    closeModal();
    toast('采购订单创建成功：' + res.order_no);
    if (andConfirm) {
      try {
        await api('/api/purchase_orders/' + res.id + '/confirm', 'POST');
        toast('采购订单已创建并入库：' + res.order_no);
      } catch (e) {
        toast('采购订单已创建（' + res.order_no + '），但确认入库失败：' + (e.message || '请稍后重试') + '；订单仍为待确认', 'error');
      }
    }
    renderPurchase();
  };
  $('#poSubmit').addEventListener('click', () => submitOrder(false));
  $('#poSubmitConfirm').addEventListener('click', () => submitOrder(true));
}

/* ==================== 应收 / 应付 ==================== */
async function renderReceivables() {
  const q = Object.assign({}, _navQuery); // 工作台待办跳转筛选（overdue:1）/ P12-D 账龄下钻 aging:'0-30'...
  const financeHealth = await api('/api/analytics/finance-health').catch(() => null);
  const renderRows = (data, err) => {
    if (err) return `<tr><td colspan="7" class="empty">加载失败：${escapeHtml(err)}</td></tr>`;
    return data.length ? data.map(r => `<tr>
      <td>${escapeHtml(r.order_no)}</td>
      <td>${escapeHtml(r.customer_name || '-')}</td>
      <td class="num">${fmtMoney(r.amount)}</td>
      <td class="num text-success">${fmtMoney(r.received)}</td>
      <td class="num text-danger">${fmtMoney((r.amount || 0) - (r.received || 0))}</td>
      <td>${statusBadge(r.status)}</td>
      <td>${escapeHtml(r.due_date || '-')}</td>
    </tr>`).join('') : '<tr><td colspan="7" class="empty">暂无应收</td></tr>';
  };

  $('#content').innerHTML = `
    ${financeHealth ? anaFinanceHealthHtml(financeHealth) : '<div class="card ana-card"><div class="ana-empty">财务健康度暂无数据</div></div>'}
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="rSearch" placeholder="搜索订单号/客户">
          <select class="input" id="rStatus">
            <option value="">全部</option>
            <option value="未收">未收</option>
            <option value="部分收款">部分收款</option>
            <option value="已收完">已收完</option>
          </select>
          <select class="input" id="rAgingFilter" title="按创建日期距今天数筛选账龄（仅未结清余额）">
            <option value="">全部账龄</option>
            <option value="0-30">账龄 0-30 天</option>
            <option value="31-60">账龄 31-60 天</option>
            <option value="61-90">账龄 61-90 天</option>
            <option value="90+">账龄 90+ 天</option>
          </select>
          <label class="flt-check" title="仅显示已过到期日且尚有余额的应收">
            <input type="checkbox" id="rOverdue"> 仅看逾期
          </label>
          <button class="btn btn-primary" id="rSearchBtn">查询</button>
          <button class="btn" id="rAging">账龄分析</button>
          ${exportAllowed('receivables') ? `<button class="btn" onclick="downloadWithDialog('/api/export/receivables', 'receivables_' + Date.now() + '.csv')">导出CSV</button>` : ''}
        </div>
      </div>
      <div class="table-wrap list-scroll"><table class="table">
        <thead><tr><th>订单号</th><th>客户</th><th class="num">应收</th>
          <th class="num">已收</th><th class="num">余额</th><th>状态</th><th>到期日</th></tr></thead>
        <tbody id="rTbody">${loadingRow(7)}</tbody></table></div>
      ${pagerHtml()}
    </div>`;

  const fetchPage = (offset, limit) => {
    const kw = $('#rSearch').value.trim(), st = $('#rStatus').value;
    const od = $('#rOverdue') && $('#rOverdue').checked ? '1' : '';
    const ag = $('#rAgingFilter') ? $('#rAgingFilter').value : '';
    return api('/api/receivables?keyword=' + encodeURIComponent(kw) + '&status=' + encodeURIComponent(st) +
      '&overdue=' + od + '&aging=' + encodeURIComponent(ag) + '&limit=' + limit + '&offset=' + offset);
  };
  const pager = bindListPager($('#content'), fetchPage, (rows, err) => { $('#rTbody').innerHTML = renderRows(rows, err); });
  anaBindFinanceHealth();
  $('#rSearchBtn').addEventListener('click', () => pager.reload(true));
  $('#rSearch').addEventListener('keydown', e => { if (e.key === 'Enter') pager.reload(true); });
  $('#rStatus').addEventListener('change', () => pager.reload(true));
  $('#rAgingFilter').addEventListener('change', () => pager.reload(true));
  $('#rOverdue').addEventListener('change', () => pager.reload(true));
  $('#rAging').addEventListener('click', async () => {
    const d = await api('/api/receivables/aging');
    const sumRows = d.summary.map(s =>
      `<tr><td>${s.bucket} 天</td><td class="num">${fmtMoney(s.amount)}</td></tr>`).join('');
    const detRows = d.details.map(x => `<tr>
        <td>${escapeHtml(x.order_no)}</td>
        <td>${escapeHtml(x.customer_name || '-')}</td>
        <td class="num">${fmtMoney(x.balance)}</td>
        <td class="num">${x.days}</td><td>${x.bucket}</td>
      </tr>`).join('');
    openModal('账龄分析',
      `<div class="card-title">汇总</div>
       <table class="detail-table" style="margin-bottom:16px">
         <thead><tr><th>账龄</th><th class="num">金额</th></tr></thead>
         <tbody>${sumRows}</tbody></table>
       <div class="card-title">明细</div>
       <div style="max-height:300px;overflow:auto"><table class="detail-table">
         <thead><tr><th>订单号</th><th>客户</th><th class="num">余额</th>
           <th class="num">账龄(天)</th><th>区间</th></tr></thead>
         <tbody>${detRows || '<tr><td colspan="5" class="empty">无数据</td></tr>'}</tbody></table></div>`,
      `<button class="btn" id="agClose">关闭</button>`, '720px');
    $('#agClose').addEventListener('click', closeModal);
  });
  if (q.overdue) $('#rOverdue').checked = true;
  if (q.aging && $$('#rAgingFilter option').some(o => o.value === q.aging)) $('#rAgingFilter').value = q.aging;
  pager.reload(true);
}

async function renderPayables() {
  const q = Object.assign({}, _navQuery); // P12-D 账龄下钻 aging:'0-30'...
  const financeHealth = await api('/api/analytics/finance-health').catch(() => null);
  const renderRows = (data, err) => {
    if (err) return `<tr><td colspan="7" class="empty">加载失败：${escapeHtml(err)}</td></tr>`;
    return data.length ? data.map(r => `<tr>
      <td>${escapeHtml(r.order_no)}</td>
      <td>${escapeHtml(r.supplier_name || '-')}</td>
      <td class="num">${fmtMoney(r.amount)}</td>
      <td class="num text-success">${fmtMoney(r.paid)}</td>
      <td class="num text-danger">${fmtMoney((r.amount || 0) - (r.paid || 0))}</td>
      <td>${statusBadge(r.status)}</td>
      <td>${escapeHtml(r.due_date || '-')}</td>
    </tr>`).join('') : '<tr><td colspan="7" class="empty">暂无应付</td></tr>';
  };

  $('#content').innerHTML = `
    ${financeHealth ? anaFinanceHealthHtml(financeHealth) : '<div class="card ana-card"><div class="ana-empty">财务健康度暂无数据</div></div>'}
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="paySearch" placeholder="搜索订单号/供应商">
          <select class="input" id="payAgingFilter" title="按创建日期距今天数筛选账龄（仅未结清余额）">
            <option value="">全部账龄</option>
            <option value="0-30">账龄 0-30 天</option>
            <option value="31-60">账龄 31-60 天</option>
            <option value="61-90">账龄 61-90 天</option>
            <option value="90+">账龄 90+ 天</option>
          </select>
          <label class="flt-check" title="仅显示已过到期日且尚有余额的应付">
            <input type="checkbox" id="payOverdue"> 仅看逾期
          </label>
          <button class="btn btn-primary" id="paySearchBtn">查询</button>
          ${exportAllowed('payables') ? `<button class="btn" onclick="downloadWithDialog('/api/export/payables', 'payables_' + Date.now() + '.csv')">导出CSV</button>` : ''}
        </div>
      </div>
      <div class="table-wrap list-scroll"><table class="table">
        <thead><tr><th>订单号</th><th>供应商</th><th class="num">应付</th>
          <th class="num">已付</th><th class="num">余额</th><th>状态</th><th>到期日</th></tr></thead>
        <tbody id="payTbody">${loadingRow(7)}</tbody></table></div>
      ${pagerHtml()}
    </div>`;

  const fetchPage = (offset, limit) => api('/api/payables?keyword=' + encodeURIComponent($('#paySearch').value.trim()) +
    '&aging=' + encodeURIComponent($('#payAgingFilter') ? $('#payAgingFilter').value : '') +
    '&overdue=' + ($('#payOverdue') && $('#payOverdue').checked ? '1' : '') +
    '&limit=' + limit + '&offset=' + offset);
  const pager = bindListPager($('#content'), fetchPage, (rows, err) => { $('#payTbody').innerHTML = renderRows(rows, err); });
  anaBindFinanceHealth();
  $('#paySearchBtn').addEventListener('click', () => pager.reload(true));
  $('#paySearch').addEventListener('keydown', e => { if (e.key === 'Enter') pager.reload(true); });
  $('#payAgingFilter').addEventListener('change', () => pager.reload(true));
  $('#payOverdue').addEventListener('change', () => pager.reload(true));
  if (q.aging && $$('#payAgingFilter option').some(o => o.value === q.aging)) $('#payAgingFilter').value = q.aging;
  if (q.overdue) $('#payOverdue').checked = true;
  pager.reload(true);
}

/* ==================== 回款 / 付款 ==================== */
async function renderReceipts() {
  const list = await api('/api/receipts');
  const rows = list.length ? list.map(r => `<tr>
      <td>${escapeHtml(r.receipt_no)}</td>
      <td>${escapeHtml(r.customer_name || '-')}</td>
      <td>${escapeHtml(r.account_name || '-')}</td>
      <td class="num">${fmtMoney(r.amount)}</td>
      <td>${escapeHtml(r.method || '-')}</td>
      <td>${escapeHtml(r.receipt_date || '-')}</td>
    </tr>`).join('') : '<tr><td colspan="6" class="empty">暂无回款</td></tr>';

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left"><strong>回款单</strong></div>
        <div class="toolbar-right"><button class="btn btn-primary${roleCan('receipts.create') ? '' : ' hidden'}" id="rcAdd">+ 登记回款</button></div>
      </div>
      <div class="table-wrap"><table class="table">
        <thead><tr><th>单号</th><th>客户</th><th>收款账户</th><th class="num">金额</th>
          <th>方式</th><th>日期</th></tr></thead>
        <tbody>${rows}</tbody></table></div>
    </div>`;

  $('#rcAdd').addEventListener('click', () => openReceiptModal());
}

async function openReceiptModal() {
  const [customers, accounts] = await Promise.all([
    api('/api/customers'), api('/api/fund_accounts')
  ]);
  if (!customers.length || !accounts.length) {
    toast('请先添加客户和资金账户', 'error'); return;
  }
  const allRec = await api('/api/receivables');
  const pending = allRec.filter(r => (r.amount || 0) - (r.received || 0) > 0);

  openModal('回款登记',
    `<div class="form-row">
       <div class="form-group"><label>客户 *</label>
         <select class="input" id="rcCust"><option value="">-- 选择 --</option>
           ${customers.map(c => `<option value="${c.id}">${escapeHtml(c.code)} ${escapeHtml(c.name)}</option>`).join('')}
         </select></div>
       <div class="form-group"><label>账户 *</label>
         <select class="input" id="rcAcc">${accounts.map(a =>
           `<option value="${a.id}">${escapeHtml(a.name)}（余额 ${fmtMoney(a.balance)}）</option>`).join('')}</select></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>方式</label>
         <select class="input" id="rcMethod">
           <option value="银行转账">银行转账</option><option value="现金">现金</option>
           <option value="支票">支票</option><option value="支付宝">支付宝</option><option value="微信">微信</option>
         </select></div>
       <div class="form-group"><label>日期</label>
         <input type="date" class="input" id="rcDate" value="${todayStr()}"></div>
     </div>
     <div class="form-group"><label>核销明细（勾选自动带出余额，可修改）</label>
       <div style="max-height:260px;overflow:auto">
         <table class="detail-table">
           <thead><tr><th style="width:40px">选</th><th>订单号</th><th class="num">应收</th>
             <th class="num">余额</th><th style="width:120px">本次核销(元)</th></tr></thead>
           <tbody id="rcTbody"></tbody></table></div></div>
     <div class="form-row">
       <div class="form-group"><label>收款金额合计</label>
         <div class="total-amount" id="rcTotal">¥0.00</div></div>
       <div class="form-group"><label>备注</label>
         <input class="input" id="rcRemark"></div>
     </div>`,
    `<button class="btn" id="rcCancel">取消</button>
     <button class="btn btn-primary" id="rcSave">提交</button>`, '860px');

  const tbody = $('#rcTbody');
  const calc = () => {
    let total = 0;
    tbody.querySelectorAll('tr').forEach(tr => {
      if (tr.querySelector('.rc-check').checked) {
        total += yuanToFen(parseFloat(tr.querySelector('.rc-amt').value) || 0);
      }
    });
    $('#rcTotal').textContent = fmtMoney(total);
  };
  const renderRecs = (custId) => {
    const filtered = custId ? pending.filter(r => r.customer_id === custId) : [];
    tbody.innerHTML = filtered.length
      ? filtered.map(r => {
          const bal = (r.amount || 0) - (r.received || 0);
          return `<tr>
            <td><input type="checkbox" class="rc-check" data-id="${r.id}"></td>
            <td>${escapeHtml(r.order_no)}</td>
            <td class="num">${fmtMoney(r.amount)}</td>
            <td class="num text-danger">${fmtMoney(bal)}</td>
            <td><input type="number" step="0.01" class="input rc-amt" data-max="${fenToYuan(bal)}" value="0"></td>
          </tr>`;
        }).join('')
      : '<tr><td colspan="5" class="empty">该客户暂无未收完的应收</td></tr>';
    bindRows();
  };
  const bindRows = () => {
    tbody.querySelectorAll('.rc-check').forEach(cb => cb.addEventListener('change', () => {
      const tr = cb.closest('tr');
      if (cb.checked) tr.querySelector('.rc-amt').value = tr.querySelector('.rc-amt').dataset.max;
      else tr.querySelector('.rc-amt').value = 0;
      calc();
    }));
    tbody.querySelectorAll('.rc-amt').forEach(inp => inp.addEventListener('input', calc));
  };
  $('#rcCust').addEventListener('change', () => renderRecs(parseInt($('#rcCust').value, 10) || 0));
  $('#rcCancel').addEventListener('click', closeModal);
  $('#rcSave').addEventListener('click', async () => {
    const customer_id = parseInt($('#rcCust').value, 10);
    const account_id = parseInt($('#rcAcc').value, 10);
    if (!customer_id) { toast('请选择客户', 'error'); return; }
    const items = [];
    let total = 0;
    tbody.querySelectorAll('tr').forEach(tr => {
      const cb = tr.querySelector('.rc-check');
      if (cb && cb.checked) {
        const amt = parseFloat(tr.querySelector('.rc-amt').value) || 0;
        if (amt > 0) {
          items.push({ receivable_id: parseInt(cb.dataset.id, 10), amount: amt });
          total += amt;
        }
      }
    });
    if (!items.length) { toast('请选择核销明细', 'error'); return; }
    try {
      const res = await api('/api/receipts', 'POST', {
        customer_id, account_id, amount: total,
        method: $('#rcMethod').value,
        receipt_date: $('#rcDate').value,
        remark: $('#rcRemark').value.trim(),
        items
      });
      closeModal(); toast('回款成功：' + res.receipt_no);
      renderReceipts();
    } catch (e) {}
  });
}

async function renderPayments() {
  const list = await api('/api/payments');
  const rows = list.length ? list.map(r => `<tr>
      <td>${escapeHtml(r.payment_no)}</td>
      <td>${escapeHtml(r.supplier_name || '-')}</td>
      <td>${escapeHtml(r.account_name || '-')}</td>
      <td class="num">${fmtMoney(r.amount)}</td>
      <td>${escapeHtml(r.method || '-')}</td>
      <td>${escapeHtml(r.payment_date || '-')}</td>
    </tr>`).join('') : '<tr><td colspan="6" class="empty">暂无付款</td></tr>';

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left"><strong>付款单</strong></div>
        <div class="toolbar-right"><button class="btn btn-primary${roleCan('payments.create') ? '' : ' hidden'}" id="pyAdd">+ 登记付款</button></div>
      </div>
      <div class="table-wrap"><table class="table">
        <thead><tr><th>单号</th><th>供应商</th><th>付款账户</th><th class="num">金额</th>
          <th>方式</th><th>日期</th></tr></thead>
        <tbody>${rows}</tbody></table></div>
    </div>`;

  $('#pyAdd').addEventListener('click', () => openPaymentModal());
}

async function openPaymentModal() {
  const [suppliers, accounts] = await Promise.all([
    api('/api/suppliers'), api('/api/fund_accounts')
  ]);
  if (!suppliers.length || !accounts.length) {
    toast('请先添加供应商和资金账户', 'error'); return;
  }
  const allPay = await api('/api/payables');
  const pending = allPay.filter(p => (p.amount || 0) - (p.paid || 0) > 0);

  openModal('付款登记',
    `<div class="form-row">
       <div class="form-group"><label>供应商 *</label>
         <select class="input" id="pySup"><option value="">-- 选择 --</option>
           ${suppliers.map(s => `<option value="${s.id}">${escapeHtml(s.code)} ${escapeHtml(s.name)}</option>`).join('')}
         </select></div>
       <div class="form-group"><label>账户 *</label>
         <select class="input" id="pyAcc">${accounts.map(a =>
           `<option value="${a.id}">${escapeHtml(a.name)}（余额 ${fmtMoney(a.balance)}）</option>`).join('')}</select></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>方式</label>
         <select class="input" id="pyMethod">
           <option value="银行转账">银行转账</option><option value="现金">现金</option><option value="支票">支票</option>
         </select></div>
       <div class="form-group"><label>日期</label>
         <input type="date" class="input" id="pyDate" value="${todayStr()}"></div>
     </div>
     <div class="form-group"><label>核销明细</label>
       <div style="max-height:260px;overflow:auto">
         <table class="detail-table">
           <thead><tr><th style="width:40px">选</th><th>订单号</th><th class="num">应付</th>
             <th class="num">余额</th><th style="width:120px">本次核销(元)</th></tr></thead>
           <tbody id="pyTbody"></tbody></table></div></div>
     <div class="form-row">
       <div class="form-group"><label>付款金额合计</label>
         <div class="total-amount" id="pyTotal">¥0.00</div></div>
       <div class="form-group"><label>备注</label>
         <input class="input" id="pyRemark"></div>
     </div>`,
    `<button class="btn" id="pyCancel">取消</button>
     <button class="btn btn-primary" id="pySave">提交</button>`, '860px');

  const tbody = $('#pyTbody');
  const calc = () => {
    let total = 0;
    tbody.querySelectorAll('tr').forEach(tr => {
      if (tr.querySelector('.py-check').checked) {
        total += yuanToFen(parseFloat(tr.querySelector('.py-amt').value) || 0);
      }
    });
    $('#pyTotal').textContent = fmtMoney(total);
  };
  const renderPays = (supId) => {
    const filtered = supId ? pending.filter(p => p.supplier_id === supId) : [];
    tbody.innerHTML = filtered.length
      ? filtered.map(p => {
          const bal = (p.amount || 0) - (p.paid || 0);
          return `<tr>
            <td><input type="checkbox" class="py-check" data-id="${p.id}"></td>
            <td>${escapeHtml(p.order_no)}</td>
            <td class="num">${fmtMoney(p.amount)}</td>
            <td class="num text-danger">${fmtMoney(bal)}</td>
            <td><input type="number" step="0.01" class="input py-amt" data-max="${fenToYuan(bal)}" value="0"></td>
          </tr>`;
        }).join('')
      : '<tr><td colspan="5" class="empty">该供应商暂无未付完的应付</td></tr>';
    bindRows();
  };
  const bindRows = () => {
    tbody.querySelectorAll('.py-check').forEach(cb => cb.addEventListener('change', () => {
      const tr = cb.closest('tr');
      if (cb.checked) tr.querySelector('.py-amt').value = tr.querySelector('.py-amt').dataset.max;
      else tr.querySelector('.py-amt').value = 0;
      calc();
    }));
    tbody.querySelectorAll('.py-amt').forEach(inp => inp.addEventListener('input', calc));
  };
  $('#pySup').addEventListener('change', () => renderPays(parseInt($('#pySup').value, 10) || 0));
  $('#pyCancel').addEventListener('click', closeModal);
  $('#pySave').addEventListener('click', async () => {
    const supplier_id = parseInt($('#pySup').value, 10);
    const account_id = parseInt($('#pyAcc').value, 10);
    if (!supplier_id) { toast('请选择供应商', 'error'); return; }
    const items = [];
    let total = 0;
    tbody.querySelectorAll('tr').forEach(tr => {
      const cb = tr.querySelector('.py-check');
      if (cb && cb.checked) {
        const amt = parseFloat(tr.querySelector('.py-amt').value) || 0;
        if (amt > 0) {
          items.push({ payable_id: parseInt(cb.dataset.id, 10), amount: amt });
          total += amt;
        }
      }
    });
    if (!items.length) { toast('请选择核销明细', 'error'); return; }
    try {
      const res = await api('/api/payments', 'POST', {
        supplier_id, account_id, amount: total,
        method: $('#pyMethod').value,
        payment_date: $('#pyDate').value,
        remark: $('#pyRemark').value.trim(),
        items
      });
      closeModal(); toast('付款成功：' + res.payment_no);
      renderPayments();
    } catch (e) {}
  });
}

/* ==================== 资金账户 ==================== */
async function renderFund() {
  const accounts = await api('/api/fund_accounts');
  const accRows = accounts.length ? accounts.map(a => `<tr>
      <td>${escapeHtml(a.code)}</td><td>${escapeHtml(a.name)}</td>
      <td>${escapeHtml(a.atype || '-')}</td>
      <td class="num ${a.balance >= 0 ? 'text-success' : 'text-danger'}">${fmtMoney(a.balance)}</td>
      <td>${currentUser.role === 'admin' ? `
        <button class="btn-link" data-act="edit" data-id="${a.id}">编辑</button>
        <button class="btn-link danger" data-act="del" data-id="${a.id}">删除</button>` : '-'}</td>
    </tr>`).join('') : '<tr><td colspan="5" class="empty">暂无资金账户</td></tr>';
  const renderLogRows = (data, err) => {
    if (err) return `<tr><td colspan="7" class="empty">加载失败：${escapeHtml(err)}</td></tr>`;
    return data.length ? data.map(l => `<tr>
      <td>${escapeHtml(shortTime(l.created_at))}</td>
      <td>${escapeHtml(l.account_name || '-')}</td>
      <td><span class="badge ${l.amount >= 0 ? 'badge-success' : 'badge-danger'}">${escapeHtml(l.change_type)}</span></td>
      <td class="num ${l.amount >= 0 ? 'text-success' : 'text-danger'}">${l.amount >= 0 ? '+' : ''}${fmtMoney(l.amount)}</td>
      <td class="num">${fmtMoney(l.before_balance)}</td>
      <td class="num">${fmtMoney(l.after_balance)}</td>
      <td>${escapeHtml(l.ref_no || '-')}</td>
    </tr>`).join('') : '<tr><td colspan="7" class="empty">暂无流水</td></tr>';
  };

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left"><strong>资金账户</strong></div>
        <div class="toolbar-right">
          ${currentUser.role === 'admin' ? '<button class="btn btn-primary" id="faAdd">+ 新增账户</button>' : ''}
        </div>
      </div>
      <div class="table-wrap"><table class="table">
        <thead><tr><th>编码</th><th>名称</th><th>类型</th>
          <th class="num">余额</th><th>操作</th></tr></thead>
        <tbody>${accRows}</tbody></table></div>
    </div>
    <div class="card">
      <div class="card-title">资金日记账</div>
      <div class="table-wrap list-scroll"><table class="table">
        <thead><tr><th>时间</th><th>账户</th><th>类型</th><th class="num">金额</th>
          <th class="num">变动前</th><th class="num">变动后</th><th>关联单号</th></tr></thead>
        <tbody id="faLogTbody">${loadingRow(7)}</tbody></table></div>
      ${pagerHtml()}
    </div>`;

  const fetchPage = (offset, limit) => api('/api/fund_logs?limit=' + limit + '&offset=' + offset);
  const pager = bindListPager($('#content'), fetchPage, (rows, err) => { $('#faLogTbody').innerHTML = renderLogRows(rows, err); });
  pager.reload(true);

  const cache = {}; accounts.forEach(a => cache[a.id] = a);
  if (currentUser.role === 'admin') {
    $('#faAdd').addEventListener('click', () => openFundModal(null));
    $$('#content [data-act]').forEach(btn => btn.addEventListener('click', () => {
      const id = Number(btn.dataset.id);
      if (btn.dataset.act === 'edit') openFundModal(cache[id]);
      else confirmDialog(`删除账户「${cache[id].name}」？`, async () => {
        await api('/api/fund_accounts/' + id, 'DELETE');
        toast('已删除'); renderFund();
      });
    }));
  }
}

function openFundModal(a) {
  const isEdit = !!a;
  openModal(isEdit ? '编辑资金账户' : '新增资金账户',
    `<div class="form-row">
       <div class="form-group"><label>编码 *</label>
         <input class="input" id="faCode" value="${isEdit ? escapeHtml(a.code) : ''}"></div>
       <div class="form-group"><label>名称 *</label>
         <input class="input" id="faName" value="${isEdit ? escapeHtml(a.name) : ''}"></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>类型</label>
         <select class="input" id="faType">
           <option value="银行" ${!isEdit || a.atype === '银行' ? 'selected' : ''}>银行</option>
           <option value="现金" ${isEdit && a.atype === '现金' ? 'selected' : ''}>现金</option>
           <option value="其他" ${isEdit && a.atype === '其他' ? 'selected' : ''}>其他</option>
         </select></div>
       ${isEdit ? '' : '<div class="form-group"><label>初始余额（元）</label><input type="number" step="0.01" class="input" id="faBalance" value="0"></div>'}
     </div>
     <div class="form-group"><label>备注</label>
       <input class="input" id="faRemark" value="${isEdit ? escapeHtml(a.remark || '') : ''}"></div>`,
    `<button class="btn" id="faCancel">取消</button>
     <button class="btn btn-primary" id="faSave">保存</button>`);
  $('#faCancel').addEventListener('click', closeModal);
  $('#faSave').addEventListener('click', async () => {
    const code = $('#faCode').value.trim(), name = $('#faName').value.trim();
    if (!code || !name) { toast('编码和名称不能为空', 'error'); return; }
    const payload = { code, name, atype: $('#faType').value, remark: $('#faRemark').value.trim() };
    if (!isEdit) payload.balance = parseFloat($('#faBalance').value) || 0;
    try {
      if (isEdit) await api('/api/fund_accounts/' + a.id, 'PUT', payload);
      else await api('/api/fund_accounts', 'POST', payload);
      closeModal(); toast('已保存'); renderFund();
    } catch (e) {}
  });
}

/* ==================== 利润分析 ==================== */
async function renderProfit() {
  $('#content').innerHTML = `
    <div class="card" id="smartAnalysisCard">
      <div class="section-title">智能分析（AI 经营洞察）</div>
      <div class="need-action-head" style="padding:0 0 10px">
        <div class="need-action-tab active" data-smart="customer">客户价值分层</div>
        <div class="need-action-tab" data-smart="product">商品 ABC 分类</div>
        <div class="need-action-tab" data-smart="inventory">库存周转</div>
      </div>
      <div id="smartContent">${loadingBlock()}</div>
    </div>
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <select class="input" id="pfDim">
            <option value="product">按商品</option>
            <option value="customer">按客户</option>
            <option value="category">按分类</option>
          </select>
          <input type="date" class="input" id="pfStart">
          <input type="date" class="input" id="pfEnd">
          <button class="btn btn-primary" id="pfSearch">查询</button>
        </div>
      </div>
      <div id="pfSummary" class="kpi-grid"></div>
      <div class="table-wrap"><table class="table">
        <thead><tr><th>编码</th><th>名称</th><th class="num">销量</th>
          <th class="num">销售额</th><th class="num">成本</th>
          <th class="num">毛利</th><th class="num">毛利率</th></tr></thead>
        <tbody id="pfTbody"></tbody></table></div>
    </div>`;

  const search = async () => {
    const d = await api('/api/profit_report?dim=' + $('#pfDim').value +
      '&start=' + $('#pfStart').value + '&end=' + $('#pfEnd').value);
    if (!$('#pfSummary') || !$('#pfTbody')) return; // P15-C：快速切页后丢弃过期响应，避免空引用
    $('#pfSummary').innerHTML = `
      <div class="kpi-card blue"><div class="kpi-icon">${ICONS.trend}</div>
        <div class="kpi-content"><div class="kpi-value">${fmtMoney(d.summary.sales_amount)}</div>
          <div class="kpi-label">销售额</div></div></div>
      <div class="kpi-card orange"><div class="kpi-icon">${ICONS.wallet}</div>
        <div class="kpi-content"><div class="kpi-value">${fmtMoney(d.summary.cost_amount)}</div>
          <div class="kpi-label">成本</div></div></div>
      <div class="kpi-card green"><div class="kpi-icon">${ICONS.trend}</div>
        <div class="kpi-content"><div class="kpi-value">${fmtMoney(d.summary.gross_profit)}</div>
          <div class="kpi-label">毛利</div></div></div>
      <div class="kpi-card cyan"><div class="kpi-icon">${svg('<line x1="5" y1="12" x2="19" y2="12"/><line x1="5" y1="12" x2="11" y2="5"/><line x1="19" y1="12" x2="13" y2="19"/>')}</div>
        <div class="kpi-content"><div class="kpi-value">${d.summary.gross_rate}%</div>
          <div class="kpi-label">毛利率</div></div></div>`;
    $('#pfTbody').innerHTML = d.details.length ? d.details.map(r => `<tr>
        <td>${escapeHtml(r.code || '-')}</td><td>${escapeHtml(r.name || '-')}</td>
        <td class="num">${fmtNum(r.qty)}</td>
        <td class="num">${fmtMoney(r.sales_amount)}</td>
        <td class="num">${fmtMoney(r.cost_amount)}</td>
        <td class="num ${r.gross_profit >= 0 ? 'text-success' : 'text-danger'}">${fmtMoney(r.gross_profit)}</td>
        <td class="num">${r.gross_rate}%</td>
      </tr>`).join('') : '<tr><td colspan="7" class="empty">暂无数据</td></tr>';
  };
  $('#pfSearch').addEventListener('click', search);
  // P15-C：支持经营分析中心下钻携带日期区间 start/end
  const qpf = Object.assign({}, _navQuery);
  if (qpf.start && /^\d{4}-\d{2}-\d{2}$/.test(qpf.start)) $('#pfStart').value = qpf.start;
  if (qpf.end && /^\d{4}-\d{2}-\d{2}$/.test(qpf.end)) $('#pfEnd').value = qpf.end;
  search();

  // ---- 智能分析 ----
  let smartData = null;
  const renderSmart = (tab) => {
    const box = $('#smartContent');
    if (!box) return; // P15-C：已离开利润分析页
    if (!smartData) { box.innerHTML = loadingBlock(); return; }
    if (tab === 'customer') {
      const cl = smartData.customer_layers;
      const smartSummaryOnly = smartData.scope === 'global_summary';
      const topA = (cl.A && Array.isArray(cl.A.top)) ? cl.A.top : [];
      box.innerHTML = `
        <div class="dash-kpi-grid" style="grid-template-columns:repeat(3,1fr);margin-bottom:12px">
          <div class="kpi-card compact red"><div class="kpi-icon">${ICONS.users}</div>
            <div class="kpi-content"><div class="kpi-value">${cl.A.count}</div><div class="kpi-label">A类客户（高价值）</div>
            <div class="kpi-sub">贡献 ${fmtMoney(cl.A.sales)}</div></div></div>
          <div class="kpi-card compact orange"><div class="kpi-icon">${ICONS.users}</div>
            <div class="kpi-content"><div class="kpi-value">${cl.B.count}</div><div class="kpi-label">B类客户（成长）</div>
            <div class="kpi-sub">贡献 ${fmtMoney(cl.B.sales)}</div></div></div>
          <div class="kpi-card compact blue"><div class="kpi-icon">${ICONS.users}</div>
            <div class="kpi-content"><div class="kpi-value">${cl.C.count}</div><div class="kpi-label">C类客户（长尾）</div>
            <div class="kpi-sub">贡献 ${fmtMoney(cl.C.sales)}</div></div></div>
        </div>
        ${smartSummaryOnly ? '<div class="text-muted" style="font-size:12px;margin-bottom:6px">只读汇总角色不展示客户明细与毛利（仅分层计数/销售额汇总）</div>' : `
        <div class="text-muted" style="font-size:12px;margin-bottom:6px">A类 Top 5（重点维护）</div>
        <div class="table-wrap"><table class="table">
          <thead><tr><th>客户</th><th class="num">累计销售额</th><th class="num">累计毛利</th><th class="num">订单数</th></tr></thead>
          <tbody>${topA.length ? topA.map(c => `<tr>
            <td>${escapeHtml(c.name)}</td><td class="num">${fmtMoney(c.total_sales)}</td>
            <td class="num ${c.total_profit >= 0 ? 'text-success' : 'text-danger'}">${fmtMoney(c.total_profit)}</td>
            <td class="num">${c.order_count}</td></tr>`).join('') : '<tr><td colspan="4" class="empty">暂无数据</td></tr>'}
          </tbody></table></div>`}`;
    } else if (tab === 'product') {
      const pa = smartData.product_abc;
      box.innerHTML = `
        <div class="dash-kpi-grid" style="grid-template-columns:repeat(3,1fr);margin-bottom:12px">
          <div class="kpi-card compact red"><div class="kpi-icon">${ICONS.box}</div>
            <div class="kpi-content"><div class="kpi-value">${pa.A.count}</div><div class="kpi-label">A类商品（70%销售额）</div>
            <div class="kpi-sub">占比 ${pa.A.sales_ratio}%</div></div></div>
          <div class="kpi-card compact orange"><div class="kpi-icon">${ICONS.box}</div>
            <div class="kpi-content"><div class="kpi-value">${pa.B.count}</div><div class="kpi-label">B类商品（20%）</div>
            <div class="kpi-sub">占比 ${pa.B.sales_ratio}%</div></div></div>
          <div class="kpi-card compact blue"><div class="kpi-icon">${ICONS.box}</div>
            <div class="kpi-content"><div class="kpi-value">${pa.C.count}</div><div class="kpi-label">C类商品（10%）</div>
            <div class="kpi-sub">占比 ${pa.C.sales_ratio}%</div></div></div>
        </div>
        <div class="text-muted" style="font-size:12px;margin-bottom:6px">A类 Top 5（核心盈利品）</div>
        <div class="table-wrap"><table class="table">
          <thead><tr><th>商品</th><th class="num">累计销售额</th><th class="num">销量</th><th class="num">销售占比</th><th class="num">当前库存</th></tr></thead>
          <tbody>${pa.A.top.length ? pa.A.top.map(p => `<tr>
            <td>${escapeHtml(p.name)}</td><td class="num">${fmtMoney(p.total_sales)}</td>
            <td class="num">${fmtNum(p.total_qty)}</td><td class="num">${p.sales_ratio}%</td>
            <td class="num ${p.stock <= p.safety_stock ? 'text-danger' : ''}">${fmtNum(p.stock)}</td></tr>`).join('') : '<tr><td colspan="5" class="empty">暂无数据</td></tr>'}
          </tbody></table></div>`;
    } else {
      const it = smartData.inventory_turnover;
      box.innerHTML = `
        <div class="dash-kpi-grid" style="grid-template-columns:repeat(4,1fr);margin-bottom:12px">
          <div class="kpi-card compact blue"><div class="kpi-icon">${ICONS.box}</div>
            <div class="kpi-content"><div class="kpi-value">${it.total_products}</div><div class="kpi-label">在库商品</div></div></div>
          <div class="kpi-card compact green"><div class="kpi-icon">${ICONS.check}</div>
            <div class="kpi-content"><div class="kpi-value">${it.healthy}</div><div class="kpi-label">周转健康(≤30天)</div></div></div>
          <div class="kpi-card compact orange"><div class="kpi-icon">${ICONS.clock}</div>
            <div class="kpi-content"><div class="kpi-value">${it.slow}</div><div class="kpi-label">周转偏慢(30-90天)</div></div></div>
          <div class="kpi-card compact red"><div class="kpi-icon">${ICONS.alert}</div>
            <div class="kpi-content"><div class="kpi-value">${it.stagnant}</div><div class="kpi-label">呆滞(>90天)</div></div></div>
        </div>
        <div class="text-muted" style="font-size:12px;margin-bottom:6px">周转最慢 Top 10（建议促销清仓）</div>
        <div class="table-wrap"><table class="table">
          <thead><tr><th>商品</th><th class="num">当前库存</th><th class="num">90天销售成本</th><th class="num">周转天数</th><th>状态</th></tr></thead>
          <tbody>${(it.top_slow || []).length ? it.top_slow.map(t => `<tr>
            <td>${escapeHtml(t.name)}</td><td class="num">${fmtNum(t.stock)}</td>
            <td class="num">${typeof t.cogs === 'number' ? fmtMoney(t.cogs) : '—'}</td>
            <td class="num ${t.turnover_days > 90 ? 'text-danger' : (t.turnover_days > 30 ? 'text-warn' : 'text-success')}">${t.turnover_days >= 999 ? '∞' : t.turnover_days}</td>
            <td><span class="badge ${t.status === '健康' ? 'badge-success' : (t.status === '偏慢' ? 'badge-warn' : 'badge-danger')}">${t.status}</span></td></tr>`).join('') : '<tr><td colspan="5" class="empty">暂无数据</td></tr>'}
          </tbody></table></div>`;
    }
  };
  $$('[data-smart]').forEach(tab => tab.addEventListener('click', () => {
    $$('[data-smart]').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    renderSmart(tab.dataset.smart);
  }));
  try {
    smartData = await api('/api/analytics/smart');
    if (!$('#smartContent')) return; // P15-C：快速切页后丢弃过期响应
    renderSmart('customer');
  } catch (e) {
    const sc = $('#smartContent');
    if (sc) sc.innerHTML = '<div class="empty">智能分析加载失败</div>';
  }
}


/* ==================== 库存流水 ==================== */
async function renderStock() {
  const q = Object.assign({}, _navQuery);
  let curMonth = q.month || '';
  let curWh = (q.warehouse_id || q.wh || '');
  /* P16-A：sales/purchase 仅低库存计数（不请求分布/周转）；warehouse 数量口径；admin/staff/finance/viewer 全量 */
  const role = (currentUser && currentUser.role) || 'staff';
  const stockFull = ['admin', 'staff', 'finance', 'viewer', 'warehouse'].includes(role);
  const [products, whs, stockHealth, stockDist, stockTurn] = await Promise.all([
    api('/api/products'), api('/api/warehouses'),
    api('/api/analytics/stock-health').catch(() => null),
    stockFull ? api('/api/analytics/stock-distribution').catch(() => null) : Promise.resolve(null),
    stockFull ? api('/api/analytics/stock-turnover').catch(() => null) : Promise.resolve(null)
  ]);
  const renderRows = (data, err) => {
    if (err) return `<tr><td colspan="9" class="empty">加载失败：${escapeHtml(err)}</td></tr>`;
    return data.length ? data.map(l => `<tr>
      <td>${escapeHtml(l.product_code || '-')}</td>
      <td>${escapeHtml(l.product_name || '-')}</td>
      <td>${escapeHtml(l.warehouse_name || '-')}</td>
      <td><span class="badge ${l.qty >= 0 ? 'badge-success' : 'badge-danger'}">${escapeHtml(l.change_type)}</span></td>
      <td class="num ${l.qty >= 0 ? 'text-success' : 'text-danger'}">${l.qty >= 0 ? '+' : ''}${fmtNum(l.qty)}</td>
      <td class="num">${fmtNum(l.before_stock)}</td>
      <td class="num">${fmtNum(l.after_stock)}</td>
      <td>${escapeHtml(l.ref_no || '-')}</td>
      <td>${escapeHtml(shortTime(l.created_at))}</td>
    </tr>`).join('') : '<tr><td colspan="9" class="empty">暂无流水</td></tr>';
  };

  $('#content').innerHTML = `
    ${stockHealth ? anaStockHealthHtml(stockHealth) : '<div class="card ana-card"><div class="ana-empty">库存健康度暂无数据</div></div>'}
    ${stockFull ? (stockDist ? stockDistHtml(stockDist) : '<div class="card ana-card"><div class="ana-empty">库存分布暂无数据</div></div>') : ''}
    ${stockFull ? (stockTurn ? stockTurnoverHtml(stockTurn) : '<div class="card ana-card"><div class="ana-empty">出入库与周转暂无数据</div></div>') : ''}
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="stSearch" placeholder="搜索商品/单号">
          <select class="input" id="stType">
            <option value="">全部类型</option>
            <option value="期初库存">期初库存</option>
            <option value="销售出库">销售出库</option>
            <option value="销售退回">销售退回</option>
            <option value="采购入库">采购入库</option>
            <option value="采购退回">采购退回</option>
            <option value="库存调整">库存调整</option>
          </select>
          <select class="input" id="stWh"><option value="">全部仓库</option>
            ${whs.map(w => `<option value="${w.id}" ${String(curWh) === String(w.id) ? 'selected' : ''}>${escapeHtml(w.name)}</option>`).join('')}</select>
          <span class="filter-chip ${curMonth ? '' : 'hidden'}" id="stMonthChip">月份 <b id="stMonthTxt">${escapeHtml(curMonth)}</b><button type="button" class="chip-x" id="stMonthClear" aria-label="清除月份筛选">×</button></span>
          <button class="btn btn-primary" id="stSearchBtn">查询</button>
        </div>
        <div class="toolbar-right">${isAdminRole() ? '<button class="btn btn-primary" id="stAdjust">+ 库存调整</button>' : ''}</div>
      </div>
      <div class="table-wrap list-scroll"><table class="table">
        <thead><tr><th>编码</th><th>名称</th><th>仓库</th><th>类型</th>
          <th class="num">变动</th><th class="num">变动前</th><th class="num">变动后</th>
          <th>单号</th><th>时间</th></tr></thead>
        <tbody id="stTbody">${loadingRow(9)}</tbody></table></div>
      ${pagerHtml()}
    </div>`;

  const fetchPage = (offset, limit) => api('/api/stock_logs?keyword=' + encodeURIComponent($('#stSearch').value.trim()) +
    '&change_type=' + encodeURIComponent($('#stType').value) +
    '&warehouse_id=' + encodeURIComponent($('#stWh').value) +
    '&month=' + encodeURIComponent(curMonth) + '&limit=' + limit + '&offset=' + offset);
  if (q.keyword) $('#stSearch').value = q.keyword;
  const pager = bindListPager($('#content'), fetchPage, (rows, err) => { $('#stTbody').innerHTML = renderRows(rows, err); });
  $('#stSearchBtn').addEventListener('click', () => pager.reload(true));
  $('#stSearch').addEventListener('keydown', e => { if (e.key === 'Enter') pager.reload(true); });
  $('#stType').addEventListener('change', () => pager.reload(true));
  $('#stWh').addEventListener('change', () => pager.reload(true));
  const setStockMonth = (m) => {
    curMonth = m || '';
    const chip = $('#stMonthChip'); if (chip) chip.classList.toggle('hidden', !curMonth);
    const txt = $('#stMonthTxt'); if (txt) txt.textContent = curMonth;
    pager.reload(true);
  };
  $('#stMonthClear').addEventListener('click', () => setStockMonth(''));
  // P13-D：仓库分布 / 月份出入库下钻（原生块，点击筛选库存流水）
  const bindStockDrill = (el, fn) => {
    if (!el) return;
    el.addEventListener('click', fn);
    el.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fn(); } });
  };
  $$('#stockDistBlock [data-dist-wh]').forEach(el => bindStockDrill(el, () => {
    $('#stWh').value = el.dataset.distWh; pager.reload(true);
  }));
  bindStockDrill($('#anaDistAll'), () => { $('#stWh').value = ''; pager.reload(true); });
  bindStockDrill($('#anaDistEmptyAll'), () => { $('#stWh').value = ''; pager.reload(true); });
  $$('#stockTurnoverBlock [data-stock-month]').forEach(el => bindStockDrill(el, () => setStockMonth(el.dataset.stockMonth)));
  bindStockDrill($('#anaTurnAll'), () => setStockMonth(''));
  bindStockDrill($('#anaTurnEmptyAll'), () => setStockMonth(''));
  // P12-D：库存健康度 3 卡片点击下钻（低库存→商品筛选；异常/流水→说明或月度分布弹窗 + 库存流水）
  const anaAll = $('#anaStockAll'); if (anaAll) anaAll.addEventListener('click', () => navigate('stock'));
  const bindAnaClick = (el, fn) => {
    if (!el) return;
    el.addEventListener('click', fn);
    el.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fn(); } });
  };
  if (stockHealth) {
    bindAnaClick($('#anaLowStock'), () => navigate('products', { lowStock: 1 }));
    bindAnaClick($('#anaStockMismatch'), () => {
      openModal('库存对账异常说明',
        `<p class="confirm-text">当前有 <strong>${stockHealth.stock_mismatch_count || 0}</strong> 个商品的总库存与分仓合计不一致。请通过库存流水核对调拨/盘点/调整记录，不要直接修改数据库。</p>`,
        `<button class="btn" id="anaMismatchClose">关闭</button>
         <button class="btn btn-primary" id="anaMismatchGo">查看库存流水</button>`, '480px');
      $('#anaMismatchClose').addEventListener('click', closeModal);
      $('#anaMismatchGo').addEventListener('click', () => { closeModal(); navigate('stock'); });
    });
    bindAnaClick($('#anaStockLogs'), () => {
      const mrows = (stockHealth.months || []).map(x =>
        `<tr><td>${escapeHtml(x.month)}</td><td class="num">${x.stock_logs}</td>
          <td class="num">${x.transfers}</td><td class="num">${x.checks}</td></tr>`).join('');
      openModal('近 6 月库存动态',
        `<table class="detail-table">
           <thead><tr><th>月份</th><th class="num">库存流水</th><th class="num">调拨单</th><th class="num">盘点单</th></tr></thead>
           <tbody>${mrows || '<tr><td colspan="4" class="empty">暂无库存动态</td></tr>'}</tbody>
         </table>`,
        `<button class="btn" id="anaLogsClose">关闭</button>
         <button class="btn btn-primary" id="anaLogsGo">查看全部流水</button>`, '560px');
      $('#anaLogsClose').addEventListener('click', closeModal);
      $('#anaLogsGo').addEventListener('click', () => { closeModal(); navigate('stock'); });
    });
  }
  const stAdjustBtn = $('#stAdjust');
  if (stAdjustBtn) stAdjustBtn.addEventListener('click', () => {
    if (!products.length) { toast('请先添加商品', 'error'); return; }
    openModal('库存调整',
      `<div class="form-row">
         <div class="form-group"><label>商品 *</label>
           <select class="input" id="adjProd"><option value="">-- 选择 --</option>
             ${products.map(p => `<option value="${p.id}">${escapeHtml(p.code)} ${escapeHtml(p.name)}（${p.stock}）</option>`).join('')}
           </select></div>
         <div class="form-group"><label>仓库 *</label>
           <select class="input" id="adjWh">${whs.map(w => `<option value="${w.id}">${escapeHtml(w.name)}</option>`).join('')}</select></div>
       </div>
       <div class="form-group"><label>数量（正数增加，负数减少）*</label>
         <input type="number" class="input" id="adjQty" value="0"></div>
       <div class="form-group"><label>原因</label>
         <input class="input" id="adjRemark"></div>`,
      `<button class="btn" id="adjCancel">取消</button>
       <button class="btn btn-primary" id="adjSave">确定</button>`, '540px');
    $('#adjCancel').addEventListener('click', closeModal);
    $('#adjSave').addEventListener('click', async () => {
      const pid = parseInt($('#adjProd').value, 10), wid = parseInt($('#adjWh').value, 10);
      const qty = parseInt($('#adjQty').value) || 0;
      if (!pid) { toast('请选择商品', 'error'); return; }
      if (qty === 0) { toast('数量不能为 0', 'error'); return; }
      try {
        await api('/api/stock/adjust', 'POST', {
          product_id: pid, warehouse_id: wid, qty,
          remark: $('#adjRemark').value.trim()
        });
        closeModal(); toast('调整成功'); pager.reload(true);
      } catch (e) {}
    });
  });
  pager.reload(true);
}

/* ==================== 操作日志（P7：最小只读列表，复用 /api/operation_logs 现有 limit/offset） ==================== */
async function renderOpLogs() {
  const renderRows = (data, err) => {
    if (err) return `<tr><td colspan="5" class="empty">加载失败：${escapeHtml(err)}</td></tr>`;
    return data.length ? data.map(l => `<tr>
        <td>${escapeHtml(shortTime(l.created_at))}</td>
        <td>${escapeHtml(l.username || '-')}</td>
        <td>${escapeHtml(l.module || '-')}</td>
        <td>${escapeHtml(l.action || '-')}</td>
        <td>${escapeHtml(l.detail || '-')}</td>
      </tr>`).join('') : '<tr><td colspan="5" class="empty">暂无操作日志</td></tr>';
  };
  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="opSearch" placeholder="搜索账号/模块/动作/详情">
          <button class="btn btn-primary" id="opSearchBtn">查询</button>
        </div>
      </div>
      <div class="table-wrap list-scroll"><table class="table">
        <thead><tr><th>时间</th><th>账号</th><th>模块</th><th>动作</th><th>详情</th></tr></thead>
        <tbody id="opTbody">${loadingRow(5)}</tbody></table></div>
      ${pagerHtml()}
    </div>`;
  const fetchPage = (offset, limit) => api('/api/operation_logs?keyword=' + encodeURIComponent($('#opSearch').value.trim()) +
    '&limit=' + limit + '&offset=' + offset);
  const pager = bindListPager($('#content'), fetchPage, (rows, err) => { $('#opTbody').innerHTML = renderRows(rows, err); });
  $('#opSearchBtn').addEventListener('click', () => pager.reload(true));
  $('#opSearch').addEventListener('keydown', e => { if (e.key === 'Enter') pager.reload(true); });
  pager.reload(true);
}

/* ==================== 员工 ==================== *//* ==================== 员工 ==================== */
async function renderEmployees() {
  const list = await api('/api/employees');
  const rows = list.map(e => `<tr>
      <td>${escapeHtml(e.code)}</td><td>${escapeHtml(e.name)}</td>
      <td>${escapeHtml(e.gender || '-')}</td><td>${escapeHtml(e.dept || '-')}</td>
      <td>${escapeHtml(e.position || '-')}</td><td>${escapeHtml(e.phone || '-')}</td>
      <td class="num">${fmtMoney(e.salary)}</td>
      <td><button class="btn-link" data-act="edit" data-id="${e.id}">编辑</button>
        ${isAdminRole() ? `<button class="btn-link danger" data-act="del" data-id="${e.id}">删除</button>` : ''}</td>
    </tr>`).join('');

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left"><strong>员工档案</strong></div>
        <div class="toolbar-right"><button class="btn btn-primary" id="eAdd">+ 新增员工</button></div>
      </div>
      <div class="table-wrap"><table class="table">
        <thead><tr><th>工号</th><th>姓名</th><th>性别</th><th>部门</th><th>职位</th>
          <th>手机</th><th class="num">月薪</th><th style="width:140px">操作</th></tr></thead>
        <tbody>${rows}</tbody></table></div>
    </div>`;

  const cache = {}; list.forEach(e => cache[e.id] = e);
  $('#eAdd').addEventListener('click', () => openEmpModal(null));
  $$('#content [data-act]').forEach(btn => btn.addEventListener('click', () => {
    const id = Number(btn.dataset.id);
    if (btn.dataset.act === 'edit') openEmpModal(cache[id]);
    else confirmDialog(`删除员工「${cache[id].name}」？`, async () => {
      await api('/api/employees/' + id, 'DELETE');
      toast('已删除'); renderEmployees();
    });
  }));
}

function openEmpModal(e) {
  const isEdit = !!e;
  openModal(isEdit ? '编辑员工' : '新增员工',
    `<div class="form-row">
       <div class="form-group"><label>工号 *</label>
         <input class="input" id="eCode" value="${isEdit ? escapeHtml(e.code) : ''}"></div>
       <div class="form-group"><label>姓名 *</label>
         <input class="input" id="eName" value="${isEdit ? escapeHtml(e.name) : ''}"></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>性别</label>
         <select class="input" id="eGender">
           <option value="男" ${!isEdit || e.gender === '男' ? 'selected' : ''}>男</option>
           <option value="女" ${isEdit && e.gender === '女' ? 'selected' : ''}>女</option>
         </select></div>
       <div class="form-group"><label>部门</label>
         <input class="input" id="eDept" value="${isEdit ? escapeHtml(e.dept || '') : ''}"></div>
       <div class="form-group"><label>职位</label>
         <input class="input" id="ePosition" value="${isEdit ? escapeHtml(e.position || '') : ''}"></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>手机</label>
         <input class="input" id="ePhone" value="${isEdit ? escapeHtml(e.phone || '') : ''}"></div>
       <div class="form-group"><label>月薪（元）</label>
         <input type="number" step="0.01" class="input" id="eSalary"
                value="${isEdit ? fenToYuan(e.salary) : 0}"></div>
     </div>`,
    `<button class="btn" id="eCancel">取消</button>
     <button class="btn btn-primary" id="eSave">保存</button>`);
  $('#eCancel').addEventListener('click', closeModal);
  $('#eSave').addEventListener('click', async () => {
    const code = $('#eCode').value.trim(), name = $('#eName').value.trim();
    if (!code || !name) { toast('工号和姓名不能为空', 'error'); return; }
    const payload = {
      code, name, gender: $('#eGender').value,
      dept: $('#eDept').value.trim(),
      position: $('#ePosition').value.trim(),
      phone: $('#ePhone').value.trim(),
      salary: parseFloat($('#eSalary').value) || 0
    };
    try {
      if (isEdit) await api('/api/employees/' + e.id, 'PUT', payload);
      else await api('/api/employees', 'POST', payload);
      closeModal(); toast('已保存'); renderEmployees();
    } catch (e) {}
  });
}

/* ==================== 用户 ==================== */
async function renderUsers() {
  if (!currentUser || currentUser.role !== 'admin') {
    $('#content').innerHTML = '<div class="empty">无权限访问该页面</div>'; return;
  }
  const list = await api('/api/users');
  // P15-A：角色徽章与下拉扩展 5 个细分预设角色（后端 PRESET_ROLES 白名单校验）
  const roleBadge = r => {
    const cls = r === 'admin' ? 'badge-info' : (r === 'staff' ? 'badge-muted' : (r === 'viewer' ? 'badge-muted' : 'badge-warn'));
    return `<span class="badge ${cls}">${escapeHtml(roleLabel(r))}</span>`;
  };
  const rows = list.map(u => `<tr>
      <td>${u.id}</td><td>${escapeHtml(u.username)}</td>
      <td>${escapeHtml(u.real_name || '-')}</td>
      <td>${roleBadge(u.role)}</td>
      <td>${u.status === 1 ? '<span class="badge badge-success">启用</span>' : '<span class="badge badge-danger">禁用</span>'}</td>
      <td>${escapeHtml(shortTime(u.created_at))}</td>
      <td><button class="btn-link" data-act="edit" data-id="${u.id}">编辑</button>
        <button class="btn-link" data-act="pwd" data-id="${u.id}">重置密码</button>
        <button class="btn-link danger" data-act="del" data-id="${u.id}">删除</button></td>
    </tr>`).join('');

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left"><strong>系统用户</strong></div>
        <div class="toolbar-right"><button class="btn btn-primary" id="uAdd">+ 新增用户</button></div>
      </div>
      <div class="table-wrap"><table class="table">
        <thead><tr><th style="width:60px">ID</th><th>用户名</th><th>姓名</th><th>角色</th>
          <th>状态</th><th>创建时间</th><th style="width:200px">操作</th></tr></thead>
        <tbody>${rows}</tbody></table></div>
    </div>`;

  const cache = {}; list.forEach(u => cache[u.id] = u);
  $('#uAdd').addEventListener('click', () => openUserModal(null));
  $$('#content [data-act]').forEach(btn => btn.addEventListener('click', () => {
    const id = Number(btn.dataset.id), act = btn.dataset.act;
    if (act === 'edit') openUserModal(cache[id]);
    else if (act === 'pwd') openPwdModal(cache[id]);
    else confirmDialog(`删除用户「${cache[id].username}」？`, async () => {
      await api('/api/users/' + id, 'DELETE');
      toast('已删除'); renderUsers();
    });
  }));
}

function openUserModal(u) {
  const isEdit = !!u;
  openModal(isEdit ? '编辑用户' : '新增用户',
    `${isEdit ? '' : `<div class="form-row">
       <div class="form-group"><label>用户名 *</label>
         <input class="input" id="uUsername"></div>
       <div class="form-group"><label>初始密码 *</label>
         <input type="password" class="input" id="uPassword" placeholder="至少6位"></div>
     </div>`}
     <div class="form-row">
       <div class="form-group"><label>姓名</label>
         <input class="input" id="uRealName" value="${isEdit ? escapeHtml(u.real_name || '') : ''}"></div>
       <div class="form-group"><label>角色</label>
         <select class="input" id="uRole">
           ${['staff', 'admin', 'sales', 'purchase', 'warehouse', 'finance', 'viewer'].map(r =>
             `<option value="${r}" ${(isEdit ? (u.role === r) : (r === 'staff')) ? 'selected' : ''}>${escapeHtml(roleLabel(r))}</option>`).join('')}
         </select></div>
     </div>
     <div class="form-group"><label>状态</label>
       <select class="input" id="uStatus">
         <option value="1" ${!isEdit || u.status === 1 ? 'selected' : ''}>启用</option>
         <option value="0" ${isEdit && u.status === 0 ? 'selected' : ''}>禁用</option>
       </select></div>`,
    `<button class="btn" id="uCancel">取消</button>
     <button class="btn btn-primary" id="uSave">保存</button>`, '520px');
  $('#uCancel').addEventListener('click', closeModal);
  $('#uSave').addEventListener('click', async () => {
    try {
      if (isEdit) {
        await api('/api/users/' + u.id, 'PUT', {
          real_name: $('#uRealName').value.trim(),
          role: $('#uRole').value,
          status: parseInt($('#uStatus').value, 10)
        });
      } else {
        const username = $('#uUsername').value.trim();
        const password = $('#uPassword').value;
        if (!username || !password) { toast('用户名和密码不能为空', 'error'); return; }
        if (password.length < 6) { toast('密码至少6位', 'error'); return; }
        await api('/api/users', 'POST', {
          username, password,
          real_name: $('#uRealName').value.trim(),
          role: $('#uRole').value,
          status: parseInt($('#uStatus').value, 10)
        });
      }
      closeModal(); toast('已保存'); renderUsers();
    } catch (e) {}
  });
}

function openPwdModal(u) {
  openModal('重置密码 - ' + u.username,
    `<div class="form-group"><label>新密码 *</label>
       <input type="password" class="input" id="rpPwd1" placeholder="至少6位"></div>
     <div class="form-group"><label>确认密码 *</label>
       <input type="password" class="input" id="rpPwd2"></div>`,
    `<button class="btn" id="rpCancel">取消</button>
     <button class="btn btn-primary" id="rpSave">确定</button>`, '440px');
  $('#rpCancel').addEventListener('click', closeModal);
  $('#rpSave').addEventListener('click', async () => {
    const p1 = $('#rpPwd1').value, p2 = $('#rpPwd2').value;
    if (p1.length < 6) { toast('密码至少6位', 'error'); return; }
    if (p1 !== p2) { toast('两次密码不一致', 'error'); return; }
    await api('/api/users/' + u.id + '/password', 'POST', { password: p1 });
    closeModal(); toast('密码已重置');
  });
}

/* ==================== 发票管理 ==================== */
async function renderInvoices(type) {
  const [list, custs, sups] = await Promise.all([
    api('/api/invoices?invoice_type=' + encodeURIComponent(type)),
    api('/api/customers'), api('/api/suppliers')
  ]);
  const isInput = type === '进项';
  const partnerList = isInput ? sups : custs;
  const partnerType = isInput ? 'supplier' : 'customer';

  const renderRows = (data) => data.length ? data.map(r => `<tr>
      <td>${escapeHtml(r.invoice_no)}</td>
      <td>${escapeHtml(r.invoice_date)}</td>
      <td>${escapeHtml(r.partner_name || '-')}</td>
      <td class="num">${fmtMoney(r.amount)}</td>
      <td class="num">${r.tax_rate}%</td>
      <td class="num">${fmtMoney(r.tax_amount)}</td>
      <td class="num"><strong>${fmtMoney(r.total_amount)}</strong></td>
      <td><span class="badge ${r.status === '已作废' ? 'badge-muted' : 'badge-success'}">${escapeHtml(r.status)}</span></td>
      <td>${escapeHtml(r.related_order || '-')}</td>
      <td>${roleCan('invoices.edit') ? `<button class="btn-link" data-act="edit" data-id="${r.id}">编辑</button>` : ''}
        ${currentUser.role === 'admin' ? `<button class="btn-link danger" data-act="del" data-id="${r.id}">删除</button>` : ''}</td>
    </tr>`).join('') : `<tr><td colspan="10" class="empty">暂无${type}发票</td></tr>`;

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input class="input" id="invSearch" placeholder="搜索发票号/对方/关联单号">
          <input type="date" class="input" id="invStart">
          <input type="date" class="input" id="invEnd">
          <button class="btn btn-primary" id="invSearchBtn">查询</button>
          <button class="btn" id="invStats">统计税额</button>
        </div>
        <div class="toolbar-right">
          <button class="btn btn-primary${roleCan('invoices.create') ? '' : ' hidden'}" id="invAdd">+ 登记${type}发票</button>
        </div>
      </div>
      <div class="table-wrap"><table class="table">
        <thead><tr><th>发票号</th><th>日期</th><th>对方</th><th class="num">不含税</th>
          <th class="num">税率</th><th class="num">税额</th><th class="num">价税合计</th>
          <th>状态</th><th>关联单号</th><th style="width:140px">操作</th></tr></thead>
        <tbody id="invTbody">${renderRows(list)}</tbody></table></div>
    </div>`;

  const cache = {}; list.forEach(r => cache[r.id] = r);
  const refresh = async () => {
    const kw = $('#invSearch').value.trim();
    const s = $('#invStart').value, e = $('#invEnd').value;
    const data = await api('/api/invoices?invoice_type=' + encodeURIComponent(type) +
      '&keyword=' + encodeURIComponent(kw) + '&start=' + s + '&end=' + e);
    data.forEach(r => cache[r.id] = r);
    $('#invTbody').innerHTML = renderRows(data); bind();
  };
  const bind = () => {
    $$('#invTbody [data-act]').forEach(btn => btn.addEventListener('click', () => {
      const id = Number(btn.dataset.id);
      if (btn.dataset.act === 'edit') openInvoiceModal(cache[id], type, partnerList, partnerType);
      else confirmDialog('确定删除该发票？', async () => {
        await api('/api/invoices/' + id, 'DELETE');
        toast('已删除'); refresh();
      });
    }));
  };
  $('#invSearchBtn').addEventListener('click', refresh);
  $('#invAdd').addEventListener('click', () => openInvoiceModal(null, type, partnerList, partnerType));
  $('#invStats').addEventListener('click', async () => {
    const s = $('#invStart').value, e = $('#invEnd').value;
    const d = await api('/api/invoices/stats?start=' + s + '&end=' + e);
    openModal('发票税额统计',
      `<div class="info-grid">
         <div><span class="info-label">销项金额：</span>${fmtMoney(d.output.amount)}</div>
         <div><span class="info-label">销项税额：</span>${fmtMoney(d.output.tax)}</div>
         <div><span class="info-label">进项金额：</span>${fmtMoney(d.input.amount)}</div>
         <div><span class="info-label">进项税额：</span>${fmtMoney(d.input.tax)}</div>
         <div style="grid-column:1/-1;font-size:16px;padding-top:10px;border-top:1px solid #eee">
           <span class="info-label">应缴增值税（销项-进项）：</span>
           <strong class="${d.diff_tax >= 0 ? 'text-danger' : 'text-success'}">${fmtMoney(d.diff_tax)}</strong>
         </div>
       </div>`,
      `<button class="btn" id="statClose">关闭</button>`, '560px');
    $('#statClose').addEventListener('click', closeModal);
  });
  bind();
}

function openInvoiceModal(inv, type, partners, partnerType) {
  const isEdit = !!inv;
  const pType = inv ? inv.partner_type : partnerType;
  openModal(isEdit ? '编辑发票' : '登记' + type + '发票',
    `<div class="form-row">
       <div class="form-group"><label>发票号 *</label>
         <input class="input" id="invNo" value="${isEdit ? escapeHtml(inv.invoice_no) : ''}"></div>
       <div class="form-group"><label>发票代码</label>
         <input class="input" id="invCode" value="${isEdit ? escapeHtml(inv.invoice_code || '') : ''}"></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>对方 *</label>
         <select class="input" id="invPartner" ${isEdit ? 'disabled' : ''}>
           <option value="">-- 请选择 --</option>
           ${partners.map(p => `<option value="${p.id}" ${isEdit && inv.partner_id === p.id ? 'selected' : ''}>${escapeHtml(p.code)} ${escapeHtml(p.name)}</option>`).join('')}
         </select></div>
       <div class="form-group"><label>日期</label>
         <input type="date" class="input" id="invDate" value="${isEdit ? inv.invoice_date : todayStr()}"></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>不含税金额（元）*</label>
         <input type="number" step="0.01" class="input" id="invAmount"
                value="${isEdit ? fenToYuan(inv.amount) : 0}"></div>
       <div class="form-group"><label>税率（%）</label>
         <input type="number" step="0.1" class="input" id="invRate"
                value="${isEdit ? inv.tax_rate : 13}"></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>税额（元）</label>
         <input type="number" step="0.01" class="input" id="invTax"
                value="${isEdit ? fenToYuan(inv.tax_amount) : 0}" readonly></div>
       <div class="form-group"><label>价税合计</label>
         <input type="text" class="input" id="invTotal"
                value="${isEdit ? fmtMoney(inv.total_amount) : '¥0.00'}" readonly></div>
     </div>
     <div class="form-row">
       <div class="form-group"><label>状态</label>
         <select class="input" id="invStatus">
           ${['已开', '已认证', '未认证', '已作废'].map(s =>
             `<option value="${s}" ${isEdit && inv.status === s ? 'selected' : ''}>${s}</option>`).join('')}
         </select></div>
       <div class="form-group"><label>关联单号</label>
         <input class="input" id="invRef"
                value="${isEdit ? escapeHtml(inv.related_order || '') : ''}"
                placeholder="如 SO202609290001"></div>
     </div>
     <div class="form-group"><label>备注</label>
       <input class="input" id="invRemark"
              value="${isEdit ? escapeHtml(inv.remark || '') : ''}"></div>`,
    `<button class="btn" id="invCancel">取消</button>
     <button class="btn btn-primary" id="invSave">保存</button>`);

  const updateCalc = () => {
    const a = yuanToFen(parseFloat($('#invAmount').value) || 0);
    const r = parseFloat($('#invRate').value) || 0;
    const tax = Math.round(a * r / 100);
    $('#invTax').value = fenToYuan(tax).toFixed(2);
    $('#invTotal').value = fmtMoney(a + tax);
  };
  $('#invAmount').addEventListener('input', updateCalc);
  $('#invRate').addEventListener('input', updateCalc);
  updateCalc();

  $('#invCancel').addEventListener('click', closeModal);
  $('#invSave').addEventListener('click', async () => {
    const no = $('#invNo').value.trim();
    const pid = parseInt($('#invPartner').value, 10);
    const amount = parseFloat($('#invAmount').value) || 0;
    if (!no) { toast('请输入发票号', 'error'); return; }
    if (!pid && !isEdit) { toast('请选择对方', 'error'); return; }
    if (amount <= 0) { toast('金额必须大于 0', 'error'); return; }

    const payload = {
      invoice_no: no,
      invoice_code: $('#invCode').value.trim(),
      invoice_type: type,
      partner_type: pType,
      partner_id: pid,
      amount,
      tax_rate: parseFloat($('#invRate').value) || 0,
      invoice_date: $('#invDate').value,
      status: $('#invStatus').value,
      related_order: $('#invRef').value.trim(),
      remark: $('#invRemark').value.trim()
    };
    try {
      if (isEdit) await api('/api/invoices/' + inv.id, 'PUT', payload);
      else await api('/api/invoices', 'POST', payload);
      closeModal(); toast('已保存'); renderInvoices(type);
    } catch (e) {}
  });
}

/* ==================== 会计凭证 ==================== */
async function renderVouchers() {
  const [maps] = await Promise.all([api('/api/account_mapping')]);
  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <input type="date" class="input" id="vStart">
          <input type="date" class="input" id="vEnd">
          <select class="input" id="vType">
            <option value="all">全部业务</option>
            <option value="sales">仅销售</option>
            <option value="purchase">仅采购</option>
            <option value="receipt">仅回款</option>
            <option value="payment">仅付款</option>
          </select>
          <button class="btn btn-primary" id="vGen">生成凭证</button>
          <button class="btn btn-success" id="vExport">导出金蝶 CSV</button>
        </div>
        <div class="toolbar-right">
          ${isAdminRole() ? '<button class="btn" id="vMap">科目映射</button>' : ''}
        </div>
      </div>
      <div id="vSummary" class="kpi-grid"></div>
      <div id="vList"></div>
    </div>`;

  $('#vGen').addEventListener('click', async () => {
    const s = $('#vStart').value, e = $('#vEnd').value, t = $('#vType').value;
    const d = await api('/api/vouchers/generate?start=' + s + '&end=' + e + '&type=' + t);
    renderVoucherData(d);
  });

  $('#vExport').addEventListener('click', () => {
    const s = $('#vStart').value;
    const e = $('#vEnd').value;
    const t = $('#vType').value;
    const ts = new Date().toISOString().slice(0, 10);
    downloadWithDialog(
      '/api/vouchers/export?start=' + encodeURIComponent(s) +
      '&end=' + encodeURIComponent(e) + '&type=' + encodeURIComponent(t),
      'vouchers_' + ts + '.csv'
    );
  });

  const vMapBtn = $('#vMap');
  if (vMapBtn) vMapBtn.addEventListener('click', () => openMapModal(maps));

  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  $('#vStart').value = `${y}-${m}-01`;
  $('#vEnd').value = todayStr();
  $('#vGen').click();
}

function renderVoucherData(d) {
  $('#vSummary').innerHTML = `
    <div class="kpi-card blue"><div class="kpi-icon">${ICONS.book}</div>
      <div class="kpi-content"><div class="kpi-value">${d.summary.count}</div>
        <div class="kpi-label">凭证张数</div></div></div>
    <div class="kpi-card green"><div class="kpi-icon">${ICONS.banknote}</div>
      <div class="kpi-content"><div class="kpi-value">${fmtMoney(d.summary.total_debit)}</div>
        <div class="kpi-label">借方合计</div></div></div>
    <div class="kpi-card orange"><div class="kpi-icon">${ICONS.wallet}</div>
      <div class="kpi-content"><div class="kpi-value">${fmtMoney(d.summary.total_credit)}</div>
        <div class="kpi-label">贷方合计</div></div></div>
    <div class="kpi-card ${d.summary.total_debit === d.summary.total_credit ? 'green' : 'red'}">
      <div class="kpi-icon">${d.summary.total_debit === d.summary.total_credit ? ICONS.check : ICONS.alert}</div>
      <div class="kpi-content">
        <div class="kpi-value">${d.summary.total_debit === d.summary.total_credit ? '借贷平衡' : '不平衡'}</div>
        <div class="kpi-label">校验</div>
      </div>
    </div>`;
  if (!d.vouchers.length) {
    $('#vList').innerHTML = '<div class="empty">该时间段内无凭证</div>';
    return;
  }
  $('#vList').innerHTML = d.vouchers.map((v, i) => `
    <div class="card" style="padding:14px 18px">
      <div style="display:flex;justify-content:space-between;margin-bottom:8px;font-size:13px">
        <span><strong>${i + 1}.</strong> ${escapeHtml(v.voucher_date)} · ${escapeHtml(v.summary)}</span>
        <span class="text-muted">${escapeHtml(v.biz_type)} · #${v.biz_id}</span>
      </div>
      <table class="detail-table">
        <thead><tr><th>摘要</th><th>科目编码</th><th>科目名称</th>
          <th class="num">借方</th><th class="num">贷方</th></tr></thead>
        <tbody>${v.entries.map(e => `<tr>
            <td>${escapeHtml(e.summary)}</td>
            <td>${escapeHtml(e.code)}</td>
            <td>${escapeHtml(e.name)}</td>
            <td class="num">${e.debit ? fmtMoney(e.debit) : '-'}</td>
            <td class="num">${e.credit ? fmtMoney(e.credit) : '-'}</td>
          </tr>`).join('')}</tbody>
      </table>
    </div>`).join('');
}

function openMapModal(maps) {
  openModal('会计科目映射',
    `<p class="text-muted" style="margin-bottom:12px;font-size:13px">
       如需调整，请与会计确认后修改。编码参考《企业会计准则》常用科目。
     </p>
     <table class="detail-table">
       <thead><tr><th>业务项</th><th>科目编码</th><th>科目名称</th></tr></thead>
       <tbody>${maps.map(m => `<tr>
           <td>${escapeHtml(m.biz_key)}</td>
           <td><input class="input" data-id="${m.id}" data-field="code"
                      value="${escapeHtml(m.code)}" style="padding:4px 8px"></td>
           <td><input class="input" data-id="${m.id}" data-field="name"
                      value="${escapeHtml(m.name)}" style="padding:4px 8px"></td>
         </tr>`).join('')}</tbody></table>`,
    `<button class="btn" id="mapCancel">取消</button>
     <button class="btn btn-primary" id="mapSave">保存</button>`, '720px');
  $('#mapCancel').addEventListener('click', closeModal);
  $('#mapSave').addEventListener('click', async () => {
    const rows = $$('#modalBody input[data-id]');
    const byId = {};
    rows.forEach(inp => {
      const id = inp.dataset.id;
      byId[id] = byId[id] || { id: Number(id) };
      byId[id][inp.dataset.field] = inp.value;
    });
    for (const id in byId) {
      await api('/api/account_mapping/' + id, 'PUT', byId[id]);
    }
    closeModal(); toast('已保存'); renderVouchers();
  });
}

/* ==================== 数据导入 ==================== */
async function renderDataImport() {
  if (!isAdminRole()) {
    $('#content').innerHTML = '<div class="empty">无权限访问该页面</div>'; return;
  }
  const tpls = [
    { k: 'products', name: '商品', icon: ICONS.box, desc: '编码、名称必填；进价/售价按元填' },
    { k: 'customers', name: '客户', icon: ICONS.users, desc: '编码、名称必填；信用额度按元填' },
    { k: 'suppliers', name: '供应商', icon: ICONS.truck, desc: '编码、名称必填' },
    { k: 'stock', name: '库存调整', icon: ICONS.list, desc: '编码、仓库编码、数量；正数增加负数减少' }
  ];
  $('#content').innerHTML = `
    <div class="card">
      <div class="card-title">Excel 批量导入</div>
      <p class="text-muted" style="margin-bottom:16px;font-size:13px">
        支持 .xlsx 格式，第一行为表头，从第二行开始导入。
        <strong>编码重复时会自动更新</strong>。
      </p>
      <div class="import-grid">
        ${tpls.map(t => `
          <div class="import-card">
            <div class="import-icon">${t.icon}</div>
            <div class="import-name">${t.name}</div>
            <div class="import-desc">${t.desc}</div>
            <div style="display:flex;gap:8px;margin-top:6px">
              <button class="btn btn-sm" data-tpl="${t.k}">下载模板</button>
              <button class="btn btn-primary btn-sm" data-import="${t.k}">选择文件导入</button>
            </div>
          </div>
        `).join('')}
      </div>
    </div>
    <div class="card" id="importResult" style="display:none">
      <div class="card-title">导入结果</div>
      <div id="importResultBody"></div>
    </div>`;

  // 下载模板：改用原生另存为对话框
  $$('[data-tpl]').forEach(btn => btn.addEventListener('click', () => {
    const kind = btn.dataset.tpl;
    downloadWithDialog('/api/import/template/' + kind, 'template_' + kind + '.xlsx');
  }));

  // 导入文件
  $$('[data-import]').forEach(btn => btn.addEventListener('click', () => {
    const kind = btn.dataset.import;
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.xlsx,.xls';
    input.onchange = async () => {
      if (!input.files.length) return;
      const fd = new FormData();
      fd.append('file', input.files[0]);
      const token = csrfToken;
      try {
        const res = await fetch('/api/import/' + kind, {
          method: 'POST',
          body: fd,
          credentials: 'same-origin',
          headers: token ? { 'X-CSRF-Token': token } : {}
        });
        const json = await res.json();
        if (json.code !== 0) { toast(json.msg, 'error'); return; }
        const d = json.data;
        $('#importResult').style.display = 'block';
        $('#importResultBody').innerHTML = `
          <div class="info-grid">
            <div><span class="info-label">新增：</span>
              <strong class="text-success">${d.success}</strong></div>
            <div><span class="info-label">更新：</span>
              <strong class="text-success">${d.updated || 0}</strong></div>
            <div><span class="info-label">失败：</span>
              <strong class="${d.errors.length ? 'text-danger' : ''}">${d.errors.length}</strong></div>
          </div>
          ${d.errors.length ? `<div style="max-height:260px;overflow:auto;margin-top:12px">
            <table class="detail-table">
              <thead><tr><th style="width:60px">序号</th><th>错误信息</th></tr></thead>
              <tbody>${d.errors.map((e, i) =>
                `<tr><td>${i + 1}</td><td class="text-danger">${escapeHtml(e)}</td></tr>`
              ).join('')}</tbody>
            </table></div>` : ''}`;
        toast(json.msg);
      } catch (e) {
        toast('导入失败：' + e.message, 'error');
      }
    };
    input.click();
  }));
}

/* ==================== 客户对账单 ==================== */
async function renderStatements() {
  const custs = await api('/api/customers');
  if (!custs.length) {
    $('#content').innerHTML = '<div class="empty">请先添加客户</div>';
    return;
  }

  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left">
          <select class="input" id="stCust">
            <option value="">-- 选择客户 --</option>
            ${custs.map(c => `<option value="${c.id}">${escapeHtml(c.code)} ${escapeHtml(c.name)}</option>`).join('')}
          </select>
          <input type="date" class="input" id="stStart" value="${y}-${m}-01">
          <input type="date" class="input" id="stEnd" value="${todayStr()}">
          <button class="btn btn-primary" id="stQuery">查询</button>
          <button class="btn" id="stPrint">打印</button>
        </div>
      </div>
      <div id="stContent"><div class="empty">请选择客户和日期范围后点击查询</div></div>
    </div>`;

  let lastData = null;
  $('#stQuery').addEventListener('click', async () => {
    const cid = $('#stCust').value;
    if (!cid) { toast('请选择客户', 'error'); return; }
    const s = $('#stStart').value, e = $('#stEnd').value;
    lastData = await api('/api/statement/customer/' + cid + '?start=' + s + '&end=' + e);
    renderStatementContent(lastData);
  });

  $('#stPrint').addEventListener('click', async () => {
    if (!lastData) { toast('请先查询', 'error'); return; }
    const tpl = await api('/api/print_templates/default/statement');
    printStatement(lastData, tpl);
  });
}

function renderStatementContent(d) {
  const txnRows = d.transactions.length ? d.transactions.map(t => `<tr>
      <td>${escapeHtml(t.date)}</td>
      <td><span class="badge ${t.type === '销售' ? 'badge-info' : 'badge-success'}">${t.type}</span></td>
      <td>${escapeHtml(t.no)}</td>
      <td class="num">${t.debit ? fmtMoney(t.debit) : '-'}</td>
      <td class="num">${t.credit ? fmtMoney(t.credit) : '-'}</td>
      <td class="num"><strong>${fmtMoney(t.balance)}</strong></td>
    </tr>`).join('') : '<tr><td colspan="6" class="empty">该时间段无交易</td></tr>';

  $('#stContent').innerHTML = `
    <div class="info-grid" style="margin-top:8px">
      <div><span class="info-label">客户：</span>${escapeHtml(d.customer.name)}</div>
      <div><span class="info-label">联系人：</span>${escapeHtml(d.customer.contact || '-')}</div>
      <div><span class="info-label">电话：</span>${escapeHtml(d.customer.phone || '-')}</div>
      <div><span class="info-label">期间：</span>${d.period.start} ~ ${d.period.end}</div>
    </div>
    <div class="table-wrap"><table class="table">
      <thead><tr><th>日期</th><th>类型</th><th>单号</th>
        <th class="num">应收增加</th><th class="num">回款减少</th><th class="num">余额</th></tr></thead>
      <tbody>
        <tr style="background:#fafbfe;font-weight:600">
          <td colspan="5">期初余额</td>
          <td class="num">${fmtMoney(d.opening_balance)}</td>
        </tr>
        ${txnRows}
        <tr style="background:#fafbfe;font-weight:600">
          <td colspan="3">本期合计</td>
          <td class="num text-success">+${fmtMoney(d.total_debit)}</td>
          <td class="num text-danger">-${fmtMoney(d.total_credit)}</td>
          <td class="num"></td>
        </tr>
        <tr style="background:#fff7ed;font-weight:700;font-size:15px">
          <td colspan="5">期末余额</td>
          <td class="num text-danger">${fmtMoney(d.closing_balance)}</td>
        </tr>
      </tbody></table></div>`;
}

function printStatement(d, tpl) {
  const tv = {
    '单号': (d.period.start || '') + '~' + (d.period.end || ''),
    '客户': d.customer.name || '', '供应商': d.customer.name || '', '往来单位': d.customer.name || '',
    '日期': d.period.end || '', '合计': fmtMoney(d.closing_balance),
    '数量': (d.transactions || []).length, '公司': tpl.company_name || '', '单据类型': '客户对账单'
  };
  const html = buildPrintHTML({
    title: tplFillText(tpl.header_text, tv) || '客户对账单',
    company: tplFillText(tpl.company_name, tv),
    footer: tplFillText(tpl.footer_text, tv),
    content: `
      <div style="margin-bottom:16px;font-size:14px">
        <div><strong>客户：</strong>${escapeHtml(d.customer.name)}</div>
        <div><strong>期间：</strong>${d.period.start} 至 ${d.period.end}</div>
      </div>
      <table class="pt">
        <thead><tr><th>日期</th><th>类型</th><th>单号</th>
          <th class="num">应收增加</th><th class="num">回款减少</th><th class="num">余额</th></tr></thead>
        <tbody>
          <tr><td colspan="5"><strong>期初余额</strong></td>
            <td class="num">${fmtMoney(d.opening_balance)}</td></tr>
          ${d.transactions.map(t => `<tr>
            <td>${escapeHtml(t.date)}</td><td>${t.type}</td><td>${escapeHtml(t.no)}</td>
            <td class="num">${t.debit ? fmtMoney(t.debit) : '-'}</td>
            <td class="num">${t.credit ? fmtMoney(t.credit) : '-'}</td>
            <td class="num">${fmtMoney(t.balance)}</td>
          </tr>`).join('')}
          <tr><td colspan="3"><strong>本期合计</strong></td>
            <td class="num">+${fmtMoney(d.total_debit)}</td>
            <td class="num">-${fmtMoney(d.total_credit)}</td>
            <td class="num"></td></tr>
          <tr><td colspan="5"><strong>期末余额</strong></td>
            <td class="num"><strong>${fmtMoney(d.closing_balance)}</strong></td></tr>
        </tbody>
      </table>`
  });
  doPrint(html);
}

/* ==================== 打印工具 ==================== */
function buildPrintHTML(opt) {
  return `<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>${escapeHtml(opt.title)}</title>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: "PingFang SC", "Microsoft YaHei", sans-serif;
    padding: 30px 40px; color: #222; font-size: 13px;
  }
  .header { text-align: center; margin-bottom: 20px;
            border-bottom: 2px solid #333; padding-bottom: 14px; }
  .company { font-size: 13px; color: #555; margin-bottom: 6px; }
  .title { font-size: 22px; font-weight: 700; letter-spacing: 2px; }
  .info { display: flex; justify-content: space-between;
          margin-bottom: 14px; font-size: 13px; }
  .pt { width: 100%; border-collapse: collapse; margin-bottom: 20px; }
  .pt th, .pt td { border: 1px solid #333; padding: 6px 8px; font-size: 12.5px; }
  .pt th { background: #f0f0f0; font-weight: 600; }
  .pt .num { text-align: right; font-variant-numeric: tabular-nums; }
  .footer { margin-top: 30px; display: flex;
            justify-content: space-between; font-size: 13px; }
  @media print {
    body { padding: 15px 20px; }
    @page { size: A4; margin: 1cm; }
  }
</style>
</head>
<body>
  <div class="header">
    ${opt.company ? `<div class="company">${escapeHtml(opt.company)}</div>` : ''}
    <div class="title">${escapeHtml(opt.title)}</div>
  </div>
  ${opt.content}
  <div class="footer">
    <div>${escapeHtml(opt.footer || '')}</div>
    <div>打印时间：${new Date().toLocaleString('zh-CN')}</div>
  </div>
</body>
</html>`;
}

function doPrint(html) {
  const iframe = document.createElement('iframe');
  iframe.style.position = 'fixed';
  iframe.style.right = '0';
  iframe.style.bottom = '0';
  iframe.style.width = '0';
  iframe.style.height = '0';
  iframe.style.border = '0';
  document.body.appendChild(iframe);
  const doc = iframe.contentDocument || iframe.contentWindow.document;
  doc.open();
  doc.write(html);
  doc.close();
  setTimeout(() => {
    iframe.contentWindow.focus();
    iframe.contentWindow.print();
    setTimeout(() => document.body.removeChild(iframe), 1000);
  }, 300);
}

async function printSalesOrder(oid) {
  const [d, tpl] = await Promise.all([
    api('/api/sales_orders/' + oid),
    api('/api/print_templates/default/delivery')
  ]);
  const tv = {
    '单号': d.order_no || '', '客户': d.customer_name || '', '供应商': d.customer_name || '',
    '往来单位': d.customer_name || '', '日期': d.order_date || '',
    '合计': fmtMoney(d.final_amount), '数量': d.items.reduce((s, it) => s + (it.qty || 0), 0),
    '公司': tpl.company_name || '', '单据类型': '送货单'
  };
  const html = buildPrintHTML({
    title: tplFillText(tpl.header_text, tv) || '送货单',
    company: tplFillText(tpl.company_name, tv),
    footer: tplFillText(tpl.footer_text, tv),
    content: `
      <div class="info">
        <div><strong>单号：</strong>${escapeHtml(d.order_no)}</div>
        <div><strong>日期：</strong>${escapeHtml(d.order_date)}</div>
      </div>
      <div class="info">
        <div><strong>客户：</strong>${escapeHtml(d.customer_name || '')}</div>
        <div><strong>联系人：</strong>${escapeHtml(d.contact || '')}
          &nbsp; <strong>电话：</strong>${escapeHtml(d.phone || '')}</div>
      </div>
      <table class="pt">
        <thead><tr><th style="width:50px">序号</th><th>商品</th><th>规格</th>
          <th class="num">数量</th><th>单位</th><th class="num">单价</th>
          <th class="num">金额</th></tr></thead>
        <tbody>
          ${d.items.map((it, i) => `<tr>
            <td style="text-align:center">${i + 1}</td>
            <td>${escapeHtml(it.product_name || '')}</td>
            <td>${escapeHtml(it.unit || '')}</td>
            <td class="num">${it.qty}</td>
            <td>${escapeHtml(it.unit || '')}</td>
            <td class="num">${fmtMoney(it.price)}</td>
            <td class="num">${fmtMoney(it.amount)}</td>
          </tr>`).join('')}
          <tr><td colspan="6" class="num"><strong>合计</strong></td>
            <td class="num"><strong>${fmtMoney(d.total_amount)}</strong></td></tr>
          ${d.discount ? `<tr><td colspan="6" class="num">优惠</td>
            <td class="num">-${fmtMoney(d.discount)}</td></tr>` : ''}
          <tr><td colspan="6" class="num"><strong>实收</strong></td>
            <td class="num"><strong>${fmtMoney(d.final_amount)}</strong></td></tr>
        </tbody>
      </table>`
  });
  doPrint(html);
}

async function printPurchaseOrder(oid) {
  const [d, tpl] = await Promise.all([
    api('/api/purchase_orders/' + oid),
    api('/api/print_templates/default/purchase')
  ]);
  const tv = {
    '单号': d.order_no || '', '客户': d.supplier_name || '', '供应商': d.supplier_name || '',
    '往来单位': d.supplier_name || '', '日期': d.order_date || '',
    '合计': fmtMoney(d.final_amount), '数量': d.items.reduce((s, it) => s + (it.qty || 0), 0),
    '公司': tpl.company_name || '', '单据类型': '采购入库单'
  };
  const html = buildPrintHTML({
    title: tplFillText(tpl.header_text, tv) || '采购入库单',
    company: tplFillText(tpl.company_name, tv),
    footer: tplFillText(tpl.footer_text, tv),
    content: `
      <div class="info">
        <div><strong>单号：</strong>${escapeHtml(d.order_no)}</div>
        <div><strong>日期：</strong>${escapeHtml(d.order_date)}</div>
      </div>
      <div class="info">
        <div><strong>供应商：</strong>${escapeHtml(d.supplier_name || '')}</div>
        <div><strong>仓库：</strong>${escapeHtml(d.warehouse_name || '')}</div>
      </div>
      <table class="pt">
        <thead><tr><th style="width:50px">序号</th><th>商品</th><th>批次</th>
          <th class="num">数量</th><th class="num">单价</th>
          <th class="num">金额</th></tr></thead>
        <tbody>
          ${d.items.map((it, i) => `<tr>
            <td style="text-align:center">${i + 1}</td>
            <td>${escapeHtml(it.product_name || '')}</td>
            <td>${escapeHtml(it.batch_no || '-')}</td>
            <td class="num">${it.qty}</td>
            <td class="num">${fmtMoney(it.price)}</td>
            <td class="num">${fmtMoney(it.amount)}</td>
          </tr>`).join('')}
          <tr><td colspan="5" class="num"><strong>合计</strong></td>
            <td class="num"><strong>${fmtMoney(d.final_amount)}</strong></td></tr>
        </tbody>
      </table>`
  });
  doPrint(html);
}

/* ==================== AI 设置（开关式接入） ==================== */
async function renderAISettings() {
  let st = { enabled: false, api_base: '', model: 'gpt-4o-mini', has_key: false, default_model: 'gpt-4o-mini' };
  let stats = null;
  try { st = await api('/api/ai/status'); } catch (e) {}
  try { stats = await api('/api/ai/stats'); } catch (e) {}

  const t = stats ? stats.today : { calls: 0, success: 0, failed: 0, cached: 0, prompt_tokens: 0, completion_tokens: 0, avg_ms: 0 };
  const tot = stats ? stats.total : { calls: 0, prompt_tokens: 0, completion_tokens: 0 };
  const statsHtml = stats ? `
    <div class="card">
      <div class="section-title">AI 调用统计</div>
      <div class="dash-kpi-grid" style="grid-template-columns:repeat(4,1fr);margin-bottom:12px">
        <div class="kpi-card compact blue"><div class="kpi-icon">${ICONS.spark}</div>
          <div class="kpi-content"><div class="kpi-value">${t.calls}</div><div class="kpi-label">今日调用</div></div></div>
        <div class="kpi-card compact green"><div class="kpi-icon">${ICONS.check}</div>
          <div class="kpi-content"><div class="kpi-value">${t.success}</div><div class="kpi-label">成功 / 缓存 ${t.cached}</div></div></div>
        <div class="kpi-card compact ${t.failed ? 'red' : 'cyan'}"><div class="kpi-icon">${ICONS.alert}</div>
          <div class="kpi-content"><div class="kpi-value">${t.failed}</div><div class="kpi-label">失败</div></div></div>
        <div class="kpi-card compact orange"><div class="kpi-icon">${ICONS.clock}</div>
          <div class="kpi-content"><div class="kpi-value">${t.avg_ms}ms</div><div class="kpi-label">平均耗时</div></div></div>
      </div>
      <div class="text-muted" style="font-size:12px">
        今日 Token：输入 ${t.prompt_tokens} + 输出 ${t.completion_tokens} ｜
        累计调用 ${tot.calls} 次，累计 Token ${tot.prompt_tokens + tot.completion_tokens}
      </div>
    </div>` : '';

  $('#content').innerHTML = `
  <div class="card">
    <div class="section-title">AI 接入设置</div>
    <p class="text-muted" style="margin-bottom:14px;font-size:13px">
      本系统预留了消耗 token 的 AI 接口位。填写下方任一兼容服务的接口信息并打开开关，
      工作台的「AI 经营摘要」将自动切换为大模型分析；未配置时使用内置规则摘要，不消耗任何 token。
    </p>

    <div class="switch-row">
      <div>
        <div class="switch-label">启用 AI（开关式接入）</div>
        <div class="switch-desc" id="aiStateDesc">当前：未启用，使用内置规则摘要</div>
      </div>
      <label class="switch">
        <input type="checkbox" id="aiEnabled" ${st.enabled ? 'checked' : ''}>
        <span class="track"></span>
      </label>
    </div>
    <div style="height:1px;background:var(--border);margin:4px 0 14px"></div>

    <div class="form-group">
      <label>API Base（接口地址）</label>
      <input class="input" id="aiApiBase" placeholder="https://api.openai.com/v1" value="${escapeHtml(st.api_base || '')}">
      <div class="text-muted" style="font-size:12px;margin-top:4px">
        常用：OpenAI https://api.openai.com/v1 ｜ DeepSeek https://api.deepseek.com/v1
        ｜ 通义 https://dashscope.aliyuncs.com/compatible-mode/v1 ｜ 本地 Ollama http://127.0.0.1:11434/v1
      </div>
    </div>
    <div class="form-group">
      <label>API Key（密钥）</label>
      <input type="password" class="input" id="aiApiKey" placeholder="${st.has_key ? '已配置（留空则保持不变）' : 'sk-...'}" autocomplete="off">
      <div class="text-muted" style="font-size:12px;margin-top:4px">密钥仅保存在本机数据库，不会上传到任何地方。</div>
    </div>
    <div class="form-group">
      <label>模型名称（Model）</label>
      <input class="input" id="aiModel" placeholder="${escapeHtml(st.default_model)}" value="${escapeHtml(st.model || '')}">
      <div class="text-muted" style="font-size:12px;margin-top:4px">
        常用：gpt-4o-mini ｜ deepseek-chat ｜ qwen-plus ｜ llama3.2（Ollama 本地）
      </div>
    </div>
    <div class="toolbar" style="margin-bottom:0">
      <div class="toolbar-left">
        <button class="btn btn-primary" id="aiSave">保存配置</button>
        <button class="btn" id="aiTest">测试连接</button>
        <button class="btn" id="aiTry">立即体验 →</button>
      </div>
      <div class="toolbar-right">
        <span class="badge ${st.enabled ? 'badge-success' : 'badge-muted'}" id="aiStateBadge">${st.enabled ? '已启用' : '未启用'}</span>
      </div>
    </div>
  </div>

  ${statsHtml}

  <div class="card">
    <div class="section-title">接入说明</div>
    <div class="ai-text" id="aiGuide" style="min-height:0"></div>
  </div>`;

  const guide = [
    '1. 在任一 AI 服务商（OpenAI / DeepSeek / 通义 / Moonshot 等）申请 API Key。',
    '2. 把「API Base」「API Key」「模型名称」填入上方，打开启用开关并保存。',
    '3. 点击「测试连接」验证链路；成功后回到工作台，AI 经营摘要将自动使用大模型生成。',
    '4. 关闭开关或留空 Key 即回到内置规则摘要，不消耗任何 token。'
  ].join('\n');
  revealText($('#aiGuide'), guide);

  const stateDesc = $('#aiStateDesc');
  const updDesc = () => {
    stateDesc.textContent = $('#aiEnabled').checked
      ? '当前：已启用，工作台摘要将由大模型生成（消耗 token）'
      : '当前：未启用，使用内置规则摘要（零消耗）';
  };
  $('#aiEnabled').addEventListener('change', updDesc);
  updDesc();

  $('#aiSave').addEventListener('click', async () => {
    try {
      await api('/api/ai/settings', 'PUT', {
        enabled: $('#aiEnabled').checked,
        api_base: $('#aiApiBase').value.trim(),
        api_key: $('#aiApiKey').value.trim(),
        model: $('#aiModel').value.trim()
      });
      toast('AI 配置已保存');
      renderAISettings();
    } catch (e) {}
  });

  $('#aiTest').addEventListener('click', async () => {
    const btn = $('#aiTest');
    btn.disabled = true;
    btn.textContent = '测试中...';
    try {
      const data = await api('/api/ai/test', 'POST', {});
      toast('AI 连接正常：' + (data.reply || ''), 'success');
    } catch (e) {
      toast('测试失败', 'error');
    } finally {
      btn.disabled = false;
      btn.textContent = '测试连接';
    }
  });
  $('#aiTry').addEventListener('click', () => {
    navigate('dashboard');
    toast('已跳转到工作台，AI 经营摘要正在生成', 'success');
  });
}
