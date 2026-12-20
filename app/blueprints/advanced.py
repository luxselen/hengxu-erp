# -*- coding: utf-8 -*-
"""高级工具：Excel 批量导入、数据备份恢复、客户对账单、打印数据"""
import os
import io
import re
import shutil
import tempfile
import zipfile
from datetime import datetime
from flask import (Blueprint, request,
                   send_file, current_app, g)
from ..models import (get_db, now_str, today_str, to_int, yuan_to_fen,
                      log_op, atomic_add_stock, log_stock, SCHEMA_VERSION)
from ..security import login_required, admin_required
from ..utils import ok, fail

bp = Blueprint('advanced', __name__)


# ==================== Excel 批量导入 ====================

def _read_excel(file, headers_expected):
    """读取 Excel，返回 [[col1, col2, ...], ...]，跳过表头"""
    from openpyxl import load_workbook
    data = io.BytesIO(file.read())
    wb = load_workbook(data, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return [], headers_expected
    header = [str(x).strip() if x else '' for x in rows[0]]
    return rows[1:], header


@bp.route('/import/products', methods=['POST'])
@login_required
@admin_required
def api_import_products():
    """商品批量导入
    表头：编码* | 名称* | 分类 | 规格 | 单位 | 条码 | 进价 | 售价 | 安全库存
    """
    f = request.files.get('file')
    if not f:
        return fail('未上传文件')
    try:
        rows, header = _read_excel(f, [])
    except Exception as e:
        return fail('Excel 解析失败：' + str(e))

    db = get_db()
    success, updated, errors = 0, 0, []
    for i, row in enumerate(rows, start=2):
        if not row or not row[0]:
            continue
        try:
            code = str(row[0]).strip()
            name = str(row[1]).strip() if len(row) > 1 and row[1] else ''
            cat_name = str(row[2]).strip() if len(row) > 2 and row[2] else ''
            spec = str(row[3]).strip() if len(row) > 3 and row[3] else ''
            unit = str(row[4]).strip() if len(row) > 4 and row[4] else '个'
            barcode = str(row[5]).strip() if len(row) > 5 and row[5] else ''
            purchase = row[6] if len(row) > 6 else 0
            sale = row[7] if len(row) > 7 else 0
            safety = row[8] if len(row) > 8 else 0

            if not code or not name:
                errors.append('第 %d 行：编码或名称为空' % i)
                continue

            cat_id = None
            if cat_name:
                c = db.execute("SELECT id FROM categories WHERE name=?", (cat_name,)).fetchone()
                if c:
                    cat_id = c['id']
                else:
                    cur = db.execute("INSERT INTO categories (name, remark, created_at) VALUES (?,?,?)",
                                     (cat_name, '导入自动创建', now_str()))
                    cat_id = cur.lastrowid

            exists = db.execute("SELECT id FROM products WHERE code=?", (code,)).fetchone()
            p_purchase = yuan_to_fen(purchase)
            p_sale = yuan_to_fen(sale)
            if exists:
                db.execute(
                    "UPDATE products SET name=?, category_id=?, spec=?, unit=?, barcode=?, "
                    "purchase_price=?, sale_price=?, safety_stock=? WHERE id=?",
                    (name, cat_id, spec, unit, barcode,
                     p_purchase, p_sale, to_int(safety, 0), exists['id'])
                )
                updated += 1
            else:
                cur = db.execute(
                    "INSERT INTO products (code,name,category_id,spec,unit,barcode,"
                    "purchase_price,sale_price,cost_price,stock,safety_stock,status,"
                    "remark,created_at) VALUES (?,?,?,?,?,?,?,?,?,0,?,1,'',?)",
                    (code, name, cat_id, spec, unit, barcode,
                     p_purchase, p_sale, p_purchase, to_int(safety, 0), now_str())
                )
                db.execute("INSERT INTO product_stocks (product_id,warehouse_id,stock) VALUES (?,1,0)",
                           (cur.lastrowid,))
                success += 1
        except Exception as e:
            errors.append('第 %d 行：%s' % (i, str(e)))

    db.commit()
    log_op('导入', '商品', '成功 %d，更新 %d' % (success, updated))
    return ok({'success': success, 'updated': updated, 'errors': errors},
              '导入完成：新增 %d，更新 %d，失败 %d' % (success, updated, len(errors)))


@bp.route('/import/customers', methods=['POST'])
@login_required
@admin_required
def api_import_customers():
    """表头：编码* | 名称* | 联系人 | 电话 | 邮箱 | 地址 | 信用额度 | 等级"""
    f = request.files.get('file')
    if not f:
        return fail('未上传文件')
    try:
        rows, _ = _read_excel(f, [])
    except Exception as e:
        return fail('Excel 解析失败：' + str(e))

    db = get_db()
    success, updated, errors = 0, 0, []
    for i, row in enumerate(rows, start=2):
        if not row or not row[0]:
            continue
        try:
            code = str(row[0]).strip()
            name = str(row[1]).strip() if len(row) > 1 and row[1] else ''
            contact = str(row[2]).strip() if len(row) > 2 and row[2] else ''
            phone = str(row[3]).strip() if len(row) > 3 and row[3] else ''
            email = str(row[4]).strip() if len(row) > 4 and row[4] else ''
            address = str(row[5]).strip() if len(row) > 5 and row[5] else ''
            credit = row[6] if len(row) > 6 else 0
            level = str(row[7]).strip() if len(row) > 7 and row[7] else '普通'

            if not code or not name:
                errors.append('第 %d 行：编码或名称为空' % i)
                continue

            exists = db.execute("SELECT id FROM customers WHERE code=?", (code,)).fetchone()
            if exists:
                db.execute(
                    "UPDATE customers SET name=?, contact=?, phone=?, email=?, address=?, "
                    "credit_limit=?, level=? WHERE id=?",
                    (name, contact, phone, email, address, yuan_to_fen(credit), level, exists['id'])
                )
                updated += 1
            else:
                db.execute(
                    "INSERT INTO customers (code,name,contact,phone,email,address,"
                    "credit_limit,level,remark,created_at) VALUES (?,?,?,?,?,?,?,?,'',?)",
                    (code, name, contact, phone, email, address, yuan_to_fen(credit), level, now_str())
                )
                success += 1
        except Exception as e:
            errors.append('第 %d 行：%s' % (i, str(e)))

    db.commit()
    log_op('导入', '客户', '成功 %d，更新 %d' % (success, updated))
    return ok({'success': success, 'updated': updated, 'errors': errors},
              '导入完成：新增 %d，更新 %d，失败 %d' % (success, updated, len(errors)))


@bp.route('/import/suppliers', methods=['POST'])
@login_required
@admin_required
def api_import_suppliers():
    """表头：编码* | 名称* | 联系人 | 电话 | 邮箱 | 地址"""
    f = request.files.get('file')
    if not f:
        return fail('未上传文件')
    try:
        rows, _ = _read_excel(f, [])
    except Exception as e:
        return fail('Excel 解析失败：' + str(e))

    db = get_db()
    success, updated, errors = 0, 0, []
    for i, row in enumerate(rows, start=2):
        if not row or not row[0]:
            continue
        try:
            code = str(row[0]).strip()
            name = str(row[1]).strip() if len(row) > 1 and row[1] else ''
            contact = str(row[2]).strip() if len(row) > 2 and row[2] else ''
            phone = str(row[3]).strip() if len(row) > 3 and row[3] else ''
            email = str(row[4]).strip() if len(row) > 4 and row[4] else ''
            address = str(row[5]).strip() if len(row) > 5 and row[5] else ''

            if not code or not name:
                errors.append('第 %d 行：编码或名称为空' % i)
                continue

            exists = db.execute("SELECT id FROM suppliers WHERE code=?", (code,)).fetchone()
            if exists:
                db.execute("UPDATE suppliers SET name=?, contact=?, phone=?, email=?, address=? WHERE id=?",
                           (name, contact, phone, email, address, exists['id']))
                updated += 1
            else:
                db.execute("INSERT INTO suppliers (code,name,contact,phone,email,address,remark,created_at) "
                           "VALUES (?,?,?,?,?,?,'',?)",
                           (code, name, contact, phone, email, address, now_str()))
                success += 1
        except Exception as e:
            errors.append('第 %d 行：%s' % (i, str(e)))

    db.commit()
    log_op('导入', '供应商', '成功 %d，更新 %d' % (success, updated))
    return ok({'success': success, 'updated': updated, 'errors': errors},
              '导入完成：新增 %d，更新 %d，失败 %d' % (success, updated, len(errors)))


@bp.route('/import/stock', methods=['POST'])
@login_required
@admin_required
def api_import_stock():
    """库存调整导入
    表头：商品编码* | 仓库编码 | 数量* | 备注
    数量为正数则增加，负数则减少
    """
    f = request.files.get('file')
    if not f:
        return fail('未上传文件')
    try:
        rows, _ = _read_excel(f, [])
    except Exception as e:
        return fail('Excel 解析失败：' + str(e))

    db = get_db()
    success, errors = 0, []
    from ..models import atomic_deduct_stock
    for i, row in enumerate(rows, start=2):
        if not row or not row[0]:
            continue
        try:
            code = str(row[0]).strip()
            wh_code = str(row[1]).strip() if len(row) > 1 and row[1] else 'WH01'
            qty = to_int(row[2], 0) if len(row) > 2 else 0
            remark = str(row[3]).strip() if len(row) > 3 and row[3] else '批量导入调整'

            if not code or qty == 0:
                errors.append('第 %d 行：编码或数量为空/0' % i)
                continue

            p = db.execute("SELECT id FROM products WHERE code=?", (code,)).fetchone()
            if not p:
                errors.append('第 %d 行：商品编码 %s 不存在' % (i, code))
                continue
            w = db.execute("SELECT id FROM warehouses WHERE code=?", (wh_code,)).fetchone()
            if not w:
                errors.append('第 %d 行：仓库编码 %s 不存在' % (i, wh_code))
                continue

            if qty > 0:
                atomic_add_stock(db, p['id'], w['id'], qty)
            else:
                if not atomic_deduct_stock(db, p['id'], w['id'], -qty):
                    errors.append('第 %d 行：库存不足无法扣减' % i)
                    continue
            log_stock(db, p['id'], w['id'], '库存调整', qty, 'IMPORT', remark)
            success += 1
        except Exception as e:
            errors.append('第 %d 行：%s' % (i, str(e)))

    db.commit()
    log_op('导入', '库存', '成功 %d 条' % success)
    return ok({'success': success, 'errors': errors},
              '导入完成：成功 %d 条，失败 %d 条' % (success, len(errors)))


@bp.route('/import/template/<string:kind>')
@login_required
def api_import_template(kind):
    """下载导入模板"""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = '模板'

    configs = {
        'products':  [['商品编码', '商品名称', '分类', '规格', '单位', '条码', '进价', '售价', '安全库存']],
        'customers': [['客户编码', '客户名称', '联系人', '电话', '邮箱', '地址', '信用额度', '等级']],
        'suppliers': [['供应商编码', '供应商名称', '联系人', '电话', '邮箱', '地址']],
        'stock':     [['商品编码', '仓库编码', '数量', '备注']],
    }
    headers = configs.get(kind, [['未知类型']])
    ws.append(headers[0])
    for col in range(1, len(headers[0]) + 1):
        ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = 18

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return send_file(out, as_attachment=True,
                     download_name='template_%s.xlsx' % kind,
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


# ==================== 数据备份与恢复 ====================

# 备份导入时必须存在的核心表（缺任一表即拒绝，避免非本系统库/残缺库覆盖当前库）
REQUIRED_BACKUP_TABLES = (
    'users', 'products', 'customers', 'suppliers', 'sales_orders', 'purchase_orders',
    'receivables', 'payables', 'fund_accounts', 'ai_settings',
)


def _validate_backup_file(path):
    """只读校验上传的备份库；返回 (ok, msg)。不修改文件、不打印内容。"""
    import sqlite3
    try:
        conn = sqlite3.connect('file:%s?mode=ro' % path.replace('\\', '/'), uri=True, timeout=5)
    except Exception as e:
        return False, '无法打开备份文件：%s' % e
    try:
        try:
            names = set(r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'").fetchall())
        except Exception as e:
            return False, '备份文件结构异常：%s' % e
        missing = [t for t in REQUIRED_BACKUP_TABLES if t not in names]
        if missing:
            return False, '备份文件缺少必需数据表（%s），不是本系统备份，已拒绝导入' % '、'.join(missing)
        try:
            row = conn.execute("PRAGMA integrity_check").fetchone()
            icheck = (row[0] if row else '') or ''
        except Exception as e:
            return False, '备份文件完整性检查失败：%s' % e
        if icheck.lower() != 'ok':
            return False, '备份文件已损坏（integrity_check=%s），已拒绝导入' % icheck[:60]
        try:
            admin_n = conn.execute(
                "SELECT COUNT(*) FROM users WHERE role='admin' AND status=1").fetchone()[0]
        except Exception:
            admin_n = 0
        if not admin_n:
            return False, '备份文件中没有可用的管理员账号，已拒绝导入'
        return True, 'ok'
    finally:
        try:
            conn.close()
        except Exception:
            pass


@bp.route('/backup/export')
@login_required
@admin_required
def api_backup_export():
    """下载当前数据库文件（导出前脱敏 API Key，临时文件任何路径下都清理）"""
    db_path = current_app.config['DB_PATH']
    # 强制关闭当前连接并 flush
    db = get_db()
    db.commit()
    tmp = db_path + '.backup'
    data = None
    err = None
    try:
        shutil.copy2(db_path, tmp)
        # 脱敏：备份导出前清除 ai_settings 中的明文 api_key，避免密钥随备份外泄（R7）
        try:
            import sqlite3
            conn = sqlite3.connect(tmp, timeout=5)
            try:
                conn.execute("UPDATE ai_settings SET value='' WHERE key='api_key'")
                conn.commit()
            finally:
                conn.close()
        except Exception:
            pass
        with open(tmp, 'rb') as fh:
            data = fh.read()
    except Exception as e:
        err = e
    finally:
        # 异常路径也必须删除临时库，避免残留含业务数据的副本
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
    if err is not None:
        return fail('备份失败：' + str(err))
    if not data:
        return fail('备份失败：导出内容为空')
    log_op('备份', '系统', '导出数据库备份')
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    return send_file(io.BytesIO(data), as_attachment=True,
                     download_name='erp_backup_%s.db' % ts,
                     mimetype='application/octet-stream')


@bp.route('/backup/export-full')
@login_required
@admin_required
def api_backup_export_full():
    """P16-D：导出完整备份 zip（管理员只读）：erp.db（置空 ai_settings.api_key）+ uploads/products/ 图片 + manifest.txt。
    不包含 .erp_secret.key / apikey.txt / logs/ / *.demo_backup / 数据库旧备份；临时目录 finally 清理；不打印 key。
    手工恢复：停服务 → 解压 → 覆盖 erp.db 与 uploads/products → 重启 → 重新填 AI key（如需要）。"""
    db_path = current_app.config['DB_PATH']
    db = get_db()
    db.commit()
    base_dir = os.path.dirname(os.path.abspath(db_path))
    updir = os.path.join(base_dir, 'uploads', 'products')
    tmpdir = tempfile.mkdtemp(prefix='erp_full_backup_')
    payload = None
    err = None
    try:
        tmp_db = os.path.join(tmpdir, 'erp.db')
        shutil.copy2(db_path, tmp_db)
        table_count = 0
        # 脱敏：完整备份中的库同样置空 ai_settings.api_key（不打印 key）
        try:
            import sqlite3
            conn = sqlite3.connect(tmp_db, timeout=5)
            try:
                conn.execute("UPDATE ai_settings SET value='' WHERE key='api_key'")
                conn.commit()
                table_count = int(conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0] or 0)
            finally:
                conn.close()
        except Exception:
            table_count = 0
        # 商品图片：仅 uploads/products 下的白名单文件名（不递归/不含目录/不含其它杂项文件）
        img_files = []
        if os.path.isdir(updir):
            for name in sorted(os.listdir(updir)):
                p = os.path.join(updir, name)
                if os.path.isfile(p) and re.match(r'^\d+\.(?:jpg|jpeg|png|webp)$', name):
                    img_files.append(name)
        manifest_lines = [
            'ERP 系统完整备份清单',
            '导出时间: ' + datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'schema 版本: %s' % SCHEMA_VERSION,
            '数据库表数量: %d' % table_count,
            '商品图片数量: %d' % len(img_files),
            '内容: erp.db（数据库，ai_settings.api_key 已置空）+ uploads/products/（商品图片，若存在）+ manifest.txt（本文件）',
            '不包含: AI key / .erp_secret.key / apikey.txt / logs/ / *.demo_backup / 数据库旧备份 / 其它上传文件',
            '手工恢复步骤: 停服务 → 解压 → 覆盖 erp.db 与 uploads/products → 重启 → 重新填 AI key（如需要）',
        ]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.write(tmp_db, 'erp.db')
            for name in img_files:
                zf.write(os.path.join(updir, name), 'uploads/products/' + name)
            zf.writestr('manifest.txt', '\r\n'.join(manifest_lines) + '\r\n')
        payload = buf.getvalue()
    except Exception as e:
        err = e
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    if err is not None:
        return fail('导出完整备份失败：' + str(err))
    if not payload:
        return fail('导出完整备份失败：导出内容为空')
    log_op('备份', '系统', '导出完整备份')
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    return send_file(io.BytesIO(payload), as_attachment=True,
                     download_name='erp_full_backup_%s.zip' % ts,
                     mimetype='application/zip')


OLD_BACKUP_KEEP = 5


def _prune_old_backups(db_path, keep=OLD_BACKUP_KEEP):
    """导入前旧库备份保留策略（P3-B2）：只保留最近 keep 个 erp.db.old_*，更早的移入 archive/ 不删除。
    返回 (保留数, 移入归档数, 归档目录)。不触碰当前库与 .upload_ 临时文件。"""
    db_dir = os.path.dirname(db_path) or '.'
    base = os.path.basename(db_path) + '.old_'
    try:
        names = sorted(n for n in os.listdir(db_dir) if n.startswith(base))
    except OSError:
        return 0, 0, ''
    if len(names) <= keep:
        return len(names), 0, ''
    old = names[:-keep]  # 时间戳命名，字典序即时间序；仅移动更早的
    archive_dir = os.path.join(db_dir, 'archive', 'backup-old')
    moved = 0
    try:
        os.makedirs(archive_dir, exist_ok=True)
        for n in old:
            dst = os.path.join(archive_dir, n)
            if os.path.exists(dst):
                dst = dst + '.' + datetime.now().strftime('%H%M%S')
            shutil.move(os.path.join(db_dir, n), dst)
            moved += 1
    except Exception:
        return len(names) - moved, moved, archive_dir
    return len(names) - moved, moved, archive_dir


@bp.route('/backup/import', methods=['POST'])
@login_required
@admin_required
def api_backup_import():
    """上传 .db 文件覆盖当前数据库（导入前严格校验，不合格一律拒绝且不动当前库）"""
    f = request.files.get('file')
    if not f:
        return fail('未上传文件')

    head = f.read(16)
    if not head.startswith(b'SQLite format 3'):
        return fail('文件不是有效的 SQLite 数据库')
    f.seek(0)

    db_path = current_app.config['DB_PATH']
    ts = datetime.now().strftime('%Y%m%d%H%M%S')
    tmp_upload = db_path + '.upload_' + ts
    try:
        f.save(tmp_upload)
    except Exception as e:
        return fail('上传文件保存失败：%s' % e)

    try:
        valid, msg = _validate_backup_file(tmp_upload)
        if not valid:
            return fail(msg)

        # 关闭当前连接（重要！）
        if 'db' in g:
            try:
                g.db.close()
            except Exception:
                pass
            g.pop('db', None)

        # 恢复前备份原库（保留，不自动删除）
        backup_path = db_path + '.old_' + ts
        try:
            if os.path.exists(db_path):
                shutil.copy2(db_path, backup_path)
            shutil.copy2(tmp_upload, db_path)
        except Exception as e:
            return fail('恢复失败：' + str(e))
    finally:
        try:
            if os.path.exists(tmp_upload):
                os.remove(tmp_upload)
        except Exception:
            pass

    # 旧库备份保留最近 5 个，更早的移入 archive/backup-old/（不自动删除）
    kept, moved, archive_dir = _prune_old_backups(db_path)

    log_op('恢复', '系统', '导入数据库备份，原库已保留旧备份')
    try:
        from .report import invalidate_dashboard_cache
        invalidate_dashboard_cache()
    except Exception:
        pass
    if moved:
        return ok({'backup': os.path.basename(backup_path), 'old_kept': kept, 'old_archived': moved,
                   'archive_dir': 'archive/backup-old'},
                  '恢复成功，请重启程序（较早的 %d 个旧备份已移入 archive/backup-old/）' % moved)
    return ok({'backup': os.path.basename(backup_path), 'old_kept': kept, 'old_archived': 0},
              '恢复成功，请重启程序')


# ==================== 客户对账单 ====================

@bp.route('/statement/customer/<int:cid>')
@login_required
def api_statement(cid):
    """客户对账单：期初 + 本期发生 + 期末"""
    db = get_db()
    cust = db.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
    if not cust:
        return fail('客户不存在')

    start = (request.args.get('start') or '').strip()
    end = (request.args.get('end') or '').strip()
    if not end:
        end = today_str()
    if not start:
        start = '2020-01-01'

    # 期初：截止 start 前一天的应收余额
    opening = db.execute(
        "SELECT IFNULL(SUM(amount) - SUM(received),0) AS b FROM receivables "
        "WHERE customer_id=? AND created_at < ?", (cid, start + ' 00:00:00')
    ).fetchone()['b'] or 0

    transactions = []

    # 本期销售订单（应收）
    orders = db.execute(
        "SELECT order_no, order_date, final_amount FROM sales_orders "
        "WHERE customer_id=? AND status='已出库' AND order_date >= ? AND order_date <= ? "
        "ORDER BY order_date", (cid, start, end)
    ).fetchall()
    for o in orders:
        transactions.append({
            'date': o['order_date'], 'type': '销售', 'no': o['order_no'],
            'debit': o['final_amount'], 'credit': 0, 'memo': '销售订单出库'
        })

    # 本期回款
    receipts = db.execute(
        "SELECT receipt_no, receipt_date, amount FROM receipts "
        "WHERE customer_id=? AND receipt_date >= ? AND receipt_date <= ? "
        "ORDER BY receipt_date", (cid, start, end)
    ).fetchall()
    for r in receipts:
        transactions.append({
            'date': r['receipt_date'], 'type': '回款', 'no': r['receipt_no'],
            'debit': 0, 'credit': r['amount'], 'memo': '客户回款'
        })

    # 计算余额
    transactions.sort(key=lambda x: x['date'])
    balance = opening
    total_debit = 0
    total_credit = 0
    for t in transactions:
        balance += t['debit'] - t['credit']
        t['balance'] = balance
        total_debit += t['debit']
        total_credit += t['credit']

    return ok({
        'customer': dict(cust),
        'period': {'start': start, 'end': end},
        'opening_balance': opening,
        'transactions': transactions,
        'total_debit': total_debit,
        'total_credit': total_credit,
        'closing_balance': balance
    })


# ==================== 打印模板 ====================

# P14-A：模板类型白名单（与 print_templates.ttype 取值一致）
TPL_TYPES = ('delivery', 'sales', 'purchase', 'statement')
TPL_TYPE_NAMES = {'delivery': '送货单', 'sales': '销售单',
                  'purchase': '采购入库单', 'statement': '对账单'}
# P14-A：可在页眉/页脚/公司抬头内插入的字段占位符（前后端同一套口径）
TPL_FIELDS = ('单号', '客户', '供应商', '往来单位', '日期', '合计', '数量', '公司', '单据类型')


def _tpl_field_values(tpl, order=None, party='', items=None, ttype=None):
    """构造模板字段映射（不含任何密码/Key）；order 为空时给示例值"""
    ttype = ttype or (tpl.get('ttype') if isinstance(tpl, dict) else None) or ''
    items = items or []
    qty_total = sum((it.get('qty') or 0) for it in items)
    amount = 0
    if order:
        amount = order.get('final_amount')
        if amount is None:
            amount = order.get('total_amount') or 0
    return {
        '公司': (tpl.get('company_name') or '') if isinstance(tpl, dict) else '',
        '单据类型': TPL_TYPE_NAMES.get(ttype, ttype or '单据'),
        '单号': (order or {}).get('order_no') or '示例单号',
        '客户': party or '示例客户',
        '供应商': party or '示例供应商',
        '往来单位': party or '示例往来单位',
        '日期': (order or {}).get('order_date') or today_str(),
        '合计': '¥%.2f' % ((amount or 0) / 100.0),
        '数量': str(qty_total if items else 6),
    }


def _tpl_fill(text, values):
    """把 {单号}/{客户}/{日期}/{合计}… 占位符替换为真实值（未知占位符原样保留）"""
    out = text or ''
    for k, v in (values or {}).items():
        out = out.replace('{' + k + '}', str(v))
    return out


def _tpl_preview_html(fields, items, ttype):
    """服务端渲染只读预览片段（纯 HTML + 内联样式，不带脚本/外链）"""
    from markupsafe import escape
    head = ('<div class="tpl-pv"><div class="tpl-pv-head">'
            '<div class="tpl-pv-company">%s</div><div class="tpl-pv-title">%s</div></div>'
            % (escape(fields.get('公司') or ''), escape(fields.get('单据类型') or '')))
    party_label = '供应商' if ttype == 'purchase' else '客户'
    info = ('<div class="tpl-pv-info"><span>单号：%s</span><span>%s：%s</span><span>日期：%s</span></div>'
            % (escape(fields.get('单号') or ''),
               party_label,
               escape(fields.get(party_label) or fields.get('往来单位') or ''),
               escape(fields.get('日期') or '')))
    rows = ''.join(
        '<tr><td style="text-align:center">%d</td><td>%s</td><td>%s</td>'
        '<td style="text-align:right">%s</td><td style="text-align:right">¥%.2f</td>'
        '<td style="text-align:right">¥%.2f</td></tr>'
        % (i + 1, escape(it.get('product_name') or ''), escape(it.get('spec') or '-'),
           escape(str(it.get('qty') or 0)),
           (it.get('price') or 0) / 100.0, (it.get('amount') or 0) / 100.0)
        for i, it in enumerate(items or []))
    table = ('<table class="tpl-pv-table"><thead><tr><th style="width:44px">序号</th><th>商品名称</th>'
             '<th>规格</th><th style="width:64px">数量</th><th style="width:88px">单价</th>'
             '<th style="width:96px">金额</th></tr></thead><tbody>%s</tbody>'
             '<tfoot><tr><td colspan="5" style="text-align:right">合计</td>'
             '<td style="text-align:right"><strong>%s</strong></td></tr></tfoot></table>')
    return head + info + (table % (rows or '<tr><td colspan="6" style="text-align:center">（无明细）</td></tr>',
                                  escape(fields.get('合计') or '¥0.00'))) + \
        ('<div class="tpl-pv-foot">%s</div>' % escape(fields.get('页脚') or ''))


def _tpl_order_context(db, ttype, order_id):
    """按模板类型取单据上下文（只读）；返回 (order, party, items)，找不到返回 (None,'',[])"""
    if not order_id:
        return None, '', []
    if ttype in ('delivery', 'sales'):
        o = db.execute(
            "SELECT o.id, o.order_no, o.order_date, o.total_amount, o.final_amount, o.status, "
            "c.name AS party FROM sales_orders o LEFT JOIN customers c ON c.id=o.customer_id "
            "WHERE o.id=?", (order_id,)).fetchone()
        if not o:
            return None, '', []
        items = [dict(r) for r in db.execute(
            "SELECT i.qty, i.price, i.amount, p.name AS product_name, p.spec "
            "FROM sales_order_items i LEFT JOIN products p ON p.id=i.product_id "
            "WHERE i.order_id=? ORDER BY i.id", (order_id,)).fetchall()]
        return dict(o), (o['party'] or ''), items
    if ttype == 'purchase':
        o = db.execute(
            "SELECT o.id, o.order_no, o.order_date, o.total_amount, o.final_amount, o.status, "
            "s.name AS party FROM purchase_orders o LEFT JOIN suppliers s ON s.id=o.supplier_id "
            "WHERE o.id=?", (order_id,)).fetchone()
        if not o:
            return None, '', []
        items = [dict(r) for r in db.execute(
            "SELECT i.qty, i.price, i.amount, p.name AS product_name, p.spec "
            "FROM purchase_order_items i LEFT JOIN products p ON p.id=i.product_id "
            "WHERE i.order_id=? ORDER BY i.id", (order_id,)).fetchall()]
        return dict(o), (o['party'] or ''), items
    return None, '', []


_TPL_SAMPLE_ITEMS = [
    {'product_name': 'A4 复印纸', 'spec': '70g/500张', 'qty': 20, 'price': 1850, 'amount': 37000},
    {'product_name': '中性笔', 'spec': '0.5mm 黑', 'qty': 100, 'price': 120, 'amount': 12000},
]


@bp.route('/print_templates')
@login_required
def api_template_list():
    db = get_db()
    rows = db.execute("SELECT * FROM print_templates ORDER BY id").fetchall()
    return ok([dict(r) for r in rows])


@bp.route('/print_templates/<int:tid>/preview')
@login_required
@admin_required
def api_template_preview(tid):
    """P14-A 模板预览（只读，不写库）：字段映射 + 渲染片段；可传 order_id 用真实单据"""
    db = get_db()
    tpl = db.execute("SELECT * FROM print_templates WHERE id=?", (tid,)).fetchone()
    if not tpl:
        return fail('模板不存在')
    tpl = dict(tpl)
    ttype = tpl.get('ttype') or ''
    if ttype not in TPL_TYPES:
        return fail('模板类型不合法（仅支持 delivery/sales/purchase/statement）')
    order_id = to_int(request.args.get('order_id'), 0)
    order, party, items = _tpl_order_context(db, ttype, order_id)
    if order_id and not order:
        return fail('单据不存在或与模板类型不匹配')
    if not items:
        items = list(_TPL_SAMPLE_ITEMS)
    fields = _tpl_field_values(tpl, order, party, items, ttype)
    fields['公司'] = _tpl_fill(tpl.get('company_name') or '', fields)
    fields['单据类型'] = _tpl_fill(tpl.get('header_text') or '', fields) or TPL_TYPE_NAMES.get(ttype, ttype)
    fields['页脚'] = _tpl_fill(tpl.get('footer_text') or '', fields)
    sample = not bool(order_id)
    return ok({
        'template': tpl,
        'ttype': ttype,
        'ttype_name': TPL_TYPE_NAMES.get(ttype, ttype),
        'fields': fields,
        'items': items,
        'sample': sample,
        'order': {'id': order.get('id'), 'order_no': order.get('order_no')} if order else None,
        'html': _tpl_preview_html(fields, items, ttype),
        'placeholders': list(TPL_FIELDS),
    })


@bp.route('/print_templates/<int:tid>', methods=['PUT'])
@login_required
@admin_required
def api_template_update(tid):
    data = request.get_json(silent=True) or {}
    db = get_db()
    row = db.execute("SELECT * FROM print_templates WHERE id=?", (tid,)).fetchone()
    if not row:
        return fail('模板不存在')
    name = (data.get('name') if data.get('name') is not None else row['name']) or ''
    name = str(name).strip()
    if not name:
        return fail('模板名称不能为空')
    ttype = (data.get('ttype') if data.get('ttype') is not None else row['ttype']) or ''
    ttype = str(ttype).strip()
    if ttype not in TPL_TYPES:
        return fail('模板类型不合法（仅支持 delivery/sales/purchase/statement）')
    company = data.get('company_name') if data.get('company_name') is not None else row['company_name']
    header = data.get('header_text') if data.get('header_text') is not None else row['header_text']
    footer = data.get('footer_text') if data.get('footer_text') is not None else row['footer_text']
    db.execute(
        "UPDATE print_templates SET name=?, ttype=?, company_name=?, header_text=?, footer_text=? WHERE id=?",
        (name, ttype, str(company or '').strip()[:200], str(header or '').strip()[:400],
         str(footer or '').strip()[:400], tid)
    )
    # 设为默认：同类型互斥（只保留一条 is_default=1）
    if data.get('is_default') is not None:
        want = 1 if to_int(data.get('is_default'), 0) == 1 else 0
        db.execute("UPDATE print_templates SET is_default=0 WHERE ttype=?", (ttype,))
        if want:
            db.execute("UPDATE print_templates SET is_default=1 WHERE id=?", (tid,))
    db.commit()
    log_op('修改', '打印模板', '模板 %s（ID %d，类型 %s）' % (name, tid, ttype))
    return ok(msg='模板已保存')


@bp.route('/print_templates/default/<string:ttype>')
@login_required
def api_template_default(ttype):
    db = get_db()
    row = db.execute(
        "SELECT * FROM print_templates WHERE ttype=? ORDER BY is_default DESC, id LIMIT 1",
        (ttype,)
    ).fetchone()
    if not row:
        return ok({'company_name': 'XX贸易有限公司', 'header_text': '', 'footer_text': ''})
    return ok(dict(row))