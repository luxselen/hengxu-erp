/* ============================================================
   ERP 系统 - 系统工具页模块（P17-D 低风险迁出自 app.js）
   包含：备份恢复、演示数据、开放接口文档（纯渲染/接口调用，无跨域业务依赖）
   依赖：core.js（api/toast/openModal/confirmDialog/downloadWithDialog/escapeHtml/revealText/csrfToken 等，运行时全局）
   加载顺序：必须在 app.js 之前（index.html 已按序引入），供 PAGES 路由表引用
   ============================================================ */

/* ==================== 备份恢复 ==================== */
async function renderBackup() {
  if (!currentUser || currentUser.role !== 'admin') {
    $('#content').innerHTML = '<div class="empty">仅管理员可操作</div>';
    return;
  }
  $('#content').innerHTML = `
    <div class="card">
      <div class="card-title">数据备份</div>
      <p class="text-muted" style="margin-bottom:16px;font-size:13px">
        下载当前数据库文件（.db）。建议每周备份一次，保存到移动硬盘或云盘。
      </p>
      <p class="text-muted" style="margin-bottom:16px;font-size:13px">
        <strong>注意：</strong>“导出数据库”只包含数据库，<strong>不含商品图片</strong>（图片目录 uploads/products 与 erp.db 同级，需随库一起手工备份）。
        需要一次带走数据库 + 商品图片时，请用下方“导出完整备份（数据库+商品图片）”；完整备份中的 AI Key 同样会置空，不含密钥/日志文件。
      </p>
      <button class="btn btn-primary" id="btnExport">导出数据库</button>
      <button class="btn" id="btnExportFull" style="margin-left:8px">导出完整备份（数据库+商品图片）</button>
      <p class="text-muted" style="margin-top:12px;font-size:12px">
        完整包含 erp.db、uploads/products/ 与 manifest.txt；不含 .erp_secret.key、apikey.txt、logs 等敏感文件。
        手工恢复：停服务 → 解压 → 覆盖 erp.db 与 uploads/products → 重启 → 重新填 AI key（如需要）。
      </p>
    </div>
    <div class="card">
      <div class="card-title">数据恢复</div>
      <p class="text-muted" style="margin-bottom:16px;font-size:13px">
        <strong class="text-danger">警告：</strong>恢复会覆盖当前所有数据！
        操作前系统会自动备份一份原库。恢复后需要<strong>重启程序</strong>才能生效。
      </p>
      <input type="file" id="restoreFile" accept=".db" style="margin-bottom:12px">
      <button class="btn btn-danger" id="btnImport">上传并恢复</button>
    </div>`;

  $('#btnExport').addEventListener('click', () => {
    const ts = new Date().toISOString().slice(0, 19).replace(/[-:T]/g, '');
    downloadWithDialog('/api/backup/export', 'erp_backup_' + ts + '.db');
  });
  $('#btnExportFull').addEventListener('click', () => {
    const ts = new Date().toISOString().slice(0, 19).replace(/[-:T]/g, '');
    downloadWithDialog('/api/backup/export-full', 'erp_full_backup_' + ts + '.zip');
  });

  $('#btnImport').addEventListener('click', () => {
    const f = $('#restoreFile').files[0];
    if (!f) { toast('请先选择 .db 文件', 'error'); return; }
    confirmDialog('确定要用该文件覆盖当前数据库吗？此操作不可撤销！', async () => {
      const fd = new FormData();
      fd.append('file', f);
      try {
        const res = await fetch('/api/backup/import', {
          method: 'POST',
          body: fd,
          credentials: 'same-origin',
          headers: csrfToken ? { 'X-CSRF-Token': csrfToken } : {}
        });
        const json = await res.json();
        if (json.code !== 0) { toast(json.msg, 'error'); return; }
        toast('恢复成功，请关闭程序后重新打开');
        setTimeout(() => location.reload(), 2000);
      } catch (e) {
        toast('恢复失败：' + e.message, 'error');
      }
    });
  });
}


/* ==================== 演示数据（P0：一键让系统“活”起来） ==================== */
async function renderDemo() {
  let st = { has_demo: false, backup_exists: false };
  try { st = await api('/api/demo/status'); } catch (e) {}

  $('#content').innerHTML = `
  <div class="card">
    <div class="section-title">一键演示数据</div>
    <p class="text-muted" style="margin-bottom:16px;font-size:13px">
      生成一套逼真的仿真业务数据，让工作台立刻「活」起来：6 个月销售趋势起伏、逾期应收、
      低库存预警、客户跟进提醒、资金流水。适合演示与测试。
    </p>
    <div class="switch-row">
      <div>
        <div class="switch-label">当前状态</div>
        <div class="switch-desc" id="demoStateDesc">${st.has_demo ? '已生成演示数据' : '尚未生成（可一键生成）'}</div>
      </div>
      <span class="badge ${st.has_demo ? 'badge-success' : 'badge-muted'}" id="demoStateBadge">
        ${st.has_demo ? '已有演示数据' : '未生成'}</span>
    </div>
    <div class="toolbar" style="margin-bottom:0">
      <div class="toolbar-left">
        <button class="btn btn-primary" id="demoSeed" ${st.has_demo ? 'disabled' : ''}>一键生成演示数据</button>
        <button class="btn btn-danger" id="demoClear" ${st.has_demo ? '' : 'disabled'}>清理演示数据</button>
      </div>
    </div>
  </div>
  <div class="card">
    <div class="section-title">生成内容</div>
    <div class="ai-text" id="demoGuide" style="min-height:0"></div>
  </div>`;

  const guide = [
    '1. 过去 6 个月销售订单（含本月），趋势图有起伏；对应采购入库与加权成本联动。',
    '2. 多笔逾期应收（未收 / 部分收款），工作台右侧出现红色紧急提醒。',
    '3. 中性笔、无线鼠标、冷轧钢板库存压到安全线以下，触发补货预警。',
    '4. 客户写入「最近跟进」备注，工作台出现客户跟进待办。',
    '5. 历史回款 / 付款与资金日记账，资金账户有真实动静。',
    '6. 安全机制：首次生成自动备份 erp.db → erp.db.demo_backup，「清理」一键还原现场，绝不残留。'
  ].join('\n');
  revealText($('#demoGuide'), guide);

  $('#demoSeed').addEventListener('click', async () => {
    const btn = $('#demoSeed');
    btn.disabled = true; btn.textContent = '生成中...';
    try {
      const r = await api('/api/demo/seed', 'POST', {});
      toast('生成完成，回到工作台查看效果', 'success');
      renderDemo();
    } catch (e) {} finally {
      btn.disabled = false; btn.textContent = '一键生成演示数据';
    }
  });

  $('#demoClear').addEventListener('click', () => {
    confirmDialog('清理演示数据将把数据库还原到生成前的状态（真实数据不受影响）。确定清理？', async () => {
      const msg = await api('/api/demo/clear', 'POST', {});
      toast(msg, 'success');
      renderDemo();
    });
  });
}

/* ==================== 开放接口文档（P2：RPA / 二次开发接入） ==================== */
async function renderOpenAPI() {
  const spec = await api('/api/openapi');
  const methodCls = { GET: 'badge-success', POST: 'badge-info', PUT: 'badge-warn', DELETE: 'badge-danger' };

  $('#content').innerHTML = `
  <div class="card">
    <div class="toolbar">
      <div class="toolbar-left">
        <div class="section-title" style="margin:0">开放接口文档</div>
      </div>
      <div class="toolbar-right">
        <span class="badge badge-info">共 ${spec.count} 个接口</span>
        <button class="btn" id="apiExport">导出 JSON</button>
      </div>
    </div>
    <p class="text-muted" style="font-size:13px;margin-bottom:14px">
      全部接口前缀 /api，需携带 Cookie 会话；写操作需附加请求头
      <code style="background:var(--table-head);padding:1px 6px;border-radius:4px">X-CSRF-Token</code>。
      可被影刀 / 按键精灵等 RPA 工具直接调用，实现机器人自动开单、抓取库存、批量对账。
    </p>
    ${Object.keys(spec.groups).map(g => `
      <div class="section-title">${escapeHtml(g)}</div>
      <div class="table-wrap" style="margin-bottom:14px"><table class="table">
        <thead><tr><th style="width:80px">方法</th><th style="width:42%">接口</th><th>说明 / 示例参数</th></tr></thead>
        <tbody>
          ${spec.groups[g].map(r => `<tr>
            <td>${r.methods.map(m => `<span class="badge ${methodCls[m] || 'badge-muted'}">${m}</span>`).join(' ')}</td>
            <td><code style="font-size:12px;color:var(--primary)">${escapeHtml(r.path)}</code></td>
            <td>
              <div>${escapeHtml(r.desc)}</div>
              ${r.params && r.params !== '-' ? `<div class="text-muted" style="font-size:12px;margin-top:2px">${escapeHtml(r.params)}</div>` : ''}
            </td>
          </tr>`).join('')}
        </tbody></table></div>
    `).join('')}
  </div>`;

  $('#apiExport').addEventListener('click', () => {
    const blob = new Blob([JSON.stringify(spec, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'erp_openapi.json';
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { document.body.removeChild(a); URL.revokeObjectURL(a.href); }, 100);
  });
}
