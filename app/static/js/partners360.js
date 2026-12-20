/* ==================== P14-B 往来 360 画像（客户 / 供应商） ==================== */
function p360TrendHtml(trend, cls) {
  const list = trend || [];
  const max = Math.max.apply(null, list.map(x => x.amount || 0).concat([1]));
  const bars = list.map(x => {
    const h = Math.max(2, Math.round((x.amount || 0) / max * 46));
    const amt = fmtMoney(x.amount || 0);
    return `<div class="p360-bar-item" title="${escapeHtml(x.month)}：${amt} · ${x.count || 0} 单">
        <span class="p360-bar-val">${x.amount ? amt.replace('¥', '') : ''}</span>
        <span class="p360-bar ${cls || ''}" style="height:${h}px"></span>
        <span class="p360-bar-m">${escapeHtml((x.month || '').slice(5))}</span>
      </div>`;
  }).join('');
  return `<div class="p360-trend">${bars || '<div class="empty">暂无趋势数据</div>'}</div>`;
}

function p360Metric(label, value, sub, tone) {
  return `<div class="p360-metric${tone ? ' ' + tone : ''}">
      <span class="p360-metric-label">${escapeHtml(label)}</span>
      <b class="p360-metric-val">${value}</b>
      <small class="p360-metric-sub">${sub || ''}</small>
    </div>`;
}

function p360ListTable(headers, rows, emptyText, colspan) {
  return `<div class="p360-table-wrap"><table class="detail-table">
      <thead><tr>${headers.map(h => `<th>${h}</th>`).join('')}</tr></thead>
      <tbody>${rows || `<tr><td colspan="${colspan || headers.length}" class="empty">${emptyText}</td></tr>`}</tbody>
    </table></div>`;
}

async function openCustomerDrawer(cid) {
  let p;
  try { p = await api('/api/customers/' + cid + '/profile'); } catch (e) { return; }
  const c = p.customer || {}, s = p.summary || {};
  if (!c.id) { toast('客户不存在', 'error'); return; }
  const isAdmin = isAdminRole();
  const orderRows = (p.recent_orders || []).map(o => `<tr>
      <td><button class="btn-link" data-p360-so="${o.id}">${escapeHtml(o.order_no)}</button></td>
      <td>${escapeHtml(o.order_date || '-')}</td>
      <td class="num">${fmtMoney(o.final_amount)}</td>
      <td>${escapeHtml(o.status || '-')}</td>
    </tr>`).join('');
  const receiptRows = (p.recent_receipts || []).map(r => `<tr>
      <td><button class="btn-link" data-p360-receipt="${r.id}">${escapeHtml(r.receipt_no)}</button></td>
      <td>${escapeHtml(r.receipt_date || '-')}</td>
      <td class="num">${fmtMoney(r.amount)}</td>
      <td>${escapeHtml(r.method || '-')}</td>
    </tr>`).join('');
  const followRows = (p.recent_follows || []).map(f => `<tr>
      <td>${escapeHtml(f.follow_date || '-')}</td>
      <td>${escapeHtml(f.content || '')}</td>
      <td>${escapeHtml(f.follower || '-')}</td>
      <td>${escapeHtml(f.next_date || '-')}</td>
      ${isAdmin ? `<td><button class="btn-link danger" data-del-follow="${f.id}">删除</button></td>` : ''}
    </tr>`).join('');
  const body = `
    <div class="p360-head">
      <div class="p360-title"><strong>${escapeHtml(c.name || '')}</strong>
        <span class="badge">${escapeHtml(c.level || '普通')}</span></div>
      <div class="p360-sub">${escapeHtml(c.code || '')} · ${escapeHtml(c.contact === null ? '—' : (c.contact || '无联系人'))} · ${escapeHtml(c.phone === null ? '—' : (c.phone || '无电话'))}${c.address ? ' · ' + escapeHtml(c.address) : ''}</div>
    </div>
    <div class="p360-metrics">
      ${p360Metric('应收余额', fmtMoney(s.ar_outstanding || 0), '信用额度 ' + fmtMoney(c.credit_limit), (s.overdue_amount || 0) > 0 ? 'warn' : '')}
      ${p360Metric('逾期应收', fmtMoney(s.overdue_amount || 0), (s.overdue_count || 0) + ' 笔逾期', (s.overdue_amount || 0) > 0 ? 'danger' : '')}
      ${p360Metric('累计销售', fmtMoney(s.sales_total || 0), (s.order_count || 0) + ' 张出库单')}
      ${p360Metric('应收笔数', (s.unpaid_count || 0) + ' / ' + (s.partial_count || 0) + ' / ' + (s.paid_count || 0), '未收 / 部分 / 已收完')}
    </div>
    <div class="section-title">近 6 月销售趋势</div>
    ${p360TrendHtml(p.trend)}
    <div class="p360-cols">
      <div>
        <div class="section-title">最近订单 Top5</div>
        ${p360ListTable(['单号', '日期', '金额', '状态'], orderRows, '暂无订单', 4)}
      </div>
      <div>
        <div class="section-title">最近回款 Top5</div>
        ${p360ListTable(['单号', '日期', '金额', '方式'], receiptRows, '暂无回款', 4)}
      </div>
    </div>
    <div class="section-title">最近跟进 Top5</div>
    ${p360ListTable(['跟进日期', '内容', '跟进人', '下次跟进'].concat(isAdmin ? ['操作'] : []), followRows, '暂无跟进记录', isAdmin ? 5 : 4)}
    ${roleCan('follows.create') ? `<div class="section-title">新增跟进</div>
    <div class="form-group"><label>跟进内容 *</label>
      <textarea class="input" id="cfContent" rows="2" placeholder="记录沟通内容..."></textarea></div>
    <div class="form-row">
      <div class="form-group"><label>跟进日期</label>
        <input type="date" class="input" id="cfDate" value="${_localToday()}"></div>
      <div class="form-group"><label>下次跟进</label>
        <input type="date" class="input" id="cfNext" value=""></div>
    </div>
    <div class="form-group"><label>跟进人</label>
      <input class="input" id="cfFollower" value="${escapeHtml((currentUser && (currentUser.real_name || currentUser.username)) || '')}"></div>
    <div style="margin-top:8px;text-align:right">
      <button type="button" class="btn btn-primary" id="cfSave">保存跟进</button></div>`
      : '<div class="p360-readonly-tip">当前角色为只读查看，不能新增跟进记录。</div>'}`;
  openDrawer({
    title: '客户 360 · ' + (c.name || ''),
    body,
    foot: '<button type="button" class="btn" id="drClose">关闭</button>',
    onMount(panel) {
      const footClose = panel.querySelector('#drClose');
      if (footClose) footClose.addEventListener('click', closeDrawer);
      panel.querySelectorAll('[data-p360-so]').forEach(btn => btn.addEventListener('click', () => {
        const oid = Number(btn.dataset.p360So);
        closeDrawer();
        Promise.resolve(navigate('sales')).then(() => openSODrawer(oid)).catch(() => {});
      }));
      panel.querySelectorAll('[data-p360-receipt]').forEach(btn => btn.addEventListener('click', () => {
        closeDrawer();
        navigate('receipts');
      }));
      const saveBtn = panel.querySelector('#cfSave');
      if (saveBtn) saveBtn.addEventListener('click', async () => {
        const content = panel.querySelector('#cfContent').value.trim();
        if (!content) { toast('跟进内容不能为空', 'error'); return; }
        const payload = {
          content,
          follow_date: panel.querySelector('#cfDate').value,
          next_date: panel.querySelector('#cfNext').value,
          follower: panel.querySelector('#cfFollower').value.trim()
        };
        try {
          await api('/api/customers/' + cid + '/follows', 'POST', payload);
          toast('跟进已保存');
          if (typeof _listRefreshers.customers === 'function') _listRefreshers.customers();
          openCustomerDrawer(cid);
        } catch (e) {}
      });
      panel.querySelectorAll('[data-del-follow]').forEach(btn => btn.addEventListener('click', () => {
        const fid = Number(btn.dataset.delFollow);
        confirmDialog('确定删除这条跟进记录？', async () => {
          try {
            await api('/api/customers/' + cid + '/follows/' + fid, 'DELETE');
            toast('已删除');
            if (typeof _listRefreshers.customers === 'function') _listRefreshers.customers();
            openCustomerDrawer(cid);
          } catch (e) {}
        });
      }));
    }
  });
}

async function openSupplierDrawer(sid) {
  let p;
  try { p = await api('/api/suppliers/' + sid + '/profile'); } catch (e) { return; }
  const s0 = p.supplier || {}, s = p.summary || {};
  if (!s0.id) { toast('供应商不存在', 'error'); return; }
  const orderRows = (p.recent_orders || []).map(o => `<tr>
      <td><button class="btn-link" data-p360-po="${o.id}">${escapeHtml(o.order_no)}</button></td>
      <td>${escapeHtml(o.order_date || '-')}</td>
      <td class="num">${fmtMoney(o.final_amount)}</td>
      <td>${escapeHtml(o.status || '-')}</td>
    </tr>`).join('');
  const payRows = (p.recent_payments || []).map(x => `<tr>
      <td><button class="btn-link" data-p360-payment="${x.id}">${escapeHtml(x.payment_no)}</button></td>
      <td>${escapeHtml(x.payment_date || '-')}</td>
      <td class="num">${fmtMoney(x.amount)}</td>
      <td>${escapeHtml(x.method || '-')}</td>
    </tr>`).join('');
  const body = `
    <div class="p360-head">
      <div class="p360-title"><strong>${escapeHtml(s0.name || '')}</strong></div>
      <div class="p360-sub">${escapeHtml(s0.code || '')} · ${escapeHtml(s0.contact === null ? '—' : (s0.contact || '无联系人'))} · ${escapeHtml(s0.phone === null ? '—' : (s0.phone || '无电话'))}${s0.address ? ' · ' + escapeHtml(s0.address) : ''}</div>
    </div>
    <div class="p360-metrics">
      ${p360Metric('应付余额', fmtMoney(s.ap_outstanding || 0), '累计采购 ' + fmtMoney(s.purchase_total), '')}
      ${p360Metric('逾期应付', fmtMoney(s.overdue_amount || 0), (s.overdue_count || 0) + ' 笔逾期', (s.overdue_amount || 0) > 0 ? 'danger' : '')}
      ${p360Metric('采购单数', (s.order_count || 0) + ' 张', '已入库单')}
      ${p360Metric('应付笔数', (s.unpaid_count || 0) + ' / ' + (s.partial_count || 0) + ' / ' + (s.paid_count || 0), '未付 / 部分 / 已付完')}
    </div>
    <div class="section-title">近 6 月采购趋势</div>
    ${p360TrendHtml(p.trend, 'buy')}
    <div class="p360-cols">
      <div>
        <div class="section-title">最近采购 Top5</div>
        ${p360ListTable(['单号', '日期', '金额', '状态'], orderRows, '暂无采购单', 4)}
      </div>
      <div>
        <div class="section-title">最近付款 Top5</div>
        ${p360ListTable(['单号', '日期', '金额', '方式'], payRows, '暂无付款', 4)}
      </div>
    </div>`;
  openDrawer({
    title: '供应商 360 · ' + (s0.name || ''),
    body,
    foot: '<button type="button" class="btn" id="drClose">关闭</button>',
    onMount(panel) {
      const footClose = panel.querySelector('#drClose');
      if (footClose) footClose.addEventListener('click', closeDrawer);
      panel.querySelectorAll('[data-p360-po]').forEach(btn => btn.addEventListener('click', () => {
        const oid = Number(btn.dataset.p360Po);
        closeDrawer();
        Promise.resolve(navigate('purchase')).then(() => openPODrawer(oid)).catch(() => {});
      }));
      panel.querySelectorAll('[data-p360-payment]').forEach(btn => btn.addEventListener('click', () => {
        closeDrawer();
        navigate('payments');
      }));
    }
  });
}
