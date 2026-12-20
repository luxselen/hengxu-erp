# 衡序 ERP（Hengxu ERP）

> 项目展示名：衡序 ERP（Hengxu ERP）；代码/旧说明保留历史名：ERP 企业资源管理系统。

面向中小企业的轻量业财一体 ERP：把进销存、库存、资金、发票、凭证导出与经营分析放在同一套本地系统里，支持单机桌面与局域网多人使用。

- **技术栈**：Python · Flask · SQLite · 原生 HTML/CSS/JS（无前端框架、无图表库、无 ORM）
- **当前规模**：约 36 张表 · 139 个 `/api/*` 接口 · 14 个蓝图 · 7 个角色 · 4 个运行依赖 · schema v4
- **运行形态**：Windows 桌面（pywebview / WebView2）或局域网服务器模式
- **AI 助手**：可选接入 OpenAI 兼容接口，仅做受控意图路由与摘要生成，失败自动回退规则

## 功能

- **基础资料**：商品（含图片）、商品分类、仓库、客户（含跟进记录）、供应商、员工
- **销售**：销售订单、确认出库、生成应收、毛利结算、取消
- **采购**：采购订单、确认入库、移动加权成本、采购成本快照、生成应付、取消
- **库存**：多仓库存、库存流水、库存调拨、库存盘点、补货建议、供应商比价、库存分布与周转
- **财务**：应收应付、回款/付款与核销/红冲、资金账户与资金日记账、客户对账单
- **发票与凭证**：进项/销项发票登记、会计凭证生成、金蝶 CSV 导出、科目映射
- **经营分析**：工作台（KPI / 近 6 月趋势 / 待办）、经营分析中心、通知中心、我的待办
- **系统能力**：角色权限矩阵、字段脱敏、CSV 导出、操作日志、备份恢复（脱敏备份 / 完整备份）、演示数据、打印模板与实时预览、帮助中心、开放接口清单（`/api/openapi`）
- **AI 助手**：经营摘要、自然语言问答（8 类白名单意图）、流式输出

## 角色与权限

| 角色 | 标识 | 可见范围（菜单） |
|---|---|---|
| 管理员 | `admin` | 全部菜单与接口 |
| 普通员工 | `staff` | 除系统管理类菜单（操作日志、数据导入、打印模板、备份恢复、用户管理、AI 设置、演示数据）外的全部业务菜单 |
| 销售 | `sales` | 工作台、经营分析、商品、客户、销售管理、库存流水、应收管理、回款单、开放接口；不显示成本与进价字段 |
| 采购 | `purchase` | 工作台、经营分析、商品、仓库、供应商、采购管理、库存流水、应付管理、付款单、开放接口；不显示售价与销售毛利 |
| 仓管 | `warehouse` | 工作台、商品、仓库、库存调拨、库存盘点、库存流水、开放接口；不显示价格字段 |
| 财务 | `finance` | 工作台、经营分析、商品、客户、供应商、销售、采购、应收、应付、回款、付款、资金账户、客户对账单、利润分析、发票、凭证、开放接口 |
| 只读 | `viewer` | 除系统管理与员工管理外的只读菜单；写接口统一拒绝 |

权限实现要点：

- 5 个细分角色（`sales` / `purchase` / `warehouse` / `finance` / `viewer`）在请求入口按「HTTP 方法 + 路径前缀」白名单校验，未命中返回业务码 `403`。
- 敏感字段按角色置空脱敏：商品价格/成本、客户与供应商联系方式、销售成本与毛利、采购单内嵌供应商联系方式；员工接口对细分角色统一拒绝。
- 我的待办、通知、角色化经营分析和 CSV 导出按创建人/跟进人做归属过滤。
- 这是**模块级白名单 + 字段脱敏 + 部分归属过滤**，不是统一的租户级或行级数据范围：列表/详情接口仍以模块级授权为主。

## 架构

```mermaid
flowchart TD
    A["入口 main.py<br/>桌面模式 pywebview / 服务器模式 Flask"] --> B["应用工厂 app/__init__.py<br/>create_app()"]
    B --> C["蓝图 app/blueprints/*<br/>14 个业务蓝图 · 统一挂载 /api"]
    C --> D["数据层 app/models.py<br/>SQLite · 36 表 · schema v4 · 事务与加权成本"]
    C --> E["受控 AI app/ai.py<br/>8 类白名单意图 + 规则回退"]
    C --> F["审计 / 演示 / 开放接口<br/>audit.py · demo.py · extras.py"]
    B --> G["前端 templates/index.html + app/static<br/>原生 HTML/CSS/JS · 10 个 JS 文件"]
    G -->|"fetch /api/*"| B
```

### 目录结构

```text
├─ main.py                 # 双模式入口（桌面 / 服务器）
├─ run_demo_server.py      # 演示库服务器模式
├─ seed_demo_data.py       # 一键演示数据脚本
├─ smoke_test.py           # 冒烟测试（使用临时数据库）
├─ requirements.txt        # 运行依赖
├─ requirements-dev.txt    # 打包依赖
├─ build.bat / 打包分发.bat / 启动服务.bat / 桌面启动.bat / 创建快捷方式.bat
├─ ERP系统.spec             # PyInstaller 规格文件
├─ 使用说明.txt
├─ 发版说明.txt / 部署清单.txt
├─ LICENSE
├─ app/
│  ├─ __init__.py          # 应用工厂 create_app()
│  ├─ config.py            # 配置与密钥加载
│  ├─ models.py            # 表结构、连接、事务、加权成本、schema 升级
│  ├─ security.py          # 密码、CSRF、登录锁定、角色白名单、导出矩阵
│  ├─ role_scope.py        # 字段脱敏与数据范围辅助
│  ├─ ai.py                # 受控 AI 层（摘要 / 意图分类 / 重试回退）
│  ├─ audit.py / demo.py / utils.py
│  ├─ blueprints/          # 14 个业务蓝图
│  └─ static/              # 原生 CSS + 10 个 JS 文件
└─ templates/index.html    # 单页骨架
```

## 快速开始（Windows）

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

首次启动会在项目目录自动创建 `erp.db` 与 `.erp_secret.key`（均已排除在版本控制之外），并初始化基础数据。`main.py` 默认进入桌面模式（依赖 Windows WebView2 运行时）。

### 服务器模式（局域网）

```powershell
$env:ERP_MODE = "server"
$env:ERP_PORT = "5000"
.\.venv\Scripts\python.exe main.py
```

也可以在命令行中执行：

```bat
set ERP_MODE=server
set ERP_PORT=5000
python main.py
```

启动后浏览器访问 `http://127.0.0.1:5000`，同一局域网的同事通过主机 IP 访问。`启动服务.bat` 与 `桌面启动.bat` 提供等价的快捷入口。

### 演示数据

```powershell
.\.venv\Scripts\python.exe seed_demo_data.py --db erp_demo.db
.\.venv\Scripts\python.exe run_demo_server.py
```

`run_demo_server.py` 固定读取项目根目录的 `erp_demo.db` 并监听 `127.0.0.1:5000`。演示数据为虚构样例，可随时通过 `seed_demo_data.py --clear` 还原。

## 测试

```powershell
.\.venv\Scripts\python.exe smoke_test.py
```

- 测试在系统临时目录创建全新数据库，**不读取、不修改 `erp.db`**。
- 覆盖登录/CSRF、基础资料、销售/采购确认与取消、回款/付款、红冲、发票、凭证、调拨盘点、导出、角色权限与字段脱敏、AI 状态等主流程。
- 运行前请先安装 `requirements.txt` 中的依赖。

## 打包

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
build.bat
```

- 默认生成 `dist\ERP系统.exe`（PyInstaller 单文件、窗口程序，不包含数据库与密钥）。
- `打包分发.bat` 可生成带 `使用说明.txt` 与安装/卸载脚本的 zip 分发包。
- 构建脚本为 GBK 编码、CRLF 换行，请勿转码；仓库不包含任何 exe / zip 构建产物。

## 数据与升级

- schema 版本常量为 `SCHEMA_VERSION = 4`，记录在 `schema_version` 表中。
- 启动时 `_ensure_schema_version()` 对旧库执行增量补丁：仅 `CREATE TABLE/INDEX IF NOT EXISTS` 与 `ALTER TABLE ... ADD COLUMN`，按版本顺序执行。
- 升级前请先备份 `erp.db`；仅支持向前升级，不提供回滚脚本。

## 安全说明

- 初始管理员账号为 `admin`；**默认初始口令见 `app/models.py` 初始化段，本文档不复述其值，首次部署必须修改**（登录后可在用户管理中修改）。
- 会话密钥来自环境变量 `ERP_SECRET_KEY`；未设置时首次启动自动生成并写入 `.erp_secret.key`。多人或正式使用建议显式设置 `ERP_SECRET_KEY`。
- 以下文件/目录**不会入库**，由 `.gitignore` 排除：`erp.db`、`erp_demo.db`、`*.db`、`*.backup`、`*.demo_backup`、`apikey.txt`、`*.key`、`.erp_secret.key`、`logs/`、`uploads/`、`archive/`、`dist/`、`packages/`、`build/`、`.venv/`。
- AI Key 保存在本地 `apikey.txt`（或 AI 设置页），不入库；“导出数据库”备份会自动清空 AI Key 字段，“导出完整备份”打包数据库与商品图片，不包含密钥、日志等敏感文件。
- 备份文件含经营数据，请妥善保管，不要公开分享或提交到代码仓库。
- 上传的商品图片在登录校验与文件名白名单校验后提供访问。
- 系统定位为单机 / 局域网工具，**不要直接暴露到公网**；如需远程访问，请自行在前方增加 VPN、反向代理、HTTPS 与访问控制。
- 已内置：登录失败锁定（同 IP + 用户名连续失败 5 次锁定 5 分钟）、会话超时、CSRF Token、Cookie `HttpOnly` + `SameSite=Lax`。
- AI 层只把用户问题（截断）发送给 LLM 做 8 类白名单意图分类，不发送业务表数据，LLM 不生成也不执行 SQL；不可用或输出非法时自动回退规则答案。

## 已知边界与未实现

- **运行形态**：单机桌面或局域网单机部署；SQLite 单文件数据库；无租户隔离、无 SSO/LDAP、无统一行级数据范围。
- **数据层**：无外键约束（由应用层保证）、无通用迁移框架 / Alembic、无读写分离、无分布式缓存。
- **业务**：退货、费用单、多单位、批次/库位、凭证审核与落库、审批流等尚未实现。
- **运维**：无自动定时备份（仅手动导出/备份恢复）、无远端 CI、无容器编排。
- **AI**：仅 8 类白名单意图（本月销售 / 回款 / 付款 / 毛利、逾期应收、低库存、库存查询、待确认单据）与规则回退；不做自动决策，不执行 LLM 生成的 SQL。
- **界面**：桌面模式依赖 Windows WebView2 运行时；移动端仅做基础响应式适配。

## 许可证

MIT License，详见 [LICENSE](LICENSE)。