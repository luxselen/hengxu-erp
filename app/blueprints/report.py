# -*- coding: utf-8 -*-
"""工作台 / 利润分析 / 操作日志"""
import time
from flask import Blueprint, request, Response, current_app, session, jsonify
from datetime import datetime, timedelta
from ..models import get_db
from ..security import login_required, admin_required, PRESET_ROLES
from ..utils import ok, fail, page_args

bp = Blueprint('report', __name__)

# 工作台进程内 TTL 缓存（P1-C2 / R23）：按 (角色, 数据库路径) 区分，5-10 秒过期
_DASHBOARD_CACHE = {}
_DASHBOARD_TTL = 8  # 秒


def invalidate_dashboard_cache():
    """清空工作台缓存（演示数据 seed/clear、备份恢复等批量变更后调用）"""
    _DASHBOARD_CACHE.clear()


def _six_month_keys():
    """返回含本月在内的近 6 个自然月（YYYY-MM，升序）"""
    now = datetime.now()
    y, m = now.year, now.month
    months = []
    for _ in range(6):
        months.append('%04d-%02d' % (y, m))
        m -= 1
        if m == 0:
            y -= 1
            m = 12
    return list(reversed(months))


def _build_trend_6m(db):
    """近 6 月销售/毛利/回款/订单数（dashboard 与 /analytics/sales-health 复用）"""
    months = _six_month_keys()
    trend_rows = db.execute(
        "SELECT substr(order_date,1,7) AS m, IFNULL(SUM(final_amount),0) AS s, "
        "IFNULL(SUM(gross_profit),0) AS g, COUNT(*) AS c FROM sales_orders "
        "WHERE status!='已取消' AND order_date>=? GROUP BY m ORDER BY m",
        (months[0] + '-01',)
    ).fetchall()
    trend_map = {r['m']: {'sales': r['s'] or 0, 'profit': r['g'] or 0, 'orders': r['c'] or 0}
                 for r in trend_rows}
    trend_rec_rows = db.execute(
        "SELECT substr(receipt_date,1,7) AS m, IFNULL(SUM(amount),0) AS v FROM receipts "
        "WHERE receipt_date>=? GROUP BY m", (months[0] + '-01',)
    ).fetchall()
    trend_rec_map = {r['m']: r['v'] or 0 for r in trend_rec_rows}
    return [{'month': m, 'sales': (trend_map.get(m) or {}).get('sales', 0),
             'profit': (trend_map.get(m) or {}).get('profit', 0),
             'receipt': trend_rec_map.get(m, 0),
             'orders': (trend_map.get(m) or {}).get('orders', 0)} for m in months]


@bp.route('/dashboard')
@login_required
def api_dashboard():
    """角色化工作台数据（数据收集见 collect_dashboard_data，供 AI 摘要复用）"""
    return ok(collect_dashboard_data())


def collect_dashboard_data():
    """收集工作台全部数据（KPI/待办/明细/趋势），前端与 AI 摘要共用；按角色 TTL 缓存"""
    from flask import session
    role = session.get('role', 'staff')
    cache_key = (role, current_app.config.get('DB_PATH', ''))
    now_ts = time.time()
    hit = _DASHBOARD_CACHE.get(cache_key)
    if hit and now_ts - hit[0] < _DASHBOARD_TTL:
        data = dict(hit[1])
        data['cached'] = True
        return data
    data = _collect_dashboard_fresh(role)
    data['cached'] = False
    _DASHBOARD_CACHE[cache_key] = (now_ts, dict(data))
    return data


def _collect_dashboard_fresh(role):
    db = get_db()
    today = datetime.now().strftime('%Y-%m-%d')
    month = datetime.now().strftime('%Y-%m')

    # ---- 核心 KPI ----
    today_row = db.execute(
        "SELECT IFNULL(SUM(final_amount),0) AS s, COUNT(*) AS c "
        "FROM sales_orders WHERE status!='已取消' AND order_date=?", (today,)
    ).fetchone()
    month_row = db.execute(
        "SELECT COUNT(*) AS c, IFNULL(SUM(final_amount),0) AS s, IFNULL(SUM(gross_profit),0) AS g "
        "FROM sales_orders WHERE status!='已取消' AND substr(order_date,1,7)=?", (month,)
    ).fetchone()
    rec_row = db.execute(
        "SELECT IFNULL(SUM(amount),0) AS v FROM receipts WHERE substr(receipt_date,1,7)=?", (month,)
    ).fetchone()
    pay_row = db.execute(
        "SELECT IFNULL(SUM(amount),0) AS v FROM payments WHERE substr(payment_date,1,7)=?", (month,)
    ).fetchone()
    ar = db.execute(
        "SELECT IFNULL(SUM(amount - received),0) AS v FROM receivables WHERE status!='已收完'"
    ).fetchone()['v'] or 0
    ap = db.execute(
        "SELECT IFNULL(SUM(amount - paid),0) AS v FROM payables WHERE status!='已付完'"
    ).fetchone()['v'] or 0
    fund_total = db.execute(
        "SELECT IFNULL(SUM(balance),0) AS v FROM fund_accounts WHERE status=1"
    ).fetchone()['v'] or 0

    # ---- 待办计数 ----
    low_stock_count = db.execute(
        "SELECT COUNT(*) AS c FROM products WHERE status=1 AND stock<=safety_stock"
    ).fetchone()['c']
    # 库存双写对账告警（只读）：总库存与分仓合计不一致的商品数
    stock_mismatch_count = db.execute(
        "SELECT COUNT(*) AS c FROM products p WHERE IFNULL(p.stock,0) != "
        "IFNULL((SELECT SUM(ps.stock) FROM product_stocks ps WHERE ps.product_id=p.id),0)"
    ).fetchone()['c']
    pending_sales_count = db.execute(
        "SELECT COUNT(*) AS c FROM sales_orders WHERE status='待确认'"
    ).fetchone()['c']
    pending_purchase_count = db.execute(
        "SELECT COUNT(*) AS c FROM purchase_orders WHERE status='待确认'"
    ).fetchone()['c']
    overdue_ar_row = db.execute(
        "SELECT COUNT(*) AS c, IFNULL(SUM(amount-received),0) AS v FROM receivables "
        "WHERE status!='已收完' AND amount>received AND due_date<?", (today,)
    ).fetchone()
    overdue_ap_row = db.execute(
        "SELECT COUNT(*) AS c, IFNULL(SUM(amount-paid),0) AS v FROM payables "
        "WHERE status!='已付完' AND amount>paid AND due_date<?", (today,)
    ).fetchone()

    # ---- 明细列表 ----
    low_stock = db.execute(
        "SELECT id, code, name, stock, safety_stock, unit FROM products "
        "WHERE status=1 AND stock<=safety_stock "
        "ORDER BY (stock - safety_stock) ASC LIMIT 10"
    ).fetchall()

    overdue_receivables = db.execute(
        "SELECT r.order_no, c.name AS customer_name, r.amount, r.received, r.due_date "
        "FROM receivables r LEFT JOIN customers c ON c.id=r.customer_id "
        "WHERE r.status!='已收完' AND r.amount>r.received AND r.due_date<? "
        "ORDER BY r.due_date ASC LIMIT 8", (today,)
    ).fetchall()
    today_dt = datetime.now().date()
    overdue_ar_list = []
    for r in overdue_receivables:
        try:
            days = (today_dt - datetime.strptime(r['due_date'], '%Y-%m-%d').date()).days
        except Exception:
            days = 0
        overdue_ar_list.append({
            'order_no': r['order_no'], 'customer_name': r['customer_name'] or '-',
            'amount': r['amount'] or 0, 'received': r['received'] or 0,
            'balance': (r['amount'] or 0) - (r['received'] or 0),
            'due_date': r['due_date'], 'days': days
        })

    pending_sales = db.execute(
        "SELECT o.id, o.order_no, o.order_date, o.final_amount, c.name AS customer_name "
        "FROM sales_orders o LEFT JOIN customers c ON c.id=o.customer_id "
        "WHERE o.status='待确认' ORDER BY o.id DESC LIMIT 6"
    ).fetchall()
    pending_purchase = db.execute(
        "SELECT o.id, o.order_no, o.order_date, o.final_amount, s.name AS supplier_name "
        "FROM purchase_orders o LEFT JOIN suppliers s ON s.id=o.supplier_id "
        "WHERE o.status='待确认' ORDER BY o.id DESC LIMIT 6"
    ).fetchall()

    recent_orders = db.execute(
        "SELECT o.id, o.order_no, o.order_date, o.final_amount, o.status, c.name AS customer_name "
        "FROM sales_orders o LEFT JOIN customers c ON c.id=o.customer_id "
        "ORDER BY o.id DESC LIMIT 8"
    ).fetchall()

    recent_fund_logs = db.execute(
        "SELECT f.change_type, f.amount, f.ref_no, f.created_at, a.name AS account_name "
        "FROM fund_logs f LEFT JOIN fund_accounts a ON a.id=f.account_id "
        "ORDER BY f.id DESC LIMIT 6"
    ).fetchall()

    # ---- 近 6 月销售趋势（P12-D：抽为共享 helper，满足精确自然月口径） ----
    trend = _build_trend_6m(db)

    # P11-B：客户待跟进优先取 customer_follows 最新一条的 next_date <= 今天；
    # 该客户无任何跟进记录时，兼容旧 customers.remark LIKE '最近跟进：%' 解析回退（不改历史 remark）。
    follow_up_count = db.execute(
        "SELECT COUNT(*) AS c FROM customers c WHERE "
        "((SELECT COUNT(*) FROM customer_follows f WHERE f.customer_id=c.id) > 0 AND "
        " COALESCE((SELECT f.next_date FROM customer_follows f WHERE f.customer_id=c.id "
        "           ORDER BY f.follow_date DESC, f.id DESC LIMIT 1), '') != '' AND "
        " (SELECT f.next_date FROM customer_follows f WHERE f.customer_id=c.id "
        "  ORDER BY f.follow_date DESC, f.id DESC LIMIT 1) <= ?) "
        "OR ((SELECT COUNT(*) FROM customer_follows f WHERE f.customer_id=c.id) = 0 "
        "    AND c.remark LIKE '最近跟进：%')",
        (today,)
    ).fetchone()['c'] or 0

    return {
        'role': role,
        'kpi': {
            'today_sales': today_row['s'] or 0,
            'today_order_count': today_row['c'] or 0,
            'month_order_count': month_row['c'] or 0,
            'month_sales_amount': month_row['s'] or 0,
            'month_gross_profit': month_row['g'] or 0,
            'month_receipt': rec_row['v'] or 0,
            'month_payment': pay_row['v'] or 0,
            'ar_balance': ar,
            'ap_balance': ap,
            'fund_total': fund_total,
        },
        'alerts': {
            'low_stock_count': low_stock_count,
            'stock_mismatch_count': stock_mismatch_count,
            'pending_sales_count': pending_sales_count,
            'pending_purchase_count': pending_purchase_count,
            'overdue_ar_count': overdue_ar_row['c'] or 0,
            'overdue_ar_amount': overdue_ar_row['v'] or 0,
            'overdue_ap_count': overdue_ap_row['c'] or 0,
            'overdue_ap_amount': overdue_ap_row['v'] or 0,
            'follow_up_count': follow_up_count,
        },
        'low_stock': [dict(r) for r in low_stock],
        'overdue_receivables': overdue_ar_list,
        'pending_sales': [dict(r) for r in pending_sales],
        'pending_purchase': [dict(r) for r in pending_purchase],
        'recent_orders': [dict(r) for r in recent_orders],
        'recent_fund_logs': [dict(r) for r in recent_fund_logs],
        'trend': trend,
    }


@bp.route('/my/todos')
@login_required
def api_my_todos():
    """P14-D 角色化“我的待办”（只读）：管理员看全局，业务员看与本人可归属相关的待办"""
    from flask import session
    db = get_db()
    role = session.get('role', 'staff')
    me = session.get('real_name') or session.get('username') or ''
    today = datetime.now().strftime('%Y-%m-%d')
    month = datetime.now().strftime('%Y-%m')
    todos = []
    if role == 'admin':
        a = (_collect_dashboard_fresh('admin') or {}).get('alerts') or {}
        if (a.get('overdue_ar_count') or 0) > 0:
            todos.append({'sev': 'emergency', 'tag': '紧急',
                          'title': '%d 笔应收已逾期' % a['overdue_ar_count'],
                          'meta': '合计 %s，请尽快跟进回款' % _fmt_money(a.get('overdue_ar_amount')),
                          'nav': 'receivables', 'params': {'overdue': 1}})
        if (a.get('low_stock_count') or 0) > 0:
            todos.append({'sev': 'important', 'tag': '重要',
                          'title': '%d 个商品低于安全库存' % a['low_stock_count'],
                          'meta': '建议及时补货，避免缺货', 'nav': 'products', 'params': {'lowStock': 1}})
        if (a.get('pending_sales_count') or 0) > 0:
            todos.append({'sev': 'important', 'tag': '重要',
                          'title': '%d 张销售单待确认出库' % a['pending_sales_count'],
                          'meta': '确认后扣减库存并生成应收', 'nav': 'sales', 'params': {'status': '待确认'}})
        if (a.get('pending_purchase_count') or 0) > 0:
            todos.append({'sev': 'tip', 'tag': '提示',
                          'title': '%d 张采购单待确认入库' % a['pending_purchase_count'],
                          'meta': '确认后更新库存与加权成本', 'nav': 'purchase', 'params': {'status': '待确认'}})
        if (a.get('overdue_ap_count') or 0) > 0:
            todos.append({'sev': 'tip', 'tag': '提示',
                          'title': '%d 笔应付已逾期' % a['overdue_ap_count'],
                          'meta': '合计 %s，请安排付款计划' % _fmt_money(a.get('overdue_ap_amount')),
                          'nav': 'payables'})
        if (a.get('follow_up_count') or 0) > 0:
            todos.append({'sev': 'important', 'tag': '重要',
                          'title': '%d 个客户待跟进' % a['follow_up_count'],
                          'meta': '建议电话回访或微信跟进，推进复购', 'nav': 'customers'})
        return ok({'role': 'admin', 'scope': 'global', 'owner': me, 'basis': '全局待办（管理员视角）',
                   'todos': todos})
    if role in ('sales', 'purchase', 'warehouse', 'finance', 'viewer'):
        return _my_todos_preset(db, role, me, today, month)
    # ---- 业务员：按可归属字段（单据 created_by / 跟进 follower）统计 ----
    ps = db.execute("SELECT COUNT(*) AS c FROM sales_orders WHERE created_by=? AND status='待确认'", (me,)).fetchone()['c']
    if ps > 0:
        todos.append({'sev': 'important', 'tag': '待确认',
                      'title': '你创建的 %d 张销售单待确认' % ps,
                      'meta': '确认后扣减库存并生成应收', 'nav': 'sales', 'params': {'status': '待确认'}})
    pp = db.execute("SELECT COUNT(*) AS c FROM purchase_orders WHERE created_by=? AND status='待确认'", (me,)).fetchone()['c']
    if pp > 0:
        todos.append({'sev': 'important', 'tag': '待确认',
                      'title': '你创建的 %d 张采购单待确认' % pp,
                      'meta': '确认后更新库存与加权成本', 'nav': 'purchase', 'params': {'status': '待确认'}})
    ar = db.execute(
        "SELECT COUNT(*) AS c, IFNULL(SUM(r.amount - r.received), 0) AS v FROM receivables r "
        "JOIN sales_orders o ON o.id = r.order_id "
        "WHERE o.created_by=? AND o.status='已出库' AND r.status!='已收完'", (me,)).fetchone()
    if ar['c']:
        todos.append({'sev': 'important', 'tag': '待收款',
                      'title': '本月经你开出的 %d 笔应收待收款' % ar['c'],
                      'meta': '合计 %s，点击查看应收明细' % _fmt_money(ar['v']),
                      'nav': 'receivables'})
    fs = db.execute(
        "SELECT COUNT(*) AS c FROM customer_follows WHERE follower=? AND next_date!='' AND next_date<=?",
        (me, today)).fetchone()['c']
    if fs > 0:
        todos.append({'sev': 'tip', 'tag': '跟进',
                      'title': '%d 个客户跟进已到期' % fs,
                      'meta': '按跟进人=你归属，点击客户管理查看', 'nav': 'customers'})
    low = db.execute("SELECT COUNT(*) AS c FROM products WHERE status=1 AND IFNULL(stock,0)<=IFNULL(safety_stock,0)").fetchone()['c']
    if low > 0:
        todos.append({'sev': 'tip', 'tag': '只读提示',
                      'title': '%d 个商品低于安全库存' % low,
                      'meta': '仅提示，补货由管理员/采购处理', 'nav': 'products', 'params': {'lowStock': 1}})
    mine = db.execute("SELECT COUNT(*) AS c FROM sales_orders WHERE created_by=? AND substr(order_date,1,7)=?",
                      (me, month)).fetchone()['c']
    if mine > 0:
        todos.append({'sev': 'tip', 'tag': '本月',
                      'title': '本月你已创建 %d 张销售单' % mine,
                      'meta': '可到销售订单查看状态与回款进度', 'nav': 'sales'})
    return ok({'role': 'staff', 'scope': 'self', 'owner': me,
               'basis': '按现有可归属字段统计：单据 created_by、跟进 follower',
               'todos': todos})


def _fmt_money(fen):
    """分转元展示串（仅用于待办文案，不参与计算）"""
    return '¥%.2f' % ((fen or 0) / 100.0)


def _my_todos_preset(db, role, me, today, month):
    """P15-A：5 个细分预设角色的“我的待办”（只读聚合；归属口径与 staff 一致：created_by / follower）"""
    todos = []
    low = db.execute("SELECT COUNT(*) AS c FROM products WHERE status=1 AND IFNULL(stock,0)<=IFNULL(safety_stock,0)").fetchone()['c']
    if role == 'sales':
        ps = db.execute("SELECT COUNT(*) AS c FROM sales_orders WHERE created_by=? AND status='待确认'", (me,)).fetchone()['c']
        if ps > 0:
            todos.append({'sev': 'important', 'tag': '待确认', 'title': '你创建的 %d 张销售单待确认' % ps,
                          'meta': '确认后扣减库存并生成应收', 'nav': 'sales', 'params': {'status': '待确认'}})
        ar = db.execute(
            "SELECT COUNT(*) AS c, IFNULL(SUM(r.amount - r.received), 0) AS v FROM receivables r "
            "JOIN sales_orders o ON o.id = r.order_id "
            "WHERE o.created_by=? AND o.status='已出库' AND r.status!='已收完'", (me,)).fetchone()
        if ar['c']:
            todos.append({'sev': 'important', 'tag': '待收款', 'title': '%d 笔应收待收款（你创建的销售单）' % ar['c'],
                          'meta': '合计 %s，点击查看应收明细' % _fmt_money(ar['v']), 'nav': 'receivables'})
        fs = db.execute(
            "SELECT COUNT(*) AS c FROM customer_follows WHERE follower=? AND next_date!='' AND next_date<=?",
            (me, today)).fetchone()['c']
        if fs > 0:
            todos.append({'sev': 'tip', 'tag': '跟进', 'title': '%d 个客户跟进已到期' % fs,
                          'meta': '按跟进人=你归属，点击客户管理查看', 'nav': 'customers', 'params': {'follow': 1}})
        mine = db.execute("SELECT COUNT(*) AS c FROM sales_orders WHERE created_by=? AND substr(order_date,1,7)=?",
                          (me, month)).fetchone()['c']
        if mine > 0:
            todos.append({'sev': 'tip', 'tag': '本月', 'title': '本月你已创建 %d 张销售单' % mine,
                          'meta': '可到销售订单查看状态与回款进度', 'nav': 'sales'})
        basis = '按现有可归属字段统计：销售单 created_by、客户跟进 follower（follower 按姓名/账号文本匹配，重名时只匹配当前用户，不做跨用户合并）；created_by 为空的历史单据记为“未归属”，不计入本人统计'
    elif role == 'purchase':
        pp = db.execute("SELECT COUNT(*) AS c FROM purchase_orders WHERE created_by=? AND status='待确认'", (me,)).fetchone()['c']
        if pp > 0:
            todos.append({'sev': 'important', 'tag': '待确认', 'title': '你创建的 %d 张采购单待确认' % pp,
                          'meta': '确认后更新库存与加权成本', 'nav': 'purchase', 'params': {'status': '待确认'}})
        ap = db.execute(
            "SELECT COUNT(*) AS c, IFNULL(SUM(p.amount - p.paid), 0) AS v FROM payables p "
            "JOIN purchase_orders o ON o.id = p.order_id "
            "WHERE o.created_by=? AND o.status='已入库' AND p.status!='已付完'", (me,)).fetchone()
        if ap['c']:
            todos.append({'sev': 'important', 'tag': '待付款', 'title': '%d 笔应付待付款（你创建的采购单）' % ap['c'],
                          'meta': '合计 %s，点击查看应付明细' % _fmt_money(ap['v']), 'nav': 'payables'})
        mine = db.execute("SELECT COUNT(*) AS c FROM purchase_orders WHERE created_by=? AND substr(order_date,1,7)=?",
                          (me, month)).fetchone()['c']
        if mine > 0:
            todos.append({'sev': 'tip', 'tag': '本月', 'title': '本月你已创建 %d 张采购单' % mine,
                          'meta': '可到采购订单查看入库进度', 'nav': 'purchase'})
        basis = '按现有可归属字段统计：采购单 created_by；created_by 为空的历史单据记为“未归属”，不计入本人统计'
    elif role == 'warehouse':
        tr = db.execute("SELECT COUNT(*) AS c FROM stock_transfers WHERE created_by=? AND status='待确认'", (me,)).fetchone()['c']
        if tr > 0:
            todos.append({'sev': 'important', 'tag': '待确认', 'title': '你创建的 %d 张调拨单待确认' % tr,
                          'meta': '确认后迁移分仓库存并写库存流水', 'nav': 'stock_transfers', 'params': {'status': '待确认'}})
        ck = db.execute("SELECT COUNT(*) AS c FROM stock_check_orders WHERE created_by=? AND status='待确认'", (me,)).fetchone()['c']
        if ck > 0:
            todos.append({'sev': 'important', 'tag': '待确认', 'title': '你创建的 %d 张盘点单待确认' % ck,
                          'meta': '确认后按差异盘盈/盘亏写库存流水', 'nav': 'stock_check', 'params': {'status': '待确认'}})
        basis = '按现有可归属字段统计：调拨单/盘点单 created_by；created_by 为空的历史单据记为“未归属”，不计入本人统计'
    elif role == 'finance':
        ar = db.execute("SELECT COUNT(*) AS c, IFNULL(SUM(amount-received),0) AS v FROM receivables "
                        "WHERE status!='已收完' AND amount>received AND due_date<?", (today,)).fetchone()
        if ar['c']:
            todos.append({'sev': 'emergency', 'tag': '紧急', 'title': '%d 笔应收已逾期' % ar['c'],
                          'meta': '合计 %s，请尽快跟进回款' % _fmt_money(ar['v']), 'nav': 'receivables', 'params': {'overdue': 1}})
        ap = db.execute("SELECT COUNT(*) AS c, IFNULL(SUM(amount-paid),0) AS v FROM payables "
                        "WHERE status!='已付完' AND amount>paid AND due_date<?", (today,)).fetchone()
        if ap['c']:
            todos.append({'sev': 'tip', 'tag': '提示', 'title': '%d 笔应付已逾期' % ap['c'],
                          'meta': '合计 %s，请安排付款计划' % _fmt_money(ap['v']), 'nav': 'payables', 'params': {'overdue': 1}})
        rc_open = db.execute("SELECT COUNT(*) AS c, IFNULL(SUM(amount-received),0) AS v FROM receivables "
                             "WHERE status!='已收完' AND IFNULL(amount,0)>IFNULL(received,0)").fetchone()
        if rc_open['c']:
            todos.append({'sev': 'tip', 'tag': '待回款', 'title': '%d 笔应收待回款' % rc_open['c'],
                          'meta': '合计 %s，点击查看应收明细' % _fmt_money(rc_open['v']), 'nav': 'receivables'})
        ap_open = db.execute("SELECT COUNT(*) AS c, IFNULL(SUM(amount-paid),0) AS v FROM payables "
                             "WHERE status!='已付完' AND IFNULL(amount,0)>IFNULL(paid,0)").fetchone()
        if ap_open['c']:
            todos.append({'sev': 'tip', 'tag': '待付款', 'title': '%d 笔应付待付款' % ap_open['c'],
                          'meta': '合计 %s，点击查看应付明细' % _fmt_money(ap_open['v']), 'nav': 'payables'})
        basis = '财务视角：应收/应付逾期与待回款/待付款汇总（只读；不含员工薪资/用户）'
    else:  # viewer
        basis = '只读账号：仅查看数据，无待办操作'
    if role in ('sales', 'purchase', 'warehouse') and low > 0:
        todos.append({'sev': 'tip', 'tag': '只读提示', 'title': '%d 个商品低于安全库存' % low,
                      'meta': '仅提示，可到商品管理查看低库存（不含库存金额）', 'nav': 'products', 'params': {'lowStock': 1}})
    resp = {'role': role, 'scope': 'none' if role == 'viewer' else 'self', 'owner': me,
            'basis': basis, 'todos': todos}
    if role in ('sales', 'purchase', 'warehouse'):
        resp['unattributed'] = _unattributed_counts(db, role)
    return ok(resp)


@bp.route('/notifications')
@login_required
def api_notifications():
    """P15-B：通知中心（实时只读，不落库；按会话角色计算可见项，无权限项不返回）。

    返回 {items:[{type,title,count,amount,severity,link_page,link_params}], total}：
      - amount 单位元（分转元，保留 2 位）；count 为笔数/张数/个数
      - link_page / link_params 为前端 navigate() 目标页与一次性筛选参数（复用现有页面）
      - 不返回客户电话、员工薪资、任何 key；无数据时 items=[]、total=0
    角色可见范围：
      - 逾期应收：admin/staff/finance 全部；sales 仅自己 created_by 销售单产生的应收
      - 待确认销售：admin/staff 全部；sales 仅自己 created_by
      - 待确认采购：admin/staff 全部；purchase 仅自己 created_by
      - 低库存：admin/staff/warehouse/purchase/sales 只读提示（viewer 不返回）
      - 应付逾期：admin/staff/finance 全部；purchase 仅本人 created_by 采购单产生的应付（P16-C）
      - 客户待跟进：admin/staff 全部；sales 仅跟进人=本人
      - 待确认调拨/盘点：仅 warehouse 本人 created_by（金额固定 0）；应收/应付待回款/待付款汇总：仅 finance（P16-C）
      - sales/purchase/warehouse 额外返回 unattributed 计数（created_by 为空 → 未归属，不计入本人统计）
    """
    from flask import session
    db = get_db()
    role = session.get('role', 'staff')
    me = session.get('real_name') or session.get('username') or ''
    today = datetime.now().strftime('%Y-%m-%d')
    items = []

    def add(t, title, count, amount_fen, severity, page, params=None):
        if not count:
            return
        items.append({'type': t, 'title': title, 'count': int(count),
                      'amount': round((amount_fen or 0) / 100.0, 2),
                      'severity': severity, 'link_page': page, 'link_params': params or {}})

    # 1) 逾期应收（未收完、尚有余额、已过到期日）
    if role in ('admin', 'staff', 'finance', 'sales'):
        sql = ("SELECT COUNT(*) AS c, IFNULL(SUM(r.amount - r.received), 0) AS v "
               "FROM receivables r JOIN sales_orders o ON o.id = r.order_id "
               "WHERE r.amount > r.received AND IFNULL(r.due_date,'')!='' AND r.due_date < ?")
        args = [today]
        if role == 'sales':
            sql += " AND o.created_by = ?"
            args.append(me)
        r_ = db.execute(sql, args).fetchone()
        add('overdue_receivable', '%d 笔应收已逾期，待回款' % r_['c'], r_['c'], r_['v'], 'danger',
            'receivables', {'overdue': 1})

    # 2) 待确认销售
    if role in ('admin', 'staff', 'sales'):
        sql = "SELECT COUNT(*) AS c, IFNULL(SUM(final_amount), 0) AS v FROM sales_orders WHERE status='待确认'"
        args = []
        if role == 'sales':
            sql += " AND created_by = ?"
            args.append(me)
        r_ = db.execute(sql, args).fetchone()
        add('pending_sale', '%d 张销售单待确认' % r_['c'], r_['c'], r_['v'], 'warning',
            'sales', {'status': '待确认'})

    # 3) 待确认采购
    if role in ('admin', 'staff', 'purchase'):
        sql = "SELECT COUNT(*) AS c, IFNULL(SUM(final_amount), 0) AS v FROM purchase_orders WHERE status='待确认'"
        args = []
        if role == 'purchase':
            sql += " AND created_by = ?"
            args.append(me)
        r_ = db.execute(sql, args).fetchone()
        add('pending_purchase', '%d 张采购单待确认' % r_['c'], r_['c'], r_['v'], 'warning',
            'purchase', {'status': '待确认'})

    # 4) 低库存（只读提示；金额固定 0）
    if role in ('admin', 'staff', 'warehouse', 'purchase', 'sales'):
        r_ = db.execute("SELECT COUNT(*) AS c FROM products WHERE status=1 "
                        "AND IFNULL(stock,0) <= IFNULL(safety_stock,0)").fetchone()
        add('low_stock', '%d 个商品低于安全库存' % r_['c'], r_['c'], 0, 'warning',
            'products', {'lowStock': 1})

    # 5) 应付逾期（未付完、尚有余额、已过到期日）；P16-C：purchase 仅本人 created_by 采购单产生的应付（LEFT JOIN 不丢历史孤儿行）
    if role in ('admin', 'staff', 'finance', 'purchase'):
        sql = ("SELECT COUNT(*) AS c, IFNULL(SUM(p.amount - p.paid), 0) AS v FROM payables p "
               "LEFT JOIN purchase_orders o ON o.id = p.order_id "
               "WHERE p.amount > p.paid AND IFNULL(p.due_date,'')!='' AND p.due_date < ?")
        args = [today]
        if role == 'purchase':
            sql += " AND o.created_by = ?"
            args.append(me)
        r_ = db.execute(sql, args).fetchone()
        add('overdue_payable', '%d 笔应付已逾期' % r_['c'], r_['c'], r_['v'], 'danger',
            'payables', {'overdue': 1})

    # 5b) P16-C：warehouse 仅本人 created_by 的待确认调拨/盘点（数量口径，不含金额）
    if role == 'warehouse':
        r_ = db.execute("SELECT COUNT(*) AS c FROM stock_transfers WHERE status='待确认' AND created_by=?", (me,)).fetchone()
        add('pending_transfer', '%d 张调拨单待确认' % r_['c'], r_['c'], 0, 'warning',
            'stock_transfers', {'status': '待确认'})
        r_ = db.execute("SELECT COUNT(*) AS c FROM stock_check_orders WHERE status='待确认' AND created_by=?", (me,)).fetchone()
        add('pending_stock_check', '%d 张盘点单待确认' % r_['c'], r_['c'], 0, 'warning',
            'stock_check', {'status': '待确认'})

    # 5c) P16-C：finance 应收/应付待回款/待付款汇总（未结清；不含员工薪资/用户）
    if role == 'finance':
        r_ = db.execute("SELECT COUNT(*) AS c, IFNULL(SUM(amount-received),0) AS v FROM receivables "
                        "WHERE IFNULL(amount,0)>IFNULL(received,0) AND status!='已收完'").fetchone()
        add('open_receivable', '%d 笔应收待回款' % r_['c'], r_['c'], r_['v'], 'warning', 'receivables', {})
        r_ = db.execute("SELECT COUNT(*) AS c, IFNULL(SUM(amount-paid),0) AS v FROM payables "
                        "WHERE IFNULL(amount,0)>IFNULL(paid,0) AND status!='已付完'").fetchone()
        add('open_payable', '%d 笔应付待付款' % r_['c'], r_['c'], r_['v'], 'warning', 'payables', {})

    # 6) 客户待跟进（最近一次跟进约定的下次跟进日 <= 今天）
    if role in ('admin', 'staff', 'sales'):
        sql = "SELECT COUNT(*) AS c FROM customer_follows WHERE IFNULL(next_date,'')!='' AND next_date <= ?"
        args = [today]
        if role == 'sales':
            sql += " AND follower = ?"
            args.append(me)
        r_ = db.execute(sql, args).fetchone()
        add('customer_follow', '%d 个客户待跟进' % r_['c'], r_['c'], 0, 'info',
            'customers', {'follow': 1})

    resp = {'items': items, 'total': len(items)}
    if role in ('sales', 'purchase', 'warehouse'):
        # P16-C：created_by 为空的历史单据记为“未归属”，不计入本人统计（不编造归属）
        resp['unattributed'] = _unattributed_counts(db, role)
        resp['unattributed_note'] = 'created_by 为空的历史单据记为“未归属”，不计入本人统计（不编造归属）'
    return ok(resp)


@bp.route('/profit_report')
@login_required
def api_profit_report():
    db = get_db()
    start = (request.args.get('start') or '').strip()
    end = (request.args.get('end') or '').strip()
    dim = (request.args.get('dim') or 'product').strip()

    where = " WHERE o.status='已出库'"
    params = []
    if start:
        where += " AND o.order_date >= ?"
        params.append(start)
    if end:
        where += " AND o.order_date <= ?"
        params.append(end)

    if dim == 'product':
        sql = ("SELECT p.id, p.code AS code, p.name AS name, "
               "SUM(i.qty) AS qty, SUM(i.amount) AS sales_amount, "
               "SUM(i.cost_price * i.qty) AS cost_amount, "
               "SUM(i.amount - i.cost_price * i.qty) AS gross_profit "
               "FROM sales_order_items i JOIN sales_orders o ON o.id=i.order_id "
               "JOIN products p ON p.id=i.product_id " + where +
               " GROUP BY p.id ORDER BY gross_profit DESC")
    elif dim == 'customer':
        sql = ("SELECT c.id, c.code AS code, c.name AS name, "
               "SUM(i.qty) AS qty, SUM(i.amount) AS sales_amount, "
               "SUM(i.cost_price * i.qty) AS cost_amount, "
               "SUM(i.amount - i.cost_price * i.qty) AS gross_profit "
               "FROM sales_order_items i JOIN sales_orders o ON o.id=i.order_id "
               "JOIN customers c ON c.id=o.customer_id " + where +
               " GROUP BY c.id ORDER BY gross_profit DESC")
    else:
        sql = ("SELECT IFNULL(c.id,0) AS id, '' AS code, IFNULL(c.name,'未分类') AS name, "
               "SUM(i.qty) AS qty, SUM(i.amount) AS sales_amount, "
               "SUM(i.cost_price * i.qty) AS cost_amount, "
               "SUM(i.amount - i.cost_price * i.qty) AS gross_profit "
               "FROM sales_order_items i JOIN sales_orders o ON o.id=i.order_id "
               "JOIN products p ON p.id=i.product_id LEFT JOIN categories c ON c.id=p.category_id "
               + where + " GROUP BY c.id ORDER BY gross_profit DESC")

    rows = db.execute(sql, params).fetchall()
    result = []
    for r in rows:
        sales = r['sales_amount'] or 0
        cost = r['cost_amount'] or 0
        gp = r['gross_profit'] or 0
        rate = round(gp / sales * 100, 2) if sales > 0 else 0
        result.append({
            'id': r['id'], 'code': r['code'], 'name': r['name'],
            'qty': r['qty'] or 0,
            'sales_amount': sales, 'cost_amount': cost,
            'gross_profit': gp, 'gross_rate': rate
        })
    total_sales = sum(x['sales_amount'] for x in result)
    total_cost = sum(x['cost_amount'] for x in result)
    total_gp = sum(x['gross_profit'] for x in result)
    return ok({
        'details': result,
        'summary': {
            'sales_amount': total_sales,
            'cost_amount': total_cost,
            'gross_profit': total_gp,
            'gross_rate': round(total_gp / total_sales * 100, 2) if total_sales > 0 else 0
        }
    })


@bp.route('/operation_logs')
@login_required
@admin_required
def api_op_logs():
    db = get_db()
    keyword = (request.args.get('keyword') or '').strip()
    sql = "SELECT * FROM operation_logs WHERE 1=1"
    params = []
    if keyword:
        sql += " AND (username LIKE ? OR module LIKE ? OR action LIKE ? OR detail LIKE ?)"
        like = '%' + keyword + '%'
        params.extend([like, like, like, like])
    limit, offset = page_args(500)
    sql += " ORDER BY id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    return ok([dict(r) for r in db.execute(sql, params).fetchall()])


# ============================================================
# 通用 CSV 导出（前端 7 个页面"导出CSV"按钮调用）
# P16-A：按角色选列 + 按归属过滤（sales/purchase/warehouse/viewer）；
# admin/staff/finance 保持原全量导出（finance 可全量对账）。
# ============================================================
def _export_analytics_response(lines, rng):
    content = '\ufeff' + '\n'.join(lines)
    fname = 'analytics_%s_%s.csv' % (rng['start'].replace('-', ''), rng['end'].replace('-', ''))
    return Response(content, mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename=%s' % fname})


def _scoped_export_csv(db, kind, role, me, csv_cell, yuan):
    """P16-A：sales/purchase/warehouse/viewer 的 CSV 导出（按角色选列 + 按归属过滤）。

    返回 Response；kind 不在该角色导出矩阵内返回 None（调用方统一 403）。
    归属字段与建单写入一致（created_by/follower = real_name or username）；不编造归属。
    """
    def _csv(header, rows):
        lines = [header] + [','.join(csv_cell(x) for x in r) for r in rows]
        content = '\ufeff' + '\n'.join(lines)
        fname = kind + '_' + datetime.now().strftime('%Y%m%d') + '.csv'
        return Response(content, mimetype='text/csv; charset=utf-8',
                        headers={'Content-Disposition': 'attachment; filename=%s' % fname})

    def _y2(fen):
        try:
            return '%.2f' % ((fen or 0) / 100.0)
        except Exception:
            return '0.00'

    if role == 'sales':
        if kind == 'products':
            rows = db.execute(
                "SELECT p.code,p.name,IFNULL(c.name,''),p.unit,p.sale_price,p.stock,p.safety_stock,IFNULL(p.remark,'') "
                "FROM products p LEFT JOIN categories c ON c.id=p.category_id ORDER BY p.id").fetchall()
            return _csv('编码,名称,分类,单位,售价(元),库存,安全库存,备注',
                        [[r[0], r[1], r[2], r[3], yuan(r[4]), r[5], r[6], r[7]] for r in rows])
        if kind == 'customers':
            rows = db.execute(
                "SELECT code,name,IFNULL(contact,''),IFNULL(phone,''),IFNULL(address,''),"
                "credit_limit,IFNULL(remark,'') FROM customers ORDER BY id").fetchall()
            return _csv('编码,名称,联系人,电话,地址,信用额度(元),备注',
                        [[r[0], r[1], r[2], r[3], r[4], yuan(r[5]), r[6]] for r in rows])
        if kind == 'sales_orders':
            rows = db.execute(
                "SELECT o.order_no,IFNULL(c.name,''),o.order_date,o.total_amount,o.discount,o.final_amount,o.status "
                "FROM sales_orders o LEFT JOIN customers c ON c.id=o.customer_id "
                "WHERE o.created_by=? ORDER BY o.id DESC", (me,)).fetchall()
            return _csv('订单号,客户,日期,总额(元),优惠(元),实收(元),状态',
                        [[r[0], r[1], r[2], yuan(r[3]), yuan(r[4]), yuan(r[5]), r[6]] for r in rows])
        if kind == 'receivables':
            rows = db.execute(
                "SELECT r.order_no,IFNULL(c.name,''),r.amount,r.received,r.amount-r.received,r.due_date,r.status "
                "FROM receivables r LEFT JOIN customers c ON c.id=r.customer_id "
                "LEFT JOIN sales_orders o ON o.id=r.order_id WHERE o.created_by=? ORDER BY r.id DESC",
                (me,)).fetchall()
            return _csv('订单号,客户,应收(元),已收(元),余额(元),到期日,状态',
                        [[r[0], r[1], yuan(r[2]), yuan(r[3]), yuan(r[4]), r[5], r[6]] for r in rows])
        if kind == 'analytics':
            ov = _analytics_overview_sales(db, me, request.args.get('start'), request.args.get('end'))
            rng = ov['range']; st = ov['sales_trend']; rc = ov['receivables']; fu = ov['followups']
            lines = ['项目,指标,数值']

            def add(k, m, v):
                lines.append('%s,%s,%s' % (csv_cell(k), csv_cell(m), csv_cell(v)))
            add('统计区间', '开始日期', rng['start']); add('统计区间', '结束日期', rng['end']); add('统计区间', '天数', rng['days'])
            add('我的销售', '销售额(元)', _y2(st['totals']['sales'])); add('我的销售', '订单数', st['totals']['orders'])
            add('我的销售', '客单价(元)', _y2(st['totals']['avg_order']))
            add('我的回款', '回款(元)', _y2(st['totals']['receipt']))
            add('我的应收', '未结清笔数', rc['open_count']); add('我的应收', '未结清余额(元)', _y2(rc['open_amount']))
            add('我的应收', '逾期笔数', rc['overdue_count']); add('我的应收', '逾期金额(元)', _y2(rc['overdue_amount']))
            add('客户待跟进', '到期待跟进客户数', fu['due_count']); add('客户待跟进', '本人跟进记录数', fu['total_count'])
            add('未归属', 'created_by为空的销售单数', ov['unattributed']['sales_orders'])
            add('未归属', 'created_by为空的回款单数', ov['unattributed']['receipts'])
            for m in st['months']:
                add('月度趋势', m['month'], '%s / %s / %s' % (_y2(m['sales']), _y2(m['receipt']), m['orders']))
            return _export_analytics_response(lines, rng)
        return None

    if role == 'purchase':
        if kind == 'products':
            rows = db.execute(
                "SELECT p.code,p.name,IFNULL(c.name,''),p.unit,p.purchase_price,p.stock,p.safety_stock,IFNULL(p.remark,'') "
                "FROM products p LEFT JOIN categories c ON c.id=p.category_id ORDER BY p.id").fetchall()
            return _csv('编码,名称,分类,单位,进价(元),库存,安全库存,备注',
                        [[r[0], r[1], r[2], r[3], yuan(r[4]), r[5], r[6], r[7]] for r in rows])
        if kind == 'suppliers':
            rows = db.execute(
                "SELECT code,name,IFNULL(contact,''),IFNULL(phone,''),IFNULL(address,''),IFNULL(remark,'') "
                "FROM suppliers ORDER BY id").fetchall()
            return _csv('编码,名称,联系人,电话,地址,备注', [[r[0], r[1], r[2], r[3], r[4], r[5]] for r in rows])
        if kind == 'purchase_orders':
            rows = db.execute(
                "SELECT o.order_no,IFNULL(s.name,''),o.order_date,o.total_amount,o.final_amount,o.status "
                "FROM purchase_orders o LEFT JOIN suppliers s ON s.id=o.supplier_id "
                "WHERE o.created_by=? ORDER BY o.id DESC", (me,)).fetchall()
            return _csv('订单号,供应商,日期,总额(元),实收(元),状态',
                        [[r[0], r[1], r[2], yuan(r[3]), yuan(r[4]), r[5]] for r in rows])
        if kind == 'payables':
            rows = db.execute(
                "SELECT p.order_no,IFNULL(s.name,''),p.amount,p.paid,p.amount-p.paid,p.due_date,p.status "
                "FROM payables p LEFT JOIN suppliers s ON s.id=p.supplier_id "
                "LEFT JOIN purchase_orders o ON o.id=p.order_id WHERE o.created_by=? ORDER BY p.id DESC",
                (me,)).fetchall()
            return _csv('订单号,供应商,应付(元),已付(元),余额(元),到期日,状态',
                        [[r[0], r[1], yuan(r[2]), yuan(r[3]), yuan(r[4]), r[5], r[6]] for r in rows])
        if kind == 'analytics':
            ov = _analytics_overview_purchase(db, me, request.args.get('start'), request.args.get('end'))
            rng = ov['range']; pt = ov['purchase_trend']; ap = ov['payables']
            lines = ['项目,指标,数值']

            def add(k, m, v):
                lines.append('%s,%s,%s' % (csv_cell(k), csv_cell(m), csv_cell(v)))
            add('统计区间', '开始日期', rng['start']); add('统计区间', '结束日期', rng['end']); add('统计区间', '天数', rng['days'])
            add('我的采购', '采购额(元)', _y2(pt['totals']['purchase'])); add('我的采购', '订单数', pt['totals']['orders'])
            add('我的采购', '客单价(元)', _y2(pt['totals']['avg_order']))
            add('我的付款', '付款(元)', _y2(pt['totals']['payment']))
            add('我的应付', '未结清笔数', ap['open_count']); add('我的应付', '未结清余额(元)', _y2(ap['open_amount']))
            add('我的应付', '逾期笔数', ap['overdue_count']); add('我的应付', '逾期金额(元)', _y2(ap['overdue_amount']))
            add('未归属', 'created_by为空的采购单数', ov['unattributed']['purchase_orders'])
            add('未归属', 'created_by为空的付款单数', ov['unattributed']['payments'])
            for m in pt['months']:
                add('月度趋势', m['month'], '%s / %s / %s' % (_y2(m['purchase']), _y2(m['payment']), m['orders']))
            return _export_analytics_response(lines, rng)
        return None

    if role == 'warehouse':
        if kind == 'products':
            rows = db.execute(
                "SELECT p.code,p.name,IFNULL(p.spec,''),p.stock,p.safety_stock FROM products p ORDER BY p.id"
            ).fetchall()
            return _csv('编码,名称,规格,库存,安全库存', [[r[0], r[1], r[2], r[3], r[4]] for r in rows])
        if kind == 'stock_logs':
            rows = db.execute(
                "SELECT l.created_at,IFNULL(p.code,''),IFNULL(p.name,''),IFNULL(w.name,''),IFNULL(l.change_type,''),"
                "l.qty,l.before_stock,l.after_stock,IFNULL(l.ref_no,'') FROM stock_logs l "
                "LEFT JOIN products p ON p.id=l.product_id LEFT JOIN warehouses w ON w.id=l.warehouse_id "
                "ORDER BY l.id DESC").fetchall()
            return _csv('时间,商品编码,商品名称,仓库,类型,变动数量,变动前,变动后,单号',
                        [[r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8]] for r in rows])
        if kind == 'analytics':
            ov = _analytics_overview_warehouse(db, me, request.args.get('start'), request.args.get('end'))
            rng = ov['range']; sk = ov['stock']; ct = ov['counts']
            lines = ['项目,指标,数值']

            def add(k, m, v):
                lines.append('%s,%s,%s' % (csv_cell(k), csv_cell(m), csv_cell(v)))
            add('统计区间', '开始日期', rng['start']); add('统计区间', '结束日期', rng['end']); add('统计区间', '天数', rng['days'])
            add('库存数量', '低库存商品数', sk['low_stock_count']); add('库存数量', '库存对账异常数', sk['stock_mismatch_count'])
            add('库存数量', '当前总库存数量', sk['current_stock_qty']); add('库存数量', '区间入库数量', sk['in_qty'])
            add('库存数量', '区间出库数量', sk['out_qty']); add('库存数量', '区间流水条数', sk['log_count'])
            add('周转摘要', '日均出库数量', sk['avg_daily_out'])
            add('周转摘要', '周转天数估算', '' if sk['days_estimate'] is None else sk['days_estimate'])
            add('单据计数', '区间调拨单数', ct['transfers_in_range']); add('单据计数', '区间盘点单数', ct['checks_in_range'])
            add('单据计数', '本人待确认调拨单数', ct['transfers_pending_mine']); add('单据计数', '本人待确认盘点单数', ct['checks_pending_mine'])
            add('未归属', 'created_by为空的调拨单数', ov['unattributed']['stock_transfers'])
            add('未归属', 'created_by为空的盘点单数', ov['unattributed']['stock_check_orders'])
            for m in ov['months']:
                add('月度计数', m['month'], '流水 %s / 调拨 %s / 盘点 %s' % (m['stock_logs'], m['transfers'], m['checks']))
            return _export_analytics_response(lines, rng)
        return None

    if role == 'viewer':
        if kind == 'analytics':
            ov = _analytics_overview_viewer(db, request.args.get('start'), request.args.get('end'))
            rng = ov['range']; st = ov['sales_trend']; ag = ov['aging']; sk = ov['stock']
            lines = ['项目,指标,数值']

            def add(k, m, v):
                lines.append('%s,%s,%s' % (csv_cell(k), csv_cell(m), csv_cell(v)))
            add('统计区间', '开始日期', rng['start']); add('统计区间', '结束日期', rng['end']); add('统计区间', '天数', rng['days'])
            add('经营总览', '销售额(元)', _y2(st['totals']['sales'])); add('经营总览', '毛利(元)', _y2(st['totals']['profit']))
            add('经营总览', '回款(元)', _y2(st['totals']['receipt'])); add('经营总览', '订单数', st['totals']['orders'])
            add('经营总览', '客单价(元)', _y2(st['totals']['avg_order'])); add('经营总览', '毛利率(%)', st['totals']['gross_rate'])
            for label, key in (('应收汇总', 'receivables'), ('应付汇总', 'payables')):
                blk = ag[key]
                add(label, '未结清余额合计(元)', _y2(blk['total_amount'])); add(label, '未结清笔数', blk['total_count'])
                for b in blk['buckets']:
                    add(label, '%s天金额(元)' % b['bucket'], _y2(b['amount'])); add(label, '%s天笔数' % b['bucket'], b['count'])
            add('逾期汇总', '逾期应收金额(元)', _y2(ag['overdue']['receivable_amount']))
            add('逾期汇总', '逾期应收笔数', ag['overdue']['receivable_count'])
            add('逾期汇总', '逾期应付金额(元)', _y2(ag['overdue']['payable_amount']))
            add('逾期汇总', '逾期应付笔数', ag['overdue']['payable_count'])
            add('库存数量', '低库存商品数', sk['low_stock_count']); add('库存数量', '库存对账异常数', sk['stock_mismatch_count'])
            add('库存数量', '区间入库数量', sk['in_qty']); add('库存数量', '区间出库数量', sk['out_qty'])
            add('库存周转', '当前总库存数量', sk['current_stock_qty']); add('库存周转', '日均出库数量', sk['avg_daily_out'])
            add('库存周转', '周转天数估算', '' if sk['days_estimate'] is None else sk['days_estimate'])
            for m in st['months']:
                add('月度趋势', m['month'], '%s / %s / %s / %s' % (_y2(m['sales']), _y2(m['profit']), _y2(m['receipt']), m['orders']))
            return _export_analytics_response(lines, rng)
        return None

    return None


@bp.route('/export/<kind>')
@login_required
def api_export_csv(kind):
    db = get_db()
    role = session.get('role')

    def csv_cell(v):
        s = '' if v is None else str(v)
        if any(c in s for c in (',', '"', '\n', '\r')):
            return '"' + s.replace('"', '""') + '"'
        return s

    def yuan(v):
        try:
            return '%.2f' % ((v or 0) / 100.0)
        except Exception:
            return '0.00'

    # ---- P16-A：细分角色导出收口（按角色选列 + 按归属过滤；admin/staff/finance 走下方既有全量逻辑） ----
    if role in ('sales', 'purchase', 'warehouse', 'viewer'):
        me = session.get('real_name') or session.get('username') or ''
        resp = _scoped_export_csv(db, kind, role, me, csv_cell, yuan)
        if resp is not None:
            return resp
        # 防御：矩阵外类型/未知 kind 一律 403（正常已被 before_request 白名单拦截）
        return jsonify({'code': 403, 'msg': '当前角色无权导出该类型', 'data': None})

    specs = {
        'products': (
            '编码,名称,分类,单位,进价(元),售价(元),成本价(元),库存,安全库存,备注',
            "SELECT p.code,p.name,IFNULL(c.name,''),p.unit,p.purchase_price,p.sale_price,"
            "p.cost_price,p.stock,p.safety_stock,IFNULL(p.remark,'') FROM products p "
            "LEFT JOIN categories c ON c.id=p.category_id ORDER BY p.id",
            lambda r: [r[0], r[1], r[2], r[3], yuan(r[4]), yuan(r[5]), yuan(r[6]), r[7], r[8], r[9]]),
        'customers': (
            '编码,名称,联系人,电话,地址,信用额度(元),备注',
            "SELECT code,name,IFNULL(contact,''),IFNULL(phone,''),IFNULL(address,''),"
            "credit_limit,IFNULL(remark,'') FROM customers ORDER BY id",
            lambda r: [r[0], r[1], r[2], r[3], r[4], yuan(r[5]), r[6]]),
        'suppliers': (
            '编码,名称,联系人,电话,地址,备注',
            "SELECT code,name,IFNULL(contact,''),IFNULL(phone,''),IFNULL(address,''),"
            "IFNULL(remark,'') FROM suppliers ORDER BY id",
            lambda r: [r[0], r[1], r[2], r[3], r[4], r[5]]),
        'sales_orders': (
            '订单号,客户,日期,总额(元),优惠(元),实收(元),毛利(元),状态',
            "SELECT o.order_no,IFNULL(c.name,''),o.order_date,o.total_amount,o.discount,"
            "o.final_amount,o.gross_profit,o.status FROM sales_orders o "
            "LEFT JOIN customers c ON c.id=o.customer_id ORDER BY o.id DESC",
            lambda r: [r[0], r[1], r[2], yuan(r[3]), yuan(r[4]), yuan(r[5]), yuan(r[6]), r[7]]),
        'purchase_orders': (
            '订单号,供应商,日期,总额(元),实收(元),状态',
            "SELECT o.order_no,IFNULL(s.name,''),o.order_date,o.total_amount,o.final_amount,"
            "o.status FROM purchase_orders o LEFT JOIN suppliers s ON s.id=o.supplier_id "
            "ORDER BY o.id DESC",
            lambda r: [r[0], r[1], r[2], yuan(r[3]), yuan(r[4]), r[5]]),
        'receivables': (
            '订单号,客户,应收(元),已收(元),余额(元),到期日,状态',
            "SELECT r.order_no,IFNULL(c.name,''),r.amount,r.received,r.amount-r.received,"
            "r.due_date,r.status FROM receivables r LEFT JOIN customers c ON c.id=r.customer_id "
            "ORDER BY r.id DESC",
            lambda r: [r[0], r[1], yuan(r[2]), yuan(r[3]), yuan(r[4]), r[5], r[6]]),
        'payables': (
            '订单号,供应商,应付(元),已付(元),余额(元),到期日,状态',
            "SELECT p.order_no,IFNULL(s.name,''),p.amount,p.paid,p.amount-p.paid,"
            "p.due_date,p.status FROM payables p LEFT JOIN suppliers s ON s.id=p.supplier_id "
            "ORDER BY p.id DESC",
            lambda r: [r[0], r[1], yuan(r[2]), yuan(r[3]), yuan(r[4]), r[5], r[6]]),
        'stock_logs': (
            '时间,商品编码,商品名称,仓库,类型,变动数量,变动前,变动后,单号',
            "SELECT l.created_at,IFNULL(p.code,''),IFNULL(p.name,''),IFNULL(w.name,''),"
            "IFNULL(l.change_type,''),l.qty,l.before_stock,l.after_stock,IFNULL(l.ref_no,'') "
            "FROM stock_logs l LEFT JOIN products p ON p.id=l.product_id "
            "LEFT JOIN warehouses w ON w.id=l.warehouse_id ORDER BY l.id DESC",
            lambda r: [r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8]]),
    }
    if kind == 'analytics':
        # P15-C：经营分析中心只读导出（与 /api/analytics/overview 同口径、同日期校验；不破坏既有 7 类导出）
        ov = _analytics_overview_payload(db, request.args.get('start'), request.args.get('end'))
        rng = ov['range']; st = ov['sales_trend']; ag = ov['aging']
        sk = ov['stock']; cu = ov['customers']; pf = ov['profit']

        def y2(fen):
            try:
                return '%.2f' % ((fen or 0) / 100.0)
            except Exception:
                return '0.00'

        lines_a = ['项目,指标,数值']

        def add_a(x, k, v):
            lines_a.append('%s,%s,%s' % (csv_cell(x), csv_cell(k), csv_cell(v)))

        add_a('统计区间', '开始日期', rng['start']); add_a('统计区间', '结束日期', rng['end']); add_a('统计区间', '天数', rng['days'])
        add_a('销售趋势', '销售额(元)', y2(st['totals']['sales'])); add_a('销售趋势', '毛利(元)', y2(st['totals']['profit']))
        add_a('销售趋势', '回款(元)', y2(st['totals']['receipt'])); add_a('销售趋势', '订单数', st['totals']['orders'])
        add_a('销售趋势', '客单价(元)', y2(st['totals']['avg_order'])); add_a('销售趋势', '毛利率(%)', st['totals']['gross_rate'])
        for label, key in (('应收账龄', 'receivables'), ('应付账龄', 'payables')):
            blk = ag[key]
            add_a(label, '未结清余额合计(元)', y2(blk['total_amount'])); add_a(label, '未结清笔数', blk['total_count'])
            for b in blk['buckets']:
                add_a(label, '%s天金额(元)' % b['bucket'], y2(b['amount'])); add_a(label, '%s天笔数' % b['bucket'], b['count'])
        add_a('逾期', '逾期应收金额(元)', y2(ag['overdue']['receivable_amount'])); add_a('逾期', '逾期应收笔数', ag['overdue']['receivable_count'])
        add_a('逾期', '逾期应付金额(元)', y2(ag['overdue']['payable_amount'])); add_a('逾期', '逾期应付笔数', ag['overdue']['payable_count'])
        add_a('库存', '低库存商品数', sk['low_stock_count']); add_a('库存', '库存对账异常数', sk['stock_mismatch_count'])
        add_a('库存', '库存金额估算(元)', y2(sk['stock_value'])); add_a('库存', '区间入库数量', sk['in_qty'])
        add_a('库存', '区间出库数量', sk['out_qty']); add_a('库存', '周转天数估算', '' if sk['days_estimate'] is None else sk['days_estimate'])
        for L in ('A', 'B', 'C'):
            lv = cu['layers'][L]
            add_a('客户分层', '%s类客户数' % L, lv['count']); add_a('客户分层', '%s类销售额(元)' % L, y2(lv['sales']))
            add_a('客户分层', '%s类毛利(元)' % L, y2(lv['profit']))
        add_a('利润摘要', '销售收入(元)', y2(pf['sales_amount'])); add_a('利润摘要', '销售成本(元)', y2(pf['cost_amount']))
        add_a('利润摘要', '毛利(元)', y2(pf['gross_profit'])); add_a('利润摘要', '毛利率(%)', pf['gross_rate'])
        add_a('利润摘要', '已出库订单数', pf['orders'])
        for m in st['months']:
            add_a('月度趋势', m['month'], '%s / %s / %s / %s' % (y2(m['sales']), y2(m['profit']), y2(m['receipt']), m['orders']))
        content_a = '\ufeff' + '\n'.join(lines_a)
        fname_a = 'analytics_%s_%s.csv' % (rng['start'].replace('-', ''), rng['end'].replace('-', ''))
        return Response(content_a, mimetype='text/csv; charset=utf-8',
                        headers={'Content-Disposition': 'attachment; filename=%s' % fname_a})
    if kind not in specs:
        return fail('不支持的导出类型')
    header, sql, mapper = specs[kind]
    rows = db.execute(sql).fetchall()
    lines = [header] + [','.join(csv_cell(x) for x in mapper(r)) for r in rows]
    content = '\ufeff' + '\n'.join(lines)   # BOM：Excel 直接打开不乱码
    fname = kind + '_' + datetime.now().strftime('%Y%m%d') + '.csv'
    return Response(content, mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename=%s' % fname})


# ============================================================
# 智能分析（S 级：客户价值分层 + 商品 ABC + 库存周转）
# ============================================================
def _role_403():
    """P16：统一的无权限响应（HTTP 200，与既有 fail/guard 约定一致）"""
    return jsonify({'code': 403, 'msg': '无权限', 'data': None})


@bp.route('/analytics/smart')
@login_required
def api_analytics_smart():
    """经营智能分析：客户价值分层、商品 ABC 分类、库存周转天数（P16-A：sales/purchase/warehouse 403；viewer 仅汇总）"""
    role = session.get('role')
    if role not in PRESET_ROLES:
        return _role_403()
    if role in ('sales', 'purchase', 'warehouse'):
        return _role_403()
    db = get_db()

    # ---- 客户价值分层（按累计销售额：A 前20% / B 中间30% / C 后50%） ----
    customers = db.execute("""
        SELECT c.id, c.name, c.code,
               COALESCE(SUM(o.final_amount),0) as total_sales,
               COALESCE(SUM(o.gross_profit),0) as total_profit,
               COUNT(o.id) as order_count
        FROM customers c
        LEFT JOIN sales_orders o ON o.customer_id=c.id AND o.status != '已取消'
        GROUP BY c.id
        ORDER BY total_sales DESC
    """).fetchall()
    total_cust = len(customers)
    a_count = max(1, int(total_cust * 0.2)) if total_cust else 0
    b_count = max(0, int(total_cust * 0.3)) if total_cust else 0
    cust_layers = {'A': [], 'B': [], 'C': []}
    for i, c in enumerate(customers):
        layer = 'A' if i < a_count else ('B' if i < a_count + b_count else 'C')
        cust_layers[layer].append({
            'id': c['id'], 'name': c['name'], 'code': c['code'],
            'total_sales': c['total_sales'], 'total_profit': c['total_profit'],
            'order_count': c['order_count']
        })
    cust_summary = {
        layer: {
            'count': len(items),
            'sales': sum(i['total_sales'] for i in items),
            'profit': sum(i['total_profit'] for i in items),
            'top': items[:5]
        } for layer, items in cust_layers.items()
    }

    # ---- 商品 ABC 分类（按销售额占比：累计 70%=A / 20%=B / 10%=C） ----
    products = db.execute("""
        SELECT p.id, p.code, p.name, p.stock, p.safety_stock,
               COALESCE(SUM(oi.amount),0) as total_sales,
               COALESCE(SUM(oi.qty),0) as total_qty
        FROM products p
        LEFT JOIN sales_order_items oi ON oi.product_id=p.id
        LEFT JOIN sales_orders o ON o.id=oi.order_id AND o.status != '已取消'
        WHERE p.status=1
        GROUP BY p.id
        ORDER BY total_sales DESC
    """).fetchall()
    total_sales = sum(p['total_sales'] for p in products) or 1
    cumulative = 0
    abc = {'A': [], 'B': [], 'C': []}
    for p in products:
        cumulative += p['total_sales']
        ratio = cumulative / total_sales
        layer = 'A' if ratio <= 0.7 else ('B' if ratio <= 0.9 else 'C')
        if p['total_sales'] == 0:
            layer = 'C'
        abc[layer].append({
            'id': p['id'], 'code': p['code'], 'name': p['name'],
            'stock': p['stock'], 'safety_stock': p['safety_stock'],
            'total_sales': p['total_sales'], 'total_qty': p['total_qty'],
            'sales_ratio': round(p['total_sales'] / total_sales * 100, 1)
        })
    abc_summary = {
        layer: {
            'count': len(items),
            'sales': sum(i['total_sales'] for i in items),
            'sales_ratio': round(sum(i['total_sales'] for i in items) / total_sales * 100, 1),
            'top': items[:5]
        } for layer, items in abc.items()
    }

    # ---- 库存周转天数（近 90 天） ----
    ninety_days_ago = (datetime.now() - timedelta(days=90)).strftime('%Y-%m-%d')
    turnover = db.execute("""
        SELECT p.id, p.code, p.name, p.stock, p.cost_price,
               COALESCE(SUM(oi.qty),0) as sold_qty,
               COALESCE(SUM(oi.cost_price * oi.qty),0) as cogs
        FROM products p
        LEFT JOIN sales_order_items oi ON oi.product_id=p.id
        LEFT JOIN sales_orders o ON o.id=oi.order_id
            AND o.status != '已取消' AND o.order_date >= ?
        WHERE p.status=1
        GROUP BY p.id
        HAVING p.stock > 0 OR sold_qty > 0
        ORDER BY cogs DESC
    """, (ninety_days_ago,)).fetchall()
    turnover_list = []
    for t in turnover:
        avg_daily_cogs = t['cogs'] / 90.0 if t['cogs'] else 0
        inventory_value = (t['stock'] or 0) * (t['cost_price'] or 0)
        days = round(inventory_value / avg_daily_cogs, 1) if avg_daily_cogs > 0 else 999
        turnover_list.append({
            'id': t['id'], 'code': t['code'], 'name': t['name'],
            'stock': t['stock'], 'cogs': t['cogs'],
            'turnover_days': min(days, 999),
            'status': '健康' if days <= 30 else ('偏慢' if days <= 90 else '呆滞')
        })
    turnover_list.sort(key=lambda x: x['turnover_days'], reverse=True)

    inv = {
        'total_products': len(turnover_list),
        'healthy': sum(1 for t in turnover_list if t['turnover_days'] <= 30),
        'slow': sum(1 for t in turnover_list if 30 < t['turnover_days'] <= 90),
        'stagnant': sum(1 for t in turnover_list if t['turnover_days'] > 90),
        'top_slow': turnover_list[:10],
    }
    if role == 'viewer':
        # P16-A：viewer 只看汇总，不返回客户名/Top/毛利/销售成本金额（cogs）
        return ok({
            'scope': 'global_summary',
            'customer_layers': {k: {'count': v['count'], 'sales': v['sales']} for k, v in cust_summary.items()},
            'product_abc': abc_summary,
            'inventory_turnover': {
                'total_products': inv['total_products'], 'healthy': inv['healthy'],
                'slow': inv['slow'], 'stagnant': inv['stagnant'],
                'top_slow': [{'id': t['id'], 'code': t['code'], 'name': t['name'], 'stock': t['stock'],
                              'turnover_days': t['turnover_days'], 'status': t['status']} for t in inv['top_slow']],
            },
            'basis': 'viewer 只读汇总：客户分层仅返回分层计数与销售额汇总（不含客户名/Top/毛利）；库存周转不返回销售成本金额（周转状态沿用成本口径估算）',
        })
    return ok({'customer_layers': cust_summary, 'product_abc': abc_summary, 'inventory_turnover': inv})


# ============================================================
# P12-D：数据可视化只读聚合接口（库存 / 销售 / 财务健康度）
# 仅返回聚合计数/金额，不返回客户名、电话、员工薪资等敏感明细。
# ============================================================
_AGING_BUCKETS = ('0-30', '31-60', '61-90', '90+')


def _aging_bucket(days):
    if days <= 30:
        return '0-30'
    if days <= 60:
        return '31-60'
    if days <= 90:
        return '61-90'
    return '90+'


@bp.route('/analytics/stock-health')
@login_required
def api_analytics_stock_health():
    """库存健康度：低库存数、库存对账异常数、近 6 月流水/调拨/盘点计数（只读聚合）
    P16-A：sales/purchase 仅返回低库存计数；admin/staff/finance/warehouse/viewer 完整（数量/计数口径，无金额）"""
    role = session.get('role')
    if role not in PRESET_ROLES:
        return _role_403()
    db = get_db()
    low_stock_count = db.execute(
        "SELECT COUNT(*) AS c FROM products WHERE status=1 AND IFNULL(stock,0)<=IFNULL(safety_stock,0)"
    ).fetchone()['c'] or 0
    if role in ('sales', 'purchase'):
        return ok({'scope': 'low_stock_only', 'role': role, 'low_stock_count': int(low_stock_count),
                   'basis': '只读低库存计数（启用商品 stock<=safety_stock）；不含金额/成本/流水明细'})
    stock_mismatch_count = db.execute(
        "SELECT COUNT(*) AS c FROM products p WHERE IFNULL(p.stock,0) != "
        "IFNULL((SELECT SUM(ps.stock) FROM product_stocks ps WHERE ps.product_id=p.id),0)"
    ).fetchone()['c'] or 0
    months = _six_month_keys()
    start = months[0]

    def _month_counts(table):
        rows = db.execute(
            "SELECT substr(created_at,1,7) AS m, COUNT(*) AS c FROM %s "
            "WHERE substr(created_at,1,7)>=? GROUP BY m" % table, (start,)
        ).fetchall()
        return {r['m']: r['c'] or 0 for r in rows}

    log_map = _month_counts('stock_logs')
    transfer_map = _month_counts('stock_transfers')
    check_map = _month_counts('stock_check_orders')
    month_rows = [{
        'month': m,
        'stock_logs': log_map.get(m, 0),
        'transfers': transfer_map.get(m, 0),
        'checks': check_map.get(m, 0),
    } for m in months]
    return ok({
        'low_stock_count': low_stock_count,
        'stock_mismatch_count': stock_mismatch_count,
        'months': month_rows,
        'stock_logs_6m': sum(x['stock_logs'] for x in month_rows),
        'transfers_6m': sum(x['transfers'] for x in month_rows),
        'checks_6m': sum(x['checks'] for x in month_rows),
    })


@bp.route('/analytics/sales-health')
@login_required
def api_analytics_sales_health():
    """销售健康度：近 6 月趋势（复用 dashboard trend）+ 客户 ABC 分层计数（不返回客户名）
    P16-A：admin/staff/finance/viewer 全量；sales 仅本人 created_by 销售/回款（无毛利/客户分层/全局）；
    purchase/warehouse 403。"""
    role = session.get('role')
    if role not in PRESET_ROLES:
        return _role_403()
    db = get_db()
    if role == 'sales':
        me = session.get('real_name') or session.get('username') or ''
        months = _six_month_keys()
        start = months[0] + '-01'
        rows = db.execute(
            "SELECT substr(order_date,1,7) AS m, IFNULL(SUM(final_amount),0) AS s, COUNT(*) AS c "
            "FROM sales_orders WHERE status!='已取消' AND created_by=? AND order_date>=? GROUP BY m",
            (me, start)).fetchall()
        rmap = {r['m']: r for r in rows}
        rc_rows = db.execute(
            "SELECT substr(receipt_date,1,7) AS m, IFNULL(SUM(amount),0) AS v FROM receipts "
            "WHERE created_by=? AND receipt_date>=? GROUP BY m", (me, start)).fetchall()
        rcmap = {r['m']: int(r['v'] or 0) for r in rc_rows}
        trend = [{'month': m,
                  'sales': int((rmap.get(m) or {'s': 0})['s'] or 0),
                  'receipt': rcmap.get(m, 0),
                  'orders': int((rmap.get(m) or {'c': 0})['c'] or 0)} for m in months]
        return ok({
            'scope': 'self', 'role': 'sales', 'trend': trend,
            'totals': {
                'sales_6m': sum(t['sales'] for t in trend),
                'receipt_6m': sum(t['receipt'] for t in trend),
                'orders_6m': sum(t['orders'] for t in trend),
            },
            'basis': '本人 created_by 销售单（status!=已取消）与本人 created_by 登记回款，近 6 个月；不含毛利/成本/全局数据',
        })
    if role in ('purchase', 'warehouse'):
        return _role_403()
    # admin/staff/finance/viewer：全量汇总（只含计数，无客户名/电话）
    trend = _build_trend_6m(db)
    # 与 /api/analytics/smart 的客户分层口径一致：按累计销售额（status!='已取消'）降序，A 前 20% / B 中 30% / C 其余
    cust_rows = db.execute(
        "SELECT c.id, COALESCE(SUM(o.final_amount),0) AS total_sales "
        "FROM customers c LEFT JOIN sales_orders o ON o.customer_id=c.id AND o.status!='已取消' "
        "GROUP BY c.id ORDER BY total_sales DESC"
    ).fetchall()
    total_cust = len(cust_rows)
    a_count = max(1, int(total_cust * 0.2)) if total_cust else 0
    b_count = max(0, int(total_cust * 0.3)) if total_cust else 0
    c_count = max(0, total_cust - a_count - b_count)
    return ok({
        'trend': trend,
        'customer_layers': {'A': a_count, 'B': b_count, 'C': c_count},
        'totals': {
            'sales_6m': sum(t['sales'] for t in trend),
            'profit_6m': sum(t['profit'] for t in trend),
            'receipt_6m': sum(t['receipt'] for t in trend),
            'orders_6m': sum(t['orders'] for t in trend),
        },
    })


def _finance_aging_summary(rows, paid_key):
    """按创建日期距今天数分段（与 /api/receivables/aging 口径一致）；rows 已带 id/order_no/amount/paid/received/created_at/due_date"""
    today = datetime.now().date()
    today_s = today.strftime('%Y-%m-%d')
    buckets = {b: {'bucket': b, 'count': 0, 'amount': 0} for b in _AGING_BUCKETS}
    overdue_count = 0
    overdue_amount = 0
    overdue_items = []
    for r in rows:
        bal = (r['amount'] or 0) - (r[paid_key] or 0)
        if bal <= 0:
            continue
        try:
            created = datetime.strptime((r['created_at'] or '')[:10], '%Y-%m-%d').date()
            days = (today - created).days
        except Exception:
            days = 0
        b = _aging_bucket(days)
        buckets[b]['count'] += 1
        buckets[b]['amount'] += bal
        due = r['due_date'] or ''
        if due and due < today_s:
            try:
                odays = (today - datetime.strptime(due[:10], '%Y-%m-%d').date()).days
            except Exception:
                odays = 0
            overdue_count += 1
            overdue_amount += bal
            overdue_items.append({'order_no': r['order_no'], 'balance': bal, 'days': odays, 'due_date': due})
    overdue_items.sort(key=lambda x: (-x['days'], -x['balance'], x['order_no'] or ''))
    return {
        'total_count': sum(v['count'] for v in buckets.values()),
        'total_amount': sum(v['amount'] for v in buckets.values()),
        'buckets': [buckets[b] for b in _AGING_BUCKETS],
    }, overdue_count, overdue_amount, overdue_items[:5]


def _finance_health_payload(db):
    """应收/应付账龄 + 逾期聚合（/api/analytics/finance-health 与 /api/analytics/overview 共用，口径一致）"""
    rec_rows = db.execute(
        "SELECT r.id, r.order_no, r.amount, r.received, r.created_at, r.due_date "
        "FROM receivables r WHERE IFNULL(r.amount,0) > IFNULL(r.received,0)"
    ).fetchall()
    pay_rows = db.execute(
        "SELECT p.id, p.order_no, p.amount, p.paid, p.created_at, p.due_date "
        "FROM payables p WHERE IFNULL(p.amount,0) > IFNULL(p.paid,0)"
    ).fetchall()
    rec_summary, rec_od_count, rec_od_amount, rec_top = _finance_aging_summary(rec_rows, 'received')
    pay_summary, pay_od_count, pay_od_amount, pay_top = _finance_aging_summary(pay_rows, 'paid')
    return {
        'buckets': list(_AGING_BUCKETS),
        'receivables': rec_summary,
        'payables': pay_summary,
        'overdue': {
            'receivable_count': rec_od_count,
            'receivable_amount': rec_od_amount,
            'payable_count': pay_od_count,
            'payable_amount': pay_od_amount,
        },
        'top_overdue_receivables': rec_top,
        'top_overdue_payables': pay_top,
    }


@bp.route('/analytics/finance-health')
@login_required
def api_analytics_finance_health():
    """财务健康度：应收/应付账龄分段计数与金额 + 逾期计数/Top（不返回客户/供应商名）
    P16-A：admin/staff/finance 全量；viewer 汇总（无明细单号）；sales 仅本人销售单应收；purchase 仅本人采购单应付；warehouse 403"""
    role = session.get('role')
    if role not in PRESET_ROLES:
        return _role_403()
    db = get_db()
    if role in ('admin', 'staff', 'finance'):
        return ok(_finance_health_payload(db))
    if role == 'warehouse':
        return _role_403()
    if role == 'viewer':
        fh = _finance_health_payload(db)
        return ok({
            'scope': 'global_summary', 'role': 'viewer', 'buckets': fh['buckets'],
            'receivables': fh['receivables'], 'payables': fh['payables'], 'overdue': fh['overdue'],
            'basis': '全局应收/应付账龄汇总（当前时点快照；不返回明细单号/往来单位）',
        })
    me = session.get('real_name') or session.get('username') or ''
    if role == 'sales':
        rows = db.execute(
            "SELECT r.id, r.order_no, r.amount, r.received, r.created_at, r.due_date "
            "FROM receivables r JOIN sales_orders o ON o.id=r.order_id "
            "WHERE o.created_by=? AND IFNULL(r.amount,0) > IFNULL(r.received,0)", (me,)).fetchall()
        summary, od_c, od_a, od_top = _finance_aging_summary(rows, 'received')
        return ok({
            'scope': 'self', 'role': 'sales', 'buckets': list(_AGING_BUCKETS),
            'receivables': summary,
            'overdue': {'receivable_count': od_c, 'receivable_amount': od_a},
            'top_overdue_receivables': od_top,
            'basis': '仅本人 created_by 销售单产生的未结清应收账龄与逾期（当前时点快照）；不含应付/全局数据',
        })
    # purchase：仅本人 created_by 采购单产生的应付
    rows = db.execute(
        "SELECT p.id, p.order_no, p.amount, p.paid, p.created_at, p.due_date "
        "FROM payables p JOIN purchase_orders o ON o.id=p.order_id "
        "WHERE o.created_by=? AND IFNULL(p.amount,0) > IFNULL(p.paid,0)", (me,)).fetchall()
    summary, od_c, od_a, od_top = _finance_aging_summary(rows, 'paid')
    return ok({
        'scope': 'self', 'role': 'purchase', 'buckets': list(_AGING_BUCKETS),
        'payables': summary,
        'overdue': {'payable_count': od_c, 'payable_amount': od_a},
        'top_overdue_payables': od_top,
        'basis': '仅本人 created_by 采购单产生的未结清应付账龄与逾期（当前时点快照）；不含应收/全局数据',
    })


# ============================================================
# P13-D：库存分布与周转只读聚合（仓库分布 + 近 6 月出入库/周转估算）
# ============================================================
@bp.route('/analytics/stock-distribution')
@login_required
def api_analytics_stock_distribution():
    """按仓库汇总库存数量/商品数/低库存数/库存金额（cost_price×分仓库存估算，元）与商品汇总
    P16-A：sales/purchase 403；warehouse 仅数量口径（无金额/成本/售价）；viewer 可看库存金额（老板看板）；admin/staff/finance 全量"""
    role = session.get('role')
    if role not in PRESET_ROLES:
        return _role_403()
    if role in ('sales', 'purchase'):
        return _role_403()
    db = get_db()
    whs = db.execute("SELECT id, name FROM warehouses ORDER BY id").fetchall()
    wh_map = {}
    order = []
    for w in whs:
        wid = w['id']
        order.append(wid)
        wh_map[wid] = {
            'warehouse_id': wid, 'warehouse_name': w['name'],
            'sku_count': 0, 'stock_qty': 0, 'low_stock_count': 0,
            'stock_value': 0.0, 'items': [],
        }
    rows = db.execute(
        "SELECT ps.warehouse_id, ps.product_id, IFNULL(ps.stock,0) AS stock, "
        "p.code, p.name, p.spec, p.unit, p.status, "
        "IFNULL(p.safety_stock,0) AS safety_stock, IFNULL(p.cost_price,0) AS cost_price "
        "FROM product_stocks ps JOIN products p ON p.id=ps.product_id "
        "ORDER BY ps.warehouse_id, p.id"
    ).fetchall()
    totals_fen = 0
    for r in rows:
        wid = r['warehouse_id']
        if wid not in wh_map:
            order.append(wid)
            wh_map[wid] = {
                'warehouse_id': wid, 'warehouse_name': '仓库#%s' % wid,
                'sku_count': 0, 'stock_qty': 0, 'low_stock_count': 0,
                'stock_value': 0.0, 'items': [],
            }
        w = wh_map[wid]
        stock = int(r['stock'] or 0)
        safe = int(r['safety_stock'] or 0)
        cost = int(r['cost_price'] or 0)
        if r['status'] == 1 and stock <= safe:
            w['low_stock_count'] += 1
        if stock > 0:
            value_fen = stock * cost
            totals_fen += value_fen
            w['sku_count'] += 1
            w['stock_qty'] += stock
            w['items'].append({
                'product_id': r['product_id'], 'code': r['code'], 'name': r['name'],
                'spec': r['spec'] or '', 'unit': r['unit'] or '',
                'stock': stock, 'safety_stock': safe,
                'cost_price_yuan': round(cost / 100.0, 2),
                'stock_value_yuan': round(value_fen / 100.0, 2),
            })
    for w in wh_map.values():
        w['items'].sort(key=lambda x: (-x['stock_value_yuan'], x['product_id']))
    out = [wh_map[wid] for wid in order]
    for w in out:
        fen = sum(int(round(it['stock_value_yuan'] * 100)) for it in w['items'])
        w['stock_value'] = round(fen / 100.0, 2)
    total_fen = sum(int(round(w['stock_value'] * 100)) for w in out)
    if role == 'warehouse':
        # P16-A：warehouse 仅数量口径（不返回库存金额/成本/售价）
        wh_out = []
        for w in out:
            items = [{
                'product_id': it['product_id'], 'code': it['code'], 'name': it['name'],
                'spec': it['spec'], 'unit': it['unit'], 'stock': it['stock'], 'safety_stock': it['safety_stock'],
            } for it in w['items']]
            items.sort(key=lambda x: (-x['stock'], x['product_id']))
            wh_out.append({
                'warehouse_id': w['warehouse_id'], 'warehouse_name': w['warehouse_name'],
                'sku_count': w['sku_count'], 'stock_qty': w['stock_qty'],
                'low_stock_count': w['low_stock_count'], 'items': items,
            })
        tot = {'warehouse_count': len(out), 'sku_count': sum(w['sku_count'] for w in out),
               'stock_qty': sum(w['stock_qty'] for w in out),
               'low_stock_count': sum(w['low_stock_count'] for w in out)}
        return ok({'role': 'warehouse', 'scope': 'qty_only', 'warehouses': wh_out, 'totals': tot,
                   'basis': '仅数量口径：按仓库汇总商品数/库存数量/低库存数（低库存=启用商品且该仓库存≤安全库存）；不返回库存金额、成本、售价'})
    return ok({
        'warehouses': out,
        'totals': {
            'warehouse_count': len(out),
            'sku_count': sum(w['sku_count'] for w in out),
            'stock_qty': sum(w['stock_qty'] for w in out),
            'low_stock_count': sum(w['low_stock_count'] for w in out),
            'stock_value': round(total_fen / 100.0, 2),
        },
        'basis': '库存金额=分仓库存×products.cost_price 估算（元）；低库存=启用商品且该仓库存≤安全库存（仅统计已有分仓库存记录的商品）；items 仅列库存>0 商品',
    })


@bp.route('/analytics/stock-turnover')
@login_required
def api_analytics_stock_turnover():
    """近 6 月出入库数量（stock_logs 数量口径）与周转天数估算（只读，无金额）
    P16-A：sales/purchase 403；admin/staff/finance/warehouse/viewer 可读（均为数量/计数/周转口径）"""
    role = session.get('role')
    if role not in PRESET_ROLES:
        return _role_403()
    if role in ('sales', 'purchase'):
        return _role_403()
    db = get_db()
    months = _six_month_keys()
    start = months[0]
    rows = db.execute(
        "SELECT substr(created_at,1,7) AS m, "
        "IFNULL(SUM(CASE WHEN qty>0 THEN qty ELSE 0 END),0) AS in_qty, "
        "IFNULL(SUM(CASE WHEN qty<0 THEN -qty ELSE 0 END),0) AS out_qty, "
        "IFNULL(SUM(qty),0) AS net_qty, COUNT(*) AS log_count "
        "FROM stock_logs WHERE substr(created_at,1,7)>=? GROUP BY m", (start,)
    ).fetchall()
    mm = {r['m']: r for r in rows}
    month_rows = []
    for m in months:
        r = mm.get(m)
        month_rows.append({
            'month': m,
            'in_qty': int(r['in_qty'] or 0) if r else 0,
            'out_qty': int(r['out_qty'] or 0) if r else 0,
            'net_qty': int(r['net_qty'] or 0) if r else 0,
            'log_count': int(r['log_count'] or 0) if r else 0,
        })
    in_total = sum(x['in_qty'] for x in month_rows)
    out_total = sum(x['out_qty'] for x in month_rows)
    cur = db.execute("SELECT IFNULL(SUM(stock),0) AS s FROM products").fetchone()['s'] or 0
    avg_daily = out_total / 180.0
    days_est = round(cur / avg_daily, 1) if avg_daily > 0 else None
    return ok({
        'months': month_rows,
        'totals': {
            'in_qty_6m': in_total, 'out_qty_6m': out_total,
            'net_qty_6m': in_total - out_total,
            'log_count_6m': sum(x['log_count'] for x in month_rows),
        },
        'turnover': {
            'current_stock_qty': int(cur),
            'avg_daily_out': round(avg_daily, 2),
            'days_estimate': days_est,
        },
        'basis': '出入库数量=stock_logs.qty 正数为入/负数为出（含销售出库、采购入库、调拨、盘点、调整）；周转天数估算=当前商品总库存 ÷（近 180 天出库数量÷180），无出库记录返回 null',
    })



# ============================================================
# P15-C：经营分析中心（只读聚合 overview + 只读导出复用 /api/export/analytics）
# 口径全部复用现有接口：dashboard 趋势 / finance-health 账龄 / stock-health+stock-turnover 库存 /
# analytics/smart 客户分层 / profit_report 利润；不返回客户电话、员工薪资等敏感明细。
# ============================================================
def _parse_ymd(s):
    """严格解析 YYYY-MM-DD（长度必须 10）；非法返回 None"""
    try:
        if not isinstance(s, str) or len(s) != 10:
            return None
        return datetime.strptime(s, '%Y-%m-%d').date()
    except Exception:
        return None


def _resolve_analytics_range(raw_start, raw_end, today=None):
    """解析/校验经营分析日期区间（缺省本月1日~今天；格式错/start>end/超731天回退本月）。返回 (range_dict, months)"""
    today = today or datetime.now().date()
    raw_s = (raw_start or '').strip()
    raw_e = (raw_end or '').strip()
    default_s = today.replace(day=1)
    s = e = None
    fallback = False
    if not raw_s and not raw_e:
        s, e = default_s, today
    else:
        if raw_s:
            s = _parse_ymd(raw_s)
            if s is None:
                fallback = True
        if raw_e:
            e = _parse_ymd(raw_e)
            if e is None:
                fallback = True
        if not fallback:
            if s is None and e is not None:      # 仅传 end：取该月月初 → end
                s = e.replace(day=1)
            if e is None and s is not None:      # 仅传 start：start → 今天
                e = today
            if s is None or e is None:
                fallback = True
            elif s > e or (e - s).days > 731:    # start>end 或超过 2 年：非法回退默认本月
                fallback = True
    if fallback or s is None or e is None:
        s, e = default_s, today
        fallback = True
    start = s.strftime('%Y-%m-%d')
    end = e.strftime('%Y-%m-%d')
    days = (e - s).days + 1
    months = []
    yy, mm = s.year, s.month
    while (yy, mm) <= (e.year, e.month):
        months.append('%04d-%02d' % (yy, mm))
        mm += 1
        if mm > 12:
            yy += 1
            mm = 1
    rng = {'start': start, 'end': end, 'days': days, 'fallback': fallback, 'today': today.strftime('%Y-%m-%d')}
    return rng, months


def _analytics_overview_payload(db, raw_start, raw_end, today=None):
    rng, months = _resolve_analytics_range(raw_start, raw_end, today)
    start = rng['start']
    end = rng['end']
    days = rng['days']

    # ---- 1) 销售/毛利/回款趋势（与工作台 _build_trend_6m 同口径：status!='已取消'） ----
    so_rows = db.execute(
        "SELECT substr(order_date,1,7) AS m, IFNULL(SUM(final_amount),0) AS s, "
        "IFNULL(SUM(gross_profit),0) AS g, COUNT(*) AS c FROM sales_orders "
        "WHERE status!='已取消' AND order_date>=? AND order_date<=? GROUP BY m", (start, end)).fetchall()
    so_map = {r['m']: r for r in so_rows}
    rc_rows = db.execute(
        "SELECT substr(receipt_date,1,7) AS m, IFNULL(SUM(amount),0) AS v FROM receipts "
        "WHERE receipt_date>=? AND receipt_date<=? GROUP BY m", (start, end)).fetchall()
    rc_map = {r['m']: (r['v'] or 0) for r in rc_rows}
    trend = []
    for mkey in months:
        r = so_map.get(mkey)
        trend.append({
            'month': mkey,
            'sales': int(r['s'] or 0) if r else 0,
            'profit': int(r['g'] or 0) if r else 0,
            'orders': int(r['c'] or 0) if r else 0,
            'receipt': int(rc_map.get(mkey, 0)),
        })
    t_sales = sum(x['sales'] for x in trend)
    t_profit = sum(x['profit'] for x in trend)
    t_receipt = sum(x['receipt'] for x in trend)
    t_orders = sum(x['orders'] for x in trend)
    trend_totals = {
        'sales': t_sales, 'profit': t_profit, 'receipt': t_receipt, 'orders': t_orders,
        'avg_order': int(round(t_sales / t_orders)) if t_orders else 0,
        'gross_rate': round(t_profit / t_sales * 100, 2) if t_sales > 0 else 0,
    }

    # ---- 2) 应收/应付账龄（当前时点快照，复用 finance-health 口径） ----
    fh = _finance_health_payload(db)
    aging = {
        'buckets': fh['buckets'],
        'receivables': fh['receivables'],
        'payables': fh['payables'],
        'overdue': fh['overdue'],
        'top_overdue_receivables': fh['top_overdue_receivables'],
        'top_overdue_payables': fh['top_overdue_payables'],
    }

    # ---- 3) 库存健康 / 周转摘要（低库存 + 对账异常 + 库存金额估算 + 区间出入库） ----
    low = db.execute("SELECT COUNT(*) AS c FROM products WHERE status=1 AND IFNULL(stock,0)<=IFNULL(safety_stock,0)").fetchone()['c'] or 0
    mismatch = db.execute(
        "SELECT COUNT(*) AS c FROM products p WHERE IFNULL(p.stock,0) != "
        "IFNULL((SELECT SUM(ps.stock) FROM product_stocks ps WHERE ps.product_id=p.id),0)").fetchone()['c'] or 0
    stock_value = db.execute(
        "SELECT IFNULL(SUM(IFNULL(stock,0)*IFNULL(cost_price,0)),0) AS v FROM products WHERE status=1").fetchone()['v'] or 0
    cur_stock = db.execute("SELECT IFNULL(SUM(stock),0) AS s FROM products").fetchone()['s'] or 0
    sg = db.execute(
        "SELECT IFNULL(SUM(CASE WHEN qty>0 THEN qty ELSE 0 END),0) AS in_qty, "
        "IFNULL(SUM(CASE WHEN qty<0 THEN -qty ELSE 0 END),0) AS out_qty, COUNT(*) AS c "
        "FROM stock_logs WHERE substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?", (start, end)).fetchone()
    in_qty = int(sg['in_qty'] or 0)
    out_qty = int(sg['out_qty'] or 0)
    avg_daily = out_qty / float(days)
    days_est = round(cur_stock / avg_daily, 1) if out_qty > 0 else None
    top_low = [{
        'id': r['id'], 'code': r['code'], 'name': r['name'],
        'stock': int(r['stock'] or 0), 'safety_stock': int(r['safety_stock'] or 0), 'unit': r['unit'] or ''
    } for r in db.execute(
        "SELECT id, code, name, IFNULL(stock,0) AS stock, IFNULL(safety_stock,0) AS safety_stock, unit "
        "FROM products WHERE status=1 AND IFNULL(stock,0)<=IFNULL(safety_stock,0) "
        "ORDER BY (IFNULL(stock,0)-IFNULL(safety_stock,0)) ASC, id ASC LIMIT 5").fetchall()]
    stock = {
        'low_stock_count': int(low), 'stock_mismatch_count': int(mismatch), 'stock_value': int(stock_value),
        'in_qty': in_qty, 'out_qty': out_qty, 'log_count': int(sg['c'] or 0),
        'current_stock_qty': int(cur_stock), 'avg_daily_out': round(avg_daily, 2), 'days_estimate': days_est,
        'top_low_stock': top_low,
    }

    # ---- 4) 客户分层摘要（与 sales-health/smart 同口径：累计销售额 A 前20% / B 中30% / C 其余） ----
    cust_rows = db.execute(
        "SELECT c.id, COALESCE(SUM(o.final_amount),0) AS total_sales, COALESCE(SUM(o.gross_profit),0) AS total_profit "
        "FROM customers c LEFT JOIN sales_orders o ON o.customer_id=c.id AND o.status!='已取消' "
        "GROUP BY c.id ORDER BY total_sales DESC").fetchall()
    total_cust = len(cust_rows)
    a_n = max(1, int(total_cust * 0.2)) if total_cust else 0
    b_n = max(0, int(total_cust * 0.3)) if total_cust else 0
    layers = {k: {'count': 0, 'sales': 0, 'profit': 0} for k in ('A', 'B', 'C')}
    for i, c in enumerate(cust_rows):
        layer = 'A' if i < a_n else ('B' if i < a_n + b_n else 'C')
        layers[layer]['count'] += 1
        layers[layer]['sales'] += int(c['total_sales'] or 0)
        layers[layer]['profit'] += int(c['total_profit'] or 0)
    customers = {
        'total': total_cust, 'layers': layers,
        'basis': "客户分层按累计销售额（全部历史，status!='已取消'）降序：A 前 20% / B 中间 30% / C 其余，与 /api/analytics/smart、/api/analytics/sales-health 口径一致",
    }

    # ---- 5) 利润摘要（与 /api/profit_report 同口径：仅已出库销售单明细） ----
    pr = db.execute(
        "SELECT IFNULL(SUM(i.amount),0) AS sales, IFNULL(SUM(i.cost_price*i.qty),0) AS cost, "
        "IFNULL(SUM(i.amount - i.cost_price*i.qty),0) AS gp, IFNULL(SUM(i.qty),0) AS qty, "
        "COUNT(DISTINCT o.id) AS orders FROM sales_order_items i JOIN sales_orders o ON o.id=i.order_id "
        "WHERE o.status='已出库' AND o.order_date>=? AND o.order_date<=?", (start, end)).fetchone()
    p_sales = int(pr['sales'] or 0)
    p_cost = int(pr['cost'] or 0)
    p_gp = int(pr['gp'] or 0)
    top_products = []
    for r in db.execute(
        "SELECT p.id, p.code, p.name, IFNULL(SUM(i.qty),0) AS qty, IFNULL(SUM(i.amount),0) AS sales_amount, "
        "IFNULL(SUM(i.cost_price*i.qty),0) AS cost_amount, IFNULL(SUM(i.amount - i.cost_price*i.qty),0) AS gross_profit "
        "FROM sales_order_items i JOIN sales_orders o ON o.id=i.order_id JOIN products p ON p.id=i.product_id "
        "WHERE o.status='已出库' AND o.order_date>=? AND o.order_date<=? GROUP BY p.id ORDER BY gross_profit DESC LIMIT 5",
        (start, end)).fetchall():
        sa = int(r['sales_amount'] or 0)
        gp_v = int(r['gross_profit'] or 0)
        top_products.append({
            'id': r['id'], 'code': r['code'], 'name': r['name'], 'qty': int(r['qty'] or 0),
            'sales_amount': sa, 'cost_amount': int(r['cost_amount'] or 0), 'gross_profit': gp_v,
            'gross_rate': round(gp_v / sa * 100, 2) if sa > 0 else 0,
        })
    cx = db.execute(
        "SELECT COUNT(*) AS c, IFNULL(SUM(final_amount),0) AS v FROM sales_orders "
        "WHERE status='已取消' AND order_date>=? AND order_date<=?", (start, end)).fetchone()
    profit = {
        'sales_amount': p_sales, 'cost_amount': p_cost, 'gross_profit': p_gp,
        'gross_rate': round(p_gp / p_sales * 100, 2) if p_sales > 0 else 0,
        'qty': int(pr['qty'] or 0), 'orders': int(pr['orders'] or 0),
        'cancelled_orders': int(cx['c'] or 0), 'cancelled_amount': int(cx['v'] or 0),
        'top_products': top_products,
    }

    basis = {
        'sales_trend': "销售额/毛利/订单数取 sales_orders（status!='已取消'，order_date 在区间内，含待确认单，与工作台趋势同口径）；回款取 receipts.receipt_date 在区间内；金额单位分",
        'aging': '应收/应付账龄=未结清余额按创建日期距今天数分段（当前时点快照，不随区间变化；与 /api/analytics/finance-health 同口径）',
        'stock': '低库存=启用商品 stock<=safety_stock；库存金额估算=SUM(stock×cost_price)（启用商品）；周转天数估算=当前总库存÷(区间出库数量÷区间天数)，无出库为 null；与 /api/analytics/stock-health、/api/analytics/stock-turnover 同口径',
        'customers': customers['basis'],
        'profit': "利润摘要与 /api/profit_report 同口径：仅统计已出库销售单明细（SUM(items.amount)、成本=SUM(cost_price×qty)），不含待确认单",
    }
    return {
        'range': rng,
        'sales_trend': {'months': trend, 'totals': trend_totals},
        'aging': aging,
        'stock': stock,
        'customers': customers,
        'profit': profit,
        'basis': basis,
    }


def _unattributed_counts(db, role):
    """P16：归属口径下的“未归属”历史数据计数（created_by 为空，不计入本人统计，也不编造归属）"""
    def _cnt(sql, args=()):
        try:
            return int(db.execute(sql, args).fetchone()[0] or 0)
        except Exception:
            return 0
    if role == 'sales':
        return {
            'sales_orders': _cnt("SELECT COUNT(*) FROM sales_orders WHERE IFNULL(created_by,'')=''"),
            'receipts': _cnt("SELECT COUNT(*) FROM receipts WHERE IFNULL(created_by,'')=''"),
        }
    if role == 'purchase':
        return {
            'purchase_orders': _cnt("SELECT COUNT(*) FROM purchase_orders WHERE IFNULL(created_by,'')=''"),
            'payments': _cnt("SELECT COUNT(*) FROM payments WHERE IFNULL(created_by,'')=''"),
        }
    if role == 'warehouse':
        return {
            'stock_transfers': _cnt("SELECT COUNT(*) FROM stock_transfers WHERE IFNULL(created_by,'')=''"),
            'stock_check_orders': _cnt("SELECT COUNT(*) FROM stock_check_orders WHERE IFNULL(created_by,'')=''"),
        }
    return {}


def _analytics_overview_sales(db, me, raw_start, raw_end, today=None):
    """sales 口径：仅本人 created_by 销售单/回款 + 本人 follower 客户待跟进 + 本人应收（无毛利/成本/全局/库存金额/客户分层）"""
    rng, months = _resolve_analytics_range(raw_start, raw_end, today)
    start, end, days = rng['start'], rng['end'], rng['days']
    so_rows = db.execute(
        "SELECT substr(order_date,1,7) AS m, IFNULL(SUM(final_amount),0) AS s, COUNT(*) AS c "
        "FROM sales_orders WHERE status!='已取消' AND created_by=? AND order_date>=? AND order_date<=? GROUP BY m",
        (me, start, end)).fetchall()
    so_map = {r['m']: r for r in so_rows}
    rc_rows = db.execute(
        "SELECT substr(receipt_date,1,7) AS m, IFNULL(SUM(amount),0) AS v FROM receipts "
        "WHERE created_by=? AND receipt_date>=? AND receipt_date<=? GROUP BY m", (me, start, end)).fetchall()
    rc_map = {r['m']: int(r['v'] or 0) for r in rc_rows}
    trend = [{
        'month': m,
        'sales': int((so_map.get(m) or {'s': 0})['s'] or 0),
        'orders': int((so_map.get(m) or {'c': 0})['c'] or 0),
        'receipt': rc_map.get(m, 0),
    } for m in months]
    t_sales = sum(x['sales'] for x in trend)
    t_orders = sum(x['orders'] for x in trend)
    t_receipt = sum(x['receipt'] for x in trend)
    rec = db.execute(
        "SELECT COUNT(*) AS open_cnt, IFNULL(SUM(r.amount-r.received),0) AS open_amt, "
        "IFNULL(SUM(CASE WHEN IFNULL(r.due_date,'')!='' AND r.due_date<? AND r.amount>r.received THEN 1 ELSE 0 END),0) AS od_cnt, "
        "IFNULL(SUM(CASE WHEN IFNULL(r.due_date,'')!='' AND r.due_date<? AND r.amount>r.received THEN r.amount-r.received ELSE 0 END),0) AS od_amt "
        "FROM receivables r JOIN sales_orders o ON o.id=r.order_id "
        "WHERE o.created_by=? AND IFNULL(r.amount,0)>IFNULL(r.received,0)",
        (rng['today'], rng['today'], me)).fetchone()
    due_follow = db.execute(
        "SELECT COUNT(*) AS c FROM customer_follows WHERE follower=? AND IFNULL(next_date,'')!='' AND next_date<=?",
        (me, rng['today'])).fetchone()['c'] or 0
    follow_total = db.execute(
        "SELECT COUNT(*) AS c FROM customer_follows WHERE follower=?", (me,)).fetchone()['c'] or 0
    return {
        'role': 'sales', 'scope': 'self', 'range': rng,
        'sales_trend': {
            'months': trend,
            'totals': {
                'sales': t_sales, 'receipt': t_receipt, 'orders': t_orders,
                'avg_order': int(round(t_sales / t_orders)) if t_orders else 0,
            },
        },
        'receivables': {
            'open_count': int(rec['open_cnt'] or 0), 'open_amount': int(rec['open_amt'] or 0),
            'overdue_count': int(rec['od_cnt'] or 0), 'overdue_amount': int(rec['od_amt'] or 0),
        },
        'followups': {'due_count': int(due_follow), 'total_count': int(follow_total or 0)},
        'unattributed': _unattributed_counts(db, 'sales'),
        'basis': {
            'sales_trend': "仅本人 created_by=当前用户 的销售单（status!='已取消'，order_date 在区间内）与本人 created_by 登记的回款（receipt_date 在区间内）；金额单位分；不返回毛利/成本/全局数据",
            'receivables': '仅本人 created_by 销售单产生的未结清应收与逾期（当前时点快照，due_date 早于今天）',
            'followups': '仅统计客户跟进 follower=当前用户（按姓名/账号文本匹配；重名时只按当前用户匹配，不做跨用户合并）；到期=next_date<=今天',
            'unattributed': 'created_by 为空的历史单据记为“未归属”，不计入本人统计（不编造归属）',
        },
    }


def _analytics_overview_purchase(db, me, raw_start, raw_end, today=None):
    """purchase 口径：仅本人 created_by 采购单/付款 + 本人应付（无销售/利润/库存金额/客户数据）"""
    rng, months = _resolve_analytics_range(raw_start, raw_end, today)
    start, end = rng['start'], rng['end']
    po_rows = db.execute(
        "SELECT substr(order_date,1,7) AS m, IFNULL(SUM(final_amount),0) AS s, COUNT(*) AS c "
        "FROM purchase_orders WHERE status!='已取消' AND created_by=? AND order_date>=? AND order_date<=? GROUP BY m",
        (me, start, end)).fetchall()
    po_map = {r['m']: r for r in po_rows}
    pm_rows = db.execute(
        "SELECT substr(payment_date,1,7) AS m, IFNULL(SUM(amount),0) AS v FROM payments "
        "WHERE created_by=? AND payment_date>=? AND payment_date<=? GROUP BY m", (me, start, end)).fetchall()
    pm_map = {r['m']: int(r['v'] or 0) for r in pm_rows}
    trend = [{
        'month': m,
        'purchase': int((po_map.get(m) or {'s': 0})['s'] or 0),
        'orders': int((po_map.get(m) or {'c': 0})['c'] or 0),
        'payment': pm_map.get(m, 0),
    } for m in months]
    t_purchase = sum(x['purchase'] for x in trend)
    t_orders = sum(x['orders'] for x in trend)
    t_payment = sum(x['payment'] for x in trend)
    ap = db.execute(
        "SELECT COUNT(*) AS open_cnt, IFNULL(SUM(p.amount-p.paid),0) AS open_amt, "
        "IFNULL(SUM(CASE WHEN IFNULL(p.due_date,'')!='' AND p.due_date<? AND p.amount>p.paid THEN 1 ELSE 0 END),0) AS od_cnt, "
        "IFNULL(SUM(CASE WHEN IFNULL(p.due_date,'')!='' AND p.due_date<? AND p.amount>p.paid THEN p.amount-p.paid ELSE 0 END),0) AS od_amt "
        "FROM payables p JOIN purchase_orders o ON o.id=p.order_id "
        "WHERE o.created_by=? AND IFNULL(p.amount,0)>IFNULL(p.paid,0)",
        (rng['today'], rng['today'], me)).fetchone()
    return {
        'role': 'purchase', 'scope': 'self', 'range': rng,
        'purchase_trend': {
            'months': trend,
            'totals': {
                'purchase': t_purchase, 'payment': t_payment, 'orders': t_orders,
                'avg_order': int(round(t_purchase / t_orders)) if t_orders else 0,
            },
        },
        'payables': {
            'open_count': int(ap['open_cnt'] or 0), 'open_amount': int(ap['open_amt'] or 0),
            'overdue_count': int(ap['od_cnt'] or 0), 'overdue_amount': int(ap['od_amt'] or 0),
        },
        'supplier_followups': {'supported': False, 'note': '供应商主档无跟进字段，本版不提供供应商待跟进（不编造归属）'},
        'unattributed': _unattributed_counts(db, 'purchase'),
        'basis': {
            'purchase_trend': "仅本人 created_by=当前用户 的采购单（status!='已取消'，order_date 在区间内）与本人 created_by 登记的付款（payment_date 在区间内）；金额单位分；不返回销售/利润/库存金额",
            'payables': '仅本人 created_by 采购单产生的未结清应付与逾期（当前时点快照，due_date 早于今天）',
            'unattributed': 'created_by 为空的历史单据记为“未归属”，不计入本人统计（不编造归属）',
        },
    }


def _analytics_overview_warehouse(db, me, raw_start, raw_end, today=None):
    """warehouse 口径：仅库存数量/低库存数/调拨盘点计数/流水计数（不返回任何金额、成本、利润、应收应付）"""
    rng, months = _resolve_analytics_range(raw_start, raw_end, today)
    start, end, days = rng['start'], rng['end'], rng['days']
    low = db.execute(
        "SELECT COUNT(*) AS c FROM products WHERE status=1 AND IFNULL(stock,0)<=IFNULL(safety_stock,0)"
    ).fetchone()['c'] or 0
    mismatch = db.execute(
        "SELECT COUNT(*) AS c FROM products p WHERE IFNULL(p.stock,0) != "
        "IFNULL((SELECT SUM(ps.stock) FROM product_stocks ps WHERE ps.product_id=p.id),0)"
    ).fetchone()['c'] or 0
    cur_stock = db.execute("SELECT IFNULL(SUM(stock),0) AS s FROM products").fetchone()['s'] or 0
    sg = db.execute(
        "SELECT IFNULL(SUM(CASE WHEN qty>0 THEN qty ELSE 0 END),0) AS in_qty, "
        "IFNULL(SUM(CASE WHEN qty<0 THEN -qty ELSE 0 END),0) AS out_qty, COUNT(*) AS c "
        "FROM stock_logs WHERE substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?", (start, end)).fetchone()
    in_qty = int(sg['in_qty'] or 0)
    out_qty = int(sg['out_qty'] or 0)
    avg_daily = out_qty / float(days)
    days_est = round(cur_stock / avg_daily, 1) if out_qty > 0 else None

    def _month_counts(table):
        rows = db.execute(
            "SELECT substr(created_at,1,7) AS m, COUNT(*) AS c FROM %s "
            "WHERE substr(created_at,1,10)>=? AND substr(created_at,1,10)<=? GROUP BY m" % table, (start, end)
        ).fetchall()
        return {r['m']: int(r['c'] or 0) for r in rows}

    log_map = _month_counts('stock_logs')
    tr_map = _month_counts('stock_transfers')
    ck_map = _month_counts('stock_check_orders')
    month_rows = [{'month': m, 'stock_logs': log_map.get(m, 0),
                   'transfers': tr_map.get(m, 0), 'checks': ck_map.get(m, 0)} for m in months]
    transfers_in_range = sum(x['transfers'] for x in month_rows)
    checks_in_range = sum(x['checks'] for x in month_rows)
    tr_pending = db.execute(
        "SELECT COUNT(*) AS c FROM stock_transfers WHERE status='待确认' AND created_by=?", (me,)).fetchone()['c'] or 0
    ck_pending = db.execute(
        "SELECT COUNT(*) AS c FROM stock_check_orders WHERE status='待确认' AND created_by=?", (me,)).fetchone()['c'] or 0
    return {
        'role': 'warehouse', 'scope': 'stock_qty_only', 'range': rng,
        'stock': {
            'low_stock_count': int(low), 'stock_mismatch_count': int(mismatch),
            'in_qty': in_qty, 'out_qty': out_qty, 'log_count': int(sg['c'] or 0),
            'current_stock_qty': int(cur_stock), 'avg_daily_out': round(avg_daily, 2), 'days_estimate': days_est,
        },
        'counts': {
            'transfers_in_range': transfers_in_range, 'checks_in_range': checks_in_range,
            'transfers_pending_mine': int(tr_pending), 'checks_pending_mine': int(ck_pending),
        },
        'months': month_rows,
        'unattributed': _unattributed_counts(db, 'warehouse'),
        'basis': {
            'stock': '低库存=启用商品 stock<=safety_stock；区间入/出库数量与流水计数取 stock_logs（数量口径）；周转天数估算=当前总库存÷(区间出库数量÷区间天数)，无出库为 null；不含任何金额/成本',
            'counts': '区间调拨/盘点单数按 created_at 落在区间内计数；待确认按 status=待确认 且 created_by=当前用户',
            'unattributed': 'created_by 为空的历史调拨/盘点单记为“未归属”，不计入本人待确认统计',
        },
    }


def _analytics_overview_viewer(db, raw_start, raw_end, today=None):
    """viewer 口径：全局经营总览（销售额/毛利/回款/应收应付汇总/库存数量/周转摘要）；
    不返回客户分层、利润明细/成本明细、Top 明细订单、库存金额/低库存明细、任何联系方式。"""
    full = _analytics_overview_payload(db, raw_start, raw_end, today)
    ag = full['aging']
    sk = full['stock']
    return {
        'role': 'viewer', 'scope': 'global_summary', 'blocks': ['sales_trend', 'aging', 'stock'],
        'hidden_blocks': ['customers', 'profit'],
        'range': full['range'],
        'sales_trend': full['sales_trend'],
        'aging': {
            'buckets': ag['buckets'], 'receivables': ag['receivables'],
            'payables': ag['payables'], 'overdue': ag['overdue'],
        },
        'stock': {k: sk[k] for k in ('low_stock_count', 'stock_mismatch_count', 'in_qty', 'out_qty',
                                     'log_count', 'current_stock_qty', 'avg_daily_out', 'days_estimate')},
        'basis': {
            'sales_trend': full['basis']['sales_trend'],
            'aging': '全局应收/应付账龄汇总（当前时点快照；不返回明细单号/往来单位）',
            'stock': '低库存=启用商品 stock<=safety_stock；区间入/出库与流水计数取 stock_logs；周转天数估算=当前总库存÷(区间出库数量÷区间天数)，无出库为 null；不返回库存金额估算',
        },
    }


@bp.route('/analytics/overview')
@login_required
def api_analytics_overview():
    """P15-C/P16-A 经营分析中心总览（只读，角色化口径）。

    - admin/staff/finance：全量五区块（销售/毛利/回款趋势、账龄、库存健康/周转、客户分层、利润摘要）
    - sales：仅本人 created_by 销售/回款 + 本人应收 + 本人 follower 客户待跟进（sales_trend 不含 profit）
    - purchase：仅本人 created_by 采购/付款 + 本人应付（purchase_trend）
    - warehouse：仅库存数量/低库存数/调拨盘点计数/流水计数（无金额）
    - viewer：全局经营总览（sales_trend/aging/stock 汇总；隐藏 customers/profit；无明细订单）
    - 非法角色 403；日期范围 ?start=&end= 缺省本月，非法回退本月（range.fallback=true）。
    """
    role = session.get('role')
    if role not in PRESET_ROLES:
        return _role_403()
    db = get_db()
    raw_s, raw_e = request.args.get('start'), request.args.get('end')
    if role in ('admin', 'staff', 'finance'):
        return ok(_analytics_overview_payload(db, raw_s, raw_e))
    me = session.get('real_name') or session.get('username') or ''
    if role == 'sales':
        return ok(_analytics_overview_sales(db, me, raw_s, raw_e))
    if role == 'purchase':
        return ok(_analytics_overview_purchase(db, me, raw_s, raw_e))
    if role == 'warehouse':
        return ok(_analytics_overview_warehouse(db, me, raw_s, raw_e))
    return ok(_analytics_overview_viewer(db, raw_s, raw_e))