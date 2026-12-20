/* ============================================================
   ERP 系统 - 帮助中心（P15-D）
   顶栏「帮助」按钮 → 右侧抽屉：按当前角色显示 5 个高频动作 + 常见错误 + 数据口径提示；
   admin 追加「部署安全提示」；内容为内置只读常量（摘要自《09 用户手册》），不引外部文件/接口；
   不包含任何口令、API Key、密钥值。快捷动作按钮仅在当前角色可访问该页面时渲染。
   ============================================================ */

const HELP_COMMON_ERRORS = [
  '提示「库存不足」：先核对商品当前库存与安全库存；可先保存为待确认单，待采购入库后再确认；确需负库存请让管理员按流程处理。',
  '提示「超出信用额度」：客户未收金额已超过信用额度，可先登记回款，或由管理员在客户资料中调整信用额度。',
  '提示「无权限」或「无权限访问该页面」：该功能不在当前角色范围（细分角色按方法 + 路由白名单放行，宁严勿宽），属预期行为，请联系管理员调整角色。',
  '页面提示加载失败 / 网络错误：确认主机上后端服务仍在运行（启动窗口未关闭），刷新页面重试；仍失败请把提示文案截图发给管理员。',
  '删除 / 红冲被拒：已有回款、付款或关联单据时禁止删除与红冲；历史回款/付款单核销明细（items）为空时系统同样拒绝自动红冲，这是数据保护，不要手工补造或直接改库。'
];

const HELP_COMMON_BASIS = [
  '金额：数据库以「分」存整数，页面与 CSV 以「元」两位小数展示，不要手工改库里的分单位数值。',
  '销售实收/应收按优惠后的 final_amount；毛利按确认出库时的成本快照结转；取消已出库单会回滚库存与应收（已有回款时禁止取消）。',
  '采购入库按移动加权更新成本价并写成本快照；应付按入库金额生成；取消已入库单会回滚库存与成本快照。',
  '经营分析：销售/毛利/回款趋势取 status!=\'已取消\'（含待确认单，与工作台趋势同口径）；利润摘要与利润分析仅统计「已出库」明细；账龄为当前时点快照，不随统计区间变化。',
  '通知中心 / 我的待办 / 经营分析均为实时只读聚合，不落库，不返回客户电话、员工薪资与任何密钥。'
];

const HELP_ROLES = {
  admin: {
    freq: [
      { t: '建用户 / 重置密码 / 停用账号', d: '系统 → 用户管理：新增用户默认角色为「普通员工」，按岗位可选销售 / 采购 / 仓管 / 财务 / 只读。', nav: 'users' },
      { t: '基础资料维护', d: '商品 / 仓库 / 分类 / 客户 / 供应商 / 员工：新增与编辑所有角色可用，删除仅管理员。', nav: 'products' },
      { t: '备份、恢复与风险兜底', d: '系统 → 备份恢复：导出备份（AI Key 自动清空）与导入恢复；恢复前请先导出当前库，演示数据清理可还原。', nav: 'backup' },
      { t: '看工作台、只读审计与操作日志', d: '工作台看全局待办与趋势；系统 → 操作日志 / 系统 → 开放接口可查操作记录与审计提示（fund_opening_diff 为期初记法提示）。', nav: 'op_logs' },
      { t: 'AI 开关、测试与统计', d: '系统 → AI 设置：启用 / 测试连通性 / 查看调用统计；未接入时自动回退规则摘要，Key 不会回显。', nav: 'ai_settings' }
    ],
    errors: [
      '看不到「用户管理 / 备份恢复 / AI 设置 / 操作日志 / 打印模板」等菜单 → 请确认当前登录的是 admin 账号（细分角色与 staff 均不显示）。',
      '恢复备份或导入 Excel 提示拒绝 → 只接受本系统导出的合法 .db 备份与模板格式，坏库 / 缺表 / 无管理员账号会被拒绝，先看提示文案。',
      'AI 测试失败 → 检查 api_base、模型名与网络；api_key 留空表示不修改已保存的 Key，无需重复填写。'
    ],
    basis: [
      'admin 的待办与通知为全局视角；staff 与细分角色只看到自己相关或岗位相关的待办/通知。',
      'staff 与细分角色调用管理员专属接口（备份、用户、AI 设置、操作日志、审计、库存调整、Excel 导入、打印模板修改等）后端一律返回 403 无权限。'
    ]
  },
  staff: {
    freq: [
      { t: '客户建档与跟进', d: '客户管理 → 新增/编辑客户，点击详情打开 360 画像并登记跟进（可填下次跟进日期，到期进入待跟进）。', nav: 'customers' },
      { t: '开销售单（保存 / 保存并确认）', d: '销售管理 → 新建：顶部可扫码/输入编码快速选品，选商品自动带价、库存与历史价；「保存并确认」直接出库并生成应收。', nav: 'sales' },
      { t: '订单查看、详情时间线与打印', d: '点击单号打开全链路详情（时间线、关联应收/回款/流水/发票）；打印使用默认打印模板。', nav: 'sales' },
      { t: '登记回款（核销应收）', d: '回款单 → 新建：选择客户与资金账户，勾选应收明细并填写本次核销金额。', nav: 'receipts' },
      { t: '看逾期应收与客户待跟进', d: '应收管理勾选「仅看逾期」；工作台「我的待办」与顶栏铃铛可直接下钻到对应筛选。', nav: 'receivables' }
    ],
    errors: [
      '「用户管理 / 备份恢复 / AI 设置 / 操作日志 / 打印模板 / 数据导入」不可见 → 属管理员专属，接口同样返回 403。',
      '删除基础资料、红冲回款/付款、库存手工调整按钮不可见 → 仅管理员可操作，请联系管理员。',
      '开单时提示库存不足 → 可先「保存」为待确认单，待采购入库后再确认出库。'
    ],
    basis: [
      '「我的待办」按现有可归属字段统计：销售/采购单 created_by 为本人、应收关联订单的创建人、客户跟进 follower 为本人；无法归属的历史数据不会算作本人待办。'
    ]
  },
  sales: {
    freq: [
      { t: '扫码开销售单（条码/编码快速选品）', d: '销售管理 → 新建：顶部输入条码或商品编码回车即可加入明细，选中后自动带价 / 库存 / 安全库存条 / 历史价。', nav: 'sales' },
      { t: '客户建档与跟进', d: '客户管理 → 新增/编辑客户，详情打开 360 画像查看更多应收与最近跟进。', nav: 'customers' },
      { t: '登记回款（核销应收）', d: '回款单 → 新建：选择本人负责的客户与收款账户，核销对应应收明细。', nav: 'receipts' },
      { t: '看逾期应收与通知', d: '应收管理勾选「仅看逾期」；顶栏铃铛中的待确认销售 / 逾期应收 / 客户待跟进只统计本人相关单据。', nav: 'receivables' },
      { t: '看经营分析', d: '经营分析：本月 / 近3月 / 近6月 / 自定义区间查看销售·毛利·回款趋势、账龄、库存与利润摘要，可导出 CSV。', nav: 'analytics' }
    ],
    errors: [
      '看不到「采购管理 / 应付管理 / 付款单 / 库存调拨 / 库存盘点 / 发票 / 凭证」→ 销售角色只开放销售主线，属预期。',
      '「库存调整 / 用户管理 / 备份 / AI 设置 / 导入」被拒绝 → 属管理员专属，细分角色一律 403。',
      '客户详情里无法删除跟进或客户 → 删除仅管理员；可继续新增跟进说明情况。'
    ],
    basis: [
      '销售角色通知中心：待确认销售、逾期应收按本人 created_by 的销售单统计，客户待跟进按 follower 为本人统计；低库存为只读提示。'
    ]
  },
  purchase: {
    freq: [
      { t: '维护供应商', d: '供应商管理 → 新增/编辑供应商，点击行查看 360 画像（应付汇总、最近采购/付款、近 6 月采购趋势）。', nav: 'suppliers' },
      { t: '开采购单并确认入库', d: '采购管理 → 新建：扫码/输入编码快速选品；「保存并确认」入库后按移动加权更新成本并生成应付。', nav: 'purchase' },
      { t: '登记付款（核销应付）', d: '付款单 → 新建：选择供应商与付款账户，勾选应付明细并填写本次付款金额。', nav: 'payments' },
      { t: '看应付逾期与到期安排', d: '应付管理勾选「仅看逾期」，按到期日安排付款；顶栏铃铛的待确认采购 / 应付逾期只统计本人相关。', nav: 'payables' },
      { t: '低库存与补货提示', d: '商品管理筛选「仅看低库存」结合安全库存安排补货；采购角色不显示经营分析菜单（只读接口仍放行）。', nav: 'products' }
    ],
    errors: [
      '看不到「销售管理 / 应收管理 / 回款单 / 客户管理 / 经营分析」→ 采购角色只开放采购主线，属预期。',
      '「库存调整 / 用户管理 / 备份 / AI 设置 / 导入」被拒绝 → 属管理员专属，细分角色一律 403。',
      '采购单无法取消（已入库且已有付款）→ 已有付款记录时禁止取消，请先联系管理员核对付款单。'
    ],
    basis: [
      '采购角色通知中心：待确认采购按本人 created_by 的采购单统计、应付逾期与低库存为岗位相关提示。'
    ]
  },
  warehouse: {
    freq: [
      { t: '查库存流水', d: '库存流水：按商品 / 类型 / 仓库 / 月份筛选，顶部可看库存健康度、库存分布与周转图表。', nav: 'stock' },
      { t: '库存调拨（仓间转移）', d: '库存调拨 → 新建：选择调出仓与调入仓，添加商品与数量，确认后源仓扣减、目标仓增加并各写一条流水。', nav: 'stock_transfers' },
      { t: '库存盘点（盘盈盘亏）', d: '库存盘点 → 新建：按仓库快照账面库存并填写实盘数量，确认后按差异写库存与流水（不改成本价）。', nav: 'stock_check' },
      { t: '处理低库存预警', d: '商品管理筛选「仅看低库存」，核对安全库存设置并按需补货。', nav: 'products' },
      { t: '看仓库与商品资料', d: '仓库管理 / 商品管理只读查看；库存手工调整与删除仅管理员可做。', nav: 'warehouses' }
    ],
    errors: [
      '「库存调整」按钮不可见 → 手工调整仅管理员可做，请联系管理员走审计后处理。',
      '调拨 / 盘点单无法取消或删除 → 仅待确认单可取消 / 删除（删除仅管理员）；已调拨或已确认盘点不可取消，调拨可做反向调拨。',
      '调拨提示库存不足 → 源仓库存不足，核对源仓当前库存与占用后再提交。'
    ],
    basis: [
      '仓管角色待办按本人 created_by 的调拨 / 盘点单统计；低库存为只读提示；库存金额估算 = SUM(库存 × 成本价)。'
    ]
  },
  finance: {
    freq: [
      { t: '应收应付核对', d: '应收管理 / 应付管理：按状态、逾期、账龄分段筛选，点击往来名称打开 360 画像查看汇总与最近单据。', nav: 'receivables' },
      { t: '回款 / 付款登记', d: '回款单 / 付款单 → 新建：选择往来单位与资金账户并核销明细；资金流水与资金账户只读查看。', nav: 'receipts' },
      { t: '客户对账单', d: '客户对账单：选择客户与起止日期生成对账单，支持打印 / 导出。', nav: 'statements' },
      { t: '发票登记、凭证生成与导出', d: '销项 / 进项发票登记与税额统计；会计凭证按日期段预览并导出金蝶 CSV（生成与导出均为只读，不改库）。', nav: 'vouchers' },
      { t: '利润分析与经营分析', d: '利润分析按商品 / 客户 / 分类看毛利；经营分析看区间趋势、账龄、库存、客户分层与利润摘要并可导出 CSV。', nav: 'profit' }
    ],
    errors: [
      '回款单 / 付款单的删除（红冲）按钮不可见 → 红冲仅管理员可操作；历史空核销明细单据系统拒绝自动红冲。',
      '「资金账户新增/修改、用户管理、备份、AI 设置、Excel 导入、操作日志」被拒绝 → 属管理员专属。',
      '凭证导出为空 → 检查所选日期段内是否有已出库 / 已入库等满足凭证生成条件的单据。'
    ],
    basis: [
      '财务角色通知中心仅含逾期应收与逾期应付；导出 CSV 可按角色导出全部只读类型（含 analytics 经营分析，支持 start/end）。'
    ]
  },
  viewer: {
    freq: [
      { t: '看工作台只读概览', d: '工作台展示只读 KPI 与规则摘要（只读角色不显示 AI 摘要），待办区为空并标注只读说明。', nav: 'dashboard' },
      { t: '看经营分析', d: '经营分析：本月 / 近3月 / 近6月 / 自定义区间，趋势、账龄、库存、客户分层、利润摘要一页查看，可导出 CSV。', nav: 'analytics' },
      { t: '查看销售 / 采购单据', d: '销售管理 / 采购管理：查看列表与全链路详情（时间线、关联单据），不能新建或确认。', nav: 'sales' },
      { t: '查看应收应付', d: '应收 / 应付管理：按状态、逾期、账龄筛选查看余额与明细。', nav: 'receivables' },
      { t: '查看库存分布与周转', d: '库存流水页顶部可看库存健康度、仓库分布与周转图表，支持只读筛选。', nav: 'stock' }
    ],
    errors: [
      '所有新建 / 保存 / 确认 / 取消 / 删除按钮不可见，直接调用写接口返回「无权限」→ 只读角色仅允许 GET 只读与 CSV 导出（登录 / 登出 / CSRF / health 除外）。',
      '看不到「用户管理 / 员工管理 / 备份 / AI 设置 / 操作日志 / 打印模板 / 库存调整」→ 属管理员专属或未对只读角色开放。'
    ],
    basis: [
      '只读角色可访问的接口：dashboard、my/todos、notifications、analytics/*、商品/客户/供应商/销售/采购/库存/应收/应付/回款/付款/资金/发票/报表等 GET，以及按角色限定的 CSV 导出 GET。'
    ]
  }
};

/* 管理员专属：部署与数据安全提示（不含任何口令 / Key 值） */
const HELP_ADMIN_SECURITY = [
  '首次改密：拿到系统后请第一时间修改管理员初始密码（用户管理 → 重置密码），并给每位同事分配独立账号，不要共用 admin。',
  '会话签名密钥：优先用环境变量 ERP_SECRET_KEY 配置；未配置时运行目录会自动生成 .erp_secret.key 文件——二者都不可外传、不可提交到代码仓库。',
  '备份含经营数据：导出的备份文件包含客户、供应商、金额等经营数据（AI Key 已自动清空），仅用于内部恢复，严禁发到公开群或外网。',
  '历史空 items 红冲被拒：早期没有核销明细的回款 / 付款单，系统拒绝自动红冲并提示联系管理员，这是数据保护，不要手工补造或直接改库。',
  'fund_opening_diff 是期初提示：只读审计中该项为历史期初记法差异（不计入 total_issues），不是资金丢失，对账看到无需恐慌。'
];

const HELP_ROLE_TITLES = {
  admin: '管理员', staff: '普通员工（业务员）', sales: '销售', purchase: '采购', warehouse: '仓管', finance: '财务', viewer: '只读'
};

function helpRoleKey() {
  const r = (typeof currentUser !== 'undefined' && currentUser && currentUser.role) || 'staff';
  return HELP_ROLES[r] ? r : 'staff';
}

// 快捷动作按钮是否可用：复用 core.js 的 MENUS + navAllowed（role 元数据口径与侧栏一致）
function helpNavAllowed(key) {
  if (!key || typeof MENUS === 'undefined' || typeof navAllowed !== 'function') return false;
  const m = MENUS.filter(x => x.key === key)[0];
  return !!(m && navAllowed(m));
}

function helpSectionHtml(id, icon, title, inner, cls) {
  return `<section class="help-sec ${cls || ''}" id="${id}">
    <div class="help-sec-head"><span class="help-sec-ico">${icon}</span><h4>${title}</h4></div>
    ${inner}
  </section>`;
}

function helpCenterHtml(role) {
  const cfg = HELP_ROLES[role] || HELP_ROLES.staff;
  const title = HELP_ROLE_TITLES[role] || HELP_ROLE_TITLES.staff;
  const freqHtml = `<ol class="help-freq">${cfg.freq.map((it, i) => {
    const canGo = it.nav && helpNavAllowed(it.nav);
    return `<li class="help-freq-item">
      <span class="help-freq-no">${i + 1}</span>
      <div class="help-freq-main">
        <div class="help-freq-title">${escapeHtml(it.t)}${canGo ? `<button type="button" class="btn-link help-go" data-help-nav="${escapeHtml(it.nav)}">去这里 →</button>` : ''}</div>
        <div class="help-freq-desc">${escapeHtml(it.d)}</div>
      </div>
    </li>`;
  }).join('')}</ol>`;
  const errHtml = `<ul class="help-list help-list-err">${cfg.errors.map(x => `<li>${escapeHtml(x)}</li>`).join('')}</ul>`;
  const basisHtml = `<ul class="help-list help-list-basis">${HELP_COMMON_BASIS.concat(cfg.basis || []).map(x => `<li>${escapeHtml(x)}</li>`).join('')}</ul>`;
  const secHtml = role === 'admin'
    ? helpSectionHtml('helpSecurity', '⚠️', '部署安全提示（仅管理员可见）',
        `<ul class="help-list help-list-sec">${HELP_ADMIN_SECURITY.map(x => `<li>${escapeHtml(x)}</li>`).join('')}</ul>`, 'help-sec-admin')
    : '';
  return `<div class="help-wrap" id="helpWrap" data-role="${escapeHtml(role)}">
    <div class="help-hero">
      <div class="help-hero-title">你好，${escapeHtml(title)}</div>
      <div class="help-hero-sub">这里是按当前角色整理的高频动作、常见错误与数据口径提示；下方「去这里 →」可直接跳到对应页面。</div>
    </div>
    ${helpSectionHtml('helpFreq', '🚀', '我常用的 5 个动作', freqHtml)}
    ${helpSectionHtml('helpErrors', '🛠', '常见错误怎么处理', errHtml)}
    ${helpSectionHtml('helpBasis', '📏', '数据口径提示', basisHtml)}
    ${secHtml}
    <div class="help-foot">以上为《用户手册（按角色 × 业务主线）》要点摘要；完整说明见项目文档 09 · 用户手册。帮助内容为内置只读文本，不会修改任何数据，也不会显示任何口令或密钥。</div>
  </div>`;
}

function openHelpCenter() {
  const role = helpRoleKey();
  openDrawer({
    title: '帮助中心',
    body: helpCenterHtml(role),
    wide: true,
    foot: `<button type="button" class="btn help-close-btn" id="helpCloseBtn">我知道了</button>`,
    onMount: (panel) => {
      const closeBtn = panel.querySelector('#helpCloseBtn');
      if (closeBtn) closeBtn.addEventListener('click', closeDrawer);
      panel.querySelectorAll('[data-help-nav]').forEach(btn => {
        btn.addEventListener('click', () => {
          const key = btn.dataset.helpNav;
          closeDrawer();
          if (key && typeof navigate === 'function') navigate(key);
        });
      });
    }
  });
}

function initHelpCenter() {
  const btn = document.getElementById('helpBtn');
  if (btn) btn.addEventListener('click', openHelpCenter);
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initHelpCenter);
else initHelpCenter();