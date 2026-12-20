# -*- coding: utf-8 -*-
from flask import Blueprint, request, session
from datetime import datetime, timedelta
from ..models import (get_db, now_str, today_str, to_int, yuan_to_fen, gen_no,
                      atomic_add_stock, log_stock, update_weighted_cost, log_op,
                      begin_immediate, insert_with_gen_no)
import sqlite3
from ..security import login_required
from ..utils import ok, fail, page_args
from ..role_scope import mask_purchase_order
from .base import _product_image_url

bp = Blueprint('purchase', __name__)


@bp.route('/purchase_orders')
@login_required
def api_po_list():
    db = get_db()
    keyword = (request.args.get('keyword') or '').strip()
    status = (request.args.get('status') or '').strip()
    sql = ("SELECT o.*, s.name AS supplier_name, w.name AS warehouse_name "
           "FROM purchase_orders o LEFT JOIN suppliers s ON s.id=o.supplier_id "
           "LEFT JOIN warehouses w ON w.id=o.warehouse_id WHERE 1=1")
    params = []
    if keyword:
        sql += " AND (o.order_no LIKE ? OR s.name LIKE ?)"
        like = '%' + keyword + '%'
        params.extend([like, like])
    if status:
        sql += " AND o.status=?"
        params.append(status)
    limit, offset = page_args(300)
    sql += " ORDER BY o.id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    rows = [dict(r) for r in db.execute(sql, params).fetchall()]
    # P16-B：viewer 隐藏内嵌供应商联系方式（列表本身无 contact/phone 字段；保留金额口径）
    return ok([mask_purchase_order(o) for o in rows])


@bp.route('/purchase_orders/<int:oid>')
@login_required
def api_po_detail(oid):
    db = get_db()
    order = db.execute(
        "SELECT o.*, s.name AS supplier_name, s.contact, s.phone, w.name AS warehouse_name "
        "FROM purchase_orders o LEFT JOIN suppliers s ON s.id=o.supplier_id "
        "LEFT JOIN warehouses w ON w.id=o.warehouse_id WHERE o.id=?", (oid,)
    ).fetchone()
    if not order:
        return fail('订单不存在')
    items = db.execute(
        "SELECT i.*, p.code AS product_code, p.name AS product_name, p.unit "
        "FROM purchase_order_items i LEFT JOIN products p ON p.id=i.product_id WHERE i.order_id=?", (oid,)
    ).fetchall()
    data = dict(order)
    data['items'] = [dict(r) for r in items]
    # P16-B：viewer 隐藏供应商 contact/phone（purchase/admin/staff/finance 原样）
    return ok(mask_purchase_order(data))


def _po_timeline(db, order):
    """只读拼装采购订单时间线：创建 / 确认入库 / 取消"""
    no = order['order_no']
    logs = db.execute(
        "SELECT action, username, created_at FROM operation_logs "
        "WHERE module='采购订单' AND detail LIKE ? ORDER BY id ASC", ('%' + no + '%',)
    ).fetchall()
    by_action = {}
    for r in logs:
        by_action.setdefault(r['action'], r)
    st = order['status']
    tl = [{
        'key': 'created', 'title': '创建订单', 'time': order['created_at'] or '',
        'desc': '创建人：' + (order['created_by'] or '-'), 'done': True, 'current': st == '待确认'
    }]
    confirmed = (st == '已入库') or ('入库' in by_action)
    if confirmed:
        lg = by_action.get('入库')
        tl.append({
            'key': 'confirmed', 'title': '确认入库', 'time': (lg['created_at'] if lg else ''),
            'desc': ('操作人：' + (lg['username'] or '-') if lg else '订单已入库（历史无操作日志）'),
            'done': True, 'current': st == '已入库'
        })
    if st == '已取消':
        lg = by_action.get('取消')
        tl.append({
            'key': 'canceled', 'title': '取消订单', 'time': (lg['created_at'] if lg else ''),
            'desc': ('操作人：' + (lg['username'] or '-') if lg else '订单已取消（历史无操作日志）'),
            'done': True, 'current': True
        })
    if st == '待确认':
        tl.append({'key': 'waiting', 'title': '等待确认入库', 'time': '',
                   'desc': '尚未入库，不生成应付', 'done': False, 'current': False})
    return tl


def _po_related(db, order):
    """只读关联单据：应付、付款、库存流水计数、发票"""
    oid, no = order['id'], order['order_no']
    pay = db.execute(
        "SELECT id, order_no, amount, paid, status, due_date, created_at "
        "FROM payables WHERE order_id=? ORDER BY id DESC LIMIT 1", (oid,)
    ).fetchone()
    payments = []
    if pay:
        payments = [dict(r) for r in db.execute(
            "SELECT p.id, p.payment_no, p.payment_date, pi.amount, p.method "
            "FROM payments p JOIN payment_items pi ON pi.payment_id=p.id "
            "WHERE pi.payable_id=? ORDER BY p.id DESC", (pay['id'],)
        ).fetchall()]
    stock_cnt = db.execute(
        "SELECT COUNT(*) AS c FROM stock_logs WHERE ref_no=?", (no,)
    ).fetchone()['c']
    invoices = [dict(r) for r in db.execute(
        "SELECT id, invoice_no, invoice_type, total_amount, status, invoice_date "
        "FROM invoices WHERE related_order LIKE ? ORDER BY id DESC", ('%' + no + '%',)
    ).fetchall()]
    return {'payable': dict(pay) if pay else None, 'payments': payments,
            'stock_logs_count': stock_cnt, 'invoices': invoices}


@bp.route('/purchase_orders/<int:oid>/full')
@login_required
def api_po_full(oid):
    """P13-B 采购订单详情全链路（只读）：主表+明细缩略图+时间线+关联单据"""
    db = get_db()
    order = db.execute(
        "SELECT o.*, s.name AS supplier_name, s.contact, s.phone, w.name AS warehouse_name "
        "FROM purchase_orders o LEFT JOIN suppliers s ON s.id=o.supplier_id "
        "LEFT JOIN warehouses w ON w.id=o.warehouse_id WHERE o.id=?", (oid,)
    ).fetchone()
    if not order:
        return fail('订单不存在')
    rows = db.execute(
        "SELECT i.*, p.code AS product_code, p.name AS product_name, p.unit, p.image_path "
        "FROM purchase_order_items i LEFT JOIN products p ON p.id=i.product_id WHERE i.order_id=?", (oid,)
    ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d['image_url'] = _product_image_url(d.get('image_path'))
        items.append(d)
    data = dict(order)
    data['items'] = items
    data['timeline'] = _po_timeline(db, order)
    data['related'] = _po_related(db, order)
    # P16-B：viewer 隐藏供应商 contact/phone
    return ok(mask_purchase_order(data))


@bp.route('/purchase_orders', methods=['POST'])
@login_required
def api_po_create():
    data = request.get_json(silent=True) or {}
    supplier_id = to_int(data.get('supplier_id'))
    warehouse_id = to_int(data.get('warehouse_id'))
    items_raw = data.get('items') or []

    if not supplier_id:
        return fail('请选择供应商')
    if not warehouse_id:
        return fail('请选择入库仓库')
    if not items_raw:
        return fail('请添加商品明细')

    db = get_db()
    if not db.execute("SELECT id FROM suppliers WHERE id=?", (supplier_id,)).fetchone():
        return fail('供应商不存在')

    total = 0
    norm = []
    for it in items_raw:
        pid = to_int(it.get('product_id'))
        qty = to_int(it.get('qty'), 0)
        price = yuan_to_fen(it.get('price', 0))
        if not pid or qty <= 0:
            return fail('商品明细不合法')
        if not db.execute("SELECT id FROM products WHERE id=?", (pid,)).fetchone():
            return fail('商品不存在')
        amt = price * qty
        total += amt
        norm.append((pid, price, qty, amt,
                     (it.get('batch_no') or '').strip(),
                     (it.get('expire_date') or '').strip()))

    discount = yuan_to_fen(data.get('discount', 0))
    final_amount = max(total - discount, 0)
    begin_immediate(db)

    def _ins_po(no):
        c = db.execute(
            "INSERT INTO purchase_orders (order_no,supplier_id,warehouse_id,order_date,total_amount,"
            "discount,final_amount,status,remark,created_by,created_at) "
            "VALUES (?,?,?,?,?,?,?,'待确认',?,?,?)",
            (no, supplier_id, warehouse_id,
             (data.get('order_date') or '').strip() or today_str(),
             total, discount, final_amount,
             (data.get('remark') or '').strip(),
             session.get('real_name') or session.get('username') or '', now_str())
        )
        return c.lastrowid

    try:
        order_no, oid = insert_with_gen_no(db, 'PO', 'purchase_orders', 'order_no', _ins_po)
    except sqlite3.IntegrityError as e:
        db.rollback()
        return fail('单号生成冲突，请重试（%s）' % e)
    for pid, price, qty, amt, batch_no, expire_date in norm:
        db.execute("INSERT INTO purchase_order_items (order_id,product_id,price,qty,amount,batch_no,expire_date) "
                   "VALUES (?,?,?,?,?,?,?)", (oid, pid, price, qty, amt, batch_no, expire_date))
    db.commit()
    return ok({'id': oid, 'order_no': order_no}, '采购订单创建成功')


@bp.route('/purchase_orders/<int:oid>/confirm', methods=['POST'])
@login_required
def api_po_confirm(oid):
    db = get_db()
    begin_immediate(db)  # 占位更新→入库存/成本，写事务避免并发重复入库（P2-C2）
    order = db.execute("SELECT * FROM purchase_orders WHERE id=?", (oid,)).fetchone()
    if not order:
        return fail('订单不存在')
    if order['status'] != '待确认':
        return fail('当前状态无法入库')

    items = db.execute("SELECT * FROM purchase_order_items WHERE order_id=?", (oid,)).fetchall()
    if not items:
        return fail('订单没有明细')

    # 原子状态迁移：先占位，防止并发重复入库
    cur = db.execute(
        "UPDATE purchase_orders SET status='已入库' WHERE id=? AND status='待确认'", (oid,))
    if cur.rowcount != 1:
        db.rollback()
        return fail('订单状态已变化，请刷新后重试')

    for it in items:
        # 成本快照：记录本明细入库前的库存与成本，供取消入库时精确恢复 cost_price（R20）
        p_before = db.execute("SELECT stock, cost_price FROM products WHERE id=?", (it['product_id'],)).fetchone()
        old_stock = (p_before['stock'] or 0) if p_before else 0
        old_cost = (p_before['cost_price'] or 0) if p_before else 0
        atomic_add_stock(db, it['product_id'], order['warehouse_id'], it['qty'])
        log_stock(db, it['product_id'], order['warehouse_id'],
                  '采购入库', it['qty'], order['order_no'], '')
        if p_before is not None:
            db.execute(
                "INSERT INTO purchase_cost_snapshots (order_id,product_id,old_stock,old_cost,qty,price,created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (oid, it['product_id'], old_stock, old_cost, it['qty'], it['price'], now_str())
            )
        update_weighted_cost(db, it['product_id'], it['qty'], it['price'])
        db.execute("UPDATE products SET purchase_price=? WHERE id=?", (it['price'], it['product_id']))

    due = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
    db.execute(
        "INSERT INTO payables (order_id,order_no,supplier_id,amount,paid,status,due_date,created_at) "
        "VALUES (?,?,?,?,0,'未付',?,?)",
        (oid, order['order_no'], order['supplier_id'], order['final_amount'], due, now_str())
    )
    db.commit()
    log_op('入库', '采购订单', '订单号：' + order['order_no'])
    return ok(msg='入库成功')


@bp.route('/purchase_orders/<int:oid>/cancel', methods=['POST'])
@login_required
def api_po_cancel(oid):
    db = get_db()
    order = db.execute("SELECT * FROM purchase_orders WHERE id=?", (oid,)).fetchone()
    if not order:
        return fail('订单不存在')
    if order['status'] == '已取消':
        return fail('订单已是取消状态')

    # 原子状态迁移：先占位，防止并发重复取消
    cur = db.execute(
        "UPDATE purchase_orders SET status='已取消' WHERE id=? AND status IN ('待确认','已入库')",
        (oid,))
    if cur.rowcount != 1:
        db.rollback()
        return fail('订单状态已变化，请刷新后重试')

    if order['status'] == '已入库':
        pay = db.execute("SELECT * FROM payables WHERE order_id=?", (oid,)).fetchone()
        if pay and (pay['paid'] or 0) > 0:
            db.rollback()
            return fail('该订单已有付款记录')
        items = db.execute("SELECT * FROM purchase_order_items WHERE order_id=?", (oid,)).fetchall()
        # 成本快照校验：历史单无快照时拒绝取消，避免加权成本静默漂移（R20）
        snap_by_product = {}
        for it in items:
            snap = db.execute(
                "SELECT old_cost FROM purchase_cost_snapshots WHERE order_id=? AND product_id=? ORDER BY id ASC LIMIT 1",
                (oid, it['product_id'])
            ).fetchone()
            if not snap:
                db.rollback()
                return fail('缺少成本快照，无法安全回滚，请联系管理员')
            snap_by_product[it['product_id']] = snap['old_cost'] or 0
        for it in items:
            p = db.execute("SELECT stock, name FROM products WHERE id=?", (it['product_id'],)).fetchone()
            if p and (p['stock'] or 0) < it['qty']:
                db.rollback()
                return fail('商品【%s】库存不足，无法退回' % p['name'])
        from ..models import atomic_deduct_stock
        for it in items:
            atomic_deduct_stock(db, it['product_id'], order['warehouse_id'], it['qty'])
            log_stock(db, it['product_id'], order['warehouse_id'],
                      '采购退回', -it['qty'], order['order_no'], '取消订单')
        # 按快照恢复每个商品的入库前成本（同一商品多明细时取该商品最早一条快照）
        for pid, old_cost in snap_by_product.items():
            db.execute("UPDATE products SET cost_price=? WHERE id=?", (old_cost, pid))
        db.execute("DELETE FROM payables WHERE order_id=?", (oid,))
    db.commit()
    log_op('取消', '采购订单', '订单号：' + order['order_no'])
    return ok(msg='订单已取消')


@bp.route('/purchase_orders/<int:oid>', methods=['DELETE'])
@login_required
def api_po_delete(oid):
    db = get_db()
    order = db.execute("SELECT * FROM purchase_orders WHERE id=?", (oid,)).fetchone()
    if not order:
        return fail('订单不存在')
    if order['status'] == '已入库':
        return fail('已入库订单不可删除')
    db.execute("DELETE FROM purchase_order_items WHERE order_id=?", (oid,))
    db.execute("DELETE FROM purchase_orders WHERE id=?", (oid,))
    db.execute("DELETE FROM purchase_cost_snapshots WHERE order_id=?", (oid,))
    db.commit()
    log_op('删除', '采购订单', '订单号：' + order['order_no'])
    return ok(msg='删除成功')