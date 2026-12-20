# -*- coding: utf-8 -*-
"""安全：密码、CSRF、登录锁定、会话超时"""
import functools
import hmac
import hashlib
import os
import sqlite3
import time

from flask import session, request, jsonify, current_app, has_app_context

_fail_counter = {}


def _now_text():
    return time.strftime('%Y-%m-%d %H:%M:%S')


def _lock_params():
    try:
        return (int(current_app.config.get('MAX_LOGIN_FAILS', 5)),
                int(current_app.config.get('LOCKOUT_SECONDS', 300)))
    except Exception:
        return 5, 300


def _db_locked(ip, username):
    """读取 login_attempts 判定是否锁定（失败返回 None，由内存兜底）"""
    conn = None
    try:
        if not has_app_context():
            return None
        db_path = current_app.config.get('DB_PATH')
        if not db_path:
            return None
        conn = sqlite3.connect(db_path, timeout=5)
        row = conn.execute(
            "SELECT locked_until FROM login_attempts WHERE ip=? AND username=?",
            (ip, username)).fetchone()
        if not row:
            return False
        locked_until = row[0] or 0
        if locked_until > time.time():
            return True
        if locked_until:
            conn.execute("DELETE FROM login_attempts WHERE ip=? AND username=?", (ip, username))
            conn.commit()
        return False
    except Exception:
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def record_login_fail(ip, username=''):
    """记录一次登录失败：内存计数 + 持久化到 login_attempts（按 IP + 用户名）"""
    now = time.time()
    max_fails, lockout = _lock_params()
    key = (ip, username)
    info = _fail_counter.setdefault(key, {'count': 0, 'locked_until': 0})
    info['count'] += 1
    if info['count'] >= max_fails:
        info['locked_until'] = now + lockout
        info['count'] = 0

    conn = None
    try:
        if not has_app_context():
            return
        db_path = current_app.config.get('DB_PATH')
        if not db_path:
            return
        conn = sqlite3.connect(db_path, timeout=5)
        row = conn.execute(
            "SELECT fail_count, locked_until FROM login_attempts WHERE ip=? AND username=?",
            key).fetchone()
        fail_count = ((row[0] if row else 0) or 0) + 1
        locked_until = (row[1] if row else 0) or 0
        if fail_count >= max_fails:
            locked_until = now + lockout
            fail_count = 0
        conn.execute(
            "INSERT INTO login_attempts (ip, username, fail_count, locked_until, updated_at) "
            "VALUES (?,?,?,?,?) "
            "ON CONFLICT(ip, username) DO UPDATE SET fail_count=excluded.fail_count, "
            "locked_until=excluded.locked_until, updated_at=excluded.updated_at",
            (ip, username, fail_count, locked_until, _now_text()))
        conn.commit()
    except Exception:
        pass  # 持久化失败时保留内存兜底计数
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def is_locked(ip, username=''):
    """是否锁定：优先看 login_attempts 持久化记录，DB 不可用时用内存计数兜底"""
    db_locked = _db_locked(ip, username)
    if db_locked is True:
        return True
    info = _fail_counter.get((ip, username))
    if not info:
        return False
    if info['locked_until'] > time.time():
        return True
    if info['locked_until'] and info['locked_until'] <= time.time():
        _fail_counter.pop((ip, username), None)
    return False


def clear_login_fail(ip, username=''):
    """登录成功后清除该 IP + 用户名的失败记录"""
    _fail_counter.pop((ip, username), None)
    conn = None
    try:
        if not has_app_context():
            return
        db_path = current_app.config.get('DB_PATH')
        if not db_path:
            return
        conn = sqlite3.connect(db_path, timeout=5)
        conn.execute("DELETE FROM login_attempts WHERE ip=? AND username=?", (ip, username))
        conn.commit()
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def generate_csrf_token():
    if '_csrf' not in session:
        session['_csrf'] = hashlib.sha256(os.urandom(32)).hexdigest()
    return session['_csrf']


def validate_csrf():
    if request.method in ('GET', 'HEAD', 'OPTIONS'):
        return True
    token = request.headers.get('X-CSRF-Token') or (request.get_json(silent=True) or {}).get('_csrf')
    stored = session.get('_csrf')
    if not stored or not token:
        return False
    return hmac.compare_digest(str(stored), str(token))


def login_required(f):
    @functools.wraps(f)
    def wrapper(*a, **kw):
        if not session.get('user_id'):
            return jsonify({'code': 401, 'msg': '未登录', 'data': None})

        last = session.get('_last_active', 0)
        now = time.time()
        timeout = current_app.config.get('SESSION_TIMEOUT', 7200)
        if last and now - last > timeout:
            session.clear()
            return jsonify({'code': 401, 'msg': '会话已过期', 'data': None})
        session['_last_active'] = now

        if not validate_csrf():
            return jsonify({'code': 403, 'msg': 'CSRF Token 无效', 'data': None})

        return f(*a, **kw)
    return wrapper


def admin_required(f):
    @functools.wraps(f)
    def wrapper(*a, **kw):
        if session.get('role') != 'admin':
            return jsonify({'code': 403, 'msg': '无权限', 'data': None})
        return f(*a, **kw)
    return wrapper


# ==================== P15-A 预设角色与模块权限矩阵 ====================
# 预设角色：admin / staff 保持原行为（不进入白名单校验，敏感接口继续由 @admin_required 保护）；
# sales / purchase / warehouse / finance / viewer 走「HTTP 方法 + 路由规则」白名单，宁严勿宽：未列出即拒绝。
PRESET_ROLES = ('admin', 'staff', 'sales', 'purchase', 'warehouse', 'finance', 'viewer')
ROLE_LABELS = {
    'admin': '管理员', 'staff': '普通员工', 'sales': '销售', 'purchase': '采购',
    'warehouse': '仓管', 'finance': '财务', 'viewer': '只读',
}
MATRIX_ROLES = ('sales', 'purchase', 'warehouse', 'finance', 'viewer')

# 公共放行（任意状态：登录/登出/当前用户/CSRF/健康检查，登录态与 CSRF 由各接口自身校验）
_ROLE_PUBLIC = frozenset({
    ('POST', '/api/login'),
    ('POST', '/api/logout'),
    ('GET', '/api/current_user'),
    ('GET', '/api/csrf_token'),
    ('GET', '/api/health'),
})

# 5 个细分角色公共只读：
#   工作台/我的待办/通知中心/经营分析只读聚合/打印默认模板/基础资料只读查询（开单与列表页下拉依赖）/开放接口
_ROLE_COMMON = frozenset({
    ('GET', '/api/openapi'),
    ('GET', '/api/dashboard'),
    ('GET', '/api/my/todos'),
    ('GET', '/api/notifications'),
    ('GET', '/api/analytics/overview'),
    ('GET', '/api/analytics/smart'),
    ('GET', '/api/analytics/stock-health'),
    ('GET', '/api/analytics/sales-health'),
    ('GET', '/api/analytics/finance-health'),
    ('GET', '/api/analytics/stock-distribution'),
    ('GET', '/api/analytics/stock-turnover'),
    ('GET', '/api/print_templates/default/<string:ttype>'),
    ('GET', '/api/categories'),
    ('GET', '/api/warehouses'),
    ('GET', '/api/products'),
})

# 各细分角色专属白名单（不含公共只读；admin/staff 不在此表内，完全保持原有行为）
_ROLE_RULES = {
    # 销售：销售订单开单/确认/取消、客户与跟进、库存流水/应收只读、回款登记、基础资料只读
    'sales': frozenset({
        ('GET', '/api/customers'),
        ('POST', '/api/customers'),
        ('PUT', '/api/customers/<int:cid>'),
        ('GET', '/api/customers/<int:cid>/follows'),
        ('POST', '/api/customers/<int:cid>/follows'),
        ('GET', '/api/customers/<int:cid>/profile'),
        ('GET', '/api/sales_orders'),
        ('POST', '/api/sales_orders'),
        ('GET', '/api/sales_orders/<int:oid>'),
        ('GET', '/api/sales_orders/<int:oid>/full'),
        ('POST', '/api/sales_orders/<int:oid>/confirm'),
        ('POST', '/api/sales_orders/<int:oid>/cancel'),
        ('GET', '/api/stock_logs'),
        ('GET', '/api/receivables'),
        ('GET', '/api/receivables/aging'),
        ('GET', '/api/receipts'),
        ('POST', '/api/receipts'),
        # 登记回款需读取资金账户下拉（仅 GET，只读）
        ('GET', '/api/fund_accounts'),
    }),
    # 采购：采购订单开单/确认/取消、供应商、库存流水/应付只读、付款登记、基础资料只读
    'purchase': frozenset({
        ('GET', '/api/suppliers'),
        ('POST', '/api/suppliers'),
        ('PUT', '/api/suppliers/<int:sid>'),
        ('GET', '/api/suppliers/<int:sid>/profile'),
        ('GET', '/api/purchase_orders'),
        ('POST', '/api/purchase_orders'),
        ('GET', '/api/purchase_orders/<int:oid>'),
        ('GET', '/api/purchase_orders/<int:oid>/full'),
        ('POST', '/api/purchase_orders/<int:oid>/confirm'),
        ('POST', '/api/purchase_orders/<int:oid>/cancel'),
        ('GET', '/api/stock_logs'),
        ('GET', '/api/payables'),
        ('GET', '/api/payments'),
        ('POST', '/api/payments'),
        # 登记付款需读取资金账户下拉（仅 GET，只读）
        ('GET', '/api/fund_accounts'),
    }),
    # 仓管：调拨/盘点开单与确认取消、库存流水/补货建议/供应商比价只读；库存调整仍仅 admin
    'warehouse': frozenset({
        ('GET', '/api/stock_logs'),
        ('GET', '/api/replenish_suggest'),
        ('GET', '/api/supplier_compare/<int:pid>'),
        ('GET', '/api/stock_transfers'),
        ('POST', '/api/stock_transfers'),
        ('GET', '/api/stock_transfers/<int:oid>'),
        ('GET', '/api/stock_transfers/<int:oid>/full'),
        ('POST', '/api/stock_transfers/<int:oid>/confirm'),
        ('POST', '/api/stock_transfers/<int:oid>/cancel'),
        ('GET', '/api/stock_check_orders'),
        ('POST', '/api/stock_check_orders'),
        ('GET', '/api/stock_check_orders/<int:oid>'),
        ('GET', '/api/stock_check_orders/<int:oid>/full'),
        ('POST', '/api/stock_check_orders/<int:oid>/confirm'),
        ('POST', '/api/stock_check_orders/<int:oid>/cancel'),
    }),
    # 财务：应收应付/回款付款/资金/发票/对账/凭证/利润/科目映射；销售采购等仅只读；禁止红冲删除与资金账户写
    'finance': frozenset({
        ('GET', '/api/receivables'),
        ('GET', '/api/receivables/aging'),
        ('GET', '/api/payables'),
        ('GET', '/api/receipts'),
        ('POST', '/api/receipts'),
        ('GET', '/api/payments'),
        ('POST', '/api/payments'),
        ('GET', '/api/fund_accounts'),
        ('GET', '/api/fund_logs'),
        ('GET', '/api/invoices'),
        ('POST', '/api/invoices'),
        ('GET', '/api/invoices/<int:iid>'),
        ('PUT', '/api/invoices/<int:iid>'),
        ('GET', '/api/invoices/stats'),
        ('GET', '/api/statement/customer/<int:cid>'),
        ('GET', '/api/vouchers/generate'),
        ('GET', '/api/vouchers/export'),
        ('GET', '/api/profit_report'),
        ('GET', '/api/account_mapping'),
        ('GET', '/api/sales_orders'),
        ('GET', '/api/sales_orders/<int:oid>'),
        ('GET', '/api/sales_orders/<int:oid>/full'),
        ('GET', '/api/purchase_orders'),
        ('GET', '/api/purchase_orders/<int:oid>'),
        ('GET', '/api/purchase_orders/<int:oid>/full'),
        ('GET', '/api/customers'),
        ('GET', '/api/customers/<int:cid>/follows'),
        ('GET', '/api/customers/<int:cid>/profile'),
        ('GET', '/api/suppliers'),
        ('GET', '/api/suppliers/<int:sid>/profile'),
    }),
    # 只读：仅核心页面 GET（登录/登出/CSRF/health 除外，禁止所有写方法）
    'viewer': frozenset({
        ('GET', '/api/customers'),
        ('GET', '/api/customers/<int:cid>/follows'),
        ('GET', '/api/customers/<int:cid>/profile'),
        ('GET', '/api/suppliers'),
        ('GET', '/api/suppliers/<int:sid>/profile'),
        ('GET', '/api/stock_logs'),
        ('GET', '/api/replenish_suggest'),
        ('GET', '/api/supplier_compare/<int:pid>'),
        ('GET', '/api/stock_transfers'),
        ('GET', '/api/stock_transfers/<int:oid>'),
        ('GET', '/api/stock_transfers/<int:oid>/full'),
        ('GET', '/api/stock_check_orders'),
        ('GET', '/api/stock_check_orders/<int:oid>'),
        ('GET', '/api/stock_check_orders/<int:oid>/full'),
        ('GET', '/api/sales_orders'),
        ('GET', '/api/sales_orders/<int:oid>'),
        ('GET', '/api/sales_orders/<int:oid>/full'),
        ('GET', '/api/purchase_orders'),
        ('GET', '/api/purchase_orders/<int:oid>'),
        ('GET', '/api/purchase_orders/<int:oid>/full'),
        ('GET', '/api/receivables'),
        ('GET', '/api/receivables/aging'),
        ('GET', '/api/payables'),
        ('GET', '/api/receipts'),
        ('GET', '/api/payments'),
        ('GET', '/api/fund_accounts'),
        ('GET', '/api/fund_logs'),
        ('GET', '/api/invoices'),
        ('GET', '/api/invoices/<int:iid>'),
        ('GET', '/api/invoices/stats'),
        ('GET', '/api/statement/customer/<int:cid>'),
        ('GET', '/api/vouchers/generate'),
        ('GET', '/api/vouchers/export'),
        ('GET', '/api/account_mapping'),
        ('GET', '/api/profit_report'),
    }),
}

# CSV 导出（GET /api/export/<kind>）按角色限定可导出范围（P16-A 收口：选列 + 按归属过滤在 report.py 内实现）
# - sales：products(不含进价/成本) / customers / sales_orders(本人,不含毛利) / receivables(本人单据) / analytics(本人口径)
# - purchase：products(不含售价/成本) / suppliers / purchase_orders(本人) / payables(本人单据) / analytics(本人口径)
# - warehouse：products(仅编码/名称/规格/库存/安全库存) / stock_logs / analytics(数量口径)
# - finance：保持 8 类全量对账；viewer：仅 analytics 汇总口径；admin/staff 不受限（走既有 8 类全量 + stock_logs）
_EXPORT_KINDS = {
    'sales': ('products', 'customers', 'sales_orders', 'receivables', 'analytics'),
    'purchase': ('products', 'suppliers', 'purchase_orders', 'payables', 'analytics'),
    'warehouse': ('products', 'stock_logs', 'analytics'),
    'finance': ('products', 'customers', 'suppliers', 'sales_orders', 'purchase_orders', 'receivables', 'payables', 'analytics'),
    'viewer': ('analytics',),
}

_ROLE_ALLOW = {
    role: (_ROLE_PUBLIC | _ROLE_COMMON | _ROLE_RULES[role] | frozenset({('GET', '/api/export/<kind>')}))
    for role in MATRIX_ROLES
}


def role_matrix_summary():
    """返回最终生效的细分角色白名单（role -> 排序后的 'METHOD path' 列表），供冒烟与交付报告核对"""
    return {role: sorted('%s %s' % (m, p) for (m, p) in _ROLE_ALLOW[role]) for role in MATRIX_ROLES}


def check_role_permission():
    """P15-A：5 个细分预设角色的全局路径/方法白名单校验（由 app.before_request 调用）。

    返回 None 放行；否则返回统一 403 JSON 响应（HTTP 200，与既有 fail 约定一致）。
    - 非 /api/ 路径、未登录 / 未知角色、admin / staff：直接放行（admin/staff 行为完全不变）
    - 仅对 sales/purchase/warehouse/finance/viewer 生效：未列入白名单的 (方法, 路由规则) 一律拒绝
    """
    path = request.path or ''
    if not path.startswith('/api/'):
        return None
    if not session.get('user_id'):
        return None  # 未登录交给 login_required 返回 401
    role = session.get('role')
    if role in ('admin', 'staff'):
        return None  # admin/staff 行为完全不变
    rule = getattr(request, 'url_rule', None)
    rule_str = rule.rule if rule is not None else ''
    if role not in MATRIX_ROLES:
        # P16-A：已登录但角色非法/未知（如直改库写入的未知角色）→ 仅放行公共路由，其余一律 403
        if (request.method, rule_str) in _ROLE_PUBLIC:
            return None
        return jsonify({'code': 403, 'msg': '无权限', 'data': None})
    if (request.method, rule_str) not in _ROLE_ALLOW.get(role, frozenset()):
        return jsonify({'code': 403, 'msg': '无权限', 'data': None})
    if rule_str == '/api/export/<kind>':
        kind = (request.view_args or {}).get('kind', '')
        if kind not in _EXPORT_KINDS.get(role, ()):
            return jsonify({'code': 403, 'msg': '无权限', 'data': None})
    return None