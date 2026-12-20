# 架构说明（Architecture）

本文档基于仓库公开源码整理，描述衡序 ERP 的模块划分、数据模型、事务口径与前端结构。

## 1. 总览

| 维度 | 现状 |
|---|---|
| 运行入口 | `main.py`：默认桌面模式（pywebview 窗口 + 本地 Flask），`ERP_MODE=server` 时进入局域网服务器模式 |
| Web 框架 | Flask 应用工厂 `app/__init__.py: create_app()` |
| API 前缀 | 所有蓝图统一挂载在 `/api`，共 14 个蓝图、139 条 `/api/*` 路由（含 `/api/csrf_token`、`/api/health`） |
| 数据库 | SQLite 单文件 `erp.db`（路径可用配置覆盖），`SCHEMA_VERSION = 4`，共 36 张表 |
| 前端 | `templates/index.html` 单页骨架 + `app/static/css/style.css` + `app/static/js/` 下 10 个原生 JS 文件 |
| 运行依赖 | Flask、Werkzeug、pywebview、openpyxl（共 4 项，`requirements.txt`） |
| 打包 | PyInstaller（`ERP系统.spec` / `build.bat`），单文件窗口程序，不包含数据库与密钥 |

## 2. 请求处理链路

1. 请求进入 Flask 应用工厂注册的 `before_request` 钩子：会话校验、CSRF 校验、角色白名单校验（`app/security.py`）。
2. 命中 `/api/*` 蓝图路由后，由蓝图调用 `app/models.py` 的数据库连接与事务辅助函数。
3. 统一响应约定：业务成功 `code = 0`；业务失败通常返回 HTTP 200 + 非 0 `code`（如权限不足返回 `code = 403`）。
4. `teardown_appcontext` 关闭当前请求的 SQLite 连接。

## 3. 蓝图职责与路由分布

| 蓝图 | 路由数 | 职责 |
|---|---:|---|
| `base` | 31 | 商品、分类、仓库、客户、供应商、员工等基础资料 |
| `finance` | 14 | 应收应付、回款/付款核销与红冲、资金账户、资金流水 |
| `stock_orders` | 14 | 库存调拨、库存盘点 |
| `advanced` | 13 | Excel 导入、备份恢复、客户对账单、打印模板与预览、图片上传、完整备份 |
| `report` | 13 | 工作台、我的待办、通知中心、利润分析、操作日志、经营分析、CSV 导出 |
| `ai` | 10 | AI 状态/设置/测试、摘要、自然语言问答、流式输出 |
| `auth` | 8 | 登录、登出、当前用户、修改密码、用户管理 |
| `purchase` | 7 | 采购订单、确认入库、移动加权成本、采购成本快照 |
| `sales` | 7 | 销售订单、确认出库、毛利结算、取消 |
| `invoice` | 6 | 进项/销项发票登记与统计 |
| `stock` | 5 | 库存流水、补货建议、供应商比价 |
| `extras` | 4 | 演示数据、开放接口清单 `/api/openapi` |
| `voucher` | 4 | 会计凭证生成、金蝶 CSV 导出、科目映射 |
| `audit` | 1 | 数据一致性只读审计 |
| 应用级 | 2 | `/api/csrf_token`、`/api/health` |

## 4. 数据模型（36 张表）

| 模块 | 表 |
|---|---|
| 系统 / 安全（7） | `users`、`operation_logs`、`login_attempts`、`schema_version`、`ai_settings`、`ai_call_logs`、`print_templates` |
| 基础资料（8） | `products`、`product_stocks`、`categories`、`warehouses`、`customers`、`customer_follows`、`suppliers`、`employees` |
| 销售（2） | `sales_orders`、`sales_order_items` |
| 采购（3） | `purchase_orders`、`purchase_order_items`、`purchase_cost_snapshots` |
| 库存（5） | `stock_logs`、`stock_transfers`、`stock_transfer_items`、`stock_check_orders`、`stock_check_items` |
| 应收应付（2） | `receivables`、`payables` |
| 回款付款（4） | `receipts`、`receipt_items`、`payments`、`payment_items` |
| 资金（2） | `fund_accounts`、`fund_logs` |
| 发票 / 凭证 / 科目（3） | `invoices`、`vouchers`、`account_mapping` |

### schema 版本与升级

| 版本 | 变更 |
|---|---|
| v1 | 基础 29 表 |
| v2 | 新增 `purchase_cost_snapshots`、`login_attempts` 及 8 条索引 |
| v3 | 新增 `stock_transfers`、`stock_transfer_items`、`stock_check_orders`、`stock_check_items` 及 4 条索引 |
| v4 | `products.image_path` 列（`ALTER TABLE ... ADD COLUMN`） |

- 启动时 `_ensure_schema_version()` 自动创建 `schema_version` 表；没有版本记录的老库按 v1 顺序执行补丁。
- 补丁仅允许 `CREATE TABLE/INDEX IF NOT EXISTS` 与 `ALTER TABLE ... ADD COLUMN`，单条失败仅记录告警不中断启动。
- 仅支持向前升级，不提供回滚脚本，也没有引入 Alembic 等迁移框架。
- 表间没有声明 `FOREIGN KEY` 约束，引用完整性由应用逻辑和事务保证。

## 5. 事务与账实一致

- **写事务**：`begin_immediate()` 在首次写操作前执行 `BEGIN IMMEDIATE`，避免 SQLite 写锁升级冲突。
- **销售确认**：开启事务后校验订单仍为「待确认」，扣减库存、写库存流水、生成应收，并以条件更新 `UPDATE sales_orders SET status='已出库', ... WHERE id=? AND status='待确认'` 收口；`rowcount != 1` 时回滚并提示刷新重试。
- **采购确认**：同样的条件更新 + `rowcount` 校验；入库前写入 `purchase_cost_snapshots`（原库存、原成本、入库数量、进价），随后按移动加权公式更新 `products.cost_price`。
- **采购取消**：按最早一条成本快照恢复成本；无快照或已有付款时拒绝取消。
- **移动加权成本**：`new_cost = round((old_stock * old_cost + in_qty * in_price) / (old_stock + in_qty))`。
- **回款/付款红冲**：空核销明细（历史数据）时直接拒绝并给出可操作提示，避免无明细冲回造成账实不一致。
- **调拨/盘点**：同样使用写事务 + 条件更新 + `rowcount` 校验。

## 6. 角色与权限

- 预设 7 个角色：`admin`、`staff`、`sales`、`purchase`、`warehouse`、`finance`、`viewer`。
- `admin` / `staff` 不进入细分角色白名单；其余 5 个角色在 `before_request` 中按「HTTP 方法 + 路径」正则白名单校验。
- 白名单由公共路由、通用只读路由和各角色业务规则组成；未命中统一返回业务码 `403`。
- 字段脱敏集中在 `app/role_scope.py`：按角色把商品价格字段、往来单位联系方式、销售成本/毛利等置为 `null`。
- CSV 导出按角色矩阵裁剪可导出的数据类型、列以及行级归属（仅导出本人创建的单据）。
- 待办、通知、角色化经营分析按 `created_by` / `follower` 做归属过滤；列表和详情接口仍以模块级授权为主，**没有统一的租户级或行级数据范围**。

## 7. 受控 AI 层

- `app/ai.py` 支持任意 OpenAI 兼容的 `/chat/completions` 接口，配置保存在 `ai_settings` 表，API Key 从本地 `apikey.txt` 或设置页读取，不入库。
- 自然语言查询优先走规则意图；规则未命中且 AI 可用时，调用 LLM 做**白名单意图分类**：
  `sales_month`、`receipt_month`、`payment_month`、`overdue_receivables`、`low_stock`、`stock_query`、`profit_month`、`pending_orders`。
- 校验规则 `_validate_llm_intent()`：未知意图、未知参数、非法月份格式、越界 `limit`（1–50）、越界 `confidence`（0–1）一律判为非法并回退。
- 发送给 LLM 的只有截断后的用户问题（500 字以内）与意图说明；**不发送业务表数据，LLM 不生成也不执行 SQL**，所有查询由固定分支执行。
- `chat()` 在返回内容为空或 `finish_reason == 'length'` 时放大 `max_tokens` 重试（`min(max(max_tokens * 4, 2048), 8192)`，默认最多 3 次）；仍为空抛出 `_EmptyContent`，由上层回退到规则答案（`source` 取 `rule` / `ai` / `fallback`）。

## 8. 前端结构（原生 HTML/CSS/JS）

| 文件 | 职责 |
|---|---|
| `core.js` | 全局状态、API 封装、弹窗/抽屉、导航菜单、角色能力位、分页/表格密度、图表辅助 |
| `dashboard.js` | 工作台 KPI、趋势图、待办、首次登录角色引导卡 |
| `stock_orders.js` | 库存调拨、库存盘点页面 |
| `print_templates.js` | 打印模板管理与实时预览 |
| `partners360.js` | 客户 / 供应商 360 画像抽屉 |
| `notify_center.js` | 通知中心 |
| `analytics_center.js` | 经营分析中心（角色化口径、下钻） |
| `help_center.js` | 帮助中心 |
| `system_tools.js` | 备份、演示数据、开放接口等系统工具 |
| `app.js` | 页面路由表与销售、采购、商品、客户、供应商、财务、发票、凭证等业务页面 |

- 所有页面通过普通 `<script>` 按顺序加载，没有前端构建工具、没有第三方图表库；柱状图、横条图、进度分段均为原生 HTML/CSS 实现。
- 页面通过 `fetch('/api/...')` 与后端通信，CSRF Token 统一注入请求头。
- 各文件之间存在少量跨文件函数调用（例如 `core.js` / `dashboard.js` 调用 `app.js` 中定义的业务弹窗函数），属于同一全局作用域下的协作关系。