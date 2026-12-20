# -*- coding: utf-8 -*-
import os
import sqlite3
import logging
import time
from datetime import datetime, timedelta
from flask import g, current_app

SCHEMA_SQL = """
-- schema 版本记录（P2-B1）：单行表，id 固定 1
CREATE TABLE IF NOT EXISTS schema_version (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    version INTEGER NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    real_name TEXT DEFAULT '',
    role TEXT NOT NULL DEFAULT 'staff',
    status INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS operation_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER, username TEXT DEFAULT '',
    action TEXT DEFAULT '', module TEXT DEFAULT '',
    detail TEXT DEFAULT '', ip TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    remark TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS warehouses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    wtype TEXT DEFAULT '正常仓',
    address TEXT DEFAULT '',
    remark TEXT DEFAULT '',
    status INTEGER DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category_id INTEGER,
    spec TEXT DEFAULT '',
    unit TEXT DEFAULT '个',
    barcode TEXT DEFAULT '',
    purchase_price INTEGER DEFAULT 0,
    sale_price INTEGER DEFAULT 0,
    cost_price INTEGER DEFAULT 0,
    stock INTEGER DEFAULT 0,
    safety_stock INTEGER DEFAULT 0,
    status INTEGER DEFAULT 1,
    remark TEXT DEFAULT '',
    image_path TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS product_stocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    warehouse_id INTEGER NOT NULL,
    stock INTEGER DEFAULT 0,
    UNIQUE(product_id, warehouse_id)
);
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    contact TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    address TEXT DEFAULT '',
    credit_limit INTEGER DEFAULT 0,
    level TEXT DEFAULT '普通',
    remark TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customer_follows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    content TEXT DEFAULT '',
    follower TEXT DEFAULT '',
    follow_date TEXT DEFAULT '',
    next_date TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    contact TEXT DEFAULT '', phone TEXT DEFAULT '',
    email TEXT DEFAULT '', address TEXT DEFAULT '',
    remark TEXT DEFAULT '', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL, gender TEXT DEFAULT '男',
    dept TEXT DEFAULT '', position TEXT DEFAULT '',
    phone TEXT DEFAULT '', email TEXT DEFAULT '',
    salary INTEGER DEFAULT 0,
    hire_date TEXT DEFAULT '',
    status INTEGER DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sales_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT NOT NULL UNIQUE,
    customer_id INTEGER NOT NULL,
    warehouse_id INTEGER,
    order_date TEXT NOT NULL,
    total_amount INTEGER DEFAULT 0,
    discount INTEGER DEFAULT 0,
    final_amount INTEGER DEFAULT 0,
    total_cost INTEGER DEFAULT 0,
    gross_profit INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT '待确认',
    remark TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sales_order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    price INTEGER DEFAULT 0,
    cost_price INTEGER DEFAULT 0,
    qty INTEGER DEFAULT 0,
    amount INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS purchase_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT NOT NULL UNIQUE,
    supplier_id INTEGER NOT NULL,
    warehouse_id INTEGER,
    order_date TEXT NOT NULL,
    total_amount INTEGER DEFAULT 0,
    discount INTEGER DEFAULT 0,
    final_amount INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT '待确认',
    remark TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchase_order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    price INTEGER DEFAULT 0,
    qty INTEGER DEFAULT 0,
    amount INTEGER DEFAULT 0,
    batch_no TEXT DEFAULT '',
    expire_date TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS receivables (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER, order_no TEXT DEFAULT '',
    customer_id INTEGER NOT NULL,
    amount INTEGER DEFAULT 0,
    received INTEGER DEFAULT 0,
    status TEXT DEFAULT '未收',
    due_date TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payables (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER, order_no TEXT DEFAULT '',
    supplier_id INTEGER NOT NULL,
    amount INTEGER DEFAULT 0,
    paid INTEGER DEFAULT 0,
    status TEXT DEFAULT '未付',
    due_date TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS receipts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_no TEXT NOT NULL UNIQUE,
    customer_id INTEGER NOT NULL,
    account_id INTEGER,
    amount INTEGER DEFAULT 0,
    method TEXT DEFAULT '银行转账',
    receipt_date TEXT NOT NULL,
    remark TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS receipt_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_id INTEGER NOT NULL,
    receivable_id INTEGER NOT NULL,
    amount INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_no TEXT NOT NULL UNIQUE,
    supplier_id INTEGER NOT NULL,
    account_id INTEGER,
    amount INTEGER DEFAULT 0,
    method TEXT DEFAULT '银行转账',
    payment_date TEXT NOT NULL,
    remark TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payment_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_id INTEGER NOT NULL,
    payable_id INTEGER NOT NULL,
    amount INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS fund_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    atype TEXT DEFAULT '银行',
    balance INTEGER DEFAULT 0,
    remark TEXT DEFAULT '',
    status INTEGER DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fund_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL,
    change_type TEXT DEFAULT '',
    amount INTEGER DEFAULT 0,
    before_balance INTEGER DEFAULT 0,
    after_balance INTEGER DEFAULT 0,
    ref_no TEXT DEFAULT '',
    remark TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stock_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    warehouse_id INTEGER,
    change_type TEXT NOT NULL,
    qty INTEGER DEFAULT 0,
    before_stock INTEGER DEFAULT 0,
    after_stock INTEGER DEFAULT 0,
    ref_no TEXT DEFAULT '',
    remark TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_so_customer ON sales_orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_po_supplier ON purchase_orders(supplier_id);
CREATE INDEX IF NOT EXISTS idx_rec_customer ON receivables(customer_id);
CREATE INDEX IF NOT EXISTS idx_log_product ON stock_logs(product_id);

-- 采购入库成本快照：确认入库时按明细记录入库前的库存与成本，取消已入库单时据此恢复 cost_price（P1-A1 / R20）
-- 登录失败持久化计数：按 IP + 用户名 记录失败次数与锁定截止时间（P1-C1 / R17）
-- P1-C2 / R23 高频查询组合索引
-- ↑ 以上 schema v2 变更统一定义在 SCHEMA_PATCHES[2]，并已拼接进本脚本（见文件下方）

CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_no TEXT NOT NULL,
    invoice_code TEXT DEFAULT '',
    invoice_type TEXT NOT NULL,          -- 进项 / 销项
    partner_type TEXT NOT NULL,          -- customer / supplier
    partner_id INTEGER,
    partner_name TEXT DEFAULT '',
    amount INTEGER DEFAULT 0,            -- 不含税金额（分）
    tax_rate REAL DEFAULT 13,            -- 税率 %
    tax_amount INTEGER DEFAULT 0,        -- 税额（分）
    total_amount INTEGER DEFAULT 0,      -- 价税合计（分）
    invoice_date TEXT NOT NULL,
    status TEXT DEFAULT '已开',          -- 未认证/已认证/已开/已作废
    related_order TEXT DEFAULT '',
    remark TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS account_mapping (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    biz_key TEXT NOT NULL UNIQUE,        -- sales_revenue 等
    code TEXT DEFAULT '',
    name TEXT DEFAULT '',
    direction TEXT DEFAULT '借',
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS vouchers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    voucher_no TEXT NOT NULL UNIQUE,
    voucher_date TEXT NOT NULL,
    biz_type TEXT DEFAULT '',
    biz_id INTEGER,
    summary TEXT DEFAULT '',
    entries_json TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS print_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    ttype TEXT NOT NULL,                 -- delivery / sales / purchase / statement
    company_name TEXT DEFAULT '',
    header_text TEXT DEFAULT '',
    footer_text TEXT DEFAULT '',
    is_default INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_invoice_type ON invoices(invoice_type);
CREATE INDEX IF NOT EXISTS idx_invoice_date ON invoices(invoice_date);

-- AI 接入配置（开关式占位：接入 API 后填写，未填写时系统使用内置规则摘要）
CREATE TABLE IF NOT EXISTS ai_settings (
    key TEXT PRIMARY KEY,
    value TEXT DEFAULT ''
);

-- AI 调用日志（记录每次 LLM 调用的类型/耗时/token/状态，用于成本统计与可观测性）
CREATE TABLE IF NOT EXISTS ai_call_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_type TEXT DEFAULT 'summary',   -- summary / parse_order / test / daily_brief
    status TEXT DEFAULT 'success',      -- success / failed / fallback / cached
    duration_ms INTEGER DEFAULT 0,
    prompt_tokens INTEGER DEFAULT 0,
    completion_tokens INTEGER DEFAULT 0,
    error_msg TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_ai_call_logs_created ON ai_call_logs(created_at);

-- ============================================================
-- 性能索引（S 级标准：高频查询字段全覆盖，大数据量下不卡）
-- ============================================================
CREATE INDEX IF NOT EXISTS idx_sales_orders_customer ON sales_orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_sales_orders_date ON sales_orders(order_date);
CREATE INDEX IF NOT EXISTS idx_sales_orders_status ON sales_orders(status);
CREATE INDEX IF NOT EXISTS idx_sales_orders_created ON sales_orders(created_at);
CREATE INDEX IF NOT EXISTS idx_sales_order_items_order ON sales_order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_sales_order_items_product ON sales_order_items(product_id);
CREATE INDEX IF NOT EXISTS idx_purchase_orders_supplier ON purchase_orders(supplier_id);
CREATE INDEX IF NOT EXISTS idx_purchase_orders_date ON purchase_orders(order_date);
CREATE INDEX IF NOT EXISTS idx_purchase_orders_status ON purchase_orders(status);
CREATE INDEX IF NOT EXISTS idx_purchase_order_items_order ON purchase_order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_purchase_order_items_product ON purchase_order_items(product_id);
CREATE INDEX IF NOT EXISTS idx_receivables_customer ON receivables(customer_id);
CREATE INDEX IF NOT EXISTS idx_receivables_status ON receivables(status);
CREATE INDEX IF NOT EXISTS idx_payables_supplier ON payables(supplier_id);
CREATE INDEX IF NOT EXISTS idx_payables_status ON payables(status);
CREATE INDEX IF NOT EXISTS idx_receipts_date ON receipts(receipt_date);
CREATE INDEX IF NOT EXISTS idx_payments_date ON payments(payment_date);
CREATE INDEX IF NOT EXISTS idx_stock_logs_product ON stock_logs(product_id);
CREATE INDEX IF NOT EXISTS idx_stock_logs_date ON stock_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_fund_logs_date ON fund_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_products_code ON products(code);
CREATE INDEX IF NOT EXISTS idx_products_status ON products(status);
CREATE INDEX IF NOT EXISTS idx_product_stocks_product ON product_stocks(product_id);
CREATE INDEX IF NOT EXISTS idx_customers_code ON customers(code);
CREATE INDEX IF NOT EXISTS idx_suppliers_code ON suppliers(code);
CREATE INDEX IF NOT EXISTS idx_operation_logs_created ON operation_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_invoices_type ON invoices(invoice_type);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices(status);
"""


# ============================================================
# schema 版本与幂等补丁（P2-B1 / R15）
# 约束：补丁只允许 CREATE TABLE / CREATE INDEX IF NOT EXISTS，以及 P12-C 的
#       ALTER TABLE ... ADD COLUMN（由 _ensure_schema_version 版本门控执行；
#       重复列错误静默跳过以保证新库/老库/重复启动幂等），不改历史数据、不删除任何对象。
# 版本 1 = P0/P1 之前的基础 schema；版本 2 = P1 新增两表 + 7 个组合索引；
# 版本 3 = P9 新增库存调拨/库存盘点 4 表 + 4 个索引（仅 CREATE IF NOT EXISTS，不改历史数据）；
# 版本 4 = P12-C products 增加 image_path（仅 ALTER TABLE ADD COLUMN，老库启动自动补列）。
# ============================================================
SCHEMA_VERSION = 4

SCHEMA_PATCHES = {
    2: [
        "CREATE TABLE IF NOT EXISTS purchase_cost_snapshots ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " order_id INTEGER NOT NULL,"
        " product_id INTEGER NOT NULL,"
        " old_stock INTEGER DEFAULT 0,"
        " old_cost INTEGER DEFAULT 0,"
        " qty INTEGER DEFAULT 0,"
        " price INTEGER DEFAULT 0,"
        " created_at TEXT NOT NULL)",
        "CREATE INDEX IF NOT EXISTS idx_purchase_cost_snapshots_order"
        " ON purchase_cost_snapshots(order_id)",
        "CREATE TABLE IF NOT EXISTS login_attempts ("
        " ip TEXT NOT NULL DEFAULT '',"
        " username TEXT NOT NULL DEFAULT '',"
        " fail_count INTEGER DEFAULT 0,"
        " locked_until REAL DEFAULT 0,"
        " updated_at TEXT DEFAULT '',"
        " PRIMARY KEY (ip, username))",
        "CREATE INDEX IF NOT EXISTS idx_receivables_status_due ON receivables(status, due_date)",
        "CREATE INDEX IF NOT EXISTS idx_payables_status_due ON payables(status, due_date)",
        "CREATE INDEX IF NOT EXISTS idx_fund_logs_account_created ON fund_logs(account_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_receipts_customer_date ON receipts(customer_id, receipt_date)",
        "CREATE INDEX IF NOT EXISTS idx_payments_supplier_date ON payments(supplier_id, payment_date)",
        "CREATE INDEX IF NOT EXISTS idx_receipt_items_receipt ON receipt_items(receipt_id)",
        "CREATE INDEX IF NOT EXISTS idx_payment_items_payment ON payment_items(payment_id)",
    ],
    # P9 schema v3：库存调拨 + 库存盘点（只允许 CREATE TABLE/INDEX IF NOT EXISTS）
    3: [
        "CREATE TABLE IF NOT EXISTS stock_transfers ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " transfer_no TEXT NOT NULL UNIQUE,"
        " from_warehouse_id INTEGER NOT NULL,"
        " to_warehouse_id INTEGER NOT NULL,"
        " status TEXT NOT NULL DEFAULT '待确认',"
        " remark TEXT DEFAULT '',"
        " created_by TEXT DEFAULT '',"
        " created_at TEXT NOT NULL,"
        " confirmed_at TEXT DEFAULT '')",
        "CREATE TABLE IF NOT EXISTS stock_transfer_items ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " transfer_id INTEGER NOT NULL,"
        " product_id INTEGER NOT NULL,"
        " qty INTEGER NOT NULL,"
        " created_at TEXT NOT NULL)",
        "CREATE INDEX IF NOT EXISTS idx_stock_transfer_items_transfer"
        " ON stock_transfer_items(transfer_id)",
        "CREATE INDEX IF NOT EXISTS idx_stock_transfer_items_product"
        " ON stock_transfer_items(product_id)",
        "CREATE TABLE IF NOT EXISTS stock_check_orders ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " check_no TEXT NOT NULL UNIQUE,"
        " warehouse_id INTEGER NOT NULL,"
        " status TEXT NOT NULL DEFAULT '待确认',"
        " remark TEXT DEFAULT '',"
        " created_by TEXT DEFAULT '',"
        " created_at TEXT NOT NULL,"
        " confirmed_at TEXT DEFAULT '')",
        "CREATE TABLE IF NOT EXISTS stock_check_items ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " check_id INTEGER NOT NULL,"
        " product_id INTEGER NOT NULL,"
        " system_qty INTEGER DEFAULT 0,"
        " actual_qty INTEGER DEFAULT 0,"
        " diff_qty INTEGER DEFAULT 0,"
        " created_at TEXT NOT NULL)",
        "CREATE INDEX IF NOT EXISTS idx_stock_check_items_check"
        " ON stock_check_items(check_id)",
        "CREATE INDEX IF NOT EXISTS idx_stock_check_items_product"
        " ON stock_check_items(product_id)",
    ],
    # P12-C schema v4：商品图片列（幂等 ALTER ADD COLUMN；老库启动自动补列）
    4: [
        "ALTER TABLE products ADD COLUMN image_path TEXT DEFAULT ''",
    ],
}

# 新库建表脚本 = 基础 schema + 全部非 ALTER 补丁（保证新建库与升级库结构一致）；
# ALTER 补丁只由 _ensure_schema_version 在版本门控内执行，避免重复建库时报 duplicate column。
SCHEMA_SQL = SCHEMA_SQL + '\n' + '\n'.join(
    stmt + ';' for _ver in sorted(SCHEMA_PATCHES) for stmt in SCHEMA_PATCHES[_ver]
    if not stmt.lstrip().upper().startswith('ALTER TABLE')) + '\n'


def get_ai_setting(key, default=''):
    """读取 AI 配置项"""
    try:
        db = get_db()
        row = db.execute("SELECT value FROM ai_settings WHERE key=?", (key,)).fetchone()
        return row['value'] if row else default
    except Exception:
        return default


def set_ai_setting(key, value):
    """写入 AI 配置项"""
    db = get_db()
    db.execute("INSERT INTO ai_settings (key,value) VALUES (?,?) "
               "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
    db.commit()


def now_str():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def today_str():
    return datetime.now().strftime('%Y-%m-%d')


def to_int(v, default=None):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def yuan_to_fen(v):
    try:
        return round(float(v) * 100)
    except (TypeError, ValueError):
        return 0


def fen_to_yuan(fen):
    return round((fen or 0) / 100.0, 2)


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(current_app.config['DB_PATH'])
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys = ON')
        # 写锁等待 5 秒再报错（P3-A1）：并发写时避免立即抛 database is locked；不改隔离级别与 journal_mode
        g.db.execute('PRAGMA busy_timeout = 5000')
    return g.db


def close_db(exc):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def log_op(action, module, detail=''):
    try:
        from flask import session, request
        db = get_db()
        db.execute(
            "INSERT INTO operation_logs (user_id, username, action, module, detail, ip, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (session.get('user_id'), session.get('username', ''),
             action, module, detail, request.remote_addr or '', now_str())
        )
        db.commit()
    except Exception:
        pass


def atomic_deduct_stock(db, product_id, warehouse_id, qty):
    """原子扣减库存（防超卖）"""
    cur = db.execute(
        "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?",
        (qty, product_id, qty)
    )
    if cur.rowcount == 0:
        return False
    if warehouse_id:
        cur2 = db.execute(
            "UPDATE product_stocks SET stock = stock - ? "
            "WHERE product_id = ? AND warehouse_id = ? AND stock >= ?",
            (qty, product_id, warehouse_id, qty)
        )
        if cur2.rowcount == 0:
            db.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (qty, product_id))
            return False
    return True


def atomic_add_stock(db, product_id, warehouse_id, qty):
    db.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (qty, product_id))
    if warehouse_id:
        ps = db.execute(
            "SELECT id FROM product_stocks WHERE product_id=? AND warehouse_id=?",
            (product_id, warehouse_id)
        ).fetchone()
        if ps:
            db.execute("UPDATE product_stocks SET stock = stock + ? WHERE id=?", (qty, ps['id']))
        else:
            db.execute(
                "INSERT INTO product_stocks (product_id, warehouse_id, stock) VALUES (?,?,?)",
                (product_id, warehouse_id, qty)
            )


def log_stock(db, product_id, warehouse_id, change_type, qty, ref_no='', remark=''):
    row = db.execute("SELECT stock FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        return
    before = row['stock'] or 0
    after = before + qty
    db.execute(
        "INSERT INTO stock_logs (product_id, warehouse_id, change_type, qty, "
        "before_stock, after_stock, ref_no, remark, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (product_id, warehouse_id, change_type, qty, before, after, ref_no, remark, now_str())
    )


def update_weighted_cost(db, product_id, in_qty, in_price_fen):
    p = db.execute("SELECT stock, cost_price FROM products WHERE id=?", (product_id,)).fetchone()
    if not p:
        return
    old_stock = max((p['stock'] or 0) - in_qty, 0)
    old_cost = p['cost_price'] or 0
    total_qty = old_stock + in_qty
    if total_qty <= 0:
        new_cost = in_price_fen
    else:
        new_cost = round((old_stock * old_cost + in_qty * in_price_fen) / total_qty)
    db.execute("UPDATE products SET cost_price=? WHERE id=?", (new_cost, product_id))


def log_fund(db, account_id, change_type, amount_fen, ref_no='', remark=''):
    acc = db.execute("SELECT * FROM fund_accounts WHERE id=?", (account_id,)).fetchone()
    if not acc:
        return None
    before = acc['balance'] or 0
    after = before + amount_fen
    if after < 0:
        return None
    db.execute("UPDATE fund_accounts SET balance=? WHERE id=?", (after, account_id))
    db.execute(
        "INSERT INTO fund_logs (account_id, change_type, amount, before_balance, "
        "after_balance, ref_no, remark, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (account_id, change_type, amount_fen, before, after, ref_no, remark, now_str())
    )
    return after


# 单号生成白名单：仅允许内部硬编码的表/列，杜绝 SQL 注入面
_NO_GEN_TABLES = {
    'sales_orders': 'order_no',
    'purchase_orders': 'order_no',
    'receipts': 'receipt_no',
    'payments': 'payment_no',
    'stock_transfers': 'transfer_no',
    'stock_check_orders': 'check_no',
}


def gen_no(db, prefix, table, col='order_no'):
    if table not in _NO_GEN_TABLES or _NO_GEN_TABLES[table] != col:
        raise ValueError('不支持的编号表/列：%s.%s' % (table, col))
    day = datetime.now().strftime('%Y%m%d')
    full = prefix + day
    row = db.execute(
        "SELECT %s AS n FROM %s WHERE %s LIKE ? ORDER BY %s DESC LIMIT 1" % (col, table, col, col),
        (full + '%',)
    ).fetchone()
    seq = 1
    if row and row['n']:
        try:
            seq = int(row['n'][len(full):]) + 1
        except ValueError:
            seq = 1
    return "%s%04d" % (full, seq)


def _ensure_schema_version(cur):
    """读取并在需要时升级 schema 版本（P2-B1）。只执行 SCHEMA_PATCHES 中的幂等语句。
    返回升级后的版本号。老库（无版本记录）视为版本 1，依次执行到当前版本。"""
    log = logging.getLogger(__name__)
    cur.execute(
        "CREATE TABLE IF NOT EXISTS schema_version ("
        "id INTEGER PRIMARY KEY CHECK (id = 1), version INTEGER NOT NULL, applied_at TEXT NOT NULL)")
    row = cur.execute("SELECT version FROM schema_version WHERE id=1").fetchone()
    if row is None:
        cur_ver = 1
    else:
        try:
            cur_ver = int(row['version'])
        except Exception:
            cur_ver = 1

    if cur_ver < SCHEMA_VERSION:
        for ver in range(cur_ver + 1, SCHEMA_VERSION + 1):
            for stmt in SCHEMA_PATCHES.get(ver, []):
                try:
                    # 幂等保护：ALTER ADD COLUMN 在列已存在时静默跳过（新库/重复启动）
                    if stmt.lstrip().upper().startswith('ALTER TABLE') and 'ADD COLUMN' in stmt.upper():
                        parts = stmt.split()
                        up = [x.upper() for x in parts]
                        tbl = parts[2] if len(parts) > 3 else ''
                        col = parts[up.index('COLUMN') + 1] if 'COLUMN' in up and up.index('COLUMN') + 1 < len(parts) else ''
                        if tbl and col:
                            cols = [r[1] for r in cur.execute("PRAGMA table_info(%s)" % tbl).fetchall()]
                            if col in cols:
                                continue
                    cur.execute(stmt)
                except sqlite3.Error as e:  # 单个补丁失败只告警，不阻塞启动
                    if 'duplicate column name' in str(e).lower():
                        continue
                    log.warning('schema 补丁 v%d 执行告警：%s', ver, e)
        if row is None:
            cur.execute("INSERT INTO schema_version (id, version, applied_at) VALUES (1,?,?)",
                        (SCHEMA_VERSION, now_str()))
        else:
            cur.execute("UPDATE schema_version SET version=?, applied_at=? WHERE id=1",
                        (SCHEMA_VERSION, now_str()))
        log.info('schema version: %d（补丁已执行，原版本 %d）', SCHEMA_VERSION, cur_ver)
    else:
        log.info('schema version: %d', cur_ver)
    return SCHEMA_VERSION


def _startup_selfcheck(cur):
    """启动只读自检（P2-B2）：库存双写一致性；异常只写日志，不阻塞启动"""
    log = logging.getLogger(__name__)
    try:
        n = cur.execute(
            "SELECT COUNT(*) FROM products p WHERE IFNULL(p.stock,0) != "
            "IFNULL((SELECT SUM(ps.stock) FROM product_stocks ps WHERE ps.product_id=p.id),0)"
        ).fetchone()[0]
        if n:
            log.warning('库存自检：%d 个商品总库存与分仓合计不一致，请查看工作台告警或 /api/stock/reconcile', n)
    except Exception as e:
        log.info('库存自检跳过：%s', e)


def _cleanup_login_attempts(cur):
    """启动清理（P4-B）：删除已过期锁定（locked_until < 现在）且 updated_at 超过 7 天的记录。
    未过期锁定、7 天内的失败记录一律保留；失败不阻塞启动。返回删除条数。"""
    log = logging.getLogger(__name__)
    try:
        now_ts = time.time()
        cutoff_text = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S')
        cur.execute(
            "DELETE FROM login_attempts WHERE IFNULL(locked_until, 0) < ? "
            "AND IFNULL(updated_at, '') != '' AND updated_at < ?",
            (now_ts, cutoff_text))
        n = cur.rowcount or 0
        if n > 0:
            log.info('login_attempts 清理：删除过期记录 %d 条', n)
        return n
    except Exception as e:
        log.info('login_attempts 清理跳过：%s', e)
        return 0


# 运行表增长提示阈值（P4-C）：超过只写 warning，不自动删除
RUNTIME_ROW_WARN = 50000
RUNTIME_ROW_TABLES = ('operation_logs', 'stock_logs', 'fund_logs', 'ai_call_logs', 'stock_transfers', 'stock_check_orders')
ARCHIVE_DIR_WARN_BYTES = 200 * 1024 * 1024  # 200MB


def _dir_size_bytes(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for fn in files:
            try:
                total += os.path.getsize(os.path.join(root, fn))
            except OSError:
                pass
    return total


def _startup_growth_check(cur):
    """启动只读增长提示（P4-C）：运行表行数、归档目录体积超过阈值只 warning，不删任何数据"""
    log = logging.getLogger(__name__)
    for t in RUNTIME_ROW_TABLES:
        try:
            n = cur.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
            if n and n > RUNTIME_ROW_WARN:
                log.warning('运行表增长提示：%s 已有 %d 行（阈值 %d），请管理员评估归档策略（系统不会自动删除）',
                            t, n, RUNTIME_ROW_WARN)
        except Exception:
            pass
    try:
        db_dir = os.path.dirname(current_app.config['DB_PATH']) or '.'
        for rel in (os.path.join('archive', 'backup-old'), os.path.join('dist', 'archive', 'backup-old')):
            d = os.path.join(db_dir, rel)
            if os.path.isdir(d):
                sz = _dir_size_bytes(d)
                if sz > ARCHIVE_DIR_WARN_BYTES:
                    log.warning('旧备份归档目录超过 200MB：%s（%.1f MB），请管理员手工清理（系统不会自动删除）',
                                rel.replace('\\', '/'), sz / 1024.0 / 1024.0)
    except Exception:
        pass


def begin_immediate(db):
    """在首次写之前开启写事务（P2-C2）。已处于事务中则跳过，不改全局隔离级别。
    SQLite 默认 deferred，先读后写并发时可能出现锁升级失败或丢更新。"""
    try:
        if not db.in_transaction:
            db.execute('BEGIN IMMEDIATE')
        return True
    except sqlite3.Error:
        return False


def insert_with_gen_no(db, prefix, table, col, insert_fn, attempts=3):
    """生成单号并插入，单号唯一冲突时重试（P2-C1）；其它异常原样抛出。
    insert_fn(no) 负责执行插入并返回自增主键。返回 (no, lastrowid)。"""
    last_err = None
    for _ in range(max(1, attempts)):
        no = gen_no(db, prefix, table, col)
        try:
            return no, insert_fn(no)
        except sqlite3.IntegrityError as e:
            last_err = e
            msg = str(e).lower()
            # 仅对单号唯一约束冲突重试；其它完整性错误立即抛出
            if col.lower() in msg or 'unique' in msg:
                continue
            raise
    raise last_err


def init_db():
    from werkzeug.security import generate_password_hash
    conn = sqlite3.connect(current_app.config['DB_PATH'])
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.executescript(SCHEMA_SQL)
    _ensure_schema_version(cur)

    if cur.execute("SELECT COUNT(*) AS c FROM users").fetchone()['c'] == 0:
        cur.execute(
            "INSERT INTO users (username,password,real_name,role,status,created_at) VALUES (?,?,?,?,?,?)",
            ('admin', generate_password_hash('admin123'), '系统管理员', 'admin', 1, now_str())
        )
    if cur.execute("SELECT COUNT(*) AS c FROM warehouses").fetchone()['c'] == 0:
        cur.executemany(
            "INSERT INTO warehouses (code,name,wtype,address,remark,status,created_at) VALUES (?,?,?,?,?,1,?)",
            [('WH01', '总仓', '正常仓', '总部', '主仓库', now_str()),
             ('WH02', '次品仓', '次品仓', '总部', '不良品仓', now_str())]
        )
    if cur.execute("SELECT COUNT(*) AS c FROM fund_accounts").fetchone()['c'] == 0:
        cur.executemany(
            "INSERT INTO fund_accounts (code,name,atype,balance,remark,status,created_at) VALUES (?,?,?,?,?,1,?)",
            [('ACC01', '工商银行基本户', '银行', 10000000, '公司基本户', now_str()),
             ('ACC02', '现金账户', '现金', 500000, '备用金', now_str())]
        )
    if cur.execute("SELECT COUNT(*) AS c FROM categories").fetchone()['c'] == 0:
        cur.executemany(
            "INSERT INTO categories (name,remark,created_at) VALUES (?,?,?)",
            [('办公用品', '耗材', now_str()),
             ('电子产品', '数码', now_str()),
             ('原材料', '生产', now_str()),
             ('其他', '', now_str())]
        )
    if cur.execute("SELECT COUNT(*) AS c FROM products").fetchone()['c'] == 0:
        prods = [
            ('P1001', 'A4复印纸 70g', 1, '500张/包', '包', '6901234500011', 1250, 1800, 1250, 50),
            ('P1002', '中性笔 0.5mm', 1, '12支/盒', '盒', '6901234500028', 800, 1500, 800, 30),
            ('P2001', '无线鼠标 2.4G', 2, '2.4G', '个', '6901234500042', 3500, 6900, 3500, 20),
            ('P2002', '机械键盘 87键', 2, '87键', '个', '6901234500059', 18000, 29900, 18000, 10),
            ('P3001', '冷轧钢板 1.0mm', 3, '1.0mm', '吨', '', 420000, 480000, 420000, 5),
        ]
        for p in prods:
            cur.execute(
                "INSERT INTO products (code,name,category_id,spec,unit,barcode,"
                "purchase_price,sale_price,cost_price,stock,safety_stock,status,remark,created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,0,?,1,'',?)",
                (p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8], p[9], now_str())
            )
            pid = cur.lastrowid
            cur.execute("INSERT INTO product_stocks (product_id,warehouse_id,stock) VALUES (?,?,0)", (pid, 1))
            cur.execute("UPDATE products SET stock=100 WHERE id=?", (pid,))
            cur.execute("UPDATE product_stocks SET stock=100 WHERE product_id=? AND warehouse_id=1", (pid,))
            cur.execute(
                "INSERT INTO stock_logs (product_id,warehouse_id,change_type,qty,"
                "before_stock,after_stock,ref_no,remark,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (pid, 1, '期初库存', 100, 0, 100, 'INIT', '系统初始化', now_str())
            )
    if cur.execute("SELECT COUNT(*) AS c FROM customers").fetchone()['c'] == 0:
        cur.executemany(
            "INSERT INTO customers (code,name,contact,phone,email,address,credit_limit,level,remark,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            [('C001', '杭州蓝天贸易', '张经理', '13800138001', 'zhang@lt.com', '杭州西湖区', 5000000, '金牌', '', now_str()),
             ('C002', '上海恒信科技', '李总', '13900139002', 'li@hx.com', '上海浦东', 3000000, '银牌', '', now_str())]
        )
    if cur.execute("SELECT COUNT(*) AS c FROM suppliers").fetchone()['c'] == 0:
        cur.executemany(
            "INSERT INTO suppliers (code,name,contact,phone,email,address,remark,created_at) VALUES (?,?,?,?,?,?,?,?)",
            [('S001', '宁波文具制造', '陈厂长', '13600136001', 'chen@nb.com', '宁波鄞州', '', now_str()),
             ('S002', '深圳华强电子', '刘经理', '13500135002', 'liu@hq.com', '深圳福田', '', now_str())]
        )
    # 默认会计科目映射
    if cur.execute("SELECT COUNT(*) AS c FROM account_mapping").fetchone()['c'] == 0:
        mappings = [
            ('sales_revenue', '6001', '主营业务收入', '贷'),
            ('receivable',    '1122', '应收账款',     '借'),
            ('sales_cost',    '6401', '主营业务成本', '借'),
            ('inventory',     '1405', '库存商品',     '贷'),
            ('payable',       '2202', '应付账款',     '贷'),
            ('bank',          '1002', '银行存款',     '借'),
            ('cash',          '1001', '库存现金',     '借'),
            ('tax_output',    '2221', '应交税费-销项税额', '贷'),
            ('tax_input',     '2221', '应交税费-进项税额', '借'),
        ]
        cur.executemany(
            "INSERT INTO account_mapping (biz_key, code, name, direction, updated_at) VALUES (?,?,?,?,?)",
            [(k, c, n, d, now_str()) for k, c, n, d in mappings]
        )

    # 默认打印模板
    if cur.execute("SELECT COUNT(*) AS c FROM print_templates").fetchone()['c'] == 0:
        cur.executemany(
            "INSERT INTO print_templates (name, ttype, company_name, header_text, footer_text, is_default, created_at) "
            "VALUES (?,?,?,?,?,1,?)",
            [('默认送货单', 'delivery', 'XX贸易有限公司', '送货单',
              '签收人：________  日期：________', now_str()),
             ('默认采购入库单', 'purchase', 'XX贸易有限公司', '采购入库单',
              '仓管：________  验收：________', now_str()),
             ('默认客户对账单', 'statement', 'XX贸易有限公司', '客户对账单',
              '盖章确认：________  日期：________', now_str())]
        )

    # 统一提交并关闭连接
    # 修复：此前 commit/close 误缩进在最后一个 if 内，当该表已有数据时
    #       （如二次启动），其余种子数据不会提交、连接也不会关闭。
    conn.commit()

    # 安全提示：若 admin 仍在使用初始口令，启动时写一条警告（不打印口令值，不改登录行为，不刷屏）
    try:
        from werkzeug.security import check_password_hash
        admin_row = cur.execute("SELECT password FROM users WHERE username='admin'").fetchone()
        if admin_row is not None and check_password_hash(admin_row['password'], 'admin123'):
            logging.getLogger(__name__).warning('管理员仍使用初始口令，请立即修改')
    except Exception:
        pass

    _startup_selfcheck(cur)
    if _cleanup_login_attempts(cur):
        conn.commit()
    _startup_growth_check(cur)

    conn.close()


def gen_voucher_no(db):
    """生成凭证号，例如 PZ202609290001"""
    day = datetime.now().strftime('%Y%m%d')
    full = 'PZ' + day
    row = db.execute(
        "SELECT voucher_no AS n FROM vouchers WHERE voucher_no LIKE ? ORDER BY voucher_no DESC LIMIT 1",
        (full + '%',)
    ).fetchone()
    seq = 1
    if row and row['n']:
        try:
            seq = int(row['n'][len(full):]) + 1
        except ValueError:
            seq = 1
    return "%s%04d" % (full, seq)


def get_account_map(db):
    """获取会计科目映射字典 {biz_key: {code, name, direction}}"""
    rows = db.execute("SELECT * FROM account_mapping").fetchall()
    return {r['biz_key']: {'code': r['code'], 'name': r['name'], 'direction': r['direction']} for r in rows}