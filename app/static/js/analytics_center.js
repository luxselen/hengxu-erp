/* ============================================================
   ERP 系统 - 经营分析中心（P15-C，只读页面；P16-A 角色化口径）
   数据：GET /api/analytics/overview?start=&end=
     - admin/staff/finance：全量 5 区块（销售·毛利·回款趋势 / 应收应付账龄 / 库存健康/周转 / 客户分层 / 利润摘要）
     - sales：本人口径（我的销售/回款/客户待跟进/本人应收，不含全局毛利·成本·库存金额）
     - viewer：只读经营总览（隐藏客户分层明细/利润明细，库存不展示金额估算）
     - purchase/warehouse：菜单已隐藏（后端仍可用：本人口径/数量口径）
   组成：日期范围（本月/近3月/近6月/自定义）+ 区块 + CSV 导出（按角色矩阵）
   不引第三方图表库：原生 HTML/CSS 柱状图 + 分段条；全部区块可下钻到现有页面
   ============================================================ */

function _acPad2(n) { return (n < 10 ? '0' : '') + n; }
function _acFmtDate(d) { return d.getFullYear() + '-' + _acPad2(d.getMonth() + 1) + '-' + _acPad2(d.getDate()); }
function _acRole() { return (currentUser && currentUser.role) || 'staff'; }

/* 预设区间：本月 / 近3月 / 近6月（自然月首日 → 今天） */
function _acPresetRange(preset) {
  const now = new Date();
  const end = (typeof todayStr === 'function' && todayStr()) || _acFmtDate(now);
  const y = now.getFullYear(), m = now.getMonth();
  if (preset === 'm1') return { start: _acFmtDate(new Date(y, m, 1)), end };
  if (preset === 'm3') return { start: _acFmtDate(new Date(y, m - 2, 1)), end };
  if (preset === 'm6') return { start: _acFmtDate(new Date(y, m - 5, 1)), end };
  return null;
}

/* 趋势柱状图（原生 CSS；Y 轴刻度复用 dashboard.js 的 niceAxisFen / fmtAxisYuan） */
function _acTrendHtml(months) {
  const rows = Array.isArray(months) ? months : [];
  if (!rows.length) return '<div class="empty">暂无趋势数据</div>';
  const maxFen = Math.max(1, ...rows.map(t => Math.max(Number(t.sales) || 0, Number(t.profit) || 0, Number(t.receipt) || 0)));
  const axis = niceAxisFen(maxFen, 4);
  const maxY = axis.maxYuan || 1;
  const gridHtml = axis.labels.map(v =>
    `<i class="${v === 0 ? 'base' : ''}" style="bottom:${(v / maxY * 100).toFixed(3)}%"></i>`).join('');
  const yHtml = axis.labels.map(v =>
    `<span style="bottom:${(v / maxY * 100).toFixed(3)}%">${fmtAxisYuan(v)}</span>`).join('');
  const cols = rows.map((t, i) => {
    const s = Number(t.sales) || 0, p = Number(t.profit) || 0, r = Number(t.receipt) || 0;
    const empty = !s && !p && !r;
    const h = v => (v > 0 ? Math.max(v / 100 / maxY * 100, 1.2) : 0);
    return `<div class="ac-col${empty ? ' is-empty' : ''}" data-i="${i}" tabindex="0" role="button"
        aria-label="${escapeHtml(String(t.month || ''))} 趋势，点击查看销售明细">
      <div class="ac-bars">
        ${s > 0 ? `<div class="ac-bar ac-bar-sales" style="height:${h(s).toFixed(2)}%"></div>` : ''}
        ${p > 0 ? `<div class="ac-bar ac-bar-profit" style="height:${h(p).toFixed(2)}%"></div>` : ''}
        ${r > 0 ? `<div class="ac-bar ac-bar-receipt" style="height:${h(r).toFixed(2)}%"></div>` : ''}
        ${empty ? '<div class="ac-bar-zero" style="width:60%"></div>' : ''}
      </div>
    </div>`;
  }).join('');
  const xLabels = rows.map(t => `<span class="ac-xlabel">${escapeHtml(String(t.month || '').slice(5))}月</span>`).join('');
  const minW = Math.max(rows.length * 58, 300);
  return `<div class="ac-chart-scroll"><div class="ac-chart" id="acChart" data-n="${rows.length}" style="min-width:${minW}px">
    <div class="ac-yaxis" aria-hidden="true">${yHtml}</div>
    <div class="ac-plot">
      <div class="ac-grid" aria-hidden="true">${gridHtml}</div>
      <div class="ac-cols">${cols}</div>
      <div class="tc-tip ac-tip" id="acTip" role="tooltip" hidden></div>
    </div>
    <div class="ac-xaxis">${xLabels}</div>
  </div></div>`;
}

/* 柱状图 hover/点击 tooltip（克隆工作台交互：悬停显示、点击下钻到销售管理月度筛选；hideProfit=本人口径不显示毛利） */
function _acBindTrend(months, hideProfit) {
  const rows = Array.isArray(months) ? months : [];
  const chart = $('#acChart');
  if (!chart) return;
  const plot = chart.querySelector('.ac-plot'), tip = $('#acTip');
  if (!plot || !tip) return;
  const buildTip = (i) => {
    const t = rows[i] || {};
    const ym = String(t.month || '');
    const title = `${ym.slice(0, 4)} 年 ${Number(ym.slice(5)) || ''} 月`;
    const s = Number(t.sales) || 0, p = Number(t.profit) || 0, r = Number(t.receipt) || 0, o = Number(t.orders) || 0;
    const profitRow = hideProfit ? '' : `<div class="tc-tip-row"><span><i class="dot dot-profit"></i>毛利</span><b>${fmtMoney(p)}</b></div>`;
    return `<div class="tc-tip-title">${escapeHtml(title)}</div>
      <div class="tc-tip-row"><span><i class="dot dot-sales"></i>销售额</span><b>${fmtMoney(s)}</b></div>
      ${profitRow}
      <div class="tc-tip-row"><span><i class="dot dot-receipt"></i>回款</span><b>${fmtMoney(r)}</b></div>
      <div class="tc-tip-row"><span><i class="dot dot-orders"></i>订单数</span><b>${o}</b><em>笔</em></div>
      <div class="tc-tip-row"><span>点击查看该月销售单 →</span></div>`;
  };
  const place = (colEl) => {
    const pr = plot.getBoundingClientRect(), cr = colEl.getBoundingClientRect();
    const pw = plot.clientWidth, tw = tip.offsetWidth || 180;
    const center = (cr.left - pr.left) + cr.width / 2;
    const half = tw / 2 + 6;
    const left = Math.max(half, Math.min(pw - half, center));
    tip.style.left = left + 'px';
  };
  const hide = () => {
    tip.hidden = true;
    $$('.ac-col', chart).forEach(c => c.classList.remove('ac-active'));
  };
  const show = (col) => {
    tip.innerHTML = buildTip(Number(col.dataset.i));
    tip.hidden = false;
    place(col);
    $$('.ac-col', chart).forEach(c => c.classList.remove('ac-active'));
    col.classList.add('ac-active');
  };
  const isTouch = () => !!(window.matchMedia && window.matchMedia('(hover: none)').matches);
  $$('.ac-col', chart).forEach(col => {
    col.addEventListener('mouseenter', () => { if (!isTouch()) show(col); });
    col.addEventListener('focus', () => { if (!isTouch()) show(col); });
    col.addEventListener('click', (e) => {
      e.stopPropagation();
      const t = rows[Number(col.dataset.i)] || {};
      if (!isTouch() && tip.hidden) { show(col); return; }
      if (t.month) navigate(hideProfit ? 'sales' : 'sales', { month: t.month });
    });
    col.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        const t = rows[Number(col.dataset.i)] || {};
        if (t.month) navigate('sales', { month: t.month });
      }
    });
  });
  plot.addEventListener('mouseleave', hide);
  chart.addEventListener('focusout', (e) => { if (!chart.contains(e.relatedTarget)) hide(); });
  if (window._acOutside) document.removeEventListener('click', window._acOutside);
  window._acOutside = (e) => { if (!chart.contains(e.target)) hide(); };
  document.addEventListener('click', window._acOutside);
}

/* 工具栏（各角色共用） */
function _acToolbarHtml(state, rg, note, fbNote) {
  return `<div class="card ac-toolbar" id="acToolbar">
      <div class="ac-presets" id="acPresets" role="group" aria-label="快捷区间">
        <button type="button" class="btn ac-preset${state.preset === 'm1' ? ' active' : ''}" data-preset="m1">本月</button>
        <button type="button" class="btn ac-preset${state.preset === 'm3' ? ' active' : ''}" data-preset="m3">近3月</button>
        <button type="button" class="btn ac-preset${state.preset === 'm6' ? ' active' : ''}" data-preset="m6">近6月</button>
      </div>
      <div class="ac-range">
        <input type="date" class="input" id="acStart" value="${escapeHtml(rg.start || '')}" aria-label="开始日期">
        <span class="ac-sep">至</span>
        <input type="date" class="input" id="acEnd" value="${escapeHtml(rg.end || '')}" aria-label="结束日期">
        <button type="button" class="btn btn-primary" id="acApply">查询</button>
        ${exportAllowed('analytics') ? '<button type="button" class="btn" id="acExport">导出CSV</button>' : ''}
      </div>
      <div class="ac-range-note" id="acRangeNote">${note}${fbNote}</div>
    </div>`;
}

function _acKpiFn() {
  return (id, label, val, sub, cls, nav, params) =>
    `<div class="ac-kpi${nav ? ' ac-click' : ''}"${id ? ` id="${id}"` : ''}${nav ? ` data-ac-nav="${nav}" data-ac-q="${escapeHtml(JSON.stringify(params || {}))}" role="button" tabindex="0"` : ''}>
      <div class="k">${escapeHtml(label)}</div>
      <div class="v ${cls || ''}">${val}</div>
      <div class="s">${escapeHtml(sub || '')}</div>
    </div>`;
}

/* P16-A：sales / purchase / warehouse 的本人口径页面（区块精简，不含全局利润/成本/客户分层明细） */
function _acScopedPageHtml(d, state, role) {
  const rg = d.range || {};
  const basis = d.basis || {};
  const fbNote = rg.fallback ? ' <span class="ac-fb">（日期参数非法，已回退默认本月）</span>' : '';
  const kpi = _acKpiFn();
  const rgTxt = `${escapeHtml(rg.start || '')} ~ ${escapeHtml(rg.end || '')}`;
  let note = '', blocks = '';

  if ((d.role || role) === 'sales') {
    const st = d.sales_trend || {}, tt = st.totals || {}, months = st.months || [];
    const rc = d.receivables || {}, fu = d.followups || {}, un = d.unattributed || {};
    note = `统计区间：<b>${rgTxt}</b>（${fmtNum(rg.days || 0)} 天 · 本人口径：仅本人 created_by 销售单/回款与本人 follower 客户跟进，不含成本/库存金额）`;
    blocks = `<div class="card ana-card ac-block" id="acBlockTrend">
      <div class="ana-head">
        <div class="ana-title">我的销售 · 回款趋势</div>
        <div class="ac-legend">
          <span><i style="background:var(--chart-sales)"></i>销售额</span>
          <span><i style="background:var(--chart-receipt)"></i>回款</span>
        </div>
        <button type="button" class="btn-link" data-ac-nav="sales">查看我的销售 →</button>
      </div>
      <div class="ac-kpis">
        ${kpi('acKpiSales', '我的销售额', fmtMoney(tt.sales || 0), '本人 created_by 销售单（含待确认，不含已取消）', '', 'sales')}
        ${kpi('acKpiReceipt', '我的回款', fmtMoney(tt.receipt || 0), '本人登记回款', '', 'receipts')}
        ${kpi('acKpiOrders', '我的订单数', fmtNum(tt.orders || 0), '客单价 ' + fmtMoney(tt.avg_order || 0), '', 'sales')}
        ${kpi('acKpiFollow', '客户待跟进', fmtNum(fu.due_count || 0), '本人跟进记录共 ' + fmtNum(fu.total_count || 0) + ' 条', (fu.due_count || 0) > 0 ? 'warn' : '', 'customers', { follow: 1 })}
      </div>
      ${_acTrendHtml(months)}
      <div class="ac-basis">口径：${escapeHtml(basis.sales_trend || '')}</div>
    </div>
    <div class="card ana-card ac-block" id="acBlockFollow">
      <div class="ana-head">
        <div class="ana-title">我的应收与客户跟进</div>
        <div class="ac-legend">
          <button type="button" class="btn-link" data-ac-nav="receivables">查看应收管理 →</button>
          <button type="button" class="btn-link" data-ac-nav="customers" data-ac-q='{"follow":1}'>查看客户待跟进 →</button>
        </div>
      </div>
      <div class="ac-kpis ac-4">
        ${kpi('acArOpen', '本人未结清应收', fmtMoney(rc.open_amount || 0), fmtNum(rc.open_count || 0) + ' 笔 · 本人销售单产生', '', 'receivables')}
        ${kpi('acOdRecv', '本人逾期应收', fmtMoney(rc.overdue_amount || 0), fmtNum(rc.overdue_count || 0) + ' 笔 · 点击查看', (rc.overdue_count || 0) > 0 ? 'danger' : '', 'receivables', { overdue: 1 })}
        ${kpi(null, '到期待跟进', fmtNum(fu.due_count || 0), 'follower=本人 且 next_date ≤ 今天', '', 'customers', { follow: 1 })}
        ${kpi(null, '未归属历史单据', fmtNum((un.sales_orders || 0) + (un.receipts || 0)), 'created_by 为空 · 不计入本人', '')}
      </div>
      <div class="ac-basis">口径：${escapeHtml(basis.receivables || '')}；${escapeHtml(basis.followups || '')}；${escapeHtml((basis.unattributed || '') + '（未归属：销售单 ' + fmtNum(un.sales_orders || 0) + ' / 回款 ' + fmtNum(un.receipts || 0) + '）')}</div>
    </div>`;
  } else if ((d.role || role) === 'purchase') {
    const pt = d.purchase_trend || {}, tt = pt.totals || {}, months = pt.months || [];
    const ap = d.payables || {}, un = d.unattributed || {};
    note = `统计区间：<b>${rgTxt}</b>（${fmtNum(rg.days || 0)} 天 · 本人口径：仅本人 created_by 采购单/付款与本人应付，不含销售/利润/库存金额）`;
    blocks = `<div class="card ana-card ac-block" id="acBlockTrend">
      <div class="ana-head">
        <div class="ana-title">我的采购 · 付款趋势</div>
        <div class="ac-legend">
          <span><i style="background:var(--chart-sales)"></i>采购额</span>
        </div>
        <button type="button" class="btn-link" data-ac-nav="purchase">查看我的采购 →</button>
      </div>
      <div class="ac-kpis">
        ${kpi('acKpiPurchase', '我的采购额', fmtMoney(tt.purchase || 0), '本人 created_by 采购单（不含已取消）', '', 'purchase')}
        ${kpi('acKpiPayment', '我的付款', fmtMoney(tt.payment || 0), '本人登记付款', '', 'payments')}
        ${kpi('acKpiOrders', '我的采购单数', fmtNum(tt.orders || 0), '客单价 ' + fmtMoney(tt.avg_order || 0), '', 'purchase')}
        ${kpi(null, '本人逾期应付', fmtMoney(ap.overdue_amount || 0), fmtNum(ap.overdue_count || 0) + ' 笔', (ap.overdue_count || 0) > 0 ? 'danger' : '', 'payables', { overdue: 1 })}
      </div>
      ${_acTrendHtml(months)}
      <div class="ac-basis">口径：${escapeHtml(basis.purchase_trend || '')}</div>
    </div>`;
  } else {
    const sk = d.stock || {}, ct = d.counts || {};
    note = `统计区间：<b>${rgTxt}</b>（${fmtNum(rg.days || 0)} 天 · 数量口径：仅库存数量/计数/周转，不返回金额/成本）`;
    blocks = `<div class="card ana-card ac-block" id="acBlockStock">
      <div class="ana-head">
        <div class="ana-title">库存数量与单据计数</div>
        <div class="ac-legend"><button type="button" class="btn-link" data-ac-nav="stock">库存流水 →</button></div>
      </div>
      <div class="ac-kpis ac-4">
        ${kpi('acLowStock', '低库存商品', fmtNum(sk.low_stock_count || 0), '库存 ≤ 安全库存', (sk.low_stock_count || 0) > 0 ? 'warn' : '', 'products', { lowStock: 1 })}
        ${kpi(null, '库存对账异常', fmtNum(sk.stock_mismatch_count || 0), '总库存 ≠ 分仓合计', '', 'stock')}
        ${kpi(null, '当前总库存数量', fmtNum(sk.current_stock_qty || 0), '周转估算 ' + (sk.days_estimate == null ? '—' : sk.days_estimate + ' 天'))}
        ${kpi(null, '区间流水条数', fmtNum(sk.log_count || 0), '入库 ' + fmtNum(sk.in_qty || 0) + ' · 出库 ' + fmtNum(sk.out_qty || 0))}
      </div>
      <div class="ac-kpis ac-4">
        ${kpi(null, '区间调拨单', fmtNum(ct.transfers_in_range || 0), '本人待确认 ' + fmtNum(ct.transfers_pending_mine || 0) + ' 单')}
        ${kpi(null, '区间盘点单', fmtNum(ct.checks_in_range || 0), '本人待确认 ' + fmtNum(ct.checks_pending_mine || 0) + ' 单')}
      </div>
      <div class="ac-basis">口径：${escapeHtml(basis.stock || '')}</div>
    </div>`;
  }
  return `<div class="ac-page" id="analyticsPage" data-ac-role="${escapeHtml(role)}">
    ${_acToolbarHtml(state, rg, note, fbNote)}
    ${blocks}
  </div>`;
}

/* 整页 HTML（5 区块；viewer 隐藏客户分层明细/利润明细；sales 等走 _acScopedPageHtml） */
function _acPageHtml(d, state) {
  const role = _acRole();
  const scope = d.scope || '';
  if (scope === 'self' || scope === 'stock_qty_only' || role === 'sales') return _acScopedPageHtml(d, state, role);
  const viewerSummary = scope === 'global_summary' || role === 'viewer';
  const rg = d.range || {}, st = d.sales_trend || {}, tt = st.totals || {}, months = st.months || [];
  const sk = d.stock || {}, cu = d.customers || {}, pf = d.profit || {};
  const layers = cu.layers || { A: {}, B: {}, C: {} };
  const basis = d.basis || {};
  const fbNote = rg.fallback ? ` <span class="ac-fb">（日期参数非法，已回退默认本月）</span>` : '';
  const kpi = _acKpiFn();

  /* 1) 销售 · 毛利 · 回款趋势 */
  const trendBlock = `<div class="card ana-card ac-block" id="acBlockTrend">
    <div class="ana-head">
      <div class="ana-title">销售 · 毛利 · 回款趋势</div>
      <div class="ac-legend">
        <span><i style="background:var(--chart-sales)"></i>销售额</span>
        <span><i style="background:var(--chart-profit)"></i>毛利</span>
        <span><i style="background:var(--chart-receipt)"></i>回款</span>
      </div>
      <button type="button" class="btn-link" data-ac-nav="sales">查看销售管理 →</button>
    </div>
    <div class="ac-kpis">
      ${kpi('acKpiSales', '销售额', fmtMoney(tt.sales || 0), '区间内非取消销售单（含待确认）', '', 'sales')}
      ${kpi('acKpiProfit', '毛利', fmtMoney(tt.profit || 0), '毛利率 ' + (tt.gross_rate || 0) + '%', tt.profit < 0 ? 'danger' : '', 'profit', { start: rg.start, end: rg.end })}
      ${kpi('acKpiReceipt', '回款', fmtMoney(tt.receipt || 0), '区间内回款单登记金额', '', 'receipts')}
      ${kpi('acKpiOrders', '订单数', fmtNum(tt.orders || 0), '客单价 ' + fmtMoney(tt.avg_order || 0), '', 'sales')}
      ${kpi('acKpiRate', '毛利率', (tt.gross_rate || 0) + '%', '毛利 ÷ 销售额', 'primary', 'profit', { start: rg.start, end: rg.end })}
    </div>
    ${_acTrendHtml(months)}
    <div class="ac-basis">口径：${escapeHtml(basis.sales_trend || '')}；点击柱子下钻到该月销售管理。</div>
  </div>`;

  /* 2) 应收 / 应付账龄（复用 P12-D 的财务健康块 + 逾期快捷卡片；viewer 为汇总口径无明细单号） */
  const od = (d.aging || {}).overdue || {};
  const agingBlock = `
    ${anaFinanceHealthHtml(d.aging || {})}
    <div class="card ana-card ac-block" id="acBlockOverdue">
      <div class="ana-head">
        <div class="ana-title">逾期与未结清</div>
        <button type="button" class="btn-link" data-ac-nav="receivables" data-ac-q='{"overdue":1}'>逾期应收明细 →</button>
        <button type="button" class="btn-link" data-ac-nav="payables" data-ac-q='{"overdue":1}'>逾期应付明细 →</button>
      </div>
      <div class="ac-kpis ac-4">
        ${kpi('acOdRecv', '逾期应收', fmtMoney(od.receivable_amount || 0), (od.receivable_count || 0) + ' 笔 · 点击查看', (od.receivable_count || 0) > 0 ? 'danger' : '', 'receivables', { overdue: 1 })}
        ${kpi('acOdPay', '逾期应付', fmtMoney(od.payable_amount || 0), (od.payable_count || 0) + ' 笔 · 点击查看', (od.payable_count || 0) > 0 ? 'danger' : '', 'payables', { overdue: 1 })}
        ${kpi('acArOpen', '未结清应收', fmtMoney((d.aging.receivables || {}).total_amount || 0), ((d.aging.receivables || {}).total_count || 0) + ' 笔', '', 'receivables')}
        ${kpi('acApOpen', '未结清应付', fmtMoney((d.aging.payables || {}).total_amount || 0), ((d.aging.payables || {}).total_count || 0) + ' 笔', '', 'payables')}
      </div>
      <div class="ac-basis">口径：${escapeHtml(basis.aging || '')}</div>
    </div>`;

  /* 3) 库存健康 / 周转摘要（viewer 不返回库存金额估算/低库存明细） */
  const hasStockValue = sk.stock_value !== undefined && sk.stock_value !== null;
  const lowList = Array.isArray(sk.top_low_stock)
    ? ((sk.top_low_stock).length
      ? `<div class="ac-low-list">${sk.top_low_stock.map(p =>
          `<span class="ac-low-chip" title="库存 ${p.stock} / 安全库存 ${p.safety_stock}">${escapeHtml(p.code)} ${escapeHtml(p.name)} · 库存 ${p.stock}${p.unit ? ' ' + escapeHtml(p.unit) : ''} / 安全 ${p.safety_stock}</span>`).join('')}</div>`
      : '<div class="text-muted" style="font-size:12px;margin-top:8px">当前没有低于安全库存的商品</div>')
    : '';
  const daysTxt = sk.days_estimate === null || sk.days_estimate === undefined ? '—' : (sk.days_estimate + ' 天');
  const stockBlock = `<div class="card ana-card ac-block" id="acBlockStock">
    <div class="ana-head">
      <div class="ana-title">库存健康与周转摘要</div>
      <div class="ana-legend">
        <button type="button" class="btn-link" data-ac-nav="products" data-ac-q='{"lowStock":1}'>低库存商品 →</button>
        <button type="button" class="btn-link" data-ac-nav="stock">库存流水 →</button>
        <button type="button" class="btn-link" data-ac-nav="products">商品管理 →</button>
      </div>
    </div>
    <div class="ac-kpis ac-4">
      ${kpi('acLowStock', '低库存商品', fmtNum(sk.low_stock_count || 0), '库存 ≤ 安全库存 · 点击查看', (sk.low_stock_count || 0) > 0 ? 'warn' : '', 'products', { lowStock: 1 })}
      ${kpi('acMismatch', '库存对账异常', fmtNum(sk.stock_mismatch_count || 0), '总库存 ≠ 分仓合计', (sk.stock_mismatch_count || 0) > 0 ? 'danger' : '', 'stock')}
      ${hasStockValue ? kpi(null, '库存金额估算', fmtMoney(sk.stock_value || 0), 'SUM(库存 × 成本价) · 启用商品')
        : kpi(null, '当前总库存数量', fmtNum(sk.current_stock_qty || 0), '件 · 启用商品总库存')}
      ${kpi('acTurnoverDays', '周转天数估算', daysTxt, '当前总库存 ' + fmtNum(sk.current_stock_qty || 0) + ' ÷ 日均出库', '', 'stock')}
    </div>
    <div class="ac-kpis ac-4">
      ${kpi(null, '区间入库数量', fmtNum(sk.in_qty || 0), 'stock_logs 正数合计（' + fmtNum(rg.days || 0) + ' 天）')}
      ${kpi(null, '区间出库数量', fmtNum(sk.out_qty || 0), 'stock_logs 负数绝对值合计')}
      ${kpi(null, '日均出库', fmtNum(sk.avg_daily_out || 0), '区间出库数量 ÷ 区间天数')}
      ${kpi(null, '区间库存流水', fmtNum(sk.log_count || 0), '条')}
    </div>
    ${lowList}
    <div class="ac-basis">口径：${escapeHtml(basis.stock || '')}</div>
  </div>`;

  /* 4) 客户分层摘要（viewer 隐藏） */
  const layerSub = (k) => `${fmtMoney((layers[k] || {}).sales || 0)} · 毛利 ${fmtMoney((layers[k] || {}).profit || 0)}`;
  const custBlock = viewerSummary ? '' : `<div class="card ana-card ac-block" id="acBlockCust">
    <div class="ana-head">
      <div class="ana-title">客户分层摘要（共 ${fmtNum(cu.total || 0)} 家客户）</div>
      <button type="button" class="btn-link" data-ac-nav="customers">客户管理 →</button>
    </div>
    <div class="ana-stock-grid">
      <div class="ana-stat" id="acLayerA" role="button" tabindex="0" title="A 类：累计销售额前 20%">
        <div class="ana-stat-label">A 类客户（高价值）</div>
        <div class="ana-stat-val primary">${fmtNum((layers.A || {}).count || 0)}</div>
        <div class="ana-stat-sub">${escapeHtml(layerSub('A'))}</div>
      </div>
      <div class="ana-stat" id="acLayerB" role="button" tabindex="0" title="B 类：累计销售额中间 30%">
        <div class="ana-stat-label">B 类客户（成长）</div>
        <div class="ana-stat-val">${fmtNum((layers.B || {}).count || 0)}</div>
        <div class="ana-stat-sub">${escapeHtml(layerSub('B'))}</div>
      </div>
      <div class="ana-stat" id="acLayerC" role="button" tabindex="0" title="C 类：其余 50%">
        <div class="ana-stat-label">C 类客户（长尾）</div>
        <div class="ana-stat-val">${fmtNum((layers.C || {}).count || 0)}</div>
        <div class="ana-stat-sub">${escapeHtml(layerSub('C'))}</div>
      </div>
    </div>
    <div class="ac-basis">口径：${escapeHtml(basis.customers || '')}</div>
  </div>`;

  /* 5) 利润摘要（已出库口径；viewer 隐藏） */
  const topRows = (pf.top_products || []).length
    ? pf.top_products.map(p => `<tr>
        <td>${escapeHtml(p.code || '-')}</td><td>${escapeHtml(p.name || '-')}</td>
        <td class="num">${fmtNum(p.qty || 0)}</td>
        <td class="num">${fmtMoney(p.sales_amount || 0)}</td>
        <td class="num">${fmtMoney(p.cost_amount || 0)}</td>
        <td class="num ${p.gross_profit >= 0 ? 'text-success' : 'text-danger'}">${fmtMoney(p.gross_profit || 0)}</td>
        <td class="num">${p.gross_rate || 0}%</td></tr>`).join('')
    : '<tr><td colspan="7" class="empty">区间内暂无已出库销售明细</td></tr>';
  const profitBlock = viewerSummary ? '' : `<div class="card ana-card ac-block" id="acBlockProfit">
    <div class="ana-head">
      <div class="ana-title">利润摘要（已出库口径）</div>
      <button type="button" class="btn-link" data-ac-nav="profit" data-ac-q="${escapeHtml(JSON.stringify({ start: rg.start, end: rg.end }))}">利润分析 →</button>
    </div>
    <div class="ac-kpis">
      ${kpi('acPfSales', '销售收入', fmtMoney(pf.sales_amount || 0), '已出库销售单明细金额', '', 'profit', { start: rg.start, end: rg.end })}
      ${kpi('acPfCost', '销售成本', fmtMoney(pf.cost_amount || 0), '明细成本价 × 数量', '', 'profit', { start: rg.start, end: rg.end })}
      ${kpi('acPfProfit', '毛利', fmtMoney(pf.gross_profit || 0), '毛利率 ' + (pf.gross_rate || 0) + '%', (pf.gross_profit || 0) < 0 ? 'danger' : '', 'profit', { start: rg.start, end: rg.end })}
      ${kpi('acPfOrders', '已出库订单', fmtNum(pf.orders || 0), '销量 ' + fmtNum(pf.qty || 0) + ' 件', '', 'sales')}
      ${kpi('acPfCancel', '区间取消单', fmtNum(pf.cancelled_orders || 0), '金额 ' + fmtMoney(pf.cancelled_amount || 0) + '（不计入趋势）')}
    </div>
    <div class="table-wrap"><table class="table">
      <thead><tr><th>编码</th><th>商品</th><th class="num">销量</th><th class="num">销售额</th>
        <th class="num">成本</th><th class="num">毛利</th><th class="num">毛利率</th></tr></thead>
      <tbody id="acTopTbody">${topRows}</tbody></table></div>
    <div class="ac-basis">口径：${escapeHtml(basis.profit || '')}；上表为毛利 Top 5 商品。</div>
  </div>`;

  const note = viewerSummary
    ? `统计区间：<b>${escapeHtml(rg.start || '')} ~ ${escapeHtml(rg.end || '')}</b>（${fmtNum(rg.days || 0)} 天 · 只读经营总览：仅汇总口径（销售额/毛利/回款/应收应付汇总/库存数量/周转摘要），隐藏客户分层明细与利润明细）`
    : `统计区间：<b>${escapeHtml(rg.start || '')} ~ ${escapeHtml(rg.end || '')}</b>（${fmtNum(rg.days || 0)} 天 · 仅只读聚合，不返回客户电话/薪资等敏感明细）`;

  return `<div class="ac-page" id="analyticsPage" data-ac-role="${escapeHtml(role)}">
    ${_acToolbarHtml(state, rg, note, fbNote)}
    ${trendBlock}
    ${agingBlock}
    ${stockBlock}
    ${custBlock}
    ${profitBlock}
  </div>`;
}

async function _acFetch(start, end) {
  return api('/api/analytics/overview?start=' + encodeURIComponent(start) + '&end=' + encodeURIComponent(end));
}

function _acBind(d, state) {
  const go = (el) => {
    let q = {};
    try { q = JSON.parse(el.dataset.acQ || '{}'); } catch (e) {}
    navigate(el.dataset.acNav, q);
  };
  $$('#analyticsPage [data-ac-nav]').forEach(el => {
    if (el.tagName === 'BUTTON' && el.classList.contains('btn-link')) {
      el.addEventListener('click', () => go(el));
    } else {
      el.addEventListener('click', () => go(el));
      el.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(el); } });
    }
  });
  ['acLayerA', 'acLayerB', 'acLayerC'].forEach(id => {
    const el = $('#' + id);
    if (el) el.addEventListener('click', () => navigate('customers'));
  });
  const rg = d.range || {};
  const reRender = async (start, end, preset) => {
    const btn = $('#acApply'); if (btn) btn.disabled = true;
    try {
      const nd = await _acFetch(start, end);
      _acPaint(nd, { preset: preset || 'custom', start: nd.range.start, end: nd.range.end });
    } catch (e) {
      toast('加载失败：' + (e && e.message ? e.message : e), 'error');
      if (btn) btn.disabled = false;
    }
  };
  $$('#acPresets .ac-preset').forEach(btn => btn.addEventListener('click', () => {
    const pr = _acPresetRange(btn.dataset.preset);
    if (pr) reRender(pr.start, pr.end, btn.dataset.preset);
  }));
  const applyBtn = $('#acApply');
  if (applyBtn) applyBtn.addEventListener('click', () => {
    const s = ($('#acStart') || {}).value || '', e2 = ($('#acEnd') || {}).value || '';
    if (!s || !e2) { toast('请选择开始和结束日期', 'error'); return; }
    reRender(s, e2, 'custom');
  });
  const expBtn = $('#acExport');
  if (expBtn) expBtn.addEventListener('click', () => {
    const s = ($('#acStart') || {}).value || rg.start || '', e2 = ($('#acEnd') || {}).value || rg.end || '';
    const fn = 'analytics_' + String(s).replace(/-/g, '') + '_' + String(e2).replace(/-/g, '') + '.csv';
    downloadWithDialog('/api/export/analytics?start=' + encodeURIComponent(s) + '&end=' + encodeURIComponent(e2), fn);
  });
  // 账龄分段下钻（P12-D 块：点击分段 → 应收/应付页 aging 筛选）
  if (typeof anaBindFinanceHealth === 'function') anaBindFinanceHealth();
  const hideProfit = d.role === 'sales' || (d.scope === 'self' && !!d.sales_trend);
  _acBindTrend((d.sales_trend || d.purchase_trend || {}).months || [], hideProfit);
}

function _acPaint(d, state) {
  const box = $('#content');
  if (!box) return;
  box.innerHTML = _acPageHtml(d, state);
  _acBind(d, state);
}

async function renderAnalytics() {
  const q = Object.assign({}, _navQuery);
  let preset = 'm1';
  let range = _acPresetRange('m1');
  if (q.start && q.end && /^\d{4}-\d{2}-\d{2}$/.test(q.start) && /^\d{4}-\d{2}-\d{2}$/.test(q.end)) {
    preset = 'custom';
    range = { start: q.start, end: q.end };
  } else if (q.preset && _acPresetRange(q.preset)) {
    preset = q.preset;
    range = _acPresetRange(q.preset);
  }
  $('#content').innerHTML = loadingBlock();
  const d = await _acFetch(range.start, range.end);
  const st = { preset: preset, start: d.range.start, end: d.range.end };
  if (preset !== 'custom' && (d.range.start !== range.start || d.range.end !== range.end)) st.preset = 'custom';
  _acPaint(d, st);
}