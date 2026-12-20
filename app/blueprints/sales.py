# -*- coding: utf-8 -*-
from flask import Blueprint, request, session
from datetime import datetime, timedelta
import re
from ..models import (get_db, now_str, today_str, to_int, yuan_to_fen, fen_to_yuan,
                      gen_no, atomic_deduct_stock, atomic_add_stock, log_stock, log_op,
                      begin_immediate, insert_with_gen_no)
import sqlite3
from ..security import login_required
from ..utils import ok, fail, page_args
from ..role_scope import mask_sales_order
from .base import _product_image_url

bp = Blueprint('sales', __name__)


@bp.route('/sales_orders')
@login_required
def api_so_list():
    db = get_db()
    keyword = (request.args.get('keyword') or '').strip()
    status = (request.args.get('status') or '').strip()
    month = (request.args.get('month') or '').strip()
    if month and not re.match(r'^\d{4}-(0[1-9]|1[0-2])$', month):
        return fail('月份格式应为 YYYY-MM')
    sql = ("SELECT o.*, c.name AS customer_name, w.name AS warehouse_name "
           "FROM sales_orders o LEFT JOIN customers c ON c.id=o.customer_id "
           "LEFT JOIN warehouses w ON w.id=o.warehouse_id WHERE 1=1")
    params = []
    if keyword:
        sql += " AND (o.order_no LIKE ? OR c.name LIKE ?)"
        like = '%' + keyword + '%'
        params.extend([like, like])
    if status:
        sql += " AND o.status=?"
        params.append(status)
    if month:
        sql += " AND substr(o.order_date,1,7)=?"
        params.append(month)
    limit, offset = page_args(300)
    sql += " ORDER BY o.id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    rows = [dict(r) for r in db.execute(sql, params).fetchall()]
    # P16-B：sales/viewer 隐藏 total_cost/gross_profit（置 null，键保留）
    return ok([mask_sales_order(o) for o in rows])


@bp.route('/sales_orders/<int:oid>')
@login_required
def api_so_detail(oid):
    db = get_db()
    order = db.execute(
        "SELECT o.*, c.name AS customer_name, c.contact, c.phone, w.name AS warehouse_name "
        "FROM sales_orders o LEFT JOIN customers c ON c.id=o.customer_id "
        "LEFT JOIN warehouses w ON w.id=o.warehouse_id WHERE o.id=?", (oid,)
    ).fetchone()
    if not order:
        return fail('订单不存在')
    items = db.execute(
        "SELECT i.*, p.code AS product_code, p.name AS product_name, p.unit "
        "FROM sales_order_items i LEFT JOIN products p ON p.id=i.product_id WHERE i.order_id=?", (oid,)
    ).fetchall()
    data = dict(order)
    data['items'] = [dict(r) for r in items]
    # P16-B：sales/viewer 隐藏订单成本/毛利与明细 cost_price；viewer 另隐藏内嵌客户联系方式
    return ok(mask_sales_order(data, with_items=True))


def _so_timeline(db, order):
    """只读拼装销售订单时间线：创建 / 确认出库 / 取消（基于字段+operation_logs）"""
    no = order['order_no']
    logs = db.execute(
        "SELECT action, username, created_at FROM operation_logs "
        "WHERE module='销售订单' AND detail LIKE ? ORDER BY id ASC", ('%' + no + '%',)
    ).fetchall()
    by_action = {}
    for r in logs:
        by_action.setdefault(r['action'], r)
    st = order['status']
    tl = [{
        'key': 'created', 'title': '创建订单', 'time': order['created_at'] or '',
        'desc': '创建人：' + (order['created_by'] or '-'), 'done': True, 'current': st == '待确认'
    }]
    confirmed = (st == '已出库') or ('出库' in by_action)
    if confirmed:
        lg = by_action.get('出库')
        tl.append({
            'key': 'confirmed', 'title': '确认出库', 'time': (lg['created_at'] if lg else ''),
            'desc': ('操作人：' + (lg['username'] or '-') if lg else '订单已出库（历史无操作日志）'),
            'done': True, 'current': st == '已出库'
        })
    if st == '已取消':
        lg = by_action.get('取消')
        tl.append({
            'key': 'canceled', 'title': '取消订单', 'time': (lg['created_at'] if lg else ''),
            'desc': ('操作人：' + (lg['username'] or '-') if lg else '订单已取消（历史无操作日志）'),
            'done': True, 'current': True
        })
    if st == '待确认':
        tl.append({'key': 'waiting', 'title': '等待确认出库', 'time': '',
                   'desc': '尚未出库，不生成应收', 'done': False, 'current': False})
    return tl


def _so_related(db, order):
    """只读关联单据：应收、回款、库存流水计数、发票"""
    oid, no = order['id'], order['order_no']
    rec = db.execute(
        "SELECT id, order_no, amount, received, status, due_date, created_at "
        "FROM receivables WHERE order_id=? ORDER BY id DESC LIMIT 1", (oid,)
    ).fetchone()
    receipts = []
    if rec:
        receipts = [dict(r) for r in db.execute(
            "SELECT r.id, r.receipt_no, r.receipt_date, ri.amount, r.method "
            "FROM receipts r JOIN receipt_items ri ON ri.receipt_id=r.id "
            "WHERE ri.receivable_id=? ORDER BY r.id DESC", (rec['id'],)
        ).fetchall()]
    stock_cnt = db.execute(
        "SELECT COUNT(*) AS c FROM stock_logs WHERE ref_no=?", (no,)
    ).fetchone()['c']
    invoices = [dict(r) for r in db.execute(
        "SELECT id, invoice_no, invoice_type, total_amount, status, invoice_date "
        "FROM invoices WHERE related_order LIKE ? ORDER BY id DESC", ('%' + no + '%',)
    ).fetchall()]
    return {'receivable': dict(rec) if rec else None, 'receipts': receipts,
            'stock_logs_count': stock_cnt, 'invoices': invoices}


@bp.route('/sales_orders/<int:oid>/full')
@login_required
def api_so_full(oid):
    """P13-B 销售订单详情全链路（只读）：主表+明细缩略图+时间线+关联单据"""
    db = get_db()
    order = db.execute(
        "SELECT o.*, c.name AS customer_name, c.contact, c.phone, w.name AS warehouse_name "
        "FROM sales_orders o LEFT JOIN customers c ON c.id=o.customer_id "
        "LEFT JOIN warehouses w ON w.id=o.warehouse_id WHERE o.id=?", (oid,)
    ).fetchone()
    if not order:
        return fail('订单不存在')
    rows = db.execute(
        "SELECT i.*, p.code AS product_code, p.name AS product_name, p.unit, p.image_path "
        "FROM sales_order_items i LEFT JOIN products p ON p.id=i.product_id WHERE i.order_id=?", (oid,)
    ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d['image_url'] = _product_image_url(d.get('image_path'))
        items.append(d)
    data = dict(order)
    data['items'] = items
    data['timeline'] = _so_timeline(db, order)
    data['related'] = _so_related(db, order)
    # P16-B：同详情脱敏口径（sales/viewer 成本/毛利/明细 cost_price；viewer 内嵌联系方式）
    return ok(mask_sales_order(data, with_items=True))


@bp.route('/sales_orders', methods=['POST'])
@login_required
def api_so_create():
    data = request.get_json(silent=True) or {}
    customer_id = to_int(data.get('customer_id'))
    warehouse_id = to_int(data.get('warehouse_id'))
    items_raw = data.get('items') or []

    if not customer_id:
        return fail('请选择客户')
    if not warehouse_id:
        return fail('请选择出库仓库')
    if not items_raw:
        return fail('请添加商品明细')

    db = get_db()
    begin_immediate(db)  # 先读后写，升级为写事务，避免并发下丢更新/锁升级失败（P2-C2）
    cust = db.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
    if not cust:
        return fail('客户不存在')

    total = 0
    norm = []
    for it in items_raw:
        pid = to_int(it.get('product_id'))
        qty = to_int(it.get('qty'), 0)
        price = yuan_to_fen(it.get('price', 0))
        if not pid or qty <= 0:
            return fail('商品明细不合法')
        p = db.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if not p:
            return fail('商品不存在')
        amt = price * qty
        total += amt
        norm.append((pid, price, qty, amt, p['cost_price'] or 0))

    discount = yuan_to_fen(data.get('discount', 0))
    final_amount = max(total - discount, 0)

    # 信用额度校验
    if cust['credit_limit'] and cust['credit_limit'] > 0:
        ar_bal = db.execute(
            "SELECT IFNULL(SUM(amount - received),0) AS v FROM receivables "
            "WHERE customer_id=? AND status!='已收完'", (customer_id,)
        ).fetchone()['v'] or 0
        if ar_bal + final_amount > cust['credit_limit'] and data.get('force') != 1:
            return fail(
                '超过信用额度（余额 ¥%s + 本单 ¥%s > 额度 ¥%s）' % (
                    fen_to_yuan(ar_bal), fen_to_yuan(final_amount),
                    fen_to_yuan(cust['credit_limit'])
                ),
                2
            )

    order_date = (data.get('order_date') or '').strip() or today_str()

    def _ins_so(no):
        c = db.execute(
            "INSERT INTO sales_orders (order_no,customer_id,warehouse_id,order_date,total_amount,"
            "discount,final_amount,total_cost,gross_profit,status,remark,created_by,created_at) "
            "VALUES (?,?,?,?,?,?,?,0,0,'待确认',?,?,?)",
            (no, customer_id, warehouse_id, order_date, total, discount, final_amount,
             (data.get('remark') or '').strip(),
             session.get('real_name') or session.get('username') or '', now_str())
        )
        return c.lastrowid

    try:
        order_no, oid = insert_with_gen_no(db, 'SO', 'sales_orders', 'order_no', _ins_so)
    except sqlite3.IntegrityError as e:
        db.rollback()
        return fail('单号生成冲突，请重试（%s）' % e)
    for pid, price, qty, amt, cost in norm:
        db.execute("INSERT INTO sales_order_items (order_id,product_id,price,cost_price,qty,amount) "
                   "VALUES (?,?,?,?,?,?)", (oid, pid, price, cost, qty, amt))
    db.commit()
    return ok({'id': oid, 'order_no': order_no}, '订单创建成功')


@bp.route('/sales_orders/<int:oid>/confirm', methods=['POST'])
@login_required
def api_so_confirm(oid):
    db = get_db()
    begin_immediate(db)  # 占位更新→扣库存，写事务避免并发重复出库（P2-C2）
    order = db.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    if not order:
        return fail('订单不存在')
    if order['status'] != '待确认':
        return fail('当前状态为「%s」，无法出库' % order['status'])

    items = db.execute("SELECT * FROM sales_order_items WHERE order_id=?", (oid,)).fetchall()
    if not items:
        return fail('订单没有明细')

    total_cost = sum((it['cost_price'] or 0) * it['qty'] for it in items)
    gross = (order['final_amount'] or 0) - total_cost

    # 原子状态迁移：先占位，防止并发重复出库；毛利按实收(final_amount)扣优惠
    cur = db.execute(
        "UPDATE sales_orders SET status='已出库', total_cost=?, gross_profit=? "
        "WHERE id=? AND status='待确认'", (total_cost, gross, oid))
    if cur.rowcount != 1:
        db.rollback()
        return fail('订单状态已变化，请刷新后重试')

    for it in items:
        if not atomic_deduct_stock(db, it['product_id'], order['warehouse_id'], it['qty']):
            p = db.execute("SELECT name FROM products WHERE id=?", (it['product_id'],)).fetchone()
            db.rollback()
            return fail('商品【%s】库存不足' % (p['name'] if p else it['product_id']))
        log_stock(db, it['product_id'], order['warehouse_id'],
                  '销售出库', -it['qty'], order['order_no'], '')

    due = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
    db.execute(
        "INSERT INTO receivables (order_id,order_no,customer_id,amount,received,status,due_date,created_at) "
        "VALUES (?,?,?,?,0,'未收',?,?)",
        (oid, order['order_no'], order['customer_id'], order['final_amount'], due, now_str())
    )

    total_sales = db.execute(
        "SELECT IFNULL(SUM(final_amount),0) AS s FROM sales_orders WHERE customer_id=? AND status='已出库'",
        (order['customer_id'],)
    ).fetchone()['s'] or 0
    level = '普通'
    if total_sales >= 10000000:
        level = '钻石'
    elif total_sales >= 5000000:
        level = '金牌'
    elif total_sales >= 1000000:
        level = '银牌'
    db.execute("UPDATE customers SET level=? WHERE id=?", (level, order['customer_id']))

    db.commit()
    log_op('出库', '销售订单', '订单号：' + order['order_no'])
    return ok(msg='出库成功')


@bp.route('/sales_orders/<int:oid>/cancel', methods=['POST'])
@login_required
def api_so_cancel(oid):
    db = get_db()
    order = db.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    if not order:
        return fail('订单不存在')
    if order['status'] == '已取消':
        return fail('订单已是取消状态')

    # 原子状态迁移：先占位，防止并发重复取消
    cur = db.execute(
        "UPDATE sales_orders SET status='已取消' WHERE id=? AND status IN ('待确认','已出库')",
        (oid,))
    if cur.rowcount != 1:
        db.rollback()
        return fail('订单状态已变化，请刷新后重试')

    if order['status'] == '已出库':
        rec = db.execute("SELECT * FROM receivables WHERE order_id=?", (oid,)).fetchone()
        if rec and (rec['received'] or 0) > 0:
            db.rollback()
            return fail('该订单已有回款记录')
        items = db.execute("SELECT * FROM sales_order_items WHERE order_id=?", (oid,)).fetchall()
        for it in items:
            atomic_add_stock(db, it['product_id'], order['warehouse_id'], it['qty'])
            log_stock(db, it['product_id'], order['warehouse_id'],
                      '销售退回', it['qty'], order['order_no'], '取消订单')
        db.execute("DELETE FROM receivables WHERE order_id=?", (oid,))
    db.commit()
    log_op('取消', '销售订单', '订单号：' + order['order_no'])
    return ok(msg='订单已取消')


@bp.route('/sales_orders/<int:oid>', methods=['DELETE'])
@login_required
def api_so_delete(oid):
    db = get_db()
    order = db.execute("SELECT * FROM sales_orders WHERE id=?", (oid,)).fetchone()
    if not order:
        return fail('订单不存在')
    if order['status'] == '已出库':
        return fail('已出库订单不可删除')
    db.execute("DELETE FROM sales_order_items WHERE order_id=?", (oid,))
    db.execute("DELETE FROM sales_orders WHERE id=?", (oid,))
    db.commit()
    log_op('删除', '销售订单', '订单号：' + order['order_no'])
    return ok(msg='删除成功')