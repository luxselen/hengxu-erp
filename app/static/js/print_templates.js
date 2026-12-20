/* ==================== 打印模板管理（P14-A：可视化编辑 + 实时预览） ==================== */
const TPL_TYPE_NAMES = { delivery: '送货单', sales: '销售单', purchase: '采购入库单', statement: '对账单' };
const TPL_FIELDS = ['单号', '客户', '供应商', '往来单位', '日期', '合计', '数量', '公司', '单据类型'];

function tplFillText(text, values) {
  let out = String(text == null ? '' : text);
  Object.keys(values || {}).forEach(k => { out = out.split('{' + k + '}').join(String(values[k])); });
  return out;
}

function tplPreviewHtml(vals, items, ttype) {
  const label = { delivery: '送货单', sales: '销售单', purchase: '采购入库单', statement: '对账单' }[ttype] || ttype || '单据';
  const partyLabel = ttype === 'purchase' ? '供应商' : '客户';
  const rows = (items || []).map((it, i) => `<tr>
      <td style="text-align:center">${i + 1}</td>
      <td>${escapeHtml(it.product_name || '')}</td>
      <td>${escapeHtml(it.spec || '-')}</td>
      <td class="num" style="text-align:right">${it.qty || 0}</td>
      <td class="num" style="text-align:right">${fmtMoney(it.price || 0)}</td>
      <td class="num" style="text-align:right">${fmtMoney(it.amount || 0)}</td>
    </tr>`).join('') || '<tr><td colspan="6" style="text-align:center" class="text-muted">（无明细）</td></tr>';
  return `<div class="tpl-pv">
      <div class="tpl-pv-head">
        <div class="tpl-pv-company">${escapeHtml(vals['公司'] || '')}</div>
        <div class="tpl-pv-title">${escapeHtml(vals['单据类型'] || label)}</div>
      </div>
      <div class="tpl-pv-info">
        <span>单号：${escapeHtml(vals['单号'] || '')}</span>
        <span>${partyLabel}：${escapeHtml(vals['往来单位'] || '')}</span>
        <span>日期：${escapeHtml(vals['日期'] || '')}</span>
      </div>
      <table class="tpl-pv-table">
        <thead><tr><th style="width:40px">序号</th><th>商品名称</th><th>规格</th>
          <th style="width:56px">数量</th><th style="width:84px">单价</th><th style="width:92px">金额</th></tr></thead>
        <tbody>${rows}</tbody>
        <tfoot><tr><td colspan="5" style="text-align:right">合计</td>
          <td style="text-align:right"><strong>${escapeHtml(vals['合计'] || '¥0.00')}</strong></td></tr></tfoot>
      </table>
      <div class="tpl-pv-foot">${escapeHtml(vals['页脚'] || '')}</div>
    </div>`;
}

function _tplInsertAtCursor(el, text) {
  if (!el) return;
  const s = (el.selectionStart == null ? el.value.length : el.selectionStart);
  const e = (el.selectionEnd == null ? el.value.length : el.selectionEnd);
  el.value = el.value.slice(0, s) + text + el.value.slice(e);
  el.selectionStart = el.selectionEnd = s + text.length;
  el.focus();
  el.dispatchEvent(new Event('input'));
}

async function renderPrintTemplates() {
  if (!currentUser || currentUser.role !== 'admin') {
    $('#content').innerHTML = '<div class="empty">仅管理员可操作</div>'; return;
  }
  const list = await api('/api/print_templates');
  if (!list.length) { $('#content').innerHTML = '<div class="empty">暂无打印模板</div>'; return; }
  let curId = list[0].id;
  let pvItems = [], pvTag = '示例数据', lastField = null;

  const typeOptions = (cur) => Object.keys(TPL_TYPE_NAMES)
    .map(k => `<option value="${k}" ${k === cur ? 'selected' : ''}>${TPL_TYPE_NAMES[k]}</option>`).join('');

  $('#content').innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-left"><div class="section-title" style="margin:0">打印模板</div></div>
        <div class="toolbar-right">
          <span class="text-muted" style="font-size:12px">修改后点「保存」，打印时自动套用默认模板</span>
        </div>
      </div>
      <div class="tpl-layout">
        <div class="tpl-list">
          <div class="table-wrap"><table class="table">
            <thead><tr><th>模板名</th><th style="width:88px">类型</th><th style="width:64px">默认</th></tr></thead>
            <tbody id="tplTbody">${list.map(t => `<tr data-tpl-id="${t.id}" tabindex="0" style="cursor:pointer">
              <td>${escapeHtml(t.name)}</td>
              <td>${TPL_TYPE_NAMES[t.ttype] || escapeHtml(t.ttype)}</td>
              <td>${t.is_default ? '<span class="badge badge-success">默认</span>' : '<span class="text-muted">—</span>'}</td>
            </tr>`).join('')}</tbody></table></div>
        </div>
        <div class="tpl-main">
          <div class="tpl-editor">
            <div class="form-row">
              <div class="form-group"><label>模板名称 *</label><input class="input" id="tplName"></div>
              <div class="form-group"><label>类型 *</label><select class="input" id="tplType"></select></div>
            </div>
            <div class="form-group"><label>公司抬头</label><input class="input" id="tplCompany"></div>
            <div class="form-group"><label>单据标题 / 页眉</label><input class="input" id="tplHeader"></div>
            <div class="form-group"><label>页脚（签名、账号、说明）</label><input class="input" id="tplFooter"></div>
            <div class="form-group">
              <label>插入字段（光标处）</label>
              <div class="tpl-fields">${TPL_FIELDS.map(f => `<button type="button" class="btn btn-sm" data-tpl-field="${f}">{${f}}</button>`).join('')}</div>
            </div>
            <div class="tpl-editor-foot">
              <label class="tpl-default"><input type="checkbox" id="tplDefault"> 设为该类型默认模板</label>
              <div class="tpl-actions">
                <input class="input tpl-order-id" id="tplOrderId" placeholder="单据ID（可选，用于真实数据预览）">
                <button class="btn" id="tplPvBtn">用该单据预览</button>
                <button class="btn btn-primary" id="tplSave">保存</button>
              </div>
            </div>
          </div>
          <div class="tpl-preview-wrap">
            <div class="tpl-preview-head"><span>实时预览</span>
              <span class="badge badge-info" id="tplPvTag">示例数据</span></div>
            <div class="tpl-preview" id="tplPreview"></div>
          </div>
        </div>
      </div>
    </div>`;

  const collect = () => ({
    name: $('#tplName').value.trim(),
    ttype: $('#tplType').value,
    company_name: $('#tplCompany').value,
    header_text: $('#tplHeader').value,
    footer_text: $('#tplFooter').value
  });
  const localVals = (v) => ({
    '公司': tplFillText(v.company_name, { '单据类型': TPL_TYPE_NAMES[v.ttype] || '' }),
    '单据类型': tplFillText(v.header_text, { '日期': pvDate, '单号': pvNo }) || (TPL_TYPE_NAMES[v.ttype] || ''),
    '单号': pvNo, '往来单位': pvParty, '客户': pvParty, '供应商': pvParty,
    '日期': pvDate, '合计': pvAmount, '数量': pvQty, '页脚': tplFillText(v.footer_text, {})
  });
  let pvNo = '示例单号', pvParty = '示例往来单位', pvDate = todayStr(), pvAmount = '¥586.00', pvQty = '120';
  const draw = () => {
    const v = collect();
    $('#tplPreview').innerHTML = tplPreviewHtml(localVals(v), pvItems, v.ttype);
    $('#tplPvTag').textContent = pvTag;
  };
  let timer = null;
  const scheduleDraw = () => { clearTimeout(timer); timer = setTimeout(draw, 120); };

  const loadPreview = async (orderId) => {
    const q = orderId ? ('?order_id=' + encodeURIComponent(orderId)) : '';
    const pv = await api('/api/print_templates/' + curId + '/preview' + q);
    pvItems = pv.items || [];
    pvTag = pv.sample ? '示例数据' : ('单据 ' + ((pv.order && pv.order.order_no) || ''));
    pvNo = (pv.fields && pv.fields['单号']) || '示例单号';
    pvParty = (pv.fields && pv.fields['往来单位']) || '示例往来单位';
    pvDate = (pv.fields && pv.fields['日期']) || todayStr();
    pvAmount = (pv.fields && pv.fields['合计']) || '¥0.00';
    pvQty = (pv.fields && pv.fields['数量']) || '0';
    draw();
  };

  const selectTpl = async (tid, keepOrder) => {
    curId = tid;
    const t = list.find(x => x.id === tid) || {};
    $('#tplName').value = t.name || '';
    $('#tplType').innerHTML = typeOptions(t.ttype);
    $('#tplCompany').value = t.company_name || '';
    $('#tplHeader').value = t.header_text || '';
    $('#tplFooter').value = t.footer_text || '';
    $('#tplDefault').checked = !!t.is_default;
    if (!keepOrder) $('#tplOrderId').value = '';
    $$('#tplTbody tr').forEach(tr => tr.classList.toggle('row-active', Number(tr.dataset.tplId) === tid));
    try { await loadPreview(keepOrder ? $('#tplOrderId').value.trim() : ''); }
    catch (e) { $('#tplPreview').innerHTML = `<div class="empty">${escapeHtml(e.message || '预览失败')}</div>`; }
  };

  $$('#tplTbody tr').forEach(tr => {
    tr.addEventListener('click', () => selectTpl(Number(tr.dataset.tplId)));
    tr.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') { ev.preventDefault(); selectTpl(Number(tr.dataset.tplId)); }
    });
  });
  ['#tplName', '#tplCompany', '#tplHeader', '#tplFooter'].forEach(sel => {
    const el = $(sel);
    el.addEventListener('focus', () => { lastField = el; });
    el.addEventListener('input', scheduleDraw);
  });
  $('#tplType').addEventListener('change', () => {
    const t = TPL_TYPE_NAMES[$('#tplType').value] || '';
    if (!$('#tplHeader').value.trim()) { $('#tplHeader').value = t; }
    scheduleDraw();
  });
  $$('#content [data-tpl-field]').forEach(btn => btn.addEventListener('click', () => {
    const target = lastField || $('#tplHeader');
    _tplInsertAtCursor(target, '{' + btn.dataset.tplField + '}');
  }));
  $('#tplPvBtn').addEventListener('click', async () => {
    const oid = $('#tplOrderId').value.trim();
    if (!oid) { toast('请输入单据ID（销售/采购单据）', 'error'); return; }
    try { await loadPreview(oid); toast('已按单据预览', 'success'); }
    catch (e) { toast(e.message || '预览失败', 'error'); }
  });
  $('#tplSave').addEventListener('click', async () => {
    const v = collect();
    if (!v.name) { toast('模板名称不能为空', 'error'); return; }
    try {
      await api('/api/print_templates/' + curId, 'PUT', Object.assign({}, v, {
        is_default: $('#tplDefault').checked ? 1 : 0
      }));
      toast('已保存');
      const fresh = await api('/api/print_templates');
      list.length = 0; fresh.forEach(x => list.push(x));
      $('#tplTbody').innerHTML = list.map(t => `<tr data-tpl-id="${t.id}" tabindex="0" style="cursor:pointer">
          <td>${escapeHtml(t.name)}</td>
          <td>${TPL_TYPE_NAMES[t.ttype] || escapeHtml(t.ttype)}</td>
          <td>${t.is_default ? '<span class="badge badge-success">默认</span>' : '<span class="text-muted">—</span>'}</td>
        </tr>`).join('');
      $$('#tplTbody tr').forEach(tr => {
        tr.addEventListener('click', () => selectTpl(Number(tr.dataset.tplId)));
        tr.addEventListener('keydown', (ev) => {
          if (ev.key === 'Enter') { ev.preventDefault(); selectTpl(Number(tr.dataset.tplId)); }
        });
      });
      await selectTpl(curId, true);
    } catch (e) {}
  });

  await selectTpl(curId);
}
