# -*- coding: utf-8 -*-
"""演示数据 + 开放接口文档（P0/P2）

- POST /api/demo/seed    一键生成演示数据（首次自动备份 erp.db -> erp.db.demo_backup）
- POST /api/demo/clear   清理演示数据（还原备份，100% 可逆）
- GET  /api/demo/status  查询演示数据状态
- GET  /api/openapi      开放接口清单（供第三方对接 / 二次开发使用）
"""
from flask import Blueprint, current_app

from ..demo import has_demo, seed, clear
from ..security import admin_required, login_required
from ..utils import ok, fail

bp = Blueprint('extras', __name__)

# 接口说明词典（路径 -> {desc, params, group}）
# 以 create_app().url_map 真实路由为准（P1-B2 / R11）：无死路径、无缺失、desc 均非空；参数示例不含任何明文口令
API_DOCS = {
    # ---- 认证 ----
    '/api/login': {'desc': '登录，返回用户信息与 CSRF Token', 'params': '{"username":"admin","password":"<登录密码>"}', 'group': '认证'},
    '/api/logout': {'desc': '退出登录', 'params': '-', 'group': '认证'},
    '/api/current_user': {'desc': '当前登录用户信息', 'params': '-', 'group': '认证'},
    '/api/csrf_token': {'desc': '获取 CSRF Token（所有写操作需携带 X-CSRF-Token 头）', 'params': '-', 'group': '认证'},
    '/api/health': {'desc': '健康检查（公开）：返回服务状态、当前 schema 版本与只读 db_ok 探测，不含用户/路径/密钥', 'params': '-', 'group': '认证'},
    '/api/audit/consistency': {'desc': '数据一致性只读审计（管理员）：返回各审计项计数与影响金额汇总，不含明细；fund_opening_diff 为历史期初记法提示（非资金丢失），另计且不计入 total_issues', 'params': '-', 'group': '报表'},
    # ---- 基础资料 ----
    '/api/categories': {'desc': '商品分类列表 / 新增', 'params': 'POST: {"name":"办公耗材","remark":""}', 'group': '基础资料'},
    '/api/categories/<int:cid>': {'desc': '商品分类修改 / 删除（仅管理员）', 'params': 'PUT: {"name":"办公耗材","remark":""}', 'group': '基础资料'},
    '/api/products': {'desc': '商品列表（支持 keyword / category_id / low_stock=1 低库存过滤；可选 warehouse_id 返回只读 warehouse_stock 该仓库存；每项附只读 image_url，无图为空；只读 last_sale_price/last_purchase_price 最近成交价，无则回退商品售价/进价，单位分） / 新增', 'params': 'GET: ?keyword=&category_id=&low_stock=1&warehouse_id= | POST: {"code":"P1001","name":"A4纸","category_id":1,...}', 'group': '基础资料'},
    '/api/products/<int:pid>': {'desc': '商品详情修改 / 删除（仅管理员）', 'params': 'PUT: 同新增字段', 'group': '基础资料'},
    '/api/products/<int:pid>/image': {'desc': '上传/替换商品图片（登录，CSRF，multipart file：jpg/jpeg/png/webp，≤2MB，保存到运行期 uploads/products/<pid>.<ext>） / 删除商品图片（管理员，CSRF）', 'params': 'POST: multipart file=*.png | DELETE', 'group': '基础资料'},
    '/api/customers': {'desc': '客户列表（含最近跟进字段 latest_follow_date/latest_next_date/follow_count） / 新增', 'params': 'POST: {"code":"C001","name":"广州启航","credit_limit":50000}', 'group': '基础资料'},
    '/api/customers/<int:cid>': {'desc': '客户修改 / 删除（仅管理员）', 'params': 'PUT: 同新增字段', 'group': '基础资料'},
    '/api/customers/<int:cid>/follows': {'desc': '客户跟进记录列表（按 follow_date DESC, id DESC，支持 limit/offset） / 新增跟进（登录，CSRF）', 'params': 'GET: ?limit=&offset= | POST: {"content":"电话回访","follow_date":"YYYY-MM-DD","next_date":"YYYY-MM-DD","follower":""}', 'group': '基础资料'},
    '/api/customers/<int:cid>/follows/<int:fid>': {'desc': '删除客户跟进记录（管理员，CSRF）', 'params': '-', 'group': '基础资料'},
    '/api/customers/<int:cid>/profile': {'desc': '客户 360 画像（只读）：基础资料 + 应收汇总（未收/部分/已收完、逾期）+ 最近订单/回款/跟进 Top5 + 近 6 月销售趋势（金额单位分）', 'params': '-', 'group': '基础资料'},
    '/api/suppliers/<int:sid>/profile': {'desc': '供应商 360 画像（只读）：基础资料 + 应付汇总（未付/部分/已付完、逾期）+ 最近采购/付款 Top5 + 近 6 月采购趋势（金额单位分）', 'params': '-', 'group': '基础资料'},
    '/api/suppliers': {'desc': '供应商列表 / 新增', 'params': 'POST: {"code":"S001","name":"广东纸业"}', 'group': '基础资料'},
    '/api/suppliers/<int:sid>': {'desc': '供应商修改 / 删除（仅管理员）', 'params': 'PUT: 同新增字段', 'group': '基础资料'},
    '/api/warehouses': {'desc': '仓库列表 / 新增', 'params': 'POST: {"code":"WH01","name":"总仓"}', 'group': '基础资料'},
    '/api/warehouses/<int:wid>': {'desc': '仓库修改 / 删除（仅管理员）', 'params': 'PUT: 同新增字段', 'group': '基础资料'},
    '/api/employees': {'desc': '员工列表 / 新增', 'params': 'POST: {"name":"张三","position":"仓管"}', 'group': '基础资料'},
    '/api/employees/<int:eid>': {'desc': '员工修改 / 删除（仅管理员）', 'params': 'PUT: 同新增字段', 'group': '基础资料'},
    '/api/users': {'desc': '系统用户列表 / 新增', 'params': 'POST: {"username":"kefu","password":"<6位以上密码>","role":"staff"}', 'group': '认证'},
    '/api/users/<int:uid>': {'desc': '用户修改 / 删除（admin 不可降级/禁用/删除）', 'params': 'PUT: {"real_name":"","role":"staff","status":1}', 'group': '认证'},
    '/api/users/<int:uid>/password': {'desc': '重置用户密码（管理员）', 'params': 'POST: {"password":"<6位以上新密码>"}', 'group': '认证'},
    # ---- 销售 ----
    '/api/sales_orders': {'desc': '销售订单列表（支持 keyword/status/month 过滤） / 创建', 'params': 'GET: ?keyword=&status=&month=YYYY-MM&limit=&offset= | POST: {"customer_id":1,"warehouse_id":1,"items":[{"product_id":1,"price":18,"qty":50}],"discount":0}', 'group': '销售'},
    '/api/sales_orders/<int:oid>': {'desc': '销售订单详情（旧结构，兼容）/ 删除待确认订单', 'params': '-', 'group': '销售'},
 '/api/sales_orders/<int:oid>/full': {'desc': '销售订单详情全链路（只读）：主表 + 明细缩略图 + timeline + 关联应收/回款/流水计数/发票', 'params': '-', 'group': '销售'},
    '/api/sales_orders/<int:oid>/confirm': {'desc': '销售订单确认出库（扣库存 + 生成应收）', 'params': '-', 'group': '销售'},
    '/api/sales_orders/<int:oid>/cancel': {'desc': '取消销售订单（已出库则退回库存并校验收款）', 'params': '-', 'group': '销售'},
    # ---- 采购 ----
    '/api/purchase_orders': {'desc': '采购订单列表 / 创建', 'params': 'POST: {"supplier_id":1,"warehouse_id":1,"items":[{"product_id":1,"price":12,"qty":100}]}', 'group': '采购'},
    '/api/purchase_orders/<int:oid>': {'desc': '采购订单详情（旧结构，兼容）/ 删除未入库订单', 'params': '-', 'group': '采购'},
 '/api/purchase_orders/<int:oid>/full': {'desc': '采购订单详情全链路（只读）：主表 + 明细缩略图 + timeline + 关联应付/付款/流水计数/发票', 'params': '-', 'group': '采购'},
    '/api/purchase_orders/<int:oid>/confirm': {'desc': '采购订单确认入库（加库存 + 成本快照 + 加权成本 + 生成应付）', 'params': '-', 'group': '采购'},
    '/api/purchase_orders/<int:oid>/cancel': {'desc': '取消采购订单（已入库需成本快照回滚成本）', 'params': '-', 'group': '采购'},
    # ---- 财务 ----
    '/api/receivables': {'desc': '应收账款列表（支持 overdue=1 仅逾期、aging=0-30|31-60|61-90|90+ 账龄分段过滤，账龄按创建日期距今天数）', 'params': 'GET: ?keyword=&status=&overdue=1&aging=0-30', 'group': '财务'},
    '/api/receivables/aging': {'desc': '应收账龄分析', 'params': '-', 'group': '财务'},
    '/api/payables': {'desc': '应付账款列表（支持 keyword/status/overdue=1 仅逾期/aging=0-30|31-60|61-90|90+ 账龄分段过滤，账龄按创建日期距今天数）', 'params': 'GET: ?keyword=&status=&overdue=1&aging=0-30', 'group': '财务'},
    '/api/receipts': {'desc': '回款单列表 / 登记回款', 'params': 'POST: {"customer_id":1,"account_id":1,"amount":1800,"items":[{"receivable_id":1,"amount":1800}]}', 'group': '财务'},
    '/api/receipts/<int:rid>': {'desc': '删除回款单（红冲校验）', 'params': '-', 'group': '财务'},
    '/api/payments': {'desc': '付款单列表 / 登记付款', 'params': 'POST: {"supplier_id":1,"account_id":1,"amount":1200,"items":[{"payable_id":1,"amount":1200}]}', 'group': '财务'},
    '/api/payments/<int:pid>': {'desc': '删除付款单（红冲校验）', 'params': '-', 'group': '财务'},
    '/api/fund_accounts': {'desc': '资金账户列表 / 新增', 'params': 'POST: {"code":"ACC01","name":"工行基本户","atype":"银行"}', 'group': '财务'},
    '/api/fund_accounts/<int:aid>': {'desc': '资金账户修改 / 删除', 'params': 'PUT: 同新增字段', 'group': '财务'},
    '/api/fund_logs': {'desc': '资金日记账', 'params': 'GET: ?account_id=1', 'group': '财务'},
    # ---- 库存 ----
    '/api/stock_logs': {'desc': '库存流水（支持 keyword/change_type，可选只读 warehouse_id、month=YYYY-MM 过滤）', 'params': 'GET: ?product_id=1&keyword=&change_type=&warehouse_id=&month=YYYY-MM&limit=&offset=', 'group': '库存'},
    '/api/stock/adjust': {'desc': '库存手工调整（仅管理员；写库存流水与操作日志）', 'params': 'POST: {"product_id":1,"warehouse_id":1,"qty":10,"remark":"盘点调整"}', 'group': '库存'},
    '/api/stock/reconcile': {'desc': '库存对账（只读）：总库存与分仓合计不一致商品清单（管理员）', 'params': '-', 'group': '库存'},
    '/api/replenish_suggest': {'desc': '补货建议（低于安全库存的商品）', 'params': '-', 'group': '库存'},
    '/api/supplier_compare/<int:pid>': {'desc': '供应商比价（按商品采购历史）', 'params': '-', 'group': '库存'},
    '/api/stock_transfers': {'desc': '库存调拨单列表（status/keyword 筛选，支持 limit/offset，数组响应） / 创建调拨单（待确认，同商品自动合并）', 'params': 'GET: ?status=&keyword=&limit=&offset= | POST: {"from_warehouse_id":1,"to_warehouse_id":2,"items":[{"product_id":1,"qty":5}],"remark":""}', 'group': '库存'},
    '/api/stock_transfers/<int:oid>': {'desc': '库存调拨单详情 {order, items}（旧结构，兼容）/ 删除待确认或已取消调拨单（仅管理员；已调拨不可删）', 'params': '-', 'group': '库存'},
 '/api/stock_transfers/<int:oid>/full': {'desc': '库存调拨单详情全链路（只读）：{order, items, timeline, related.stock_logs_count}', 'params': '-', 'group': '库存'},
    '/api/stock_transfers/<int:oid>/confirm': {'desc': '确认调拨（原子迁移：源仓扣减/目标仓增加 + 调拨出/调拨入两条库存流水；不重算成本）', 'params': '-', 'group': '库存'},
    '/api/stock_transfers/<int:oid>/cancel': {'desc': '取消调拨单（仅待确认；已调拨拒绝并提示做反向调拨）', 'params': '-', 'group': '库存'},
    '/api/stock_check_orders': {'desc': '库存盘点单列表（status/warehouse_id/keyword 筛选，支持 limit/offset，数组响应） / 创建盘点单（快照该仓账面库存并计算差异）', 'params': 'GET: ?status=&warehouse_id=&limit=&offset= | POST: {"warehouse_id":1,"items":[{"product_id":1,"actual_qty":100}],"remark":""}', 'group': '库存'},
    '/api/stock_check_orders/<int:oid>': {'desc': '库存盘点单详情 {order, items}（旧结构，兼容）/ 删除待确认或已取消盘点单（仅管理员；已确认不可删）', 'params': '-', 'group': '库存'},
 '/api/stock_check_orders/<int:oid>/full': {'desc': '库存盘点单详情全链路（只读）：{order, items, timeline, related.stock_logs_count}', 'params': '-', 'group': '库存'},
    '/api/stock_check_orders/<int:oid>/confirm': {'desc': '确认盘点（按差异盘盈 +diff / 盘亏 diff 写库存与流水；不改成本价）', 'params': '-', 'group': '库存'},
    '/api/stock_check_orders/<int:oid>/cancel': {'desc': '取消盘点单（仅待确认；已确认拒绝）', 'params': '-', 'group': '库存'},
    # ---- 报表 ----
    '/api/dashboard': {'desc': '工作台数据（角色化 KPI + 待办 + 趋势；trend 每项 month/sales/profit/receipt/orders，金额单位分）', 'params': '-', 'group': '报表'},
    '/api/my/todos': {'desc': '角色化“我的待办”（只读）：管理员返回全局待办；业务员按可归属字段（单据 created_by、跟进 follower）返回本人相关待办，不含审计/备份/AI 设置入口；P15-A 细分角色（sales/purchase/warehouse/finance/viewer）按岗位返回；P16-C：sales/purchase/warehouse 仅本人 created_by/follower 口径（低库存不含金额，返回 unattributed 未归属计数），finance 含逾期+待回款/待付款汇总（不含薪资/用户），viewer 空待办', 'params': '-', 'group': '报表'},
'/api/notifications': {'desc': '通知中心（登录，只读实时计算，不落库）：返回 {items:[{type,title,count,amount,severity,link_page,link_params}],total}；amount 单位元；按角色返回：逾期应收/待确认销售/待确认采购/低库存/应付逾期/客户待跟进（sales、purchase 仅自己 created_by 或 follower 相关）；P16-C：purchase 应付逾期仅本人 created_by 采购单，warehouse 仅低库存+本人待确认调拨/盘点（无金额），finance 另含应收/应付待回款/待付款汇总，sales/purchase/warehouse 额外返回 unattributed 未归属计数；不含电话/薪资/key', 'params': '-', 'group': '报表'},
    '/api/profit_report': {'desc': '利润分析（dim=product/customer）', 'params': 'GET: ?dim=product&start=2026-09-01&end=2026-10-31', 'group': '报表'},
    '/api/analytics/overview': {'desc': '经营分析中心总览（只读，P16-A 角色化口径）：admin/staff/finance 全量五区块（销售/毛利/回款趋势、应收应付账龄、库存健康与周转、客户分层、利润摘要）；sales 仅本人 created_by 销售/回款+本人应收+客户待跟进（无 profit）；purchase 仅本人 created_by 采购/付款+本人应付；warehouse 仅库存数量/低库存数/调拨盘点计数/流水计数（无金额）；viewer 全局汇总（sales_trend/aging/stock，隐藏 customers/profit 与明细订单）；日期非法回退本月（range.fallback=true）；非法角色 403', 'params': 'GET: ?start=2026-09-01&end=2026-09-30', 'group': '报表'},
    '/api/operation_logs': {'desc': '操作日志', 'params': '-', 'group': '报表'},
    '/api/export/<kind>': {'desc': 'CSV 导出（P16-A 角色矩阵）：admin/staff/finance 全量（products/customers/suppliers/sales_orders/purchase_orders/receivables/payables/analytics，admin/staff 另可 stock_logs）；sales=products(不含进价/成本)/customers/sales_orders(本人,不含毛利)/receivables(本人单据)/analytics(本人口径)；purchase=products(不含售价/成本)/suppliers/purchase_orders(本人)/payables(本人单据)/analytics(本人口径)；warehouse=products(仅编码/名称/规格/库存/安全库存)/stock_logs/analytics(数量口径)；viewer=仅 analytics(汇总口径)；越权/未知 kind 返回 403', 'params': 'GET: ?start=&end=（仅 analytics）', 'group': '报表'},
    '/api/analytics/smart': {'desc': '经营分析（智能洞察：客户分层/商品ABC/库存周转）；P16-A：admin/staff/finance 全量，viewer 仅汇总（无客户名/Top/毛利/成本金额），sales/purchase/warehouse 403', 'params': '-', 'group': '报表'},
    '/api/analytics/stock-health': {'desc': '库存健康度只读聚合（低库存数、库存对账异常数、近 6 月库存流水/调拨/盘点计数）；P16-A：sales/purchase 仅返回低库存计数，其余预设角色完整（均无金额）', 'params': '-', 'group': '报表'},
    '/api/analytics/sales-health': {'desc': '销售健康度只读聚合（近 6 月销售额/毛利/回款/订单数，客户 ABC 分层计数，不含客户名）；P16-A：admin/staff/finance/viewer 全量；sales 仅本人 created_by 销售/回款（无毛利/客户分层）；purchase/warehouse 403', 'params': '-', 'group': '报表'},
    '/api/analytics/finance-health': {'desc': '财务健康度只读聚合（应收/应付账龄分段计数与金额、逾期计数与 Top 明细，不含客户/供应商名）；P16-A：admin/staff/finance 全量；viewer 汇总（无明细单号）；sales 仅本人销售单应收；purchase 仅本人采购单应付；warehouse 403', 'params': '-', 'group': '报表'},
    '/api/analytics/stock-distribution': {'desc': '库存分布只读聚合（按仓库汇总库存数量/商品数/低库存数/库存金额=分仓库存×cost_price 估算元 + 各商品库存汇总）；P16-A：sales/purchase 403；warehouse 仅数量口径（无金额/成本/售价）；viewer 可看库存金额（老板看板）；admin/staff/finance 全量', 'params': '-', 'group': '报表'},
    '/api/analytics/stock-turnover': {'desc': '库存周转只读聚合（近 6 月出入库数量/净变动/流水数 + 周转天数估算=当前总库存÷近180天日均出库，无金额）；P16-A：sales/purchase 403；admin/staff/finance/warehouse/viewer 可读', 'params': '-', 'group': '报表'},
    # ---- 发票 ----
    '/api/invoices': {'desc': '发票列表 / 登记（invoice_type: 进项/销项, partner_type: customer/supplier）', 'params': 'POST: {"invoice_type":"销项","partner_type":"customer","partner_id":1,...}', 'group': '发票'},
    '/api/invoices/<int:iid>': {'desc': '发票详情 / 修改 / 删除', 'params': 'PUT: 同登记字段', 'group': '发票'},
    '/api/invoices/stats': {'desc': '发票税额统计', 'params': '-', 'group': '发票'},
    # ---- 凭证 ----
    '/api/vouchers/generate': {'desc': '按日期段批量生成凭证（预览，与导出口径一致）', 'params': 'GET: ?start=2026-09-01&end=2026-10-31&type=all', 'group': '凭证'},
    '/api/vouchers/export': {'desc': '金蝶 KIS 凭证 CSV 导出（与预览同一构造，按顺序编号）', 'params': 'GET: ?start=&end=&type=all', 'group': '凭证'},
    '/api/account_mapping': {'desc': '会计科目映射列表', 'params': '-', 'group': '凭证'},
    '/api/account_mapping/<int:mid>': {'desc': '修改会计科目映射（仅管理员）', 'params': 'PUT: {"code":"1122","name":"应收账款","direction":"借"}', 'group': '凭证'},
    # ---- 导入导出与高级 ----
    '/api/import/template/<string:kind>': {'desc': '下载 Excel 导入模板（products/customers/suppliers/stock）', 'params': '-', 'group': '高级'},
    '/api/import/products': {'desc': 'Excel 批量导入商品（仅管理员）', 'params': 'multipart: file=*.xlsx', 'group': '高级'},
    '/api/import/customers': {'desc': 'Excel 批量导入客户（仅管理员）', 'params': 'multipart: file=*.xlsx', 'group': '高级'},
    '/api/import/suppliers': {'desc': 'Excel 批量导入供应商（仅管理员）', 'params': 'multipart: file=*.xlsx', 'group': '高级'},
    '/api/import/stock': {'desc': 'Excel 批量导入期初库存（仅管理员）', 'params': 'multipart: file=*.xlsx', 'group': '高级'},
    '/api/backup/export': {'desc': '导出数据库备份（仅数据库 .db，AI Key 自动脱敏清空；不含 uploads/products 商品图片，图片需随库手工备份或使用 /api/backup/export-full）', 'params': '-', 'group': '高级'},
    '/api/backup/export-full': {'desc': 'P16-D 导出完整备份 zip（管理员只读）：erp.db（ai_settings.api_key 已置空）+ uploads/products/ 商品图片 + manifest.txt；不含 .erp_secret.key / apikey.txt / logs / *.demo_backup / 旧备份；手工恢复：停服务→解压→覆盖 erp.db 与 uploads/products→重启→重新填 AI key（如需要）', 'params': '-', 'group': '高级'},
    '/api/backup/import': {'desc': '从备份文件恢复数据库（multipart: file=*.db；仅接受 .db 单库文件，本轮不支持 zip 导入）', 'params': 'multipart: file=erp_backup.db', 'group': '高级'},
    '/api/statement/customer/<int:cid>': {'desc': '客户对账单', 'params': 'GET: ?start=&end=', 'group': '高级'},
    '/api/print_templates': {'desc': '打印模板列表', 'params': '-', 'group': '高级'},
    '/api/print_templates/<int:tid>': {'desc': '修改打印模板（管理员；name/ttype/company_name/header_text/footer_text/is_default，设为默认时同类型互斥）', 'params': 'PUT: {"name":"送货单模板","ttype":"delivery","company_name":"XX公司","header_text":"送货单","footer_text":"签收：____","is_default":1}', 'group': '高级'},
    '/api/print_templates/<int:tid>/preview': {'desc': '打印模板预览（管理员，只读）：字段映射 + 服务端渲染片段；支持 {单号}/{客户}/{日期}/{合计} 等占位符，order_id 可选真实单据', 'params': 'GET: ?order_id=42', 'group': '高级'},
    '/api/print_templates/default/<string:ttype>': {'desc': '获取默认打印模板', 'params': '-', 'group': '高级'},
    # ---- AI ----
    '/api/ai/status': {'desc': 'AI 接入状态（管理员；不返回 Key）', 'params': '-', 'group': 'AI'},
    '/api/ai/settings': {'desc': '保存 AI 配置（管理员；enabled/api_base/api_key/model，Key 留空不覆盖）', 'params': 'PUT: {"enabled":true,"api_base":"https://api.deepseek.com/v1","model":"deepseek-chat","api_key":"<API Key，留空不覆盖>"}', 'group': 'AI'},
    '/api/ai/test': {'desc': 'AI 连通性测试（管理员；接入后消耗极少量 token）', 'params': '-', 'group': 'AI'},
    '/api/ai/summary': {'desc': 'AI 经营摘要（未接入时返回规则摘要）', 'params': '-', 'group': 'AI'},
    '/api/ai/stream': {'desc': 'AI 经营摘要流式输出', 'params': '-', 'group': 'AI'},
    '/api/ai/report': {'desc': 'AI 经营分析报告（Markdown）', 'params': '-', 'group': 'AI'},
    '/api/ai/daily_brief': {'desc': 'AI 今日待办简报（按角色生成）', 'params': '-', 'group': 'AI'},
    '/api/ai/stats': {'desc': 'AI 调用统计（次数/耗时/token）', 'params': '-', 'group': 'AI'},
    '/api/ai/parse_order': {'desc': '自然语言解析销售订单（Text-to-Action 规则解析）', 'params': 'POST: {"text":"帮我给客户A开一张销售单，A4纸50包，8折"}', 'group': 'AI'},
    '/api/ai/query': {'desc': '自然语言问答（规则高置信意图优先；AI 启用且规则模糊时用 LLM 白名单意图分类，失败回退规则；不执行 LLM SQL，source=rule/ai/fallback）', 'params': 'POST: {"question":"本月回款多少"}', 'group': 'AI'},
    # ---- 演示 ----
    '/api/demo/status': {'desc': '演示数据状态', 'params': '-', 'group': '演示'},
    '/api/demo/seed': {'desc': '一键生成演示数据（自动备份）', 'params': '-', 'group': '演示'},
    '/api/demo/clear': {'desc': '清理演示数据（还原备份）', 'params': '-', 'group': '演示'},
    # ---- 系统 ----
    '/api/openapi': {'desc': '开放接口清单（按真实路由动态生成）', 'params': '-', 'group': '系统'},
}


@bp.route('/demo/status')
@login_required
@admin_required
def api_demo_status():
    db_path = current_app.config['DB_PATH']
    has = has_demo(db_path)
    bk = db_path + '.demo_backup'
    return ok({'has_demo': has, 'backup_exists': __import__('os').path.exists(bk)})


@bp.route('/demo/seed', methods=['POST'])
@login_required
@admin_required
def api_demo_seed():
    db_path = current_app.config['DB_PATH']
    try:
        r = seed(db_path)
    except Exception as e:
        return fail('生成失败：%s' % e)
    if not r['ok']:
        return fail(r['msg'])
    from .report import invalidate_dashboard_cache
    invalidate_dashboard_cache()
    return ok(r)


@bp.route('/demo/clear', methods=['POST'])
@login_required
@admin_required
def api_demo_clear():
    db_path = current_app.config['DB_PATH']
    try:
        r = clear(db_path)
    except Exception as e:
        return fail('清理失败：%s' % e)
    if not r['ok']:
        return fail(r['msg'])
    from .report import invalidate_dashboard_cache
    invalidate_dashboard_cache()
    return ok(r['msg'])


@bp.route('/openapi')
@login_required
def api_openapi():
    """开放接口清单：由真实路由动态生成，说明词典人工维护"""
    from flask import current_app as app
    rules = []
    for rule in app.url_map.iter_rules():
        path = rule.rule
        if not path.startswith('/api/'):
            continue
        methods = sorted(m for m in rule.methods if m in ('GET', 'POST', 'PUT', 'DELETE'))
        if not methods:
            continue
        doc = API_DOCS.get(path) or {}
        group = doc.get('group') or '其他'
        rules.append({
            'path': path,
            'methods': methods,
            'desc': doc.get('desc', ''),
            'params': doc.get('params', ''),
            'group': group,
        })
    rules.sort(key=lambda r: (r['group'], r['path']))
    groups = {}
    for r in rules:
        groups.setdefault(r['group'], []).append(r)
    return ok({'count': len(rules), 'groups': groups})
