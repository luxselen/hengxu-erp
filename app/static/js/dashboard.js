/* ============================================================
   ERP 系统 - 工作台模块（P10 第一阶段拆分自 app.js）
   包含：KPI 概览、近 6 月原生 CSS 柱状图与 tooltip、待办列表、
        需处理事项 tab、快速操作、AI 经营摘要渲染
   依赖：core.js（api/fmtMoney/ICONS/escapeHtml/navigate 等，运行时全局）
   ============================================================ */

/* ==================== 工作台（P6：KPI 概览 + 原生柱状图 + 右侧摘要/待办） ==================== */
// 让 Y 轴刻度落在“整齐”的数值上（入参：分；内部换算为元），返回 { maxYuan, labels[] }
function niceAxisFen(maxFen, ticks) {
  const maxYuan = Math.max(fenToYuan(maxFen), 0);
  if (!(maxYuan > 0)) {
    const labels = []; for (let i = 0; i <= 4; i++) labels.push(i * 250);
    return { maxYuan: 1000, labels };
  }
  const raw = maxYuan / ticks;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const norm = raw / mag;
  const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
  const max = Math.ceil(maxYuan / step - 1e-9) * step;
  const labels = [];
  for (let v = 0; v <= max + step * 1e-6; v += step) labels.push(Math.round(v * 100) / 100);
  return { maxYuan: max, labels };
}
// Y 轴刻度文案（元 → 万/亿 缩写）
function fmtAxisYuan(v) {
  if (v >= 100000000) return +(v / 100000000).toFixed(2) + '亿';
  if (v >= 10000) return +(v / 10000).toFixed(2) + '万';
  return String(Math.round(v * 100) / 100);
}
// 柱顶/柱内元素全部用 HTML+CSS（不依赖 viewBox 缩放），字号与柱宽由 CSS 固定，不随视口拉爆
function trendChartHtml(trend) {
  const rows = Array.isArray(trend) ? trend : [];
  if (!rows.length) return '<div class="empty">暂无趋势数据</div>';
  const maxFen = Math.max(1, ...rows.map(t => Math.max(Number(t.sales) || 0, Number(t.profit) || 0)));
  const axis = niceAxisFen(maxFen, 4);
  const maxY = axis.maxYuan || 1;
  const gridHtml = axis.labels.map(v =>
    `<i class="tc-grid-line${v === 0 ? ' base' : ''}" style="bottom:${(v / maxY * 100).toFixed(3)}%"></i>`).join('');
  const yHtml = axis.labels.map(v =>
    `<span style="bottom:${(v / maxY * 100).toFixed(3)}%">${fmtAxisYuan(v)}</span>`).join('');
  const colsHtml = rows.map((t, i) => {
    const sales = Number(t.sales) || 0, profit = Number(t.profit) || 0;
    const empty = !sales && !profit;
    const hS = sales > 0 ? Math.max(sales / 100 / maxY * 100, 1.2) : 0;
    const hP = profit > 0 ? Math.max(profit / 100 / maxY * 100, 1.2) : 0;
    return `<div class="tc-col${empty ? ' is-empty' : ''}" data-i="${i}" tabindex="0" role="button"
        aria-label="${escapeHtml(t.month || '')} 销售数据，点击或悬停查看金额">
      <div class="tc-bar-group">
        ${sales > 0 ? `<div class="tc-bar tc-bar-sales" style="height:${hS.toFixed(2)}%"></div>` : ''}
        ${profit > 0 ? `<div class="tc-bar tc-bar-profit" style="height:${hP.toFixed(2)}%"></div>` : ''}
        ${empty ? '<div class="tc-bar tc-bar-zero"></div>' : ''}
      </div>
      ${empty ? '<div class="tc-zero-note">暂无销售</div>' : ''}
    </div>`;
  }).join('');
  const xHtml = rows.map(t => `<span class="tc-xlabel">${escapeHtml(String(t.month || '').slice(5))}月</span>`).join('');
  return `<div class="trend-chart" id="trendChart" data-chart="trend">
    <div class="tc-yaxis" aria-hidden="true">${yHtml}</div>
    <div class="tc-plot">
      <div class="tc-grid" aria-hidden="true">${gridHtml}</div>
      <div class="tc-cols">${colsHtml}</div>
      <div class="tc-tip" id="tcTip" role="tooltip" hidden></div>
    </div>
    <div class="tc-xaxis">${xHtml}</div>
  </div>`;
}
// 柱状图 hover / 触屏点击 tooltip（原生 JS，无第三方库）
function bindTrendChart(trend) {
  const rows = Array.isArray(trend) ? trend : [];
  const chart = $('#trendChart');
  if (!chart) return;
  const plot = $('.tc-plot', chart), tip = $('#tcTip', chart);
  if (!plot || !tip) return;
  let pinned = null;
  const buildTip = (i) => {
    const t = rows[i] || {};
    const month = `${Number(String(t.month || '').slice(0, 4)) || ''} 年 ${Number(String(t.month || '').slice(5)) || ''} 月`;
    const sales = Number(t.sales) || 0, profit = Number(t.profit) || 0;
    const receipt = Number(t.receipt) || 0, orders = Number(t.orders) || 0;
    const empty = !sales && !profit;
    return `<div class="tc-tip-title">${escapeHtml(month)}</div>
      ${empty ? '<div class="tc-tip-empty">本月暂无销售</div>' : ''}
      <div class="tc-tip-row"><span><i class="dot dot-sales"></i>销售额</span><b>${fmtMoney(sales)}</b></div>
      <div class="tc-tip-row"><span><i class="dot dot-profit"></i>毛利</span><b>${fmtMoney(profit)}</b></div>
      <div class="tc-tip-row"><span><i class="dot dot-receipt"></i>回款</span><b>${fmtMoney(receipt)}</b></div>
      <div class="tc-tip-row"><span><i class="dot dot-orders"></i>订单数</span><b>${orders}</b><em>笔</em></div>`;
  };
  const place = (colEl) => {
    // 以柱所在列的横向中心定位，再夹在绘图区内，保证 tooltip 不溢出卡片
    const pr = plot.getBoundingClientRect(), cr = colEl.getBoundingClientRect();
    const pw = plot.clientWidth, tw = tip.offsetWidth || 180;
    const center = (cr.left - pr.left) + cr.width / 2;
    const half = tw / 2 + 6;
    const left = Math.max(half, Math.min(pw - half, center));
    tip.style.left = left + 'px';
  };
  const show = (colEl) => {
    tip.innerHTML = buildTip(Number(colEl.dataset.i));
    tip.hidden = false;
    place(colEl);
  };
  const hide = () => {
    tip.hidden = true;
    $$('.tc-col', chart).forEach(c => c.classList.remove('tc-active'));
  };
  const isTouchDevice = () => !!(window.matchMedia && window.matchMedia('(hover: none)').matches);
  const mark = (col) => { $$('.tc-col', chart).forEach(c => c.classList.remove('tc-active')); col.classList.add('tc-active'); };
  $$('.tc-col', chart).forEach(col => {
    col.addEventListener('mouseenter', () => {
      if (isTouchDevice()) return; // 触屏设备忽略 hover 事件，统一走 click 切换，避免与兼容鼠标事件打架
      pinned = null; mark(col); show(col);
    });
    col.addEventListener('focus', () => { if (!isTouchDevice()) { mark(col); show(col); } });
    col.addEventListener('click', (e) => {
      e.stopPropagation();
      if (isTouchDevice()) { // 触屏：点击切换显示/隐藏
        if (pinned === col && !tip.hidden) { pinned = null; hide(); }
        else { pinned = col; mark(col); show(col); }
      } else {
        mark(col); show(col);
      }
    });
    col.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); mark(col); show(col); } });
  });
  plot.addEventListener('mouseleave', () => { if (!isTouchDevice() && !pinned) hide(); });
  chart.addEventListener('focusout', (e) => { if (!isTouchDevice() && !chart.contains(e.relatedTarget) && !pinned) hide(); });
  // 点击卡片外区域隐藏（全局只保留最新一个监听，避免页面切换后累加）
  if (window._tcOutside) document.removeEventListener('click', window._tcOutside);
  window._tcOutside = (e) => {
    const c = document.getElementById('trendChart');
    if (!c || !c.contains(e.target)) { pinned = null; hide(); }
  };
  document.addEventListener('click', window._tcOutside);
}

/* P17-B：首次登录角色引导卡（仅新角色；localStorage 记录关闭标记，不引库；admin/staff 不显示） */
const ROLE_GUIDE_PREFIX = 'erp_role_guide_v1_';
const ROLE_GUIDES = {
  sales: {
    title: '销售上手引导',
    sub: '3 步走完一单：维护客户 → 开销售单 → 登记回款',
    steps: [
      { t: '维护客户', d: '先补全客户联系人与跟进记录', nav: 'customers', btn: '去客户管理' },
      { t: '开销售单', d: '点「新建销售单」，选品或扫码后保存并确认', nav: 'sales', btn: '去销售管理' },
      { t: '登记回款', d: '核销应收，顺手查看逾期账款', nav: 'receipts', btn: '去回款单' }
    ]
  },
  purchase: {
    title: '采购上手引导',
    sub: '3 步走完一单：维护供应商 → 开采购单 → 登记付款',
    steps: [
      { t: '维护供应商', d: '先补全供应商联系人与供货信息', nav: 'suppliers', btn: '去供应商管理' },
      { t: '开采购单', d: '选品或扫码后保存并确认入库', nav: 'purchase', btn: '去采购管理' },
      { t: '登记付款', d: '核销应付，跟踪逾期应付', nav: 'payments', btn: '去付款单' }
    ]
  },
  warehouse: {
    title: '仓管上手引导',
    sub: '3 步管好库存：看低库存 → 建调拨/盘点 → 看库存分布',
    steps: [
      { t: '看低库存', d: '先查看低于安全库存的商品', nav: 'products', params: { lowStock: 1 }, btn: '去低库存商品' },
      { t: '建调拨/盘点', d: '库存调拨、库存盘点从这里发起并确认', nav: 'stock_transfers', btn: '去库存调拨' },
      { t: '看库存分布', d: '库存流水页查看各仓分布与周转（数量口径）', nav: 'stock', btn: '去库存流水' }
    ]
  },
  finance: {
    title: '财务上手引导',
    sub: '3 步理清账务：看账龄 → 登记回款/付款 → 导出对账单',
    steps: [
      { t: '看账龄', d: '先看逾期应收与账龄健康度', nav: 'receivables', params: { overdue: 1 }, btn: '去逾期应收' },
      { t: '登记回款/付款', d: '回款单核销应收；付款在付款单登记', nav: 'receipts', btn: '去回款单' },
      { t: '导出对账单', d: '按客户生成对账单并导出', nav: 'statements', btn: '去客户对账单' }
    ]
  },
  viewer: {
    title: '只读上手引导',
    sub: '3 步了解经营：看经营总览 → 看库存健康 → 查逾期应收',
    steps: [
      { t: '看经营总览', d: '汇总口径：趋势、账龄、库存与经营指标（无客户明细）', nav: 'analytics', btn: '去经营分析' },
      { t: '看库存健康', d: '库存分布与周转（数量口径，只读）', nav: 'stock', btn: '去库存流水' },
      { t: '查逾期应收', d: '只读查看逾期与账龄，不可新增或修改', nav: 'receivables', params: { overdue: 1 }, btn: '去逾期应收' }
    ]
  }
};
function roleGuideSeen(role) {
  try { return localStorage.getItem(ROLE_GUIDE_PREFIX + role) === '1'; } catch (e) { return false; }
}
function roleGuideHtml(role) {
  const g = ROLE_GUIDES[role];
  if (!g) return '';
  if (typeof NEW_ROLES !== 'undefined' && !NEW_ROLES.includes(role)) return '';
  if (roleGuideSeen(role)) return '';
  // 仅渲染当前角色可访问页面；每个步骤都再次经过 navAllowed 过滤
  const steps = g.steps.map((s, i) => ({ ...s, i })).filter(s => {
    const m = MENUS.find(x => x.key === s.nav);
    return !!(m && navAllowed(m));
  });
  if (!steps.length) return '';
  return `<div class="dash-role-guide" id="roleGuide" data-role="${escapeHtml(role)}">
    <div class="drg-head">
      <div>
        <div class="drg-title">${escapeHtml(g.title)}</div>
        <div class="drg-sub">${escapeHtml(g.sub)}</div>
      </div>
      <button type="button" class="drg-close" id="roleGuideClose" aria-label="关闭引导" title="关闭引导">×</button>
    </div>
    <div class="drg-steps">
      ${steps.map(s => `<div class="drg-step" data-guide-nav="${escapeHtml(s.nav)}">
        <span class="drg-num">${s.i + 1}</span>
        <div class="drg-body">
          <div class="drg-step-t">${escapeHtml(s.t)}</div>
          <div class="drg-step-d">${escapeHtml(s.d)}</div>
        </div>
        <button type="button" class="btn drg-go" ${navAttrs(s.nav, s.params)}>${escapeHtml(s.btn)} →</button>
      </div>`).join('')}
    </div>
  </div>`;
}

function buildTodoList(d) {
  const a = d.alerts || {};
  const items = [];
  if (a.overdue_ar_count > 0) {
    items.push({ sev: 'emergency', tag: '紧急', title: `${a.overdue_ar_count} 笔应收已逾期`,
      meta: `合计 ${fmtMoney(a.overdue_ar_amount)}，请尽快跟进回款`, nav: 'receivables', params: { overdue: 1 } });
  }
  if (a.low_stock_count > 0) {
    items.push({ sev: 'important', tag: '重要', title: `${a.low_stock_count} 个商品低于安全库存`,
      meta: '建议及时补货，避免缺货', nav: 'products', params: { lowStock: 1 } });
  }
  if (a.stock_mismatch_count > 0) {
    items.push({ sev: 'tip', tag: '提示', title: `${a.stock_mismatch_count} 个商品总库存与分仓合计不一致`,
      meta: '请管理员核对库存流水与调拨记录' });
  }
  if (a.pending_sales_count > 0) {
    items.push({ sev: 'important', tag: '重要', title: `${a.pending_sales_count} 张销售单待确认出库`,
      meta: '确认后扣减库存并生成应收', nav: 'sales', params: { status: '待确认' } });
  }
  if (a.pending_purchase_count > 0) {
    items.push({ sev: 'tip', tag: '提示', title: `${a.pending_purchase_count} 张采购单待确认入库`,
      meta: '确认后更新库存与加权成本', nav: 'purchase', params: { status: '待确认' } });
  }
  if (a.overdue_ap_count > 0) {
    items.push({ sev: 'tip', tag: '提示', title: `${a.overdue_ap_count} 笔应付已逾期`,
      meta: `合计 ${fmtMoney(a.overdue_ap_amount)}，请安排付款计划`, nav: 'payables' });
  }
  if (a.follow_up_count > 0) {
    items.push({ sev: 'important', tag: '重要', title: `${a.follow_up_count} 个客户待跟进`,
      meta: '建议电话回访或微信跟进，推进复购', nav: 'customers' });
  }
  if (!items.length) {
    items.push({ sev: 'tip', tag: '提示', title: '今日暂无待办事项', meta: '业务均处理完毕' });
  }
  return items;
}

async function renderDashboard() {
  const d = await api('/api/dashboard');
  const k = d.kpi;
  const isAdmin = currentUser && currentUser.role === 'admin';

  // ---- 顶部：6 个 KPI 概览（复用 /api/dashboard，无新增接口；带筛选跳转） ----
  const alerts = d.alerts || {};
  const gpRate = k.month_sales_amount > 0 ? (k.month_gross_profit / k.month_sales_amount * 100).toFixed(1) + '%' : '—';
  const pendingTotal = (alerts.pending_sales_count || 0) + (alerts.pending_purchase_count || 0);
  const coreKpis = isAdmin
    ? [
        { icon: ICONS.banknote, label: '今日销售额', value: fmtMoney(k.today_sales), cls: 'blue', nav: 'sales', sub: `${k.today_order_count} 笔订单` },
        { icon: ICONS.trend, label: '本月销售额', value: fmtMoney(k.month_sales_amount), cls: 'cyan', nav: 'sales', sub: `${k.month_order_count} 笔订单` },
        { icon: ICONS.arrowDown, label: '本月回款', value: fmtMoney(k.month_receipt), cls: 'green', nav: 'receipts', sub: `本月付款 ${fmtMoney(k.month_payment)}` },
        { icon: ICONS.spark, label: '本月毛利', value: fmtMoney(k.month_gross_profit), cls: 'green', nav: 'profit', sub: `毛利率 ${gpRate}` },
        { icon: ICONS.credit, label: '逾期应收', value: fmtMoney(alerts.overdue_ar_amount), cls: 'red', nav: 'receivables', navParams: { overdue: 1 }, sub: `${alerts.overdue_ar_count} 笔 · 应收余额 ${fmtMoney(k.ar_balance)}` },
        { icon: ICONS.file, label: '待确认单据', value: pendingTotal, cls: 'orange', nav: 'sales', navParams: { status: '待确认' }, sub: `销售 ${alerts.pending_sales_count} · 采购 ${alerts.pending_purchase_count}` }
      ]
    : [
        // P12-B：staff 首页聚焦日常执行（今日/本月销售与回款 + 待确认 + 低库存；客户待跟进在侧栏单独展示）
        { icon: ICONS.banknote, label: '今日销售额', value: fmtMoney(k.today_sales), cls: 'blue', nav: 'sales', sub: `${k.today_order_count} 笔订单` },
        { icon: ICONS.trend, label: '本月销售额', value: fmtMoney(k.month_sales_amount), cls: 'cyan', nav: 'sales', sub: `${k.month_order_count} 笔订单` },
        { icon: ICONS.arrowDown, label: '本月回款', value: fmtMoney(k.month_receipt), cls: 'green', nav: 'receipts', sub: `本月付款 ${fmtMoney(k.month_payment)}` },
        { icon: ICONS.alert, label: '库存预警', value: alerts.low_stock_count, cls: 'red', nav: 'products', navParams: { lowStock: 1 }, sub: '低于安全库存' },
        { icon: ICONS.clock, label: '待确认销售', value: alerts.pending_sales_count, cls: 'orange', nav: 'sales', navParams: { status: '待确认' }, sub: '需及时处理' },
        { icon: ICONS.download, label: '待确认采购', value: alerts.pending_purchase_count, cls: 'orange', nav: 'purchase', navParams: { status: '待确认' }, sub: '待确认入库' }
      ];
  // P17-A：KPI 下钻仅保留当前角色可访问页面；无权页面不再可点击（避免点到 403/无权限提示）
  const kpiNavOk = (key) => { try { return navAllowed(MENUS.find(m => m.key === key)); } catch (e) { return false; } };
  coreKpis.forEach(kp => { if (kp.nav && !kpiNavOk(kp.nav)) { kp.nav = null; kp.navParams = null; } });
  const kpiHtml = `<div class="dash-kpi-grid">
    ${coreKpis.map(kp => `<div class="kpi-card compact ${kp.cls}${kp.nav ? ' clickable' : ''}" ${navAttrs(kp.nav, kp.navParams)}>
      <div class="kpi-icon">${kp.icon}</div>
      <div class="kpi-content">
        <div class="kpi-value">${kp.value}</div>
        <div class="kpi-label">${kp.label}</div>
        ${kp.sub ? `<div class="kpi-sub">${kp.sub}</div>` : ''}
      </div>
    </div>`).join('')}
  </div>`;

  // ---- 快速操作（高频入口前置：横排一行，紧跟 KPI 下方；P15-A 按角色能力位过滤，细分角色只显示可用入口） ----
  const isStdRole = isAdmin || (currentUser && currentUser.role === 'staff');
  const quickBtns = [];
  if (roleCan('sales.create')) quickBtns.push(`<button class="quick-btn primary" id="qkSales">${ICONS.file}<span>新建销售单</span></button>`);
  if (isStdRole) quickBtns.push(`<button class="quick-btn" id="qkAIOrder">${ICONS.spark}<span>AI 智能开单</span></button>`);
  if (roleCan('purchase.create')) quickBtns.push(`<button class="quick-btn" id="qkPurchase">${ICONS.download}<span>新建采购单</span></button>`);
  if (roleCan('receipts.create')) quickBtns.push(`<button class="quick-btn" id="qkReceipt">${ICONS.arrowDown}<span>登记回款</span></button>`);
  if (roleCan('payments.create')) quickBtns.push(`<button class="quick-btn" id="qkPayment">${ICONS.arrowUp}<span>登记付款</span></button>`);
  const quickHtml = quickBtns.length
    ? `<div class="dash-quick"><div class="dash-quick-title">快速操作</div>${quickBtns.join('')}</div>` : '';

  // ---- 趋势图（固定高度卡片 + 原生柱状图 + hover 金额 tooltip；P12-B：staff 同样保留 1 个趋势图） ----
  const trendRows = Array.isArray(d.trend) ? d.trend : [];
  const trendHtml = `<div class="dash-trend">
    <div class="dash-trend-head">
      <div class="section-title">近 6 月销售趋势</div>
      <div class="chart-legend">
        <span><i class="lg-sales"></i>销售额</span>
        <span><i class="lg-profit"></i>毛利</span>
        <span class="chart-unit">单位：元</span>
      </div>
    </div>
    ${trendChartHtml(trendRows)}
  </div>`;

  // ---- 需处理事项：tab 切换（待确认 / 低库存），减少冗余表格 ----
  // P17-A：待确认业务仅展示当前角色可查看类型的单据（仓管无销售/采购权限时不展示无关单据）
  const allowPendingSales = kpiNavOk('sales');
  const allowPendingPurchase = kpiNavOk('purchase');
  const pendingRows = [
    ...(allowPendingSales ? d.pending_sales.map(o => ({ no: o.order_no, party: o.customer_name || '-', date: o.order_date || '-', amount: o.final_amount, type: '销售' })) : []),
    ...(allowPendingPurchase ? d.pending_purchase.map(o => ({ no: o.order_no, party: o.supplier_name || '-', date: o.order_date || '-', amount: o.final_amount, type: '采购' })) : [])
  ];
  const pendingBody = pendingRows.length
    ? `<div class="table-wrap"><table class="table">
        <thead><tr><th>单号</th><th>往来单位</th><th>类型</th><th>日期</th><th class="num">金额</th></tr></thead>
        <tbody>${pendingRows.map(o => `<tr>
          <td>${escapeHtml(o.no)}</td>
          <td>${escapeHtml(o.party)}</td>
          <td><span class="badge ${o.type === '销售' ? 'badge-info' : 'badge-warn'}">${o.type}</span></td>
          <td>${escapeHtml(o.date)}</td>
          <td class="num">${fmtMoney(o.amount)}</td>
        </tr>`).join('')}</tbody></table></div>`
    : '<div class="empty">暂无待确认单据</div>';

  const lowBody = d.low_stock.length
    ? `<div class="table-wrap"><table class="table">
        <thead><tr><th>编码</th><th>名称</th><th class="num">当前库存</th>
          <th class="num">安全库存</th><th>状态</th></tr></thead>
        <tbody>${d.low_stock.map(p => `<tr>
          <td>${escapeHtml(p.code)}</td><td>${escapeHtml(p.name)}</td>
          <td class="num text-danger">${fmtNum(p.stock)}</td>
          <td class="num">${fmtNum(p.safety_stock)}</td>
          <td><span class="badge badge-danger">库存不足</span></td>
        </tr>`).join('')}</tbody></table></div>`
    : '<div class="empty">库存充足，无需补货</div>';

  const needActionHtml = `<div class="need-action">
    <div class="need-action-head">
      <div class="need-action-tab active" data-tab="pending">待确认业务
        <span class="count ${pendingRows.length ? '' : 'zero'}">${pendingRows.length}</span></div>
      <div class="need-action-tab" data-tab="lowstock">库存预警
        <span class="count ${d.alerts.low_stock_count ? '' : 'zero'}">${d.alerts.low_stock_count}</span></div>
    </div>
    <div class="need-action-body" id="naPending">${pendingBody}</div>
    <div class="need-action-body hidden" id="naLowstock">${lowBody}</div>
  </div>`;

  // ---- 侧栏：AI 摘要（紧凑） + 今日待办 + 逾期应收（精简 3 条） ----
  let todos = buildTodoList(d);
  let todoBasis = '';
  const isScopedRole = !!(currentUser && Array.isArray(NEW_ROLES) && NEW_ROLES.includes(currentUser.role));
  if (!isAdmin) {
    try {
      const mt = await api('/api/my/todos');
      // 细分角色只使用角色化“我的待办”（为空则显示“今日暂无待办”，不回退全局待办避免越权下钻）
      if (isScopedRole) todos = (mt && Array.isArray(mt.todos)) ? mt.todos : [];
      else if (mt && Array.isArray(mt.todos) && mt.todos.length) todos = mt.todos;
      todoBasis = (mt && mt.basis) || '';
    } catch (e) {
      if (isScopedRole) todos = [];
    }
  }
  // P17-A：兜底过滤掉当前角色不可访问的下钻链接（保留无链接提示项）
  if (isScopedRole) todos = todos.filter(t => !t.nav || kpiNavOk(t.nav));
  const todoHtml = todos.length
    ? todos.map(t => `<div class="todo-item sev-${t.sev}" ${navAttrs(t.nav, t.params)}>
        <span class="todo-dot"></span>
        <div class="todo-body">
          <div class="todo-title"><span class="tag tag-${t.sev === 'emergency' ? 'emergency' : (t.sev === 'important' ? 'important' : 'tip')}">${t.tag}</span>${escapeHtml(t.title)}</div>
          <div class="todo-meta">${escapeHtml(t.meta || '')}</div>
        </div>
      </div>`).join('')
    : '<div class="todo-empty">今日暂无待办</div>';

  const overdueTop = d.overdue_receivables.slice(0, 3);
  const overdueHtml = overdueTop.length
    ? `<div class="overdue-list">
        ${overdueTop.map(r => `<div class="overdue-item" ${navAttrs('receivables', { overdue: 1 })}>
          <div><div class="oi-name">${escapeHtml(r.customer_name)}</div>
          <div class="oi-meta">逾期 ${r.days} 天 · ${escapeHtml(r.order_no)}</div></div>
          <div class="oi-amount">${fmtMoney(r.balance)}</div>
        </div>`).join('')}
        ${d.overdue_receivables.length > 3 ? `<div class="text-muted" style="text-align:center;font-size:12px;padding:4px 0;cursor:pointer" ${navAttrs('receivables', { overdue: 1 })}>还有 ${d.overdue_receivables.length - 3} 笔，查看全部 →</div>` : ''}
      </div>`
    : '<div class="todo-empty">暂无逾期应收</div>';

  // ---- 侧栏：admin 看 AI 摘要 + 今日待办 + 逾期应收；staff 看我的待办 + 客户待跟进（不展示 AI 设置/审计/备份入口） ----
  const aiAsideHtml = isAdmin ? `
        <div class="ai-card compact" id="aiSummaryCard">
          <div class="ai-card-head">
            <div class="ai-card-title">
              <span class="spark">${ICONS.spark}</span>AI 经营摘要
              <span class="ai-badge ai-off" id="aiBadge">规则摘要</span>
            </div>
          </div>
          <div class="ai-text" id="aiText"><div class="loading">正在生成摘要...</div></div>
          <div class="ai-foot">
            <span id="aiHint"></span>
            <button class="ai-refresh" id="aiRefresh">${ICONS.refresh}<span>刷新</span></button>
          </div>
        </div>` : '';
  const overdueAsideHtml = isAdmin ? `
        <div class="card todo-card">
          <div class="section-title">逾期应收
            <span class="badge ${d.overdue_receivables.length ? 'badge-danger' : 'badge-success'}">${d.alerts.overdue_ar_count} 笔</span>
          </div>
          ${overdueHtml}
        </div>` : (navAllowed(MENUS.find(m => m.key === 'customers')) ? `
        <div class="card todo-card">
          <div class="section-title">客户待跟进
            <span class="badge ${(alerts.follow_up_count || 0) ? 'badge-warn' : 'badge-success'}">${alerts.follow_up_count || 0} 个</span>
          </div>
          <div class="todo-item sev-important" ${navAttrs('customers')}>
            <span class="todo-dot"></span>
            <div class="todo-body">
              <div class="todo-title"><span class="tag tag-important">跟进</span>${(alerts.follow_up_count || 0) ? `${alerts.follow_up_count} 个客户待跟进` : '暂无到期跟进客户'}</div>
              <div class="todo-meta">点击进入客户管理查看详情与跟进记录</div>
            </div>
          </div>
        </div>` : '');

  // ---- 组装页面 ----
  const guideHtml = roleGuideHtml((currentUser && currentUser.role) || '');
  $('#content').innerHTML = `
    ${guideHtml}
    <div class="dash-top">
      ${kpiHtml}
      ${quickHtml}
    </div>
    <div class="dash-layout">
      <div class="dash-main">
        ${trendHtml}
        ${needActionHtml}
      </div>
      <div class="dash-aside">
        ${aiAsideHtml}
        <div class="card todo-card">
          <div class="section-title">${isAdmin ? '今日待办' : '我的待办'}</div>
          <div class="todo-list">${todoHtml}</div>
          ${!isAdmin && todoBasis ? `<div class="todo-basis">${escapeHtml(todoBasis)}</div>` : ''}
        </div>
        ${overdueAsideHtml}
      </div>
    </div>`;

  // ---- 绑定事件 ----
  const guideCloseBtn = $('#roleGuideClose');
  if (guideCloseBtn) guideCloseBtn.addEventListener('click', () => {
    const r = (currentUser && currentUser.role) || '';
    try { localStorage.setItem(ROLE_GUIDE_PREFIX + r, '1'); } catch (e) {}
    const box = $('#roleGuide');
    if (box) box.remove();
  });
  $$('#content [data-nav]').forEach(el => el.addEventListener('click', () => navigate(el.dataset.nav, _parseNavParams(el))));
  bindTrendChart(trendRows);
  // 需处理 tab 切换
  $$('.need-action-tab').forEach(tab => tab.addEventListener('click', () => {
    $$('.need-action-tab').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    $('#naPending').classList.toggle('hidden', tab.dataset.tab !== 'pending');
    $('#naLowstock').classList.toggle('hidden', tab.dataset.tab !== 'lowstock');
  }));
  // 快速操作（P15-A：仅绑定当前角色实际渲染出的按钮）
  const qkSalesBtn = $('#qkSales');
  if (qkSalesBtn) qkSalesBtn.addEventListener('click', async () => {
    const whs = await api('/api/warehouses');
    if (whs.length) openSOCreateModal(whs); else toast('请先添加仓库', 'error');
  });
  const qkAIBtn = $('#qkAIOrder');
  if (qkAIBtn) qkAIBtn.addEventListener('click', openAIOrderDialog);
  const qkPurchaseBtn = $('#qkPurchase');
  if (qkPurchaseBtn) qkPurchaseBtn.addEventListener('click', async () => {
    const whs = await api('/api/warehouses');
    if (whs.length) openPOCreateModal(whs); else toast('请先添加仓库', 'error');
  });
  const qkReceiptBtn = $('#qkReceipt');
  if (qkReceiptBtn) qkReceiptBtn.addEventListener('click', openReceiptModal);
  const qkPaymentBtn = $('#qkPayment');
  if (qkPaymentBtn) qkPaymentBtn.addEventListener('click', openPaymentModal);

  if (isAdmin) renderAISummary();
}

/* AI 经营摘要：规则兜底，接入 API 后自动切到大模型 */
async function renderAISummary() {
  const badge = $('#aiBadge'), text = $('#aiText'), hint = $('#aiHint'), btn = $('#aiRefresh');
  if (!text) return;
  const spin = s => { if (btn) btn.classList.toggle('spinning', s); };
  try {
    spin(true);
    const s = await api('/api/ai/summary');
    spin(false);
    badge.className = 'ai-badge ' + (s.source === 'ai' ? 'ai-on' : (s.source === 'fallback' ? 'ai-err' : 'ai-off'));
    badge.textContent = s.source === 'ai' ? 'AI 已接入'
      : (s.source === 'fallback' ? 'AI 回退' : '规则摘要');

    // ---- 结构化渲染：概览（逐字晕开）+ 异常标签 + 建议列表 ----
    const overview = s.overview || s.raw_text || '暂无摘要';
    const anomalies = Array.isArray(s.anomalies) ? s.anomalies : [];
    const actions = Array.isArray(s.actions) ? s.actions : [];

    const anomalyHtml = anomalies.length
      ? `<div class="ai-anomaly-list">${anomalies.map(a =>
          `<span class="ai-anomaly ${a.level || 'warning'}" ${a.nav ? `data-nav="${a.nav}"` : ''}>${escapeHtml(a.text)}</span>`).join('')}</div>`
      : '<div class="ai-empty-anomaly">当前无异常预警</div>';
    const actionHtml = actions.length
      ? `<ol class="ai-action-list">${actions.map(a =>
          `<li ${a.nav ? `data-nav="${a.nav}" class="clickable"` : ''}>${escapeHtml(a.text || a)}</li>`).join('')}</ol>`
      : '';

    text.innerHTML = `
      <div class="ai-overview" id="aiOverview"></div>
      <div class="ai-section-label">异常信号</div>
      ${anomalyHtml}
      ${actionHtml ? `<div class="ai-section-label">行动建议</div>${actionHtml}` : ''}
    `;
    // 概览逐字晕开，异常和建议直接显示
    const ov = $('#aiOverview');
    if (ov) revealText(ov, overview);
    // 异常和建议可点击跳转
    $$('#aiText [data-nav]').forEach(el => el.addEventListener('click', () => navigate(el.dataset.nav)));

    if (hint) hint.innerHTML = (s.source === 'ai' ? '由大模型实时生成，供经营参考'
      : (s.source === 'fallback' ? 'AI 调用失败，已自动回退规则摘要'
        : '未接入 AI：可在「系统 → AI 设置」填入接口后开启'))
      + ' <button class="ai-report-btn" id="aiReportBtn">生成报告</button>';
    const rpt = $('#aiReportBtn');
    if (rpt) rpt.addEventListener('click', () => window.open('/api/ai/report', '_blank'));
  } catch (e) {
    spin(false);
    badge.className = 'ai-badge ai-err';
    badge.textContent = '摘要失败';
    text.textContent = e.message || '摘要生成失败';
  }
  if (btn) btn.addEventListener('click', renderAISummary);
}
