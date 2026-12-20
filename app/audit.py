# -*- coding: utf-8 -*-
"""数据一致性只读审计（P4-A；资金口径 P5-A 修正）

只执行 SELECT，不修改任何数据；供 /api/audit/consistency 与离线审计脚本共用。
金额单位：库内为「分」；接口与审计文件展示时换算为「元」。
"""


def _fen_to_yuan(fen):
    return round((fen or 0) / 100.0, 2)


def _status_expected(amount, paid):
    """按金额推导应有状态：未收/部分收款/已收完（应付同理）"""
    amount = amount or 0
    paid = paid or 0
    if paid >= amount:
        return '已收完'
    if paid > 0:
        return '部分收款'
    return '未收'


def audit_gross_profit_rows(db):
    """A1：已出库、有优惠，且毛利仍是旧口径 total_amount - total_cost（未扣优惠）的销售单"""
    return db.execute(
        "SELECT o.id, o.order_no, o.order_date, o.customer_id, c.name AS customer_name, "
        "o.total_amount, o.discount, o.final_amount, o.total_cost, o.gross_profit "
        "FROM sales_orders o LEFT JOIN customers c ON c.id=o.customer_id "
        "WHERE o.status='已出库' AND o.discount > 0 "
        "AND o.gross_profit = (o.total_amount - o.total_cost) ORDER BY o.id"
    ).fetchall()


def audit_receivable_rows(db):
    """A2：应收 status 与 received/amount 推导结果不一致的行"""
    rows = db.execute(
        "SELECT r.id, r.order_no, r.customer_id, c.name AS customer_name, r.amount, r.received, "
        "r.status, r.due_date FROM receivables r LEFT JOIN customers c ON c.id=r.customer_id "
        "ORDER BY r.id"
    ).fetchall()
    bad = []
    for r in rows:
        exp = _status_expected(r['amount'], r['received'])
        if (r['status'] or '') != exp:
            d = dict(r)
            d['expected_status'] = exp
            bad.append(d)
    return bad


def audit_payable_rows(db):
    """A2：应付 status 与 paid/amount 推导结果不一致的行"""
    rows = db.execute(
        "SELECT p.id, p.order_no, p.supplier_id, s.name AS supplier_name, p.amount, p.paid, "
        "p.status, p.due_date FROM payables p LEFT JOIN suppliers s ON s.id=p.supplier_id "
        "ORDER BY p.id"
    ).fetchall()
    bad = []
    _map = {'已收完': '已付完', '部分收款': '部分付款', '未收': '未付'}
    for r in rows:
        exp = _map.get(_status_expected(r['amount'], r['paid']), '')
        if (r['status'] or '') != exp:
            d = dict(r)
            d['expected_status'] = exp
            bad.append(d)
    return bad


def audit_fund_balance_rows(db):
    """A3：资金账户 balance 与该账户最新一条 fund_logs.after_balance 的差异（P5-A 口径修正）

    返回 (真异常行, 期初记法提示行, 无流水账户行)。
    - 无流水账户：只列示余额（视为期初/种子值），不计异常；
    - 期初记法提示（fund_opening_diff）：balance != 最新 after_balance，但
        implied_opening = balance - SUM(amount) > 0，且
        last_before_balance == implied_opening，且
        last_after_balance == last_before_balance + last_amount（本笔流水自身口径一致），且
        balance == last_before_balance + SUM(amount)
      说明历史流水 after_balance 按「期初 + 本笔」单笔口径记录（每笔都以同一期初为基数、未链式累加），
      差异来自期初未纳入 after_balance，不是资金丢失；
    - 其余不一致（含最新 after_balance 为空、无法被期初解释）→ 真异常。
    """
    rows = db.execute(
        "SELECT a.id, a.code, a.name, a.atype, a.balance, "
        "  (SELECT f.after_balance FROM fund_logs f WHERE f.account_id=a.id "
        "   ORDER BY f.id DESC LIMIT 1) AS last_after_balance, "
        "  (SELECT f.before_balance FROM fund_logs f WHERE f.account_id=a.id "
        "   ORDER BY f.id DESC LIMIT 1) AS last_before_balance, "
        "  (SELECT f.amount FROM fund_logs f WHERE f.account_id=a.id "
        "   ORDER BY f.id DESC LIMIT 1) AS last_amount, "
        "  (SELECT COUNT(*) FROM fund_logs f WHERE f.account_id=a.id) AS log_count, "
        "  IFNULL((SELECT SUM(f.amount) FROM fund_logs f WHERE f.account_id=a.id), 0) AS sum_amount "
        "FROM fund_accounts a ORDER BY a.id"
    ).fetchall()
    bad, opening_diff, no_log = [], [], []
    for r in rows:
        d = dict(r)
        if not d.get('log_count'):
            no_log.append(d)
            continue
        balance = d['balance'] or 0
        last = d.get('last_after_balance')
        last_before = d.get('last_before_balance')
        last_amt = d.get('last_amount') or 0
        sum_amt = d.get('sum_amount') or 0
        d['implied_opening'] = balance - sum_amt
        if last is None:
            d['diff'] = balance
            bad.append(d)
            continue
        if balance == last:
            continue
        d['diff'] = balance - last
        explained = (
            d['implied_opening'] > 0
            and last_before is not None
            and last_before == d['implied_opening']
            and last == last_before + last_amt
            and balance == last_before + sum_amt
        )
        if explained:
            opening_diff.append(d)
        else:
            bad.append(d)
    return bad, opening_diff, no_log


def audit_summary(db):
    """汇总（接口用）：只返回各审计项计数与影响金额，不含明细/客户信息。
    total_issues 只计真异常；fund_opening_diff 为期初记法提示，另计，不混入 total_issues。"""
    gp = audit_gross_profit_rows(db)
    gp_diff = sum(((r['final_amount'] or 0) - (r['total_cost'] or 0)) - (r['gross_profit'] or 0) for r in gp)
    rec = audit_receivable_rows(db)
    pay = audit_payable_rows(db)
    fb, fo, fb_nolog = audit_fund_balance_rows(db)
    fb_diff = sum(r['diff'] for r in fb)
    fo_diff = sum(r['diff'] for r in fo)
    total = len(gp) + len(rec) + len(pay) + len(fb)
    return {
        'gross_profit_legacy': {'count': len(gp), 'diff_amount': _fen_to_yuan(gp_diff)},
        'receivables_status': {'count': len(rec), 'amount': _fen_to_yuan(sum(r['amount'] or 0 for r in rec))},
        'payables_status': {'count': len(pay), 'amount': _fen_to_yuan(sum(r['amount'] or 0 for r in pay))},
        'fund_balance': {'count': len(fb), 'diff_amount': _fen_to_yuan(fb_diff)},
        'fund_opening_diff': {'count': len(fo), 'diff_amount': _fen_to_yuan(fo_diff)},
        'fund_no_log_accounts': len(fb_nolog),
        'total_issues': total,
    }