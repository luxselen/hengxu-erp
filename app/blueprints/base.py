# -*- coding: utf-8 -*-
from datetime import datetime
import os
import re

from flask import Blueprint, request, session, current_app, jsonify
from ..models import (get_db, now_str, to_int, yuan_to_fen, log_op)
from ..security import login_required, admin_required, MATRIX_ROLES
from ..utils import ok, fail, page_args
from ..role_scope import (mask_products, mask_customers, mask_customer,
                          mask_suppliers, mask_supplier)

bp = Blueprint('base', __name__)

PRODUCT_IMAGE_EXTS = ('jpg', 'jpeg', 'png', 'webp')
PRODUCT_IMAGE_MAX_BYTES = 2 * 1024 * 1024  # P12-C：商品图片 ≤2MB


def _products_upload_dir():
    """商品图片目录：<DB 同目录>/uploads/products（运行期目录，不打包、不入库）"""
    return os.path.join(os.path.dirname(current_app.config['DB_PATH']), 'uploads', 'products')


def _recent_months(n=6):
    """P14-B：最近 n 个月键（含当月），格式 YYYY-MM，用于往来 360 画像趋势"""
    now = datetime.now()
    months = []
    for i in range(n - 1, -1, -1):
        yy, mm = now.year, now.month - i
        while mm <= 0:
            mm += 12
            yy -= 1
        months.append('%04d-%02d' % (yy, mm))
    return months


def _product_image_url(image_path):
    """按数据库 image_path 返回可访问 URL（仅白名单固定文件名；无图或文件不存在返回空）"""
    if not image_path:
        return ''
    filename = os.path.basename(str(image_path).replace('\\', '/'))
    if not re.match(r'^\d+\.(?:jpg|jpeg|png|webp)$', filename):
        return ''
    if not os.path.isfile(os.path.join(_products_upload_dir(), filename)):
        return ''
    return '/uploads/products/' + filename


def _remove_product_image_files(pid):
    """删除指定商品的全部白名单后缀图片文件（不触碰目录外路径）"""
    updir = _products_upload_dir()
    for ext in PRODUCT_IMAGE_EXTS:
        p = os.path.join(updir, '%d.%s' % (pid, ext))
        try:
            if os.path.isfile(p):
                os.remove(p)
        except OSError:
            pass


def _valid_image_magic(ext, data):
    """校验图片文件头（仅白名单类型，不信任客户端 Content-Type）"""
    if ext == 'png':
        return data.startswith(b'\x89PNG\r\n\x1a\n')
    if ext == 'jpg':
        return data.startswith(b'\xff\xd8\xff')
    if ext == 'webp':
        return len(data) >= 12 and data[:4] == b'RIFF' and data[8:12] == b'WEBP'
    return False


def _valid_follow_date(s):
    """校验 YYYY-MM-DD 日期"""
    s = str(s or '').strip()
    if not re.match(r'^\d{4}-\d{2}-\d{2}$', s):
        return False
    try:
        datetime.strptime(s, '%Y-%m-%d')
        return True
    except Exception:
        return False


# ============ 分类 ============
@bp.route('/categories')
@login_required
def api_cat_list():
    db = get_db()
    rows = db.execute(
        "SELECT c.*, (SELECT COUNT(*) FROM products p WHERE p.category_id=c.id) AS product_count "
        "FROM categories c ORDER BY c.id"
    ).fetchall()
    return ok([dict(r) for r in rows])


@bp.route('/categories', methods=['POST'])
@login_required
def api_cat_create():
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    if not name:
        return fail('分类名称不能为空')
    db = get_db()
    if db.execute("SELECT id FROM categories WHERE name=?", (name,)).fetchone():
        return fail('分类名称已存在')
    db.execute("INSERT INTO categories (name,remark,created_at) VALUES (?,?,?)",
               (name, (data.get('remark') or '').strip(), now_str()))
    db.commit()
    return ok(msg='新增成功')


@bp.route('/categories/<int:cid>', methods=['PUT'])
@login_required
def api_cat_update(cid):
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    if not name:
        return fail('分类名称不能为空')
    db = get_db()
    if db.execute("SELECT id FROM categories WHERE name=? AND id!=?", (name, cid)).fetchone():
        return fail('分类名称已存在')
    db.execute("UPDATE categories SET name=?, remark=? WHERE id=?",
               (name, (data.get('remark') or '').strip(), cid))
    db.commit()
    return ok(msg='修改成功')


@bp.route('/categories/<int:cid>', methods=['DELETE'])
@login_required
@admin_required
def api_cat_delete(cid):
    db = get_db()
    if db.execute("SELECT COUNT(*) AS c FROM products WHERE category_id=?", (cid,)).fetchone()['c']:
        return fail('该分类下还有商品，无法删除')
    db.execute("DELETE FROM categories WHERE id=?", (cid,))
    db.commit()
    return ok(msg='删除成功')


# ============ 仓库 ============
@bp.route('/warehouses')
@login_required
def api_wh_list():
    db = get_db()
    return ok([dict(r) for r in db.execute("SELECT * FROM warehouses ORDER BY id").fetchall()])


@bp.route('/warehouses', methods=['POST'])
@login_required
def api_wh_create():
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip()
    name = (data.get('name') or '').strip()
    if not code or not name:
        return fail('编码和名称不能为空')
    db = get_db()
    if db.execute("SELECT id FROM warehouses WHERE code=?", (code,)).fetchone():
        return fail('仓库编码已存在')
    db.execute(
        "INSERT INTO warehouses (code,name,wtype,address,remark,status,created_at) VALUES (?,?,?,?,?,1,?)",
        (code, name, (data.get('wtype') or '正常仓').strip(),
         (data.get('address') or '').strip(), (data.get('remark') or '').strip(), now_str())
    )
    db.commit()
    return ok(msg='新增成功')


@bp.route('/warehouses/<int:wid>', methods=['PUT'])
@login_required
def api_wh_update(wid):
    data = request.get_json(silent=True) or {}
    db = get_db()
    db.execute("UPDATE warehouses SET code=?, name=?, wtype=?, address=?, remark=? WHERE id=?",
               ((data.get('code') or '').strip(), (data.get('name') or '').strip(),
                (data.get('wtype') or '正常仓').strip(), (data.get('address') or '').strip(),
                (data.get('remark') or '').strip(), wid))
    db.commit()
    return ok(msg='修改成功')


@bp.route('/warehouses/<int:wid>', methods=['DELETE'])
@login_required
@admin_required
def api_wh_delete(wid):
    db = get_db()
    if db.execute("SELECT COUNT(*) AS c FROM product_stocks WHERE warehouse_id=? AND stock>0",
                  (wid,)).fetchone()['c']:
        return fail('该仓库尚有库存')
    db.execute("DELETE FROM warehouses WHERE id=?", (wid,))
    db.commit()
    return ok(msg='删除成功')


# ============ 商品 ============
@bp.route('/products')
@login_required
def api_product_list():
    db = get_db()
    keyword = (request.args.get('keyword') or '').strip()
    category_id = to_int(request.args.get('category_id'))
    # P8：可选只读 warehouse_id，附带该仓库存字段 warehouse_stock（不传时响应结构不变，兼容旧前端）
    warehouse_id = to_int(request.args.get('warehouse_id'))
    if warehouse_id:
        sql = ("SELECT p.*, c.name AS category_name, "
               "IFNULL((SELECT stock FROM product_stocks WHERE product_id=p.id AND warehouse_id=?),0) AS warehouse_stock "
               "FROM products p LEFT JOIN categories c ON c.id=p.category_id WHERE 1=1")
        params = [warehouse_id]
    else:
        sql = ("SELECT p.*, c.name AS category_name FROM products p "
               "LEFT JOIN categories c ON c.id=p.category_id WHERE 1=1")
        params = []
    if keyword:
        sql += " AND (p.code LIKE ? OR p.name LIKE ? OR p.barcode LIKE ?)"
        like = '%' + keyword + '%'
        params.extend([like, like, like])
    if category_id:
        sql += " AND p.category_id=?"
        params.append(category_id)
    # 只读筛选：仅看低库存商品（与工作台“库存预警”口径一致：启用中且 stock<=safety_stock）
    low_stock = (request.args.get('low_stock') or '').strip().lower()
    if low_stock in ('1', 'true', 'yes'):
        sql += " AND p.status=1 AND IFNULL(p.stock,0) <= IFNULL(p.safety_stock,0)"
    sql += " ORDER BY p.id DESC"
    # P13-C：只读最近成交价（最近未取消销售/采购订单明细，无则回退商品售价/进价；单位分）
    sale_last, purchase_last = {}, {}
    for r in db.execute("SELECT i.product_id, i.price FROM sales_order_items i "
                        "JOIN sales_orders o ON o.id=i.order_id WHERE o.status!='已取消' "
                        "ORDER BY i.order_id DESC, i.id DESC").fetchall():
        sale_last.setdefault(r['product_id'], r['price'])
    for r in db.execute("SELECT i.product_id, i.price FROM purchase_order_items i "
                        "JOIN purchase_orders o ON o.id=i.order_id WHERE o.status!='已取消' "
                        "ORDER BY i.order_id DESC, i.id DESC").fetchall():
        purchase_last.setdefault(r['product_id'], r['price'])
    out = []
    for r in db.execute(sql, params).fetchall():
        d = dict(r)
        # P12-C：附加只读 image_url（无图为空字符串；不改变旧字段）
        d['image_url'] = _product_image_url(d.get('image_path'))
        # P13-C：附加只读 last_sale_price / last_purchase_price（分；不改变旧字段）
        d['last_sale_price'] = sale_last.get(d['id'], d.get('sale_price'))
        d['last_purchase_price'] = purchase_last.get(d['id'], d.get('purchase_price'))
        out.append(d)
    # P16-B：细分角色价格/成本脱敏（敏感字段置 null，键保留；admin/staff/finance 原样）
    mask_products(out)
    return ok(out)


@bp.route('/products', methods=['POST'])
@login_required
def api_product_create():
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip()
    name = (data.get('name') or '').strip()
    if not code or not name:
        return fail('商品编码和名称不能为空')
    db = get_db()
    if db.execute("SELECT id FROM products WHERE code=?", (code,)).fetchone():
        return fail('商品编码已存在')

    init_stock = to_int(data.get('stock'), 0)
    warehouse_id = to_int(data.get('warehouse_id'), 1)
    purchase = yuan_to_fen(data.get('purchase_price', 0))
    sale = yuan_to_fen(data.get('sale_price', 0))

    cur = db.execute(
        "INSERT INTO products (code,name,category_id,spec,unit,barcode,purchase_price,"
        "sale_price,cost_price,stock,safety_stock,status,remark,created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,0,?,1,?,?)",
        (code, name, to_int(data.get('category_id')), (data.get('spec') or '').strip(),
         (data.get('unit') or '个').strip(), (data.get('barcode') or '').strip(),
         purchase, sale, purchase,
         to_int(data.get('safety_stock'), 0), (data.get('remark') or '').strip(), now_str())
    )
    pid = cur.lastrowid
    db.execute("INSERT INTO product_stocks (product_id,warehouse_id,stock) VALUES (?,?,0)",
               (pid, warehouse_id))
    if init_stock > 0:
        from ..models import atomic_add_stock, log_stock
        atomic_add_stock(db, pid, warehouse_id, init_stock)
        log_stock(db, pid, warehouse_id, '期初库存', init_stock, 'INIT', '新增商品初始化')
    db.commit()
    return ok({'id': pid}, '新增成功')


@bp.route('/products/<int:pid>', methods=['PUT'])
@login_required
def api_product_update(pid):
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip()
    name = (data.get('name') or '').strip()
    if not code or not name:
        return fail('商品编码和名称不能为空')
    db = get_db()
    old = db.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if not old:
        return fail('商品不存在')
    if db.execute("SELECT id FROM products WHERE code=? AND id!=?", (code, pid)).fetchone():
        return fail('商品编码已存在')
    db.execute(
        "UPDATE products SET code=?, name=?, category_id=?, spec=?, unit=?, barcode=?, "
        "purchase_price=?, sale_price=?, safety_stock=?, remark=? WHERE id=?",
        (code, name, to_int(data.get('category_id')), (data.get('spec') or '').strip(),
         (data.get('unit') or '个').strip(), (data.get('barcode') or '').strip(),
         yuan_to_fen(data.get('purchase_price', 0)), yuan_to_fen(data.get('sale_price', 0)),
         to_int(data.get('safety_stock'), 0), (data.get('remark') or '').strip(), pid)
    )
    db.commit()
    return ok(msg='修改成功')


@bp.route('/products/<int:pid>/image', methods=['POST'])
@login_required
def api_product_image_upload(pid):
    """上传/替换商品图片（登录 + CSRF；仅 jpg/jpeg/png/webp，≤2MB；文件名固定为 <pid>.<ext>）"""
    db = get_db()
    if not db.execute("SELECT id FROM products WHERE id=?", (pid,)).fetchone():
        return fail('商品不存在')
    f = request.files.get('file')
    if not f or not (f.filename or '').strip():
        return fail('请选择图片文件')
    raw_name = os.path.basename((f.filename or '').strip().replace('\\', '/'))
    raw_ext = raw_name.rsplit('.', 1)[-1].lower() if '.' in raw_name else ''
    if raw_ext not in PRODUCT_IMAGE_EXTS:
        return fail('仅支持 jpg/jpeg/png/webp 格式的图片')
    data = f.read(PRODUCT_IMAGE_MAX_BYTES + 1)
    if not data:
        return fail('图片文件为空')
    if len(data) > PRODUCT_IMAGE_MAX_BYTES:
        return fail('图片不能超过 2MB')
    ext = 'jpg' if raw_ext in ('jpg', 'jpeg') else raw_ext
    if not _valid_image_magic(ext, data):
        return fail('图片内容格式不正确')
    updir = _products_upload_dir()
    try:
        os.makedirs(updir, exist_ok=True)
        filename = '%d.%s' % (pid, ext)
        dest = os.path.join(updir, filename)
        tmp = dest + '.upload'
        with open(tmp, 'wb') as out:
            out.write(data)
        # 替换图片时清理该商品其它后缀旧图（文件名只由 pid + 白名单后缀组成）
        for e in PRODUCT_IMAGE_EXTS:
            old_p = os.path.join(updir, '%d.%s' % (pid, e))
            if old_p != dest and os.path.isfile(old_p):
                try:
                    os.remove(old_p)
                except OSError:
                    pass
        os.replace(tmp, dest)
    except OSError:
        return fail('图片保存失败，请检查数据目录写入权限')
    rel = 'uploads/products/' + filename
    db.execute("UPDATE products SET image_path=? WHERE id=?", (rel, pid))
    db.commit()
    # 审计只记商品 ID/格式/大小，不记路径或原文件名
    log_op('上传图片', '商品', '商品ID：%d，格式：%s，大小：%dKB' % (pid, ext, max(1, len(data) // 1024)))
    return ok({'image_url': '/uploads/products/' + filename, 'image_path': rel}, '图片已上传')


@bp.route('/products/<int:pid>/image', methods=['DELETE'])
@login_required
@admin_required
def api_product_image_delete(pid):
    """删除商品图片（仅管理员 + CSRF）；删除文件并置空 image_path"""
    db = get_db()
    if not db.execute("SELECT id FROM products WHERE id=?", (pid,)).fetchone():
        return fail('商品不存在')
    _remove_product_image_files(pid)
    db.execute("UPDATE products SET image_path='' WHERE id=?", (pid,))
    db.commit()
    log_op('删除图片', '商品', '商品ID：%d' % pid)
    return ok(msg='图片已删除')


@bp.route('/products/<int:pid>', methods=['DELETE'])
@login_required
@admin_required
def api_product_delete(pid):
    db = get_db()
    used = db.execute(
        "SELECT (SELECT COUNT(*) FROM sales_order_items WHERE product_id=?) + "
        "(SELECT COUNT(*) FROM purchase_order_items WHERE product_id=?) AS c", (pid, pid)
    ).fetchone()['c']
    if used:
        return fail('该商品已被订单引用')
    _remove_product_image_files(pid)
    db.execute("DELETE FROM product_stocks WHERE product_id=?", (pid,))
    db.execute("DELETE FROM stock_logs WHERE product_id=?", (pid,))
    db.execute("DELETE FROM products WHERE id=?", (pid,))
    db.commit()
    return ok(msg='删除成功')


# ============ 客户 ============
@bp.route('/customers')
@login_required
def api_cust_list():
    db = get_db()
    keyword = (request.args.get('keyword') or '').strip()
    sql = ("SELECT c.*, "
           "IFNULL((SELECT SUM(final_amount) FROM sales_orders WHERE customer_id=c.id AND status='已出库'),0) AS total_sales, "
           "IFNULL((SELECT SUM(amount - received) FROM receivables WHERE customer_id=c.id AND status!='已收完'),0) AS ar_balance, "
           "(SELECT f.follow_date FROM customer_follows f WHERE f.customer_id=c.id ORDER BY f.follow_date DESC, f.id DESC LIMIT 1) AS latest_follow_date, "
           "(SELECT f.next_date FROM customer_follows f WHERE f.customer_id=c.id ORDER BY f.follow_date DESC, f.id DESC LIMIT 1) AS latest_next_date, "
           "(SELECT COUNT(*) FROM customer_follows f WHERE f.customer_id=c.id) AS follow_count "
           "FROM customers c WHERE 1=1")
    params = []
    if keyword:
        sql += " AND (c.code LIKE ? OR c.name LIKE ? OR c.contact LIKE ? OR c.phone LIKE ?)"
        like = '%' + keyword + '%'
        params.extend([like, like, like, like])
    sql += " ORDER BY c.id DESC"
    rows = [dict(r) for r in db.execute(sql, params).fetchall()]
    # P16-B：viewer/purchase/warehouse 隐藏客户联系方式（phone/email/contact/address 置 null；sales/finance 保留）
    return ok(mask_customers(rows))


@bp.route('/customers', methods=['POST'])
@login_required
def api_cust_create():
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip()
    name = (data.get('name') or '').strip()
    if not code or not name:
        return fail('客户编码和名称不能为空')
    db = get_db()
    if db.execute("SELECT id FROM customers WHERE code=?", (code,)).fetchone():
        return fail('客户编码已存在')
    db.execute(
        "INSERT INTO customers (code,name,contact,phone,email,address,credit_limit,level,remark,created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (code, name, (data.get('contact') or '').strip(), (data.get('phone') or '').strip(),
         (data.get('email') or '').strip(), (data.get('address') or '').strip(),
         yuan_to_fen(data.get('credit_limit', 0)), (data.get('level') or '普通').strip(),
         (data.get('remark') or '').strip(), now_str())
    )
    db.commit()
    return ok(msg='新增成功')


@bp.route('/customers/<int:cid>', methods=['PUT'])
@login_required
def api_cust_update(cid):
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip()
    name = (data.get('name') or '').strip()
    if not code or not name:
        return fail('客户编码和名称不能为空')
    db = get_db()
    if db.execute("SELECT id FROM customers WHERE code=? AND id!=?", (code, cid)).fetchone():
        return fail('客户编码已存在')
    db.execute(
        "UPDATE customers SET code=?, name=?, contact=?, phone=?, email=?, address=?, "
        "credit_limit=?, level=?, remark=? WHERE id=?",
        (code, name, (data.get('contact') or '').strip(), (data.get('phone') or '').strip(),
         (data.get('email') or '').strip(), (data.get('address') or '').strip(),
         yuan_to_fen(data.get('credit_limit', 0)), (data.get('level') or '普通').strip(),
         (data.get('remark') or '').strip(), cid)
    )
    db.commit()
    return ok(msg='修改成功')


@bp.route('/customers/<int:cid>', methods=['DELETE'])
@login_required
@admin_required
def api_cust_delete(cid):
    db = get_db()
    if db.execute("SELECT COUNT(*) AS c FROM sales_orders WHERE customer_id=?", (cid,)).fetchone()['c']:
        return fail('该客户已有订单')
    db.execute("DELETE FROM customer_follows WHERE customer_id=?", (cid,))
    db.execute("DELETE FROM customers WHERE id=?", (cid,))
    db.commit()
    return ok(msg='删除成功')


# ---------- 客户跟进（P11-B） ----------
@bp.route('/customers/<int:cid>/follows')
@login_required
def api_cust_follow_list(cid):
    db = get_db()
    if not db.execute("SELECT id FROM customers WHERE id=?", (cid,)).fetchone():
        return fail('客户不存在')
    limit, offset = page_args(500)
    rows = db.execute(
        "SELECT * FROM customer_follows WHERE customer_id=? "
        "ORDER BY follow_date DESC, id DESC LIMIT ? OFFSET ?",
        (cid, limit, offset)).fetchall()
    return ok([dict(r) for r in rows])


@bp.route('/customers/<int:cid>/follows', methods=['POST'])
@login_required
def api_cust_follow_create(cid):
    data = request.get_json(silent=True) or {}
    content = str(data.get('content') or '').strip()
    if not content:
        return fail('跟进内容不能为空')
    if len(content) > 2000:
        return fail('跟进内容过长（最多 2000 字）')
    db = get_db()
    c = db.execute("SELECT id, name FROM customers WHERE id=?", (cid,)).fetchone()
    if not c:
        return fail('客户不存在')
    follow_date = str(data.get('follow_date') or '').strip() or datetime.now().strftime('%Y-%m-%d')
    next_date = str(data.get('next_date') or '').strip()
    if not _valid_follow_date(follow_date) or (next_date and not _valid_follow_date(next_date)):
        return fail('日期格式应为 YYYY-MM-DD')
    follower = str(data.get('follower') or '').strip() or session.get('real_name') or session.get('username') or ''
    cur = db.execute(
        "INSERT INTO customer_follows (customer_id, content, follower, follow_date, next_date, created_at) "
        "VALUES (?,?,?,?,?,?)",
        (cid, content, follower[:100], follow_date, next_date, now_str()))
    fid = cur.lastrowid
    db.commit()
    log_op('新增跟进', '客户', '客户 %s（ID %d）新增跟进，跟进日期 %s' % (c['name'], cid, follow_date))
    return ok({'id': fid}, '新增成功')


@bp.route('/customers/<int:cid>/follows/<int:fid>', methods=['DELETE'])
@login_required
@admin_required
def api_cust_follow_delete(cid, fid):
    db = get_db()
    c = db.execute("SELECT id, name FROM customers WHERE id=?", (cid,)).fetchone()
    if not c:
        return fail('客户不存在')
    row = db.execute(
        "SELECT id, follow_date FROM customer_follows WHERE id=? AND customer_id=?",
        (fid, cid)).fetchone()
    if not row:
        return fail('跟进记录不存在')
    db.execute("DELETE FROM customer_follows WHERE id=? AND customer_id=?", (fid, cid))
    db.commit()
    log_op('删除跟进', '客户', '客户 %s（ID %d）删除跟进记录 ID %d（跟进日期 %s）' % (
        c['name'], cid, fid, row['follow_date']))
    return ok(msg='删除成功')


@bp.route('/customers/<int:cid>/profile')
@login_required
def api_cust_profile(cid):
    """P14-B：客户 360 画像（只读聚合，不写库、不返回任何密钥）"""
    db = get_db()
    c = db.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
    if not c:
        return fail('客户不存在')
    today = datetime.now().strftime('%Y-%m-%d')
    ar = db.execute(
        "SELECT COUNT(*) AS cnt, IFNULL(SUM(amount - received), 0) AS outstanding, "
        "IFNULL(SUM(CASE WHEN status='未收' THEN amount - received ELSE 0 END), 0) AS unpaid_amt, "
        "IFNULL(SUM(CASE WHEN status='部分收款' THEN amount - received ELSE 0 END), 0) AS partial_amt, "
        "IFNULL(SUM(CASE WHEN status='已收完' THEN amount ELSE 0 END), 0) AS paid_amt, "
        "IFNULL(SUM(CASE WHEN status='未收' THEN 1 ELSE 0 END), 0) AS unpaid_cnt, "
        "IFNULL(SUM(CASE WHEN status='部分收款' THEN 1 ELSE 0 END), 0) AS partial_cnt, "
        "IFNULL(SUM(CASE WHEN status='已收完' THEN 1 ELSE 0 END), 0) AS paid_cnt, "
        "IFNULL(SUM(CASE WHEN status!='已收完' AND due_date!='' AND due_date<? THEN amount - received ELSE 0 END), 0) AS overdue_amt, "
        "IFNULL(SUM(CASE WHEN status!='已收完' AND due_date!='' AND due_date<? THEN 1 ELSE 0 END), 0) AS overdue_cnt "
        "FROM receivables WHERE customer_id=?", (today, today, cid)).fetchone()
    sales = db.execute(
        "SELECT COUNT(*) AS cnt, IFNULL(SUM(final_amount), 0) AS total, "
        "IFNULL(SUM(gross_profit), 0) AS profit FROM sales_orders "
        "WHERE customer_id=? AND status='已出库'", (cid,)).fetchone()
    orders = [dict(r) for r in db.execute(
        "SELECT id, order_no, order_date, final_amount, status FROM sales_orders "
        "WHERE customer_id=? ORDER BY order_date DESC, id DESC LIMIT 5", (cid,)).fetchall()]
    receipts = [dict(r) for r in db.execute(
        "SELECT id, receipt_no, receipt_date, amount, method FROM receipts "
        "WHERE customer_id=? ORDER BY receipt_date DESC, id DESC LIMIT 5", (cid,)).fetchall()]
    follows = [dict(r) for r in db.execute(
        "SELECT id, content, follower, follow_date, next_date FROM customer_follows "
        "WHERE customer_id=? ORDER BY follow_date DESC, id DESC LIMIT 5", (cid,)).fetchall()]
    rows = db.execute(
        "SELECT substr(order_date, 1, 7) AS ym, IFNULL(SUM(final_amount), 0) AS amt, COUNT(*) AS cnt "
        "FROM sales_orders WHERE customer_id=? AND status='已出库' AND substr(order_date, 1, 7)>=? "
        "GROUP BY ym", (cid, _recent_months(6)[0])).fetchall()
    trend_map = {r['ym']: r for r in rows}
    trend = [{'month': m, 'amount': (trend_map.get(m) or {'amt': 0})['amt'],
              'count': (trend_map.get(m) or {'cnt': 0})['cnt']} for m in _recent_months(6)]
    return ok({
        'customer': mask_customer(dict(c)),
        'summary': {
            'order_count': sales['cnt'], 'sales_total': sales['total'], 'gross_profit': sales['profit'],
            'ar_count': ar['cnt'], 'ar_outstanding': ar['outstanding'],
            'unpaid_count': ar['unpaid_cnt'], 'unpaid_amount': ar['unpaid_amt'],
            'partial_count': ar['partial_cnt'], 'partial_amount': ar['partial_amt'],
            'paid_count': ar['paid_cnt'], 'paid_amount': ar['paid_amt'],
            'overdue_count': ar['overdue_cnt'], 'overdue_amount': ar['overdue_amt'],
        },
        'recent_orders': orders, 'recent_receipts': receipts, 'recent_follows': follows,
        'trend': trend,
    })


@bp.route('/suppliers/<int:sid>/profile')
@login_required
def api_sup_profile(sid):
    """P14-B：供应商 360 画像（只读聚合，不写库、不返回任何密钥）"""
    db = get_db()
    s = db.execute("SELECT * FROM suppliers WHERE id=?", (sid,)).fetchone()
    if not s:
        return fail('供应商不存在')
    today = datetime.now().strftime('%Y-%m-%d')
    ap = db.execute(
        "SELECT COUNT(*) AS cnt, IFNULL(SUM(amount - paid), 0) AS outstanding, "
        "IFNULL(SUM(CASE WHEN status='未付' THEN amount - paid ELSE 0 END), 0) AS unpaid_amt, "
        "IFNULL(SUM(CASE WHEN status='部分付款' THEN amount - paid ELSE 0 END), 0) AS partial_amt, "
        "IFNULL(SUM(CASE WHEN status='已付完' THEN amount ELSE 0 END), 0) AS paid_amt, "
        "IFNULL(SUM(CASE WHEN status='未付' THEN 1 ELSE 0 END), 0) AS unpaid_cnt, "
        "IFNULL(SUM(CASE WHEN status='部分付款' THEN 1 ELSE 0 END), 0) AS partial_cnt, "
        "IFNULL(SUM(CASE WHEN status='已付完' THEN 1 ELSE 0 END), 0) AS paid_cnt, "
        "IFNULL(SUM(CASE WHEN status!='已付完' AND due_date!='' AND due_date<? THEN amount - paid ELSE 0 END), 0) AS overdue_amt, "
        "IFNULL(SUM(CASE WHEN status!='已付完' AND due_date!='' AND due_date<? THEN 1 ELSE 0 END), 0) AS overdue_cnt "
        "FROM payables WHERE supplier_id=?", (today, today, sid)).fetchone()
    pur = db.execute(
        "SELECT COUNT(*) AS cnt, IFNULL(SUM(final_amount), 0) AS total FROM purchase_orders "
        "WHERE supplier_id=? AND status='已入库'", (sid,)).fetchone()
    orders = [dict(r) for r in db.execute(
        "SELECT id, order_no, order_date, final_amount, status FROM purchase_orders "
        "WHERE supplier_id=? ORDER BY order_date DESC, id DESC LIMIT 5", (sid,)).fetchall()]
    payments = [dict(r) for r in db.execute(
        "SELECT id, payment_no, payment_date, amount, method FROM payments "
        "WHERE supplier_id=? ORDER BY payment_date DESC, id DESC LIMIT 5", (sid,)).fetchall()]
    rows = db.execute(
        "SELECT substr(order_date, 1, 7) AS ym, IFNULL(SUM(final_amount), 0) AS amt, COUNT(*) AS cnt "
        "FROM purchase_orders WHERE supplier_id=? AND status='已入库' AND substr(order_date, 1, 7)>=? "
        "GROUP BY ym", (sid, _recent_months(6)[0])).fetchall()
    trend_map = {r['ym']: r for r in rows}
    trend = [{'month': m, 'amount': (trend_map.get(m) or {'amt': 0})['amt'],
              'count': (trend_map.get(m) or {'cnt': 0})['cnt']} for m in _recent_months(6)]
    return ok({
        'supplier': mask_supplier(dict(s)),
        'summary': {
            'order_count': pur['cnt'], 'purchase_total': pur['total'],
            'ap_count': ap['cnt'], 'ap_outstanding': ap['outstanding'],
            'unpaid_count': ap['unpaid_cnt'], 'unpaid_amount': ap['unpaid_amt'],
            'partial_count': ap['partial_cnt'], 'partial_amount': ap['partial_amt'],
            'paid_count': ap['paid_cnt'], 'paid_amount': ap['paid_amt'],
            'overdue_count': ap['overdue_cnt'], 'overdue_amount': ap['overdue_amt'],
        },
        'recent_orders': orders, 'recent_payments': payments, 'trend': trend,
    })


# ============ 供应商 ============
@bp.route('/suppliers')
@login_required
def api_sup_list():
    db = get_db()
    keyword = (request.args.get('keyword') or '').strip()
    sql = "SELECT * FROM suppliers WHERE 1=1"
    params = []
    if keyword:
        sql += " AND (code LIKE ? OR name LIKE ? OR contact LIKE ?)"
        like = '%' + keyword + '%'
        params.extend([like, like, like])
    sql += " ORDER BY id DESC"
    rows = [dict(r) for r in db.execute(sql, params).fetchall()]
    # P16-B：viewer/sales/warehouse 隐藏供应商联系方式（contact/phone/email/address 置 null；purchase/finance 保留）
    return ok(mask_suppliers(rows))


@bp.route('/suppliers', methods=['POST'])
@login_required
def api_sup_create():
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip()
    name = (data.get('name') or '').strip()
    if not code or not name:
        return fail('编码和名称不能为空')
    db = get_db()
    if db.execute("SELECT id FROM suppliers WHERE code=?", (code,)).fetchone():
        return fail('编码已存在')
    db.execute(
        "INSERT INTO suppliers (code,name,contact,phone,email,address,remark,created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (code, name, (data.get('contact') or '').strip(), (data.get('phone') or '').strip(),
         (data.get('email') or '').strip(), (data.get('address') or '').strip(),
         (data.get('remark') or '').strip(), now_str())
    )
    db.commit()
    return ok(msg='新增成功')


@bp.route('/suppliers/<int:sid>', methods=['PUT'])
@login_required
def api_sup_update(sid):
    data = request.get_json(silent=True) or {}
    db = get_db()
    db.execute("UPDATE suppliers SET code=?, name=?, contact=?, phone=?, email=?, address=?, remark=? WHERE id=?",
               ((data.get('code') or '').strip(), (data.get('name') or '').strip(),
                (data.get('contact') or '').strip(), (data.get('phone') or '').strip(),
                (data.get('email') or '').strip(), (data.get('address') or '').strip(),
                (data.get('remark') or '').strip(), sid))
    db.commit()
    return ok(msg='修改成功')


@bp.route('/suppliers/<int:sid>', methods=['DELETE'])
@login_required
@admin_required
def api_sup_delete(sid):
    db = get_db()
    if db.execute("SELECT COUNT(*) AS c FROM purchase_orders WHERE supplier_id=?", (sid,)).fetchone()['c']:
        return fail('该供应商已有订单')
    db.execute("DELETE FROM suppliers WHERE id=?", (sid,))
    db.commit()
    return ok(msg='删除成功')


# ============ 员工 ============
def _emp_role_denied():
    """P16-B：员工接口（含薪资）仅 admin/staff 兼容（staff 可读）；sales/purchase/warehouse/finance/viewer 一律 403"""
    if session.get('role') in MATRIX_ROLES:
        return jsonify({'code': 403, 'msg': '无权限', 'data': None})
    return None


@bp.route('/employees')
@login_required
def api_emp_list():
    denied = _emp_role_denied()
    if denied is not None:
        return denied
    db = get_db()
    return ok([dict(r) for r in db.execute("SELECT * FROM employees ORDER BY id DESC").fetchall()])


@bp.route('/employees', methods=['POST'])
@login_required
def api_emp_create():
    denied = _emp_role_denied()
    if denied is not None:
        return denied
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip()
    name = (data.get('name') or '').strip()
    if not code or not name:
        return fail('工号和姓名不能为空')
    db = get_db()
    if db.execute("SELECT id FROM employees WHERE code=?", (code,)).fetchone():
        return fail('工号已存在')
    db.execute(
        "INSERT INTO employees (code,name,gender,dept,position,phone,email,salary,hire_date,status,created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,1,?)",
        (code, name, (data.get('gender') or '男').strip(), (data.get('dept') or '').strip(),
         (data.get('position') or '').strip(), (data.get('phone') or '').strip(),
         (data.get('email') or '').strip(), yuan_to_fen(data.get('salary', 0)),
         (data.get('hire_date') or '').strip(), now_str())
    )
    db.commit()
    return ok(msg='新增成功')


@bp.route('/employees/<int:eid>', methods=['PUT'])
@login_required
def api_emp_update(eid):
    denied = _emp_role_denied()
    if denied is not None:
        return denied
    data = request.get_json(silent=True) or {}
    db = get_db()
    db.execute("UPDATE employees SET name=?, gender=?, dept=?, position=?, phone=?, email=?, salary=? WHERE id=?",
               ((data.get('name') or '').strip(), (data.get('gender') or '男').strip(),
                (data.get('dept') or '').strip(), (data.get('position') or '').strip(),
                (data.get('phone') or '').strip(), (data.get('email') or '').strip(),
                yuan_to_fen(data.get('salary', 0)), eid))
    db.commit()
    return ok(msg='修改成功')


@bp.route('/employees/<int:eid>', methods=['DELETE'])
@login_required
@admin_required
def api_emp_delete(eid):
    denied = _emp_role_denied()
    if denied is not None:
        return denied
    db = get_db()
    db.execute("DELETE FROM employees WHERE id=?", (eid,))
    db.commit()
    return ok(msg='删除成功')