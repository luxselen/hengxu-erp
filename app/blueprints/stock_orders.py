# -*- coding: utf-8 -*-
"""P9 库存域逆向单据：库存调拨（TR）+ 库存盘点（CK，schema v3）。

约束：
- 不改销售/采购退货代码（退货仅设计草案）；
- 不涉及成本重算、不涉及资金/应收应付；
- 写操作统一 ok/fail + CSRF（login_required 内校验），写事务 BEGIN IMMEDIATE + 原子状态迁移。
"""
import sqlite3
from flask import Blueprint, request, session

from ..models import (get_db, now_str, to_int, atomic_deduct_stock,
                      atomic_add_stock, log_op, begin_immediate, insert_with_gen_no)
from ..security import login_required, admin_required
from ..utils import ok, fail, page_args
from .base import _product_image_url

bp = Blueprint('stock_orders', __name__)


def _parse_int(v):
    """严格整数解析：拒绝 bool/小数/非法字符串（用于数量字段）。"""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v) if v.is_integer() else None
    if isinstance(v, str):
        try:
            return int(v.strip())
        except ValueError:
            return None
    return None


def _actor():
    return session.get('real_name') or session.get('username') or ''


def _write_stock_log(db, product_id, warehouse_id, change_type, qty,
                     before_stock, after_stock, ref_no, remark=''):
    """按真实前后库存写 stock_logs（调拨出/调拨入/盘盈/盘亏）。"""
    db.execute(
        "INSERT INTO stock_logs (product_id, warehouse_id, change_type, qty, "
        "before_stock, after_stock, ref_no, remark, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (product_id, warehouse_id, change_type, qty, before_stock, after_stock,
         ref_no, remark or '', now_str())
    )


# ============================================================
# 库存调拨 /api/stock_transfers
# ============================================================
@bp.route('/stock_transfers')
@login_required
def api_transfer_list():
    db = get_db()
    keyword = (request.args.get('keyword') or '').strip()
    status = (request.args.get('status') or '').strip()
    sql = ("SELECT t.*, wf.name AS from_warehouse_name, wt.name AS to_warehouse_name, "
           "(SELECT COUNT(*) FROM stock_transfer_items i WHERE i.transfer_id=t.id) AS item_count, "
           "(SELECT IFNULL(SUM(i.qty),0) FROM stock_transfer_items i WHERE i.transfer_id=t.id) AS total_qty "
           "FROM stock_transfers t "
           "LEFT JOIN warehouses wf ON wf.id=t.from_warehouse_id "
           "LEFT JOIN warehouses wt ON wt.id=t.to_warehouse_id WHERE 1=1")
    params = []
    if keyword:
        sql += " AND (t.transfer_no LIKE ? OR wf.name LIKE ? OR wt.name LIKE ?)"
        like = '%' + keyword + '%'
        params.extend([like, like, like])
    if status:
        sql += " AND t.status=?"
        params.append(status)
    limit, offset = page_args(300)
    sql += " ORDER BY t.id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    return ok([dict(r) for r in db.execute(sql, params).fetchall()])


@bp.route('/stock_transfers/<int:oid>')
@login_required
def api_transfer_detail(oid):
    db = get_db()
    order = db.execute(
        "SELECT t.*, wf.name AS from_warehouse_name, wt.name AS to_warehouse_name "
        "FROM stock_transfers t "
        "LEFT JOIN warehouses wf ON wf.id=t.from_warehouse_id "
        "LEFT JOIN warehouses wt ON wt.id=t.to_warehouse_id WHERE t.id=?", (oid,)
    ).fetchone()
    if not order:
        return fail('调拨单不存在')
    items = db.execute(
        "SELECT i.*, p.code AS product_code, p.name AS product_name, p.unit "
        "FROM stock_transfer_items i LEFT JOIN products p ON p.id=i.product_id "
        "WHERE i.transfer_id=? ORDER BY i.id", (oid,)
    ).fetchall()
    return ok({'order': dict(order), 'items': [dict(r) for r in items]})


def _transfer_timeline(db, order):
    no = order['transfer_no']; st = order['status']
    logs = db.execute(
        "SELECT action, username, created_at FROM operation_logs "
        "WHERE module='库存调拨' AND detail LIKE ? ORDER BY id ASC", ('%' + no + '%',)
    ).fetchall()
    by_action = {}
    for r in logs:
        by_action.setdefault(r['action'], r)
    tl = [{'key': 'created', 'title': '创建调拨单', 'time': order['created_at'] or '',
           'desc': '创建人：' + (order['created_by'] or '-'), 'done': True, 'current': st == '待确认'}]
    confirmed = (st == '已调拨') or ('确认调拨' in by_action)
    if confirmed:
        lg = by_action.get('确认调拨')
        tl.append({'key': 'confirmed', 'title': '确认调拨',
                   'time': order['confirmed_at'] or (lg['created_at'] if lg else ''),
                   'desc': ('操作人：' + (lg['username'] or '-') if lg else '调拨已确认（历史无操作日志）'),
                   'done': True, 'current': st == '已调拨'})
    if st == '已取消':
        lg = by_action.get('取消')
        tl.append({'key': 'canceled', 'title': '取消调拨单', 'time': (lg['created_at'] if lg else ''),
                   'desc': ('操作人：' + (lg['username'] or '-') if lg else '调拨单已取消（历史无操作日志）'),
                   'done': True, 'current': True})
    if st == '待确认':
        tl.append({'key': 'waiting', 'title': '等待确认调拨', 'time': '',
                   'desc': '确认后源仓扣减、目标仓增加', 'done': False, 'current': False})
    return tl


@bp.route('/stock_transfers/<int:oid>/full')
@login_required
def api_transfer_full(oid):
    """P13-B 调拨单全链路（只读）：主表+明细缩略图+时间线+库存流水计数"""
    db = get_db()
    order = db.execute(
        "SELECT t.*, wf.name AS from_warehouse_name, wt.name AS to_warehouse_name "
        "FROM stock_transfers t LEFT JOIN warehouses wf ON wf.id=t.from_warehouse_id "
        "LEFT JOIN warehouses wt ON wt.id=t.to_warehouse_id WHERE t.id=?", (oid,)
    ).fetchone()
    if not order:
        return fail('调拨单不存在')
    rows = db.execute(
        "SELECT i.*, p.code AS product_code, p.name AS product_name, p.unit, p.image_path "
        "FROM stock_transfer_items i LEFT JOIN products p ON p.id=i.product_id "
        "WHERE i.transfer_id=? ORDER BY i.id", (oid,)
    ).fetchall()
    items = []
    for r in rows:
        d = dict(r); d['image_url'] = _product_image_url(d.get('image_path')); items.append(d)
    cnt = db.execute("SELECT COUNT(*) AS c FROM stock_logs WHERE ref_no=?",
                     (order['transfer_no'],)).fetchone()['c']
    return ok({'order': dict(order), 'items': items, 'timeline': _transfer_timeline(db, order),
               'related': {'stock_logs_count': cnt}})


@bp.route('/stock_transfers', methods=['POST'])
@login_required
def api_transfer_create():
    data = request.get_json(silent=True) or {}
    from_wid = to_int(data.get('from_warehouse_id'))
    to_wid = to_int(data.get('to_warehouse_id'))
    if not from_wid or not to_wid:
        return fail('请选择源仓和目标仓')
    if from_wid == to_wid:
        return fail('源仓和目标仓不能相同')
    db = get_db()
    wf = db.execute("SELECT id, name FROM warehouses WHERE id=?", (from_wid,)).fetchone()
    if not wf:
        return fail('源仓不存在')
    wt = db.execute("SELECT id, name FROM warehouses WHERE id=?", (to_wid,)).fetchone()
    if not wt:
        return fail('目标仓不存在')
    items_raw = data.get('items') or []
    if not isinstance(items_raw, list) or not items_raw:
        return fail('请添加调拨商品')

    # 校验 + 同商品合并/去重（保持首次出现顺序）
    merged = {}
    pids = []
    for it in items_raw:
        if not isinstance(it, dict):
            return fail('商品明细不合法')
        pid = to_int(it.get('product_id'))
        qty = _parse_int(it.get('qty'))
        if not pid:
            return fail('请选择商品')
        if qty is None:
            return fail('调拨数量必须为整数')
        if qty <= 0:
            return fail('调拨数量必须大于 0')
        p = db.execute("SELECT id FROM products WHERE id=?", (pid,)).fetchone()
        if not p:
            return fail('商品不存在')
        if pid not in merged:
            pids.append(pid)
            merged[pid] = 0
        merged[pid] += qty

    remark = (data.get('remark') or '').strip()
    created_by = _actor()
    begin_immediate(db)
    try:
        def _ins(no):
            cur = db.execute(
                "INSERT INTO stock_transfers (transfer_no, from_warehouse_id, to_warehouse_id, "
                "status, remark, created_by, created_at, confirmed_at) VALUES (?,?,?,'待确认',?,?,?,'')",
                (no, from_wid, to_wid, remark, created_by, now_str())
            )
            tid = cur.lastrowid
            ts = now_str()
            for pid in pids:
                db.execute(
                    "INSERT INTO stock_transfer_items (transfer_id, product_id, qty, created_at) "
                    "VALUES (?,?,?,?)", (tid, pid, merged[pid], ts))
            return tid

        order_no, tid = insert_with_gen_no(db, 'TR', 'stock_transfers', 'transfer_no', _ins)
        db.commit()
    except Exception as e:
        db.rollback()
        return fail('调拨单创建失败：%s' % e)

    log_op('创建', '库存调拨', '调拨单：%s %s→%s 明细%d项' % (order_no, wf['name'], wt['name'], len(pids)))
    return ok({'id': tid, 'transfer_no': order_no, 'status': '待确认'}, '调拨单创建成功')


@bp.route('/stock_transfers/<int:oid>/confirm', methods=['POST'])
@login_required
def api_transfer_confirm(oid):
    db = get_db()
    begin_immediate(db)
    order = db.execute("SELECT * FROM stock_transfers WHERE id=?", (oid,)).fetchone()
    if not order:
        db.rollback()
        return fail('调拨单不存在')
    if order['status'] != '待确认':
        db.rollback()
        return fail('当前状态为「%s」，无法确认调拨' % order['status'])
    items = db.execute(
        "SELECT * FROM stock_transfer_items WHERE transfer_id=? ORDER BY id", (oid,)).fetchall()
    if not items:
        db.rollback()
        return fail('调拨单没有明细')

    # 原子状态迁移：先占位，防止并发重复调拨
    cur = db.execute(
        "UPDATE stock_transfers SET status='已调拨', confirmed_at=? WHERE id=? AND status='待确认'",
        (now_str(), oid))
    if cur.rowcount != 1:
        db.rollback()
        return fail('调拨单状态已变化，请刷新后重试')

    wf = db.execute("SELECT name FROM warehouses WHERE id=?", (order['from_warehouse_id'],)).fetchone()
    wt = db.execute("SELECT name FROM warehouses WHERE id=?", (order['to_warehouse_id'],)).fetchone()
    from_name = wf['name'] if wf else str(order['from_warehouse_id'])
    to_name = wt['name'] if wt else str(order['to_warehouse_id'])
    for it in items:
        pid = it['product_id']
        qty = it['qty']
        p = db.execute("SELECT stock, name FROM products WHERE id=?", (pid,)).fetchone()
        if not p:
            db.rollback()
            return fail('商品不存在')
        before = p['stock'] or 0
        if not atomic_deduct_stock(db, pid, order['from_warehouse_id'], qty):
            db.rollback()
            return fail('商品【%s】源仓库存不足，无法调拨' % (p['name'] or pid))
        _write_stock_log(db, pid, order['from_warehouse_id'], '调拨出', -qty,
                         before, before - qty, order['transfer_no'], '调拨至：' + to_name)
        atomic_add_stock(db, pid, order['to_warehouse_id'], qty)
        _write_stock_log(db, pid, order['to_warehouse_id'], '调拨入', qty,
                         before - qty, before, order['transfer_no'], '调拨自：' + from_name)
    db.commit()
    log_op('确认调拨', '库存调拨', '调拨单：' + order['transfer_no'])
    return ok({'id': oid, 'transfer_no': order['transfer_no'], 'status': '已调拨'}, '调拨成功')


@bp.route('/stock_transfers/<int:oid>/cancel', methods=['POST'])
@login_required
def api_transfer_cancel(oid):
    db = get_db()
    begin_immediate(db)
    order = db.execute("SELECT * FROM stock_transfers WHERE id=?", (oid,)).fetchone()
    if not order:
        db.rollback()
        return fail('调拨单不存在')
    if order['status'] == '已调拨':
        db.rollback()
        return fail('已调拨订单不可取消，请做反向调拨')
    if order['status'] == '已取消':
        db.rollback()
        return fail('调拨单已是取消状态')
    cur = db.execute(
        "UPDATE stock_transfers SET status='已取消' WHERE id=? AND status='待确认'", (oid,))
    if cur.rowcount != 1:
        db.rollback()
        return fail('调拨单状态已变化，请刷新后重试')
    db.commit()
    log_op('取消', '库存调拨', '调拨单：' + order['transfer_no'])
    return ok({'id': oid, 'transfer_no': order['transfer_no'], 'status': '已取消'}, '调拨单已取消')


@bp.route('/stock_transfers/<int:oid>', methods=['DELETE'])
@login_required
@admin_required
def api_transfer_delete(oid):
    db = get_db()
    begin_immediate(db)
    order = db.execute("SELECT * FROM stock_transfers WHERE id=?", (oid,)).fetchone()
    if not order:
        db.rollback()
        return fail('调拨单不存在')
    if order['status'] == '已调拨':
        db.rollback()
        return fail('已调拨订单不可删除')
    if order['status'] not in ('待确认', '已取消'):
        db.rollback()
        return fail('当前状态无法删除')
    try:
        cur = db.execute(
            "DELETE FROM stock_transfers WHERE id=? AND status IN ('待确认','已取消')", (oid,))
        if cur.rowcount != 1:
            db.rollback()
            return fail('调拨单状态已变化，请刷新后重试')
        db.execute("DELETE FROM stock_transfer_items WHERE transfer_id=?", (oid,))
        db.commit()
    except sqlite3.Error as e:
        db.rollback()
        return fail('删除失败：%s' % e)
    log_op('删除', '库存调拨', '调拨单：' + order['transfer_no'])
    return ok(msg='删除成功')


# ============================================================
# 库存盘点 /api/stock_check_orders
# ============================================================
@bp.route('/stock_check_orders')
@login_required
def api_check_list():
    db = get_db()
    keyword = (request.args.get('keyword') or '').strip()
    status = (request.args.get('status') or '').strip()
    warehouse_id = to_int(request.args.get('warehouse_id'))
    sql = ("SELECT c.*, w.name AS warehouse_name, "
           "(SELECT COUNT(*) FROM stock_check_items i WHERE i.check_id=c.id) AS item_count, "
           "(SELECT IFNULL(SUM(i.diff_qty),0) FROM stock_check_items i WHERE i.check_id=c.id) AS total_diff, "
           "(SELECT IFNULL(SUM(CASE WHEN i.diff_qty>0 THEN i.diff_qty ELSE 0 END),0) "
           "   FROM stock_check_items i WHERE i.check_id=c.id) AS gain_qty, "
           "(SELECT IFNULL(SUM(CASE WHEN i.diff_qty<0 THEN -i.diff_qty ELSE 0 END),0) "
           "   FROM stock_check_items i WHERE i.check_id=c.id) AS loss_qty "
           "FROM stock_check_orders c LEFT JOIN warehouses w ON w.id=c.warehouse_id WHERE 1=1")
    params = []
    if keyword:
        sql += " AND (c.check_no LIKE ? OR w.name LIKE ?)"
        like = '%' + keyword + '%'
        params.extend([like, like])
    if status:
        sql += " AND c.status=?"
        params.append(status)
    if warehouse_id:
        sql += " AND c.warehouse_id=?"
        params.append(warehouse_id)
    limit, offset = page_args(300)
    sql += " ORDER BY c.id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    return ok([dict(r) for r in db.execute(sql, params).fetchall()])


@bp.route('/stock_check_orders/<int:oid>')
@login_required
def api_check_detail(oid):
    db = get_db()
    order = db.execute(
        "SELECT c.*, w.name AS warehouse_name FROM stock_check_orders c "
        "LEFT JOIN warehouses w ON w.id=c.warehouse_id WHERE c.id=?", (oid,)
    ).fetchone()
    if not order:
        return fail('盘点单不存在')
    items = db.execute(
        "SELECT i.*, p.code AS product_code, p.name AS product_name, p.unit "
        "FROM stock_check_items i LEFT JOIN products p ON p.id=i.product_id "
        "WHERE i.check_id=? ORDER BY i.id", (oid,)
    ).fetchall()
    return ok({'order': dict(order), 'items': [dict(r) for r in items]})


def _check_timeline(db, order):
    no = order['check_no']; st = order['status']
    logs = db.execute(
        "SELECT action, username, created_at FROM operation_logs "
        "WHERE module='库存盘点' AND detail LIKE ? ORDER BY id ASC", ('%' + no + '%',)
    ).fetchall()
    by_action = {}
    for r in logs:
        by_action.setdefault(r['action'], r)
    tl = [{'key': 'created', 'title': '创建盘点单', 'time': order['created_at'] or '',
           'desc': '创建人：' + (order['created_by'] or '-'), 'done': True, 'current': st == '待确认'}]
    confirmed = (st == '已确认') or ('确认盘点' in by_action)
    if confirmed:
        lg = by_action.get('确认盘点')
        tl.append({'key': 'confirmed', 'title': '确认盘点',
                   'time': order['confirmed_at'] or (lg['created_at'] if lg else ''),
                   'desc': ('操作人：' + (lg['username'] or '-') if lg else '盘点已确认（历史无操作日志）'),
                   'done': True, 'current': st == '已确认'})
    if st == '已取消':
        lg = by_action.get('取消')
        tl.append({'key': 'canceled', 'title': '取消盘点单', 'time': (lg['created_at'] if lg else ''),
                   'desc': ('操作人：' + (lg['username'] or '-') if lg else '盘点单已取消（历史无操作日志）'),
                   'done': True, 'current': True})
    if st == '待确认':
        tl.append({'key': 'waiting', 'title': '等待确认盘点', 'time': '',
                   'desc': '确认后按差异写入盘盈/盘亏流水', 'done': False, 'current': False})
    return tl


@bp.route('/stock_check_orders/<int:oid>/full')
@login_required
def api_check_full(oid):
    """P13-B 盘点单全链路（只读）：主表+明细缩略图+时间线+库存流水计数"""
    db = get_db()
    order = db.execute(
        "SELECT c.*, w.name AS warehouse_name FROM stock_check_orders c "
        "LEFT JOIN warehouses w ON w.id=c.warehouse_id WHERE c.id=?", (oid,)
    ).fetchone()
    if not order:
        return fail('盘点单不存在')
    rows = db.execute(
        "SELECT i.*, p.code AS product_code, p.name AS product_name, p.unit, p.image_path "
        "FROM stock_check_items i LEFT JOIN products p ON p.id=i.product_id "
        "WHERE i.check_id=? ORDER BY i.id", (oid,)
    ).fetchall()
    items = []
    for r in rows:
        d = dict(r); d['image_url'] = _product_image_url(d.get('image_path')); items.append(d)
    cnt = db.execute("SELECT COUNT(*) AS c FROM stock_logs WHERE ref_no=?",
                     (order['check_no'],)).fetchone()['c']
    return ok({'order': dict(order), 'items': items, 'timeline': _check_timeline(db, order),
               'related': {'stock_logs_count': cnt}})


@bp.route('/stock_check_orders', methods=['POST'])
@login_required
def api_check_create():
    data = request.get_json(silent=True) or {}
    warehouse_id = to_int(data.get('warehouse_id'))
    if not warehouse_id:
        return fail('请选择盘点仓库')
    db = get_db()
    wh = db.execute("SELECT id, name FROM warehouses WHERE id=?", (warehouse_id,)).fetchone()
    if not wh:
        return fail('仓库不存在')
    items_raw = data.get('items') or []
    if not isinstance(items_raw, list) or not items_raw:
        return fail('请添加盘点商品')

    # 校验 + 同商品去重（后录入的实盘数覆盖前者），按出现顺序保留
    actual_map = {}
    pids = []
    for it in items_raw:
        if not isinstance(it, dict):
            return fail('盘点明细不合法')
        pid = to_int(it.get('product_id'))
        if not pid:
            return fail('请选择商品')
        actual = _parse_int(it.get('actual_qty'))
        if actual is None:
            return fail('实盘数量必须为整数')
        if actual < 0:
            return fail('实盘数量不能小于 0')
        p = db.execute("SELECT id FROM products WHERE id=?", (pid,)).fetchone()
        if not p:
            return fail('商品不存在')
        if pid not in actual_map:
            pids.append(pid)
        actual_map[pid] = actual

    # 后端读取该仓账面库存作为 system_qty 快照，计算 diff_qty = actual - system
    snap = []
    for pid in pids:
        row = db.execute(
            "SELECT IFNULL(stock,0) AS stock FROM product_stocks WHERE product_id=? AND warehouse_id=?",
            (pid, warehouse_id)).fetchone()
        system_qty = (row['stock'] if row else 0) or 0
        actual_qty = actual_map[pid]
        snap.append((pid, system_qty, actual_qty, actual_qty - system_qty))

    remark = (data.get('remark') or '').strip()
    created_by = _actor()
    begin_immediate(db)
    try:
        def _ins(no):
            ts = now_str()
            cur = db.execute(
                "INSERT INTO stock_check_orders (check_no, warehouse_id, status, remark, "
                "created_by, created_at, confirmed_at) VALUES (?,?,'待确认',?,?,?,'')",
                (no, warehouse_id, remark, created_by, ts))
            cid = cur.lastrowid
            for pid, system_qty, actual_qty, diff_qty in snap:
                db.execute(
                    "INSERT INTO stock_check_items (check_id, product_id, system_qty, actual_qty, "
                    "diff_qty, created_at) VALUES (?,?,?,?,?,?)",
                    (cid, pid, system_qty, actual_qty, diff_qty, ts))
            return cid

        order_no, cid = insert_with_gen_no(db, 'CK', 'stock_check_orders', 'check_no', _ins)
        db.commit()
    except Exception as e:
        db.rollback()
        return fail('盘点单创建失败：%s' % e)

    gain = sum(x[3] for x in snap if x[3] > 0)
    loss = sum(-x[3] for x in snap if x[3] < 0)
    log_op('创建', '库存盘点',
           '盘点单：%s 仓库：%s 明细%d项 盘盈%d 盘亏%d' % (order_no, wh['name'], len(snap), gain, loss))
    return ok({'id': cid, 'check_no': order_no, 'status': '待确认'}, '盘点单创建成功')


@bp.route('/stock_check_orders/<int:oid>/confirm', methods=['POST'])
@login_required
def api_check_confirm(oid):
    db = get_db()
    begin_immediate(db)
    order = db.execute("SELECT * FROM stock_check_orders WHERE id=?", (oid,)).fetchone()
    if not order:
        db.rollback()
        return fail('盘点单不存在')
    if order['status'] != '待确认':
        db.rollback()
        return fail('当前状态为「%s」，无法确认盘点' % order['status'])
    items = db.execute(
        "SELECT * FROM stock_check_items WHERE check_id=? ORDER BY id", (oid,)).fetchall()
    if not items:
        db.rollback()
        return fail('盘点单没有明细')

    # 原子状态迁移：先占位，防止并发重复调整库存
    cur = db.execute(
        "UPDATE stock_check_orders SET status='已确认', confirmed_at=? WHERE id=? AND status='待确认'",
        (now_str(), oid))
    if cur.rowcount != 1:
        db.rollback()
        return fail('盘点单状态已变化，请刷新后重试')

    for it in items:
        pid = it['product_id']
        diff = it['diff_qty'] or 0
        if not diff:
            continue
        p = db.execute("SELECT stock, name FROM products WHERE id=?", (pid,)).fetchone()
        if not p:
            db.rollback()
            return fail('商品不存在')
        before = p['stock'] or 0
        if diff > 0:
            atomic_add_stock(db, pid, order['warehouse_id'], diff)
            _write_stock_log(db, pid, order['warehouse_id'], '盘盈', diff,
                             before, before + diff, order['check_no'], '')
        else:
            if not atomic_deduct_stock(db, pid, order['warehouse_id'], -diff):
                db.rollback()
                return fail('商品【%s】库存不足，无法盘亏' % (p['name'] or pid))
            _write_stock_log(db, pid, order['warehouse_id'], '盘亏', diff,
                             before, before + diff, order['check_no'], '')
    db.commit()
    log_op('确认盘点', '库存盘点', '盘点单：' + order['check_no'])
    return ok({'id': oid, 'check_no': order['check_no'], 'status': '已确认'}, '盘点确认成功')


@bp.route('/stock_check_orders/<int:oid>/cancel', methods=['POST'])
@login_required
def api_check_cancel(oid):
    db = get_db()
    begin_immediate(db)
    order = db.execute("SELECT * FROM stock_check_orders WHERE id=?", (oid,)).fetchone()
    if not order:
        db.rollback()
        return fail('盘点单不存在')
    if order['status'] == '已确认':
        db.rollback()
        return fail('已确认盘点单不可取消')
    if order['status'] == '已取消':
        db.rollback()
        return fail('盘点单已是取消状态')
    cur = db.execute(
        "UPDATE stock_check_orders SET status='已取消' WHERE id=? AND status='待确认'", (oid,))
    if cur.rowcount != 1:
        db.rollback()
        return fail('盘点单状态已变化，请刷新后重试')
    db.commit()
    log_op('取消', '库存盘点', '盘点单：' + order['check_no'])
    return ok({'id': oid, 'check_no': order['check_no'], 'status': '已取消'}, '盘点单已取消')


@bp.route('/stock_check_orders/<int:oid>', methods=['DELETE'])
@login_required
@admin_required
def api_check_delete(oid):
    db = get_db()
    begin_immediate(db)
    order = db.execute("SELECT * FROM stock_check_orders WHERE id=?", (oid,)).fetchone()
    if not order:
        db.rollback()
        return fail('盘点单不存在')
    if order['status'] == '已确认':
        db.rollback()
        return fail('已确认盘点单不可删除')
    if order['status'] not in ('待确认', '已取消'):
        db.rollback()
        return fail('当前状态无法删除')
    try:
        cur = db.execute(
            "DELETE FROM stock_check_orders WHERE id=? AND status IN ('待确认','已取消')", (oid,))
        if cur.rowcount != 1:
            db.rollback()
            return fail('盘点单状态已变化，请刷新后重试')
        db.execute("DELETE FROM stock_check_items WHERE check_id=?", (oid,))
        db.commit()
    except sqlite3.Error as e:
        db.rollback()
        return fail('删除失败：%s' % e)
    log_op('删除', '库存盘点', '盘点单：' + order['check_no'])
    return ok(msg='删除成功')