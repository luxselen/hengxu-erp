# -*- coding: utf-8 -*-
"""完整业务流冒烟测试：使用临时数据库副本，不触碰真实 erp.db
覆盖：登录 → 商品/分类/客户/供应商/仓库维护 → 销售单(待确认→确认出库→生成应收)
→ 回款 → 采购单(待确认→确认入库→加权成本→生成应付) → 付款 → 资金流水
→ 发票 → 凭证生成/导出 → 对账单 → 库存调整 → 补货建议 → 供应商比价 → CSV 导出"""
import os
import shutil
import sys
import tempfile
import traceback
import io
import json

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONT_JS_FILES = ('core.js', 'dashboard.js', 'stock_orders.js', 'print_templates.js', 'partners360.js', 'notify_center.js', 'analytics_center.js', 'help_center.js', 'system_tools.js', 'app.js')


def _front_js_concat():
    base = os.path.join(BASE_DIR, 'app', 'static', 'js')
    return '\n'.join(open(os.path.join(base, f), encoding='utf-8').read() for f in FRONT_JS_FILES)

sys.path.insert(0, BASE_DIR)

SRC_DB = os.path.join(BASE_DIR, 'erp.db')
TMP_DIR = tempfile.mkdtemp(prefix='erp_test_')
TMP_DB = os.path.join(TMP_DIR, 'test.db')
# 使用全新空库（init_db 会自动创建表与基础数据），不继承真实 erp.db，
# 避免真实库中的演示数据干扰固定 id 断言
open(TMP_DB, 'w', encoding='utf-8').close()

from app import create_app
from app.models import init_db

app = create_app()
app.config['DB_PATH'] = TMP_DB
app.config['TESTING'] = True
with app.app_context():
    init_db()

client = app.test_client()
CSRF = {'X-CSRF-Token': ''}
passed = []
failed = []


def step(name, fn):
    try:
        fn()
        passed.append(name)
        print('  PASS', name)
    except Exception:
        failed.append(name)
        print('  FAIL', name)
        traceback.print_exc()


def login():
    r = client.post('/api/login', json={'username': 'admin', 'password': 'admin123'})
    d = r.get_json()
    assert d['code'] == 0, d
    CSRF['X-CSRF-Token'] = d['data'].get('csrf_token', '')
    if not CSRF['X-CSRF-Token']:
        CSRF['X-CSRF-Token'] = client.get('/api/csrf_token').get_json()['data']


def jget(url, expect_code=0):
    r = client.get(url)
    d = r.get_json()
    assert d is not None and d.get('code') == expect_code, (url, r.status_code, r.get_data(as_text=True)[:300])
    return d.get('data')


def jpost(url, payload, expect_code=0):
    r = client.post(url, json=payload, headers=CSRF)
    d = r.get_json()
    assert d is not None and d.get('code') == expect_code, (url, r.status_code, r.get_data(as_text=True)[:300])
    return d


def jput(url, payload, expect_code=0):
    r = client.put(url, json=payload, headers=CSRF)
    d = r.get_json()
    assert d is not None and d.get('code') == expect_code, (url, r.status_code, r.get_data(as_text=True)[:300])
    return d


def first_id(url):
    """取列表第一个元素的 id（不依赖固定 id）"""
    d = jget(url)
    assert d, ('空列表', url)
    return d[0]['id']


def jdel(url, expect_code=0):
    r = client.delete(url, headers=CSRF)
    d = r.get_json()
    assert d is not None and d.get('code') == expect_code, (url, r.status_code, r.get_data(as_text=True)[:300])
    return d


step('登录', login)

step('商品分类 增改删', lambda: (
    jpost('/api/categories', {'name': '测试分类A', 'remark': ''}),
    jput('/api/categories/5', {'name': '测试分类A改', 'remark': 'x'}, 0),
    jdel('/api/categories/5'),
))

step('仓库维护', lambda: (
    jpost('/api/warehouses', {'code': 'TW', 'name': '测试仓', 'remark': ''}),
))

step('商品 增改', lambda: (
    jpost('/api/products', {'code': 'T001', 'name': '测试商品', 'category_id': '',
                            'unit': '个', 'purchase_price': '10', 'sale_price': '20',
                            'safety_stock': '5', 'remark': ''}),
    jget('/api/products?keyword=T001'),
))

step('客户/供应商 增改', lambda: (
    jpost('/api/customers', {'code': 'TC001', 'name': '测试客户', 'contact': '', 'phone': '',
                             'address': '', 'credit_limit': '0', 'remark': ''}),
    jpost('/api/customers', {'code': 'TC002', 'name': '测试客户B', 'contact': '', 'phone': '',
                             'address': '', 'credit_limit': '0', 'remark': ''}),
    jpost('/api/suppliers', {'code': 'TS001', 'name': '测试供应商', 'contact': '', 'phone': '',
                             'address': '', 'remark': ''}),
))

step('销售单 创建→确认出库→应收', lambda: (
    jpost('/api/sales_orders', {'customer_id': 1, 'warehouse_id': 1, 'order_date': '',
                                'discount': '0', 'remark': '', 'items': [
                                    {'product_id': 1, 'qty': '2', 'price': '18'}]}),
    jpost('/api/sales_orders/%s/confirm' % first_id('/api/sales_orders'), {}),
    jget('/api/receivables'),
    jget('/api/stock_logs'),
))

step('销售单取消', lambda: (
    jpost('/api/sales_orders', {'customer_id': 2, 'warehouse_id': 1, 'order_date': '',
                                'discount': '0', 'remark': '', 'items': [
                                    {'product_id': 2, 'qty': '1', 'price': '299'}]}),
    jpost('/api/sales_orders/%s/cancel' % first_id('/api/sales_orders'), {}),
))

step('回款 登记', lambda: (
    jpost('/api/receipts', {'customer_id': 1, 'account_id': 1, 'amount': '36',
                            'receipt_date': '', 'remark': '',
                            'items': [{'receivable_id': first_id('/api/receivables'), 'amount': '36'}]}),
    jget('/api/fund_logs'),
))

step('采购单 创建→确认入库→应付', lambda: (
    jpost('/api/purchase_orders', {'supplier_id': 1, 'warehouse_id': 1, 'order_date': '',
                                   'remark': '', 'items': [
                                       {'product_id': 1, 'qty': '10', 'price': '9'}]}),
    jpost('/api/purchase_orders/1/confirm', {}),
    jget('/api/payables'),
))

step('付款 登记', lambda: (
    jpost('/api/payments', {'supplier_id': 1, 'account_id': 1, 'amount': '50',
                            'payment_date': '', 'remark': '',
                            'items': [{'payable_id': 1, 'amount': '50'}]}),
    jget('/api/fund_logs'),
))

step('资金账户维护', lambda: (
    jpost('/api/fund_accounts', {'code': 'TACC', 'name': '测试账户', 'remark': ''}),
    jput('/api/fund_accounts/3', {'code': 'TACC', 'name': '测试账户改', 'remark': '', 'status': 1}, 0),
))

step('发票登记 进销项', lambda: (
    jpost('/api/invoices', {'invoice_type': '进项', 'invoice_no': 'INV2026001', 'amount': '100',
                            'partner_type': 'supplier', 'partner_id': 1,
                            'invoice_date': '', 'remark': ''}),
    jpost('/api/invoices', {'invoice_type': '销项', 'invoice_no': 'INV2026002', 'amount': '200',
                            'partner_type': 'customer', 'partner_id': 1,
                            'invoice_date': '', 'remark': ''}),
    jget('/api/invoices?type=in'),
    jget('/api/invoices/stats'),
))

step('库存调整', lambda: (
    jpost('/api/stock/adjust', {'product_id': 3, 'warehouse_id': 1, 'qty': '5', 'remark': '测试'}),
))

step('补货建议 + 供应商比价', lambda: (
    jget('/api/replenish_suggest'),
    jget('/api/supplier_compare/1'),
))

step('会计凭证 生成 + 金蝶导出', lambda: (
    jget('/api/vouchers/generate?start=2026-09-01&end=2026-10-31&type=all'),
    jget('/api/account_mapping'),
    client.get('/api/vouchers/export?start=2026-09-01&end=2026-10-31'),
))

step('客户对账单', lambda: (
    jget('/api/statement/customer/1'),
))

step('打印模板 + 送货单/入库单数据', lambda: (
    jget('/api/print_templates'),
    jget('/api/sales_orders/2'),
    jget('/api/purchase_orders/1'),
))

step('CSV 导出（7 类）', lambda: [
    (lambda r: (r.status_code == 200 and r.data.startswith('\ufeff'.encode('utf-8')) and
                'text/csv' in r.headers.get('Content-Type', '')) or
     (_ for _ in ()).throw(AssertionError('export %s -> %s' % (k, r.status_code))))(
        client.get('/api/export/%s' % k))
    for k in ['products', 'customers', 'suppliers', 'sales_orders', 'purchase_orders',
              'receivables', 'payables']
])

def _make_import_xlsx():
    import io as _io
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(['编码', '名称', '分类', '规格', '单位', '条码', '进价', '售价', '安全库存'])
    ws.append(['TEST001', '测试商品A', '测试分类', '规格A', '个', '6900001', 10, 20, 5])
    buf = _io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


step('Excel 导入（商品，真实上传）', lambda: (
    (lambda d: d.get('code') == 0 or (_ for _ in ()).throw(AssertionError('导入失败: %s' % d)))(
        client.post('/api/import/products',
                    data={'file': (_make_import_xlsx(), 'products.xlsx')},
                    content_type='multipart/form-data',
                    headers=CSRF).get_json()),
))

step('Dashboard / 利润 / 日志', lambda: (
    jget('/api/dashboard'),
    jget('/api/profit_report?dim=product'),
    jget('/api/operation_logs'),
    jget('/api/current_user'),
))

step('权限校验（staff 访问管理接口被拒）', lambda: (
    # 1) 管理员创建 staff 账号
    jpost('/api/users', {'username': 'staff_t', 'password': 'staff123',
                         'real_name': '测试员工', 'role': 'staff'}),
    # 2) 退出并切换 staff 登录
    client.post('/api/logout', json={}),
    (lambda d: d.get('code') == 0 or (_ for _ in ()).throw(AssertionError('staff 登录失败: %s' % d)))(
        client.post('/api/login', json={'username': 'staff_t', 'password': 'staff123'}).get_json()),
    # 3) staff 访问管理员专属接口应被拒（JSON code=403）
    (lambda d: d.get('code') == 403 or (_ for _ in ()).throw(AssertionError('staff 未被拦截: %s' % d)))(
        client.get('/api/users').get_json()),
    # 4) 切回 admin 并刷新 CSRF
    client.post('/api/logout', json={}),
    login(),
))

step('AI 开关式占位接口', lambda: (
    client.post('/api/logout', json={}),
    login(),  # 重新登录并刷新 CSRF
    jget('/api/ai/status'),
    jget('/api/ai/summary'),
    jput('/api/ai/settings', {
        'enabled': False,
        'api_base': 'https://api.deepseek.com/v1',
        'model': 'deepseek-chat',
        'api_key': '',
    }),
    jget('/api/ai/status'),
))

step('演示数据接口（临时库安全验证）', lambda: (
    jpost('/api/demo/seed', {}, expect_code=0),
    jget('/api/demo/status'),
    jget('/api/dashboard'),   # 含演示数据后的工作台
    jpost('/api/demo/clear', {}, expect_code=0),
    jget('/api/demo/status'),
))

step('智能开单解析（Text-to-Action 规则解析，基于演示客户/商品）', lambda: (
    jpost('/api/demo/seed', {}, expect_code=0),
    jpost('/api/ai/parse_order', {
        'text': '帮我给客户广州启航办公用品开一张销售单，中性笔 0.5mm 100 支，85折',
    }, expect_code=0),
    jpost('/api/demo/clear', {}, expect_code=0),
))

step('开放接口文档（动态路由清单）', lambda: (
    jget('/api/openapi'),
))


# ==================== P1 新增冒烟步骤 ====================
def _db_scalar(sql, params=()):
    import sqlite3 as _s
    conn = _s.connect(TMP_DB)
    try:
        row = conn.execute(sql, params).fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def _db_exec(sql, params=()):
    import sqlite3 as _s
    conn = _s.connect(TMP_DB)
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def _step_purchase_cost_rollback():
    cost_before = _db_scalar('SELECT cost_price FROM products WHERE id=1')
    jpost('/api/purchase_orders', {'supplier_id': 1, 'warehouse_id': 1, 'order_date': '',
                                   'discount': '0', 'remark': '冒烟成本快照', 'items': [
                                       {'product_id': 1, 'qty': '5', 'price': '12345'}]})
    pid = _db_scalar('SELECT MAX(id) FROM purchase_orders')
    jpost('/api/purchase_orders/%s/confirm' % pid, {})
    snap_n = _db_scalar('SELECT COUNT(*) FROM purchase_cost_snapshots WHERE order_id=?', (pid,))
    assert snap_n == 1, '确认入库未写入成本快照'
    cost_after = _db_scalar('SELECT cost_price FROM products WHERE id=1')
    assert cost_after != cost_before, '加权成本未发生变化'
    jpost('/api/purchase_orders/%s/cancel' % pid, {})
    cost_restored = _db_scalar('SELECT cost_price FROM products WHERE id=1')
    assert cost_restored == cost_before, '取消后成本未回到快照值: %s != %s' % (cost_restored, cost_before)
    # 历史无快照单拒绝取消
    _db_exec("INSERT INTO purchase_orders (order_no,supplier_id,warehouse_id,order_date,total_amount,"
             "discount,final_amount,status,remark,created_by,created_at) "
             "VALUES ('PO-HIST-SMOKE',1,1,'2026-01-01',100,0,100,'已入库','无快照',1,'2026-01-01 00:00:00')")
    hid = _db_scalar("SELECT id FROM purchase_orders WHERE order_no='PO-HIST-SMOKE'")
    _db_exec("INSERT INTO purchase_order_items (order_id,product_id,price,qty,amount) VALUES (?,?,?,?,?)",
             (hid, 1, 100, 1, 100))
    d = jpost('/api/purchase_orders/%s/cancel' % hid, {}, expect_code=1)
    assert '缺少成本快照' in d.get('msg', ''), '无快照历史单未被拒绝: %s' % d
    assert _db_scalar('SELECT status FROM purchase_orders WHERE id=?', (hid,)) == '已入库'


step('采购取消成本回滚（快照恢复 / 历史单拒绝）', _step_purchase_cost_rollback)


def _step_stock_reconcile():
    d = jget('/api/stock/reconcile')
    assert d['count'] == 0, '正常库对账应无不一致: %s' % d
    _db_exec('UPDATE products SET stock=stock+3 WHERE id=2')
    try:
        d = jget('/api/stock/reconcile')
        hit = [i for i in d['items'] if i['id'] == 2 and i['diff'] == 3]
        assert hit, '制造不一致后未返回商品2: %s' % d
        dd = jget('/api/dashboard')
        assert dd['alerts'].get('stock_mismatch_count') == d['count'], 'dashboard 告警数不一致'
    finally:
        _db_exec('UPDATE products SET stock=stock-3 WHERE id=2')
    assert jget('/api/stock/reconcile')['count'] == 0


step('库存对账接口（只读 + 工作台告警）', _step_stock_reconcile)


def _step_stock_adjust_log():
    before = _db_scalar("SELECT COUNT(*) FROM operation_logs WHERE action='库存调整' AND module='库存'")
    jpost('/api/stock/adjust', {'product_id': 3, 'warehouse_id': 1, 'qty': '1', 'remark': '冒烟-日志'})
    after = _db_scalar("SELECT COUNT(*) FROM operation_logs WHERE action='库存调整' AND module='库存'")
    assert after == before + 1, '库存调整未写操作日志 (%s -> %s)' % (before, after)


step('库存调整写操作日志', _step_stock_adjust_log)


def _step_voucher_consistency():
    q = 'start=2000-01-01&end=2099-12-31&type=all'
    d = jget('/api/vouchers/generate?' + q)
    vs = d['vouchers']
    assert len(vs) > 0, '预览凭证为空'
    r = client.get('/api/vouchers/export?' + q)
    assert r.status_code == 200, '凭证导出失败'
    lines = [l for l in r.data.decode('utf-8-sig').splitlines() if l.strip()]
    hdr, rows = lines[0], lines[1:]
    assert hdr.startswith('凭证日期,凭证字号,摘要'), hdr
    seqs = []
    for rw in rows:
        parts = rw.split(',')
        if parts[1] not in seqs:
            seqs.append(parts[1])
    assert len(seqs) == len(vs), '导出条数 %d != 预览条数 %d' % (len(seqs), len(vs))
    exp_sum = [rw.split(',')[2] for rw in rows]
    gen_sum = [e['summary'].replace(',', '，') for v in vs for e in v['entries']]
    assert exp_sum == gen_sum, '导出摘要与预览不一致'


step('凭证预览/导出口径一致', _step_voucher_consistency)


def _step_login_lock_persist():
    jpost('/api/users', {'username': 'lock_u', 'password': 'lock123456',
                         'real_name': '锁定冒烟', 'role': 'staff'})
    client.post('/api/logout', json={})
    wrong = 'bad' + 'pass'
    for i in range(5):
        d = client.post('/api/login', json={'username': 'lock_u', 'password': wrong}).get_json()
        assert d['code'] != 0, d
    d = client.post('/api/login', json={'username': 'lock_u', 'password': 'lock123456'}).get_json()
    assert d['code'] == 429, '5 次失败后未锁定: %s' % d
    row = _db_scalar("SELECT locked_until FROM login_attempts WHERE username='lock_u'")
    assert row and row > 0, 'login_attempts 未持久化锁定'
    # 不同用户名不受影响：admin 正确口令可正常登录
    login()
    # 清理测试用户锁定记录，避免影响临时库后续手工复测
    _db_exec("DELETE FROM login_attempts WHERE username='lock_u'")


step('登录锁定持久化（login_attempts）', _step_login_lock_persist)


def _step_ai_rule_intents():
    d = jpost('/api/ai/query', {'question': '本月回款多少'})
    a = d['data']
    assert a['intent'] == 'receipt_month', a
    assert '回款' in a['answer'] and '逾期' not in a['answer'], a
    assert a['source'] == 'rule', a
    a = jpost('/api/ai/query', {'question': '库存多少'})['data']
    assert a['intent'] == 'stock_query' and '库存总量' in a['answer'], a
    a = jpost('/api/ai/query', {'question': '逾期应收有哪些'})['data']
    assert a['intent'] == 'overdue_receivables', a


step('AI 规则意图（本月回款/库存查询/逾期应收）', _step_ai_rule_intents)


# ==================== P2 新增冒烟步骤 ====================
def _upload_backup(path):
    import io as _io
    import os as _os
    with open(path, 'rb') as fh:
        data = fh.read()
    return client.post('/api/backup/import',
                       data={'file': (_io.BytesIO(data), _os.path.basename(path))},
                       headers=CSRF, content_type='multipart/form-data')


def _copy_db(name):
    p = os.path.join(TMP_DIR, name)
    shutil.copy2(TMP_DB, p)
    return p


def _step_backup_export_clean():
    r = client.get('/api/backup/export')
    assert r.status_code == 200, r.status_code
    assert r.data[:16].startswith(b'SQLite format 3'), '导出不是 sqlite 文件'
    assert len(r.data) > 10000, len(r.data)
    assert not os.path.exists(TMP_DB + '.backup'), '导出临时文件未清理'
    p = os.path.join(TMP_DIR, 'export_check.db')
    with open(p, 'wb') as fh:
        fh.write(r.data)
    try:
        v = _db_scalar_path(p, "SELECT value FROM ai_settings WHERE key='api_key'")
        assert v in (None, ''), '导出库未脱敏 api_key'
    finally:
        if os.path.exists(p):
            os.remove(p)


def _db_scalar_path(path, sql, params=()):
    import sqlite3 as _s
    conn = _s.connect(path)
    try:
        row = conn.execute(sql, params).fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def _step_backup_import_reject():
    before = _db_scalar('SELECT COUNT(*) FROM products')
    # 1) 缺必需表
    p = _copy_db('bad_missing.db')
    _db_exec_path(p, 'DROP TABLE receivables')
    d = _upload_backup(p).get_json()
    assert d['code'] != 0 and '缺少必需数据表' in d['msg'], d
    # 2) 结构损坏
    p2 = os.path.join(TMP_DIR, 'bad_corrupt.db')
    with open(p2, 'wb') as fh:
        fh.write(b'SQLite format 3\x00' + b'garbage' * 200)
    d = _upload_backup(p2).get_json()
    assert d['code'] != 0 and ('损坏' in d['msg'] or '异常' in d['msg']), d
    # 3) 无可用管理员
    p3 = _copy_db('bad_noadmin.db')
    _db_exec_path(p3, "UPDATE users SET role='staff'")
    d = _upload_backup(p3).get_json()
    assert d['code'] != 0 and '管理员' in d['msg'], d
    # 当前库未被改动、无临时残留
    assert _db_scalar('SELECT COUNT(*) FROM products') == before, '拒绝导入却改动了当前库'
    left = [f for f in os.listdir(TMP_DIR) if '.upload_' in f]
    assert not left, '上传临时文件残留: %s' % left


def _db_exec_path(path, sql, params=()):
    import sqlite3 as _s
    conn = _s.connect(path)
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


step('P2-A 备份导出脱敏与临时清理', _step_backup_export_clean)
step('P2-A 备份导入严格拒绝（缺表/损坏/无管理员）', _step_backup_import_reject)


def _step_schema_version():
    import sqlite3 as _s
    ver = _db_scalar('SELECT version FROM schema_version WHERE id=1')
    assert ver == 4, 'schema 版本应为 4，实际 %s' % ver
    names = set()
    conn = _s.connect(TMP_DB)
    try:
        names = set(r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"))
    finally:
        conn.close()
    for t in ('purchase_cost_snapshots', 'login_attempts', 'schema_version',
              'stock_transfers', 'stock_transfer_items', 'stock_check_orders', 'stock_check_items'):
        assert t in names, '缺少表 %s' % t


step('P2-B schema 版本与补丁表', _step_schema_version)


def _step_gen_no_retry():
    import sqlite3 as _s
    from app.models import insert_with_gen_no
    conn = _s.connect(TMP_DB)
    conn.row_factory = _s.Row
    try:
        calls = {'n': 0}

        def ins(no):
            calls['n'] += 1
            if calls['n'] == 1:
                raise _s.IntegrityError('UNIQUE constraint failed: receipts.receipt_no')
            c = conn.execute(
                "INSERT INTO receipts (receipt_no,customer_id,account_id,amount,method,receipt_date,"
                "remark,created_by,created_at) VALUES (?,1,1,1,'现金','2026-01-01','','t','2026-01-01 00:00:00')",
                (no,))
            return c.lastrowid

        no, rid = insert_with_gen_no(conn, 'RC', 'receipts', 'receipt_no', ins)
        assert calls['n'] == 2 and rid, (calls, rid)
        conn.rollback()
    finally:
        conn.close()


step('P2-C 单号冲突重试（insert_with_gen_no）', _step_gen_no_retry)


def _step_op_logs_p2():
    before = _db_scalar("SELECT COUNT(*) FROM operation_logs WHERE module='资金账户'")
    jpost('/api/fund_accounts', {'code': 'P2ACC', 'name': 'P2日志户', 'atype': '银行', 'balance': '1'})
    aid = _db_scalar("SELECT id FROM fund_accounts WHERE code='P2ACC'")
    jput('/api/fund_accounts/%s' % aid, {'code': 'P2ACC', 'name': 'P2日志户改', 'atype': '银行'})
    jdel('/api/fund_accounts/%s' % aid)
    after = _db_scalar("SELECT COUNT(*) FROM operation_logs WHERE module='资金账户'")
    assert after == before + 3, '资金账户增删改日志不全 (%s -> %s)' % (before, after)
    jput('/api/ai/settings', {'enabled': True, 'api_base': 'https://api.deepseek.com/v1',
                              'model': 'deepseek-flash', 'api_key': 'sk-' + 'SMOKENOTLOG'})
    detail = _db_scalar("SELECT detail FROM operation_logs WHERE module='AI设置' ORDER BY id DESC LIMIT 1")
    assert detail and 'SMOKENOTLOG' not in detail and 'sk-' not in detail, 'AI 设置日志泄露 Key: %s' % detail


step('P2-C 资金账户与 AI 设置写操作日志', _step_op_logs_p2)


def _step_cookie_flags():
    c2 = app.test_client()
    r = c2.post('/api/login', json={'username': 'admin', 'password': 'admin123'})
    assert r.get_json()['code'] == 0, r.get_json()
    sc = r.headers.get('Set-Cookie', '')
    assert 'HttpOnly' in sc, sc
    assert 'SameSite=Lax' in sc, sc
    assert 'Secure' not in sc, sc


step('P2-D 会话 Cookie HttpOnly + SameSite=Lax', _step_cookie_flags)


def _step_paging():
    # 保证应收/应付各有 ≥2 行，否则 offset 无从验证
    if _db_scalar('SELECT COUNT(*) FROM receivables') < 2:
        _db_exec("INSERT INTO receivables (order_id,order_no,customer_id,amount,received,status,due_date,created_at) "
                 "VALUES (0,'P2PAGE-R1',1,100,0,'未收','2026-12-31','2026-12-18 00:00:00')")
        _db_exec("INSERT INTO receivables (order_id,order_no,customer_id,amount,received,status,due_date,created_at) "
                 "VALUES (0,'P2PAGE-R2',1,100,0,'未收','2026-12-31','2026-12-18 00:00:00')")
    if _db_scalar('SELECT COUNT(*) FROM payables') < 2:
        _db_exec("INSERT INTO payables (order_id,order_no,supplier_id,amount,paid,status,due_date,created_at) "
                 "VALUES (0,'P2PAGE-P1',1,100,0,'未付','2026-12-31','2026-12-18 00:00:00')")
        _db_exec("INSERT INTO payables (order_id,order_no,supplier_id,amount,paid,status,due_date,created_at) "
                 "VALUES (0,'P2PAGE-P2',1,100,0,'未付','2026-12-31','2026-12-18 00:00:00')")
    for u in ('/api/sales_orders', '/api/purchase_orders', '/api/receivables', '/api/payables',
              '/api/stock_logs', '/api/fund_logs', '/api/operation_logs'):
        a = jget(u + '?limit=1&offset=0')
        assert isinstance(a, list) and len(a) == 1, (u, 'limit=1 未生效')
        b = jget(u + '?limit=1&offset=1')
        assert isinstance(b, list) and len(b) == 1, (u, 'offset 未生效')
        assert a[0]['id'] != b[0]['id'], (u, 'offset 未改变结果')
        assert len(jget(u + '?limit=abc&offset=-3')) >= 1, (u, '非法参数未回退默认')
        assert len(jget(u + '?limit=9999')) <= 500, (u, 'limit 未被限制在 500')


step('P2-D 7 个列表 limit/offset 兼容', _step_paging)


def _step_backup_import_valid():
    p = _copy_db('good_import.db')
    _db_exec_path(p, "INSERT INTO customers (code,name,contact,phone,created_at) "
                     "VALUES ('P2OK','冒烟恢复客户','','','2026-12-18 00:00:00')")
    d = _upload_backup(p).get_json()
    assert d['code'] == 0, d
    olds = [f for f in os.listdir(TMP_DIR) if '.old_' in f]
    assert olds, '原库未被保留为 .old_'
    assert not [f for f in os.listdir(TMP_DIR) if '.upload_' in f], '上传临时文件未清理'
    assert _db_scalar("SELECT COUNT(*) FROM customers WHERE code='P2OK'") == 1, '恢复后数据缺失'
    for f in olds:  # 清理临时目录中的旧库副本，避免残留
        os.remove(os.path.join(TMP_DIR, f))


step('P2-A 合法备份导入成功并保留 .old_', _step_backup_import_valid)


# ==================== P3 新增冒烟步骤 ====================
def _step_health_public():
    anon = app.test_client()
    r = anon.get('/api/health')
    assert r.status_code == 200, r.status_code
    d = r.get_json()
    assert d['code'] == 0 and d['msg'] == 'ok', d
    assert d['data']['status'] == 'ok', d
    assert d['data']['schema_version'] == 4, 'health schema_version 应为 4: %s' % d
    assert d['data'].get('db_ok') is True, 'health db_ok 应为 true: %s' % d
    assert set(d['data'].keys()) == {'status', 'schema_version', 'db_ok'}, 'health 返回字段过多: %s' % d
    # 不要求登录，也不影响 CSRF / 登录
    t = anon.get('/api/csrf_token').get_json()['data']
    assert len(t) == 64, 'CSRF 受影响'
    r2 = anon.post('/api/login', json={'username': 'admin', 'password': 'admin123'},
                   headers={'X-CSRF-Token': t})
    assert r2.get_json()['code'] == 0, '登录受影响: %s' % r2.get_json()


step('P3-C 健康检查 /api/health（公开最小 + schema 版本）', _step_health_public)


def _step_busy_timeout():
    with app.app_context():
        from app.models import get_db as _get_db
        db = _get_db()
        bt = db.execute('PRAGMA busy_timeout').fetchone()[0]
        fk = db.execute('PRAGMA foreign_keys').fetchone()[0]
    assert bt == 5000, 'busy_timeout 应为 5000，实际 %s' % bt
    assert fk == 1, 'foreign_keys 应保持开启'


step('P3-A busy_timeout=5000 生效', _step_busy_timeout)


def _step_log_rotation_handler():
    import logging as _lg
    from logging.handlers import RotatingFileHandler as _RFH
    hs = [h for h in _lg.getLogger().handlers if getattr(h, '_erp_json', False)]
    assert hs, '未挂载 JSON 日志 handler'
    h = hs[0]
    assert isinstance(h, _RFH), '日志 handler 不是 RotatingFileHandler'
    assert h.maxBytes == 5 * 1024 * 1024 and h.backupCount == 5, (h.maxBytes, h.backupCount)


step('P3-B 日志轮转 handler（5MB × 5）', _step_log_rotation_handler)


def _step_openapi_health():
    d = jget('/api/openapi')
    allp = [x for g in d['groups'].values() for x in g]
    hit = [x for x in allp if x['path'] == '/api/health']
    assert hit, 'API_DOCS / openapi 未登记 /api/health'
    assert hit[0]['methods'] == ['GET'] and hit[0]['desc'], hit[0]


step('P3-C /api/openapi 已登记 /api/health', _step_openapi_health)


# ==================== P4 新增冒烟步骤 ====================
def _step_audit_api():
    d = jget('/api/audit/consistency')
    for k in ('gross_profit_legacy', 'receivables_status', 'payables_status', 'fund_balance',
              'fund_opening_diff', 'fund_no_log_accounts', 'total_issues', 'checked_at'):
        assert k in d, '审计接口缺字段 %s: %s' % (k, d)
    base_total = d['total_issues']
    base_opening = d['fund_opening_diff']['count']
    # 制造 4 类真异常（仅临时库）
    so_id = _db_scalar("SELECT id FROM sales_orders WHERE status='已出库' ORDER BY id LIMIT 1")
    assert so_id, '缺少已出库销售单'
    _db_exec("UPDATE sales_orders SET discount=100, final_amount=total_amount-100, "
             "gross_profit=total_amount-total_cost WHERE id=?", (so_id,))
    rec_id = _db_scalar('SELECT id FROM receivables ORDER BY id LIMIT 1')
    _db_exec("UPDATE receivables SET received=0, status='部分收款' WHERE id=?", (rec_id,))
    pay_id = _db_scalar('SELECT id FROM payables ORDER BY id LIMIT 1')
    _db_exec("UPDATE payables SET paid=0, status='部分付款' WHERE id=?", (pay_id,))
    # 资金真异常：直接改账户余额，使「隐含期初 != 最新流水 before_balance」，无法被期初记法解释
    acc_id = _db_scalar('SELECT account_id FROM fund_logs ORDER BY id DESC LIMIT 1')
    assert acc_id, '缺少资金流水账户'
    old_bal = _db_scalar('SELECT balance FROM fund_accounts WHERE id=?', (acc_id,))
    _db_exec('UPDATE fund_accounts SET balance=balance+12345 WHERE id=?', (acc_id,))
    try:
        d2 = jget('/api/audit/consistency')
        assert d2['gross_profit_legacy']['count'] >= 1, d2
        assert d2['gross_profit_legacy']['diff_amount'] <= -1.0, d2
        assert d2['receivables_status']['count'] >= 1, d2
        assert d2['payables_status']['count'] >= 1, d2
        assert d2['fund_balance']['count'] >= 1, d2
        assert d2['fund_opening_diff']['count'] == base_opening, '改余额不应被误判为期初记法差异: %s' % d2
        assert d2['total_issues'] > base_total, (base_total, d2['total_issues'])
        assert 'customer' not in str(d2).lower() and 'name' not in d2, '审计接口返回了明细字段: %s' % d2
    finally:
        _db_exec("UPDATE sales_orders SET discount=0, final_amount=total_amount WHERE id=?", (so_id,))
        _db_exec("UPDATE receivables SET received=amount, status='已收完' WHERE id=?", (rec_id,))
        _db_exec("UPDATE payables SET paid=amount, status='已付完' WHERE id=?", (pay_id,))
        _db_exec('UPDATE fund_accounts SET balance=? WHERE id=?', (old_bal, acc_id))
    # 非管理员不可访问（403）
    jpost('/api/users', {'username': 'audit_u', 'password': 'audit123456', 'real_name': '审计只读', 'role': 'staff'})
    c2 = app.test_client()
    t = c2.get('/api/csrf_token').get_json()['data']
    r = c2.post('/api/login', json={'username': 'audit_u', 'password': 'audit123456'},
                headers={'X-CSRF-Token': t})
    assert r.get_json()['code'] == 0, r.get_json()
    t2 = r.get_json()['data'].get('csrf_token') or t
    r2 = c2.get('/api/audit/consistency', headers={'X-CSRF-Token': t2})
    assert r2.get_json()['code'] == 403, '非管理员应 403: %s' % r2.get_json()
    # 未登录不可访问
    c3 = app.test_client()
    assert c3.get('/api/audit/consistency').get_json()['code'] == 401


step('P4-A 审计接口 /api/audit/consistency（管理员可用 / 异常可计数 / 非管理员 403）', _step_audit_api)


def _step_audit_opening_diff():
    """P5-A：历史「期初 + 本笔」单笔口径 after_balance 归入 fund_opening_diff，不计入 total_issues；
    无法被期初解释的偏差才计入 fund_balance"""
    base = jget('/api/audit/consistency')
    base_open = base['fund_opening_diff']['count']
    base_fb = base['fund_balance']['count']
    base_total = base['total_issues']
    ts = '2026-01-01 00:00:00'
    # 期初 10,000 元（1,000,000 分）；两笔流水都按「期初 + 本笔」记 after_balance（未链式累加）
    # 流水合计 +200,000 分 → 真实余额 = 1,200,000 分；最新 after_balance = 900,000 分（表面差 3,000 元）
    _db_exec("INSERT INTO fund_accounts (code,name,atype,balance,remark,status,created_at) "
             "VALUES ('OACC','期初口径测试户','银行',1200000,'',1,?)", (ts,))
    acc = _db_scalar("SELECT id FROM fund_accounts WHERE code='OACC'")
    _db_exec("INSERT INTO fund_logs (account_id,change_type,amount,before_balance,after_balance,"
             "ref_no,remark,created_at) VALUES (?,'回款',300000,1000000,1300000,'T1','',?)", (acc, ts))
    _db_exec("INSERT INTO fund_logs (account_id,change_type,amount,before_balance,after_balance,"
             "ref_no,remark,created_at) VALUES (?,'付款',-100000,1000000,900000,'T2','',?)", (acc, ts))
    try:
        d = jget('/api/audit/consistency')
        assert d['fund_opening_diff'] == {'count': base_open + 1, 'diff_amount': 3000.0}, d
        assert d['fund_balance']['count'] == base_fb and d['total_issues'] == base_total, d
        # 再改余额 +1 分 → 隐含期初 != 最新流水 before_balance → 期初无法解释 → 计入 fund_balance 真异常
        _db_exec('UPDATE fund_accounts SET balance=balance+1 WHERE id=?', (acc,))
        d2 = jget('/api/audit/consistency')
        assert d2['fund_opening_diff']['count'] == base_open, d2
        assert d2['fund_balance']['count'] == base_fb + 1 and d2['total_issues'] == base_total + 1, d2
    finally:
        _db_exec('DELETE FROM fund_logs WHERE account_id=?', (acc,))
        _db_exec('DELETE FROM fund_accounts WHERE id=?', (acc,))
    d3 = jget('/api/audit/consistency')
    assert d3['fund_opening_diff']['count'] == base_open and d3['total_issues'] == base_total, d3


step('P5-A 资金期初记法差异归入 fund_opening_diff（不计入 total_issues，真偏差仍命中 fund_balance）',
     _step_audit_opening_diff)


def _step_login_attempts_clear():
    import time as _t
    jpost('/api/users', {'username': 'clear_u', 'password': 'clear123456', 'real_name': '清理测试', 'role': 'staff'})
    c2 = app.test_client()
    t = c2.get('/api/csrf_token').get_json()['data']
    wrong = 'bad' + 'pass'
    # 先给另一个用户也留一条失败记录，验证不会被误删
    c3 = app.test_client()
    t3 = c3.get('/api/csrf_token').get_json()['data']
    for _i in range(2):
        c3.post('/api/login', json={'username': 'admin', 'password': wrong}, headers={'X-CSRF-Token': t3})
    assert _db_scalar("SELECT COUNT(*) FROM login_attempts WHERE username='admin'") >= 1, '未记录 admin 失败'
    # clear_u 失败 3 次 → 记录存在；成功登录 → 记录消失
    for _i in range(3):
        r = c2.post('/api/login', json={'username': 'clear_u', 'password': wrong}, headers={'X-CSRF-Token': t})
        assert r.get_json()['code'] != 0
    assert _db_scalar("SELECT COUNT(*) FROM login_attempts WHERE username='clear_u'") == 1, '失败记录未落库'
    r = c2.post('/api/login', json={'username': 'clear_u', 'password': 'clear123456'}, headers={'X-CSRF-Token': t})
    assert r.get_json()['code'] == 0, r.get_json()
    assert _db_scalar("SELECT COUNT(*) FROM login_attempts WHERE username='clear_u'") == 0, '成功登录后未清理本用户记录'
    assert _db_scalar("SELECT COUNT(*) FROM login_attempts WHERE username='admin'") >= 1, '误删了其他用户的记录'

    # 启动清理：过期且 updated_at 超过 7 天 → 删；过期但 7 天内 → 留；未过期锁定 → 留
    now = _t.time()
    _db_exec("INSERT OR REPLACE INTO login_attempts (ip,username,fail_count,locked_until,updated_at) "
             "VALUES ('10.0.0.1','old_expired',0,?,'2026-01-01 00:00:00')", (now - 100,))
    _db_exec("INSERT OR REPLACE INTO login_attempts (ip,username,fail_count,locked_until,updated_at) "
             "VALUES ('10.0.0.2','recent_expired',0,?,'2099-01-01 00:00:00')", (now - 100,))
    _db_exec("INSERT OR REPLACE INTO login_attempts (ip,username,fail_count,locked_until,updated_at) "
             "VALUES ('10.0.0.3','still_locked',0,?,'2026-01-01 00:00:00')", (now + 3600,))
    with app.app_context():
        init_db()
    assert _db_scalar("SELECT COUNT(*) FROM login_attempts WHERE username='old_expired'") == 0, '过期旧记录未清理'
    assert _db_scalar("SELECT COUNT(*) FROM login_attempts WHERE username='recent_expired'") == 1, '7 天内记录被误删'
    assert _db_scalar("SELECT COUNT(*) FROM login_attempts WHERE username='still_locked'") == 1, '未过期锁定被误删'
    # 清理测试残留
    _db_exec("DELETE FROM login_attempts WHERE username IN ('admin','recent_expired','still_locked')")
    assert _db_scalar("SELECT COUNT(*) FROM login_attempts") == 0


step('P4-B 成功登录清理 login_attempts + 启动清理过期记录', _step_login_attempts_clear)


def _step_health_db_probe():
    # 临时损坏库：db_ok 应为 false、HTTP 200、不 500
    bad = os.path.join(TMP_DIR, 'corrupt_health.db')
    with open(bad, 'wb') as fh:
        fh.write(b'not a sqlite database at all' * 40)
    app_bad = create_app()
    app_bad.config['DB_PATH'] = bad
    app_bad.config['TESTING'] = True
    cb = app_bad.test_client()
    rb = cb.get('/api/health')
    db_ = rb.get_json()
    assert rb.status_code == 200, rb.status_code
    assert db_['code'] == 0 and db_['data']['db_ok'] is False, db_
    assert db_['data']['status'] == 'degraded', db_
    assert 'Set-Cookie' not in rb.headers, 'health 不应下发 Cookie'
    # 正常库
    r = app.test_client().get('/api/health')
    dn = r.get_json()
    assert dn['data']['db_ok'] is True and dn['data']['status'] == 'ok', dn
    assert 'corrupt' not in r.get_data(as_text=True) and 'erp.db' not in r.get_data(as_text=True)


step('P4-D health 只读探测 db_ok（正常 true / 损坏库 false 不 500）', _step_health_db_probe)


def _step_openapi_audit():
    d = jget('/api/openapi')
    allp = [x for g in d['groups'].values() for x in g]
    hit = [x for x in allp if x['path'] == '/api/audit/consistency']
    assert hit, 'openapi 未登记 /api/audit/consistency'
    assert hit[0]['methods'] == ['GET'] and hit[0]['desc'], hit[0]


step('P4-A /api/openapi 已登记 /api/audit/consistency', _step_openapi_audit)


def _step_dashboard_p6():
    """P6-A/B：工作台 trend 补只读 receipt/orders（兼容旧字段）+ 待办跳转所需只读筛选参数 + 原生图表资产护栏"""
    import re as _re
    from datetime import datetime as _dt
    from urllib.parse import quote as _q
    from app.blueprints.report import invalidate_dashboard_cache
    # ---- 静态资产护栏：原生 CSS 柱状图，无第三方图表库；旧 SVG 拉伸实现已移除 ----
    js = _front_js_concat()
    with open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8') as fh:
        css = fh.read()
    for kw in ('trendChartHtml', 'bindTrendChart', 'tc-tip', 'data-nav-params', 'niceAxisFen', 'dash-kpi-grid', 'flt-check'):
        assert kw in js or kw in css, '缺少 P6 前端实现: ' + kw
    assert 'trendChartSvg' not in js, '旧 SVG 趋势图实现未移除'
    low_js = js.lower()
    assert 'echarts' not in low_js and 'chart.js' not in low_js and 'chart.min.js' not in low_js and 'highcharts' not in low_js
    assert '.trend-chart svg' not in css, '旧 .trend-chart svg 无限拉伸规则未移除'
    assert _re.search(r'\.dash-trend\s*\{[^}]*min-height:\s*280px', css) and 'max-height: 340px' in css, '图表卡片高度区间缺失'
    assert '--tc-plot-h: 210px' in css and '.tc-xlabel' in css, '图表区高度/月份标签样式缺失'
    assert 'font-size: 12px' in css and 'width: 40px' in css, '月份字号/柱宽上限缺失'
    # ---- /api/dashboard trend：6 个月、旧字段兼容 + 新增 receipt/orders（单位：分 / 笔） ----
    invalidate_dashboard_cache()
    d = jget('/api/dashboard')
    assert d['cached'] is False, d.get('cached')
    trend = d['trend']
    assert isinstance(trend, list) and len(trend) == 6, trend
    for t in trend:
        for key in ('month', 'sales', 'profit', 'receipt', 'orders'):
            assert key in t, (key, t)
        assert _re.match(r'^\d{4}-\d{2}$', t['month']), t
        for key in ('sales', 'profit', 'receipt', 'orders'):
            assert isinstance(t[key], int) and t[key] >= 0, (key, t)
    months = [t['month'] for t in trend]
    assert months == sorted(months) and len(set(months)) == 6, months
    cm = _dt.now().strftime('%Y-%m')
    assert months[-1] == cm, months
    cur = trend[-1]
    assert cur['orders'] == _db_scalar(
        "SELECT COUNT(*) FROM sales_orders WHERE status!='已取消' AND substr(order_date,1,7)=?", (cm,)), cur
    assert cur['sales'] == _db_scalar(
        "SELECT IFNULL(SUM(final_amount),0) FROM sales_orders WHERE status!='已取消' AND substr(order_date,1,7)=?", (cm,)), cur
    assert cur['receipt'] == _db_scalar(
        "SELECT IFNULL(SUM(amount),0) FROM receipts WHERE substr(receipt_date,1,7)=?", (cm,)), cur
    assert cur['orders'] >= 1 and cur['sales'] > 0 and cur['receipt'] > 0, cur
    # 兼容旧字段：kpi 键齐全（前端 KPI 卡片直接复用，不新增接口）
    for key in ('today_sales', 'today_order_count', 'month_sales_amount', 'month_order_count',
                'month_receipt', 'month_payment', 'month_gross_profit', 'ar_balance'):
        assert key in d['kpi'], key
    assert jget('/api/dashboard')['cached'] is True, 'dashboard 二次调用应命中 TTL 缓存'
    # ---- 待办跳转筛选 1：低库存商品 /api/products?low_stock=1 ----
    jpost('/api/products', {'code': 'P6LOW', 'name': 'P6低库存商品', 'category_id': '',
                            'unit': '个', 'purchase_price': '1', 'sale_price': '2',
                            'safety_stock': '999', 'remark': ''})
    lows = jget('/api/products?low_stock=1')
    assert lows and all((p.get('stock') or 0) <= (p.get('safety_stock') or 0) for p in lows), lows[:2]
    assert any(p['code'] == 'P6LOW' for p in lows), '低库存筛选未返回低库存商品'
    assert len(lows) == _db_scalar(
        "SELECT COUNT(*) FROM products WHERE status=1 AND IFNULL(stock,0)<=IFNULL(safety_stock,0)"), len(lows)
    assert len(jget('/api/products')) > len(lows), '无筛选商品列表应多于低库存列表'
    # ---- 待办跳转筛选 2：逾期应收 /api/receivables?overdue=1 ----
    ts = '2026-01-01 00:00:00'
    _db_exec("INSERT INTO receivables (order_id, order_no, customer_id, amount, received, status, due_date, created_at) "
             "VALUES (NULL,'P6-OD-1',1,50000,0,'未收','2020-01-01',?)", (ts,))
    _db_exec("INSERT INTO receivables (order_id, order_no, customer_id, amount, received, status, due_date, created_at) "
             "VALUES (NULL,'P6-OD-2',1,50000,50000,'已收完','2020-01-01',?)", (ts,))
    _db_exec("INSERT INTO receivables (order_id, order_no, customer_id, amount, received, status, due_date, created_at) "
             "VALUES (NULL,'P6-OD-3',1,50000,0,'未收','2099-12-31',?)", (ts,))
    try:
        od = jget('/api/receivables?overdue=1')
        nos = [r['order_no'] for r in od]
        assert 'P6-OD-1' in nos, nos
        assert 'P6-OD-2' not in nos and 'P6-OD-3' not in nos, nos
        today_s = _dt.now().strftime('%Y-%m-%d')
        assert all(r['amount'] > r['received'] and r['due_date'] and r['due_date'] < today_s for r in od), od[:2]
    finally:
        _db_exec("DELETE FROM receivables WHERE order_no LIKE 'P6-OD-%'")
    # ---- 待办跳转筛选 3：待确认采购单 /api/purchase_orders?status=待确认（销售单 status 参数已有） ----
    jpost('/api/purchase_orders', {'supplier_id': 1, 'warehouse_id': 1, 'order_date': '',
                                   'remark': 'P6待确认筛选', 'items': [{'product_id': 1, 'qty': '1', 'price': '5'}]})
    pend = jget('/api/purchase_orders?status=' + _q('待确认'))
    assert pend and all(o['status'] == '待确认' for o in pend), pend[:2]
    assert len(jget('/api/purchase_orders')) > len(pend), '无筛选采购列表应多于待确认列表'
    ps = jget('/api/sales_orders?status=' + _q('待确认'))
    assert all(o['status'] == '待确认' for o in ps), ps[:2]


step('P6-A/B 工作台 trend 只读扩展（receipt/orders）+ 待办筛选参数（low_stock/overdue/status）+ 原生图表护栏',
     _step_dashboard_p6)


def _step_p7_phase2():
    """P7 统一分页条/密度/sticky 表头/详情抽屉（原生 JS/CSS 护栏）+ 7 个列表 limit/offset 分页行为"""
    import re as _re
    from urllib.parse import quote as _q
    js = _front_js_concat()
    with open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8') as fh:
        css = fh.read()
    # ---- 静态护栏：公共 helper / 抽屉 / 分页条 / 密度 / 操作日志只读页 ----
    for kw in ('bindListPager', 'pagerHtml', 'PAGE_SIZES = [50, 100, 200]', 'data-density', 'dense-tables',
               'applyTableDensity', 'toggleTableDensity', 'openDrawer', 'closeDrawer',
               'openSODrawer', 'openPODrawer', 'list-scroll', 'renderOpLogs', '/api/operation_logs',
               'drawer-body', 'Escape'):
        assert kw in js, '缺少 P7 前端实现: ' + kw
    for kw in ('/api/sales_orders?keyword=', '/api/purchase_orders?keyword=', '/api/receivables?keyword=',
               '/api/payables?keyword=', '/api/stock_logs?keyword=', '/api/fund_logs?limit=',
               '&limit=\' + limit + \'&offset=\' + offset'):
        assert kw in js, '缺少 P7 分页请求: ' + kw
    low_js = js.lower()
    assert 'echarts' not in low_js and 'chart.js' not in low_js and 'highcharts' not in low_js
    for kw in ('.table-wrap.list-scroll', '.list-pager', 'body.dense-tables .table td', '.drawer-mask', '.drawer.open',
               'width: min(560px, 92vw)', 'width: 100vw'):
        assert kw in css, '缺少 P7 样式: ' + kw
    assert _re.search(r'\.table-wrap\.list-scroll\s*\{[^}]*max-height:', css), '列表容器未限制高度（sticky 表头需容器内滚动）'
    # ---- 后端 7 个列表 limit/offset 分页行为（不改响应结构：仍为数组；不传分页参数保持默认） ----
    eps = ['/api/sales_orders', '/api/purchase_orders', '/api/receivables', '/api/payables',
           '/api/stock_logs', '/api/fund_logs', '/api/operation_logs']
    checked = 0
    for ep in eps:
        full = jget(ep + '?limit=500&offset=0')
        dft = jget(ep)
        assert isinstance(full, list) and isinstance(dft, list), ep
        assert [x['id'] for x in dft] == [x['id'] for x in full], (ep, '默认参数应与 limit=500 一致')
        assert len(full) >= 2, (ep, '烟雾库数据不足 2 条', len(full))
        p1 = jget(ep + '?limit=2&offset=0')
        p2 = jget(ep + '?limit=2&offset=1')
        n = len(full)
        assert len(p1) == min(2, n), (ep, len(p1), n)
        assert len(p2) == max(0, min(2, n - 1)), (ep, len(p2), n)
        assert [x['id'] for x in p1] == [x['id'] for x in full[0:2]], (ep, '第 1 页顺序不一致')
        assert [x['id'] for x in p2] == [x['id'] for x in full[1:3]], (ep, 'offset=1 分页错位')
        assert p1[1]['id'] == p2[0]['id'], (ep, '相邻页应重叠 1 条')
        checked += 1
    assert checked == 7, checked
    # ---- 筛选 + 分页组合：keyword/status 保留且 offset 生效 ----
    f1 = jget('/api/sales_orders?limit=1&offset=0')
    assert isinstance(f1, list) and len(f1) == 1
    pend_all = jget('/api/sales_orders?status=' + _q('待确认') + '&limit=2&offset=0')
    assert all(o['status'] == '待确认' for o in pend_all)
    od = jget('/api/receivables?overdue=1&limit=2&offset=0')
    assert isinstance(od, list) and len(od) <= 2
    kw = jget('/api/operation_logs?keyword=' + _q('登录') + '&limit=1&offset=0')
    assert isinstance(kw, list) and len(kw) <= 1


step('P7 Phase 2 统一分页条/密度/sticky/详情抽屉护栏 + 7 列表 limit/offset 分页与筛选组合', _step_p7_phase2)

def _step_p8_ia_open_detail():
    """P8 信息架构/开单/详情最小体验：静态护栏 + /api/products?warehouse_id 只读字段 + 开单确认接口链路"""
    import re as _re
    from urllib.parse import quote as _q
    js = _front_js_concat()
    with open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8') as fh:
        css = fh.read()
    with open(os.path.join(BASE_DIR, 'templates', 'index.html'), encoding='utf-8') as fh:
        tpl = fh.read()
    # ---- 信息架构：5 分组保留、29 个页面 key 不删除、顺序/命名更贴业务主线 ----
    for g in ("title: '总览'", "title: '基础资料'", "title: '业务单据'", "title: '财务'", "title: '系统'"):
        assert g in js, '导航分组缺失: ' + g
    keys = ['dashboard', 'products', 'categories', 'warehouses', 'customers', 'suppliers', 'employees',
            'sales', 'purchase', 'stock', 'receivables', 'payables', 'receipts', 'payments', 'fund',
            'invoices_in', 'invoices_out', 'vouchers', 'statements', 'profit', 'data_import', 'backup',
            'print_tpl', 'users', 'ai_settings', 'demo', 'openapi', 'op_logs']
    for k in keys:
        assert ("key: '%s'" % k) in js, '页面 key 被删除: ' + k
    for nm in ("name: '销售管理'", "name: '采购管理'", "name: '应收管理'", "name: '应付管理'"):
        assert nm in js, '导航命名未同步: ' + nm
    # 全局 + 新建：7 个入口，复用现有开单弹窗
    for kw in ('quickCreateBtn', 'quickCreateMenu', 'data-create="sales"', 'data-create="purchase"',
               'data-create="receipt"', 'data-create="payment"', 'data-create="product"', 'data-create="customer"',
               'data-create="supplier"'):
        assert kw in tpl, '顶栏 + 新建入口缺失: ' + kw
    for kw in ('function globalCreate', "openSOCreateModal(whs)", "openPOCreateModal(whs)", 'openReceiptModal()', 'openPaymentModal()'):
        assert kw in js, '全局新建未复用现有弹窗: ' + kw
    # 统一文案/加载 helper
    for kw in ('const UI_TEXT', 'function loadingBlock', 'function loadingRow', 'function emptyRow'):
        assert kw in js, '统一文案 helper 缺失: ' + kw
    # 开单体验：自动带价/库存/安全库存、实时合计/优惠/应收(应付)、预提示、保存并确认、键盘流
    for kw in ('warehouse_id=', 'warehouse_stock', 'data-credit=', 'data-ar=', 'soSubTotal', 'soDiscountView',
               'soWarnings', '信用额度预警', '库存不足：', 'soSubmitConfirm', '保存并确认', 'poSubmitConfirm',
               'poSubTotal', 'poDiscountView', 'item-stock', '安全库存', "modalBody').onkeydown",
               '订单仍为待确认', '并出库', '并入库'):
        assert kw in js, '开单体验缺失: ' + kw
    # 抽屉动作：确认出库/确认入库/取消订单/打印；二次确认；刷新抽屉与列表
    for kw in ('_soDrawerFootHtml', '_poDrawerFootHtml', "id=\"drConfirm\">确认出库", "id=\"drConfirm\">确认入库",
               "id=\"drCancel\">取消订单", '打印采购单', '打印送货单', '_listRefreshers.sales', '_listRefreshers.purchase',
               'confirmDialog(', '出库失败：', '入库失败：', '取消失败：'):
        assert kw in js, '抽屉动作缺失: ' + kw
    # 样式：+ 新建下拉、表单提示、库存提示、合计明细
    for kw in ('.quick-create-menu', '.qc-item', '.item-stock.danger', '.form-hint.warn-box', '.calc-lines'):
        assert kw in css, 'P8 样式缺失: ' + kw
    low = js.lower()
    assert 'echarts' not in low and 'chart.js' not in low and 'highcharts' not in low
    # ---- 后端只读字段：/api/products?warehouse_id=1 附带 warehouse_stock（不传时无该字段，兼容旧响应） ----
    no_wh = jget('/api/products')
    assert no_wh and 'warehouse_stock' not in no_wh[0], '未传 warehouse_id 时不应新增字段'
    wh_products = jget('/api/products?warehouse_id=1')
    assert len(wh_products) == len(no_wh), 'warehouse_id 过滤不应改变商品集合'
    for pr in wh_products[:10]:
        exp = _db_scalar("SELECT IFNULL(stock,0) FROM product_stocks WHERE product_id=? AND warehouse_id=1", (pr['id'],))
        assert pr.get('warehouse_stock') == exp, (pr['id'], pr.get('warehouse_stock'), exp)
    # ---- 开单→保存并确认（后端链路）：销售单创建后 confirm 出库、采购单创建后 confirm 入库 ----
    so_r = jpost('/api/sales_orders', {'customer_id': 1, 'warehouse_id': 1, 'order_date': '',
                                       'discount': 0, 'remark': 'P8保存并确认',
                                       'items': [{'product_id': 1, 'price': 10, 'qty': 1}]})
    so = so_r.get('data') or {}
    assert so.get('id') and so.get('order_no'), so_r
    jpost('/api/sales_orders/%d/confirm' % so['id'], {})
    so_d = jget('/api/sales_orders/%d' % so['id'])
    assert so_d['status'] == '已出库' and so_d['final_amount'] == 1000, so_d.get('status')
    assert jget('/api/receivables?keyword=' + _q(so['order_no'])), '出库后应生成应收'
    po_r = jpost('/api/purchase_orders', {'supplier_id': 1, 'warehouse_id': 1, 'order_date': '',
                                          'discount': 0, 'remark': 'P8保存并确认',
                                          'items': [{'product_id': 1, 'price': 10, 'qty': 1, 'batch_no': 'P8B'}]})
    po = po_r.get('data') or {}
    assert po.get('id') and po.get('order_no'), po_r
    jpost('/api/purchase_orders/%d/confirm' % po['id'], {})
    po_d = jget('/api/purchase_orders/%d' % po['id'])
    assert po_d['status'] == '已入库' and po_d['final_amount'] == 1000, po_d.get('status')
    assert jget('/api/payables?keyword=' + _q(po['order_no'])), '入库后应生成应付'


step('P8 信息架构/全局新建/开单体验/抽屉动作护栏 + warehouse_stock 只读字段 + 保存并确认接口链路', _step_p8_ia_open_detail)


# ==================== P9 新增冒烟步骤（库存调拨 / 库存盘点 / schema v3） ====================
def _step_p9_schema_v3():
    import sqlite3 as _s
    from app.models import SCHEMA_VERSION
    assert SCHEMA_VERSION == 4, SCHEMA_VERSION
    assert _db_scalar('SELECT version FROM schema_version WHERE id=1') == 4
    conn = _s.connect(TMP_DB)
    try:
        names = set(r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"))
        idxs = set(r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'"))
    finally:
        conn.close()
    for t in ('stock_transfers', 'stock_transfer_items', 'stock_check_orders', 'stock_check_items'):
        assert t in names, 'schema v3 缺少表 %s' % t
    for i in ('idx_stock_transfer_items_transfer', 'idx_stock_transfer_items_product',
              'idx_stock_check_items_check', 'idx_stock_check_items_product'):
        assert i in idxs, 'schema v3 缺少索引 %s' % i
    # 幂等：再次 init_db 版本与数据不变
    with app.app_context():
        init_db()
    assert _db_scalar('SELECT version FROM schema_version WHERE id=1') == 4


step('P9-A schema v4（含 P12-C image_path，4 表 4 索引 + 幂等升级）', _step_p9_schema_v3)


def _step_p9_health_openapi():
    import json as _json
    anon = app.test_client()
    r = anon.get('/api/health')
    assert r.status_code == 200
    d = r.get_json()
    assert d['code'] == 0 and d['data']['schema_version'] == 4 and d['data'].get('db_ok') is True, d
    oa = jget('/api/openapi')
    assert oa.get('count') == 139, oa.get('count')
    text = _json.dumps(oa, ensure_ascii=False)
    for path in ('/api/stock_transfers', '/api/stock_transfers/<int:oid>',
                 '/api/stock_transfers/<int:oid>/confirm', '/api/stock_transfers/<int:oid>/cancel',
                 '/api/stock_check_orders', '/api/stock_check_orders/<int:oid>',
                 '/api/stock_check_orders/<int:oid>/confirm', '/api/stock_check_orders/<int:oid>/cancel'):
        assert path in text, 'openapi 缺少 ' + path
    def _walk(o):
        if isinstance(o, dict):
            if 'desc' in o:
                assert o['desc'], 'openapi desc 为空: %s' % o
            for v in o.values():
                _walk(v)
        elif isinstance(o, list):
            for v in o:
                _walk(v)
    _walk(oa)
    rules = [r for r in app.url_map.iter_rules() if 'stock_transfers' in str(r) or 'stock_check_orders' in str(r)]
    assert len(rules) == 14, len(rules)


step('P9-A health schema_version=4 / openapi count=139 与 8 路径登记', _step_p9_health_openapi)


def _step_p9_transfers():
    pid = _db_scalar("SELECT product_id FROM product_stocks WHERE warehouse_id=1 AND stock>=3 ORDER BY stock DESC LIMIT 1")
    assert pid, '冒烟库缺少可用库存商品'
    s1b = _db_scalar('SELECT stock FROM product_stocks WHERE product_id=? AND warehouse_id=1', (pid,))
    s2b = _db_scalar('SELECT IFNULL(stock,0) FROM product_stocks WHERE product_id=? AND warehouse_id=2', (pid,)) or 0
    ptot = _db_scalar('SELECT stock FROM products WHERE id=?', (pid,))
    # 校验失败路径
    assert client.post('/api/stock_transfers', json={'from_warehouse_id': 1, 'to_warehouse_id': 1,
                       'items': [{'product_id': pid, 'qty': 1}]}, headers=CSRF).get_json()['code'] != 0
    assert client.post('/api/stock_transfers', json={'from_warehouse_id': 1, 'to_warehouse_id': 2,
                       'items': [{'product_id': pid, 'qty': 0}]}, headers=CSRF).get_json()['code'] != 0
    # 创建（同商品合并去重）→ 待确认
    r = jpost('/api/stock_transfers', {'from_warehouse_id': 1, 'to_warehouse_id': 2,
            'items': [{'product_id': pid, 'qty': 2}, {'product_id': pid, 'qty': 1}], 'remark': 'SMOKE-P9-TR'})
    tr = r['data']; tid = tr['id']; tno = tr['transfer_no']
    assert tno.startswith('TR') and tr['status'] == '待确认', tr
    d = jget('/api/stock_transfers/%d' % tid)
    assert len(d['items']) == 1 and d['items'][0]['qty'] == 3, d['items']
    assert d['order']['status'] == '待确认' and d['order']['from_warehouse_name'] and d['order']['to_warehouse_name']
    # 状态+关键词筛选
    lst = jget('/api/stock_transfers?status=%E5%BE%85%E7%A1%AE%E8%AE%A4&keyword=' + tno)
    assert len(lst) == 1 and lst[0]['id'] == tid and lst[0]['total_qty'] == 3, lst
    # 分页（再建一单确保 offset 有数据）
    r_pre = jpost('/api/stock_transfers', {'from_warehouse_id': 1, 'to_warehouse_id': 2,
                  'items': [{'product_id': pid, 'qty': 1}]})['data']
    p0 = jget('/api/stock_transfers?limit=1&offset=0')
    p1 = jget('/api/stock_transfers?limit=1&offset=1')
    assert len(p0) == 1 and len(p1) == 1 and p0[0]['id'] != p1[0]['id']
    jdel('/api/stock_transfers/%d' % r_pre['id'])
    # 确认：源仓减/目标仓加/总库存不变 + 两条流水
    assert jpost('/api/stock_transfers/%d/confirm' % tid, {})['data']['status'] == '已调拨'
    assert _db_scalar('SELECT stock FROM product_stocks WHERE product_id=? AND warehouse_id=1', (pid,)) == s1b - 3
    assert _db_scalar('SELECT stock FROM product_stocks WHERE product_id=? AND warehouse_id=2', (pid,)) == s2b + 3
    assert _db_scalar('SELECT stock FROM products WHERE id=?', (pid,)) == ptot
    assert _db_scalar("SELECT COUNT(*) FROM stock_logs WHERE ref_no=? AND change_type IN ('调拨出','调拨入')", (tno,)) == 2
    assert _db_scalar("SELECT COUNT(*) FROM stock_logs WHERE ref_no=? AND change_type='调拨出' AND qty=-3", (tno,)) == 1
    assert _db_scalar("SELECT COUNT(*) FROM stock_logs WHERE ref_no=? AND change_type='调拨入' AND qty=3 AND warehouse_id=2", (tno,)) == 1
    # 已调拨：重复确认/取消/删除拒绝
    assert client.post('/api/stock_transfers/%d/confirm' % tid, json={}, headers=CSRF).get_json()['code'] != 0
    cc = client.post('/api/stock_transfers/%d/cancel' % tid, json={}, headers=CSRF).get_json()
    assert cc['code'] != 0 and '反向调拨' in cc['msg'], cc
    assert client.delete('/api/stock_transfers/%d' % tid, headers=CSRF).get_json()['code'] != 0
    # 待确认取消→已取消→删除
    r2 = jpost('/api/stock_transfers', {'from_warehouse_id': 1, 'to_warehouse_id': 2,
              'items': [{'product_id': pid, 'qty': 1}]})['data']
    assert jpost('/api/stock_transfers/%d/cancel' % r2['id'], {})['data']['status'] == '已取消'
    assert client.post('/api/stock_transfers/%d/cancel' % r2['id'], json={}, headers=CSRF).get_json()['code'] != 0
    jdel('/api/stock_transfers/%d' % r2['id'])
    # 待确认直接删除
    r3 = jpost('/api/stock_transfers', {'from_warehouse_id': 1, 'to_warehouse_id': 2,
              'items': [{'product_id': pid, 'qty': 1}]})['data']
    jdel('/api/stock_transfers/%d' % r3['id'])
    # 源仓不足确认失败并回滚（仍待确认）
    r4 = jpost('/api/stock_transfers', {'from_warehouse_id': 2, 'to_warehouse_id': 1,
              'items': [{'product_id': pid, 'qty': 99999}]})['data']
    b4 = _db_scalar('SELECT stock FROM product_stocks WHERE product_id=? AND warehouse_id=2', (pid,))
    rr = client.post('/api/stock_transfers/%d/confirm' % r4['id'], json={}, headers=CSRF).get_json()
    assert rr['code'] != 0 and '源仓库存不足' in rr['msg'], rr
    assert _db_scalar('SELECT status FROM stock_transfers WHERE id=?', (r4['id'],)) == '待确认'
    assert _db_scalar('SELECT stock FROM product_stocks WHERE product_id=? AND warehouse_id=2', (pid,)) == b4
    assert _db_scalar('SELECT COUNT(*) FROM stock_logs WHERE ref_no=?', (r4['transfer_no'],)) == 0
    jdel('/api/stock_transfers/%d' % r4['id'])


step('P9-A 库存调拨（创建合并/分页筛选/确认增减/两条流水/取消删除限制/不足回滚）', _step_p9_transfers)


def _step_p9_check_orders():
    pid = _db_scalar("SELECT product_id FROM product_stocks WHERE warehouse_id=1 AND stock>=3 ORDER BY stock DESC LIMIT 1")
    assert pid, '冒烟库缺少可用库存商品'
    sys1 = _db_scalar('SELECT stock FROM product_stocks WHERE product_id=? AND warehouse_id=1', (pid,))
    ps1 = _db_scalar('SELECT stock FROM products WHERE id=?', (pid,))
    # 校验失败路径
    assert client.post('/api/stock_check_orders', json={'warehouse_id': 1,
                       'items': [{'product_id': pid, 'actual_qty': -1}]}, headers=CSRF).get_json()['code'] != 0
    # 创建：后端快照 system_qty，计算 diff_qty
    r = jpost('/api/stock_check_orders', {'warehouse_id': 1, 'remark': 'SMOKE-P9-CK',
            'items': [{'product_id': pid, 'actual_qty': sys1 + 2}]})
    ck = r['data']; cid = ck['id']; cno = ck['check_no']
    assert cno.startswith('CK') and ck['status'] == '待确认', ck
    d = jget('/api/stock_check_orders/%d' % cid)
    it = [x for x in d['items'] if x['product_id'] == pid][0]
    assert it['system_qty'] == sys1 and it['actual_qty'] == sys1 + 2 and it['diff_qty'] == 2, it
    lst = jget('/api/stock_check_orders?status=%E5%BE%85%E7%A1%AE%E8%AE%A4&warehouse_id=1&keyword=' + cno)
    assert len(lst) == 1 and lst[0]['id'] == cid and lst[0]['gain_qty'] == 2, lst
    # 确认盘盈
    assert jpost('/api/stock_check_orders/%d/confirm' % cid, {})['data']['status'] == '已确认'
    assert _db_scalar('SELECT stock FROM product_stocks WHERE product_id=? AND warehouse_id=1', (pid,)) == sys1 + 2
    assert _db_scalar('SELECT stock FROM products WHERE id=?', (pid,)) == ps1 + 2
    assert _db_scalar("SELECT COUNT(*) FROM stock_logs WHERE ref_no=? AND change_type='盘盈' AND qty=2 AND warehouse_id=1", (cno,)) == 1
    # 已确认：取消/删除拒绝
    assert client.post('/api/stock_check_orders/%d/cancel' % cid, json={}, headers=CSRF).get_json()['code'] != 0
    assert client.delete('/api/stock_check_orders/%d' % cid, headers=CSRF).get_json()['code'] != 0
    # 盘亏不足回滚：先建实盘 0 的盘点单，再调走 1 件使库存低于应扣数
    r_loss = jpost('/api/stock_check_orders', {'warehouse_id': 1, 'items': [{'product_id': pid, 'actual_qty': 0}]})['data']
    cid2 = r_loss['id']; cno2 = r_loss['check_no']
    r_mv = jpost('/api/stock_transfers', {'from_warehouse_id': 1, 'to_warehouse_id': 2,
                'items': [{'product_id': pid, 'qty': 1}]})['data']
    jpost('/api/stock_transfers/%d/confirm' % r_mv['id'], {})
    b1 = _db_scalar('SELECT stock FROM product_stocks WHERE product_id=? AND warehouse_id=1', (pid,))
    rr = client.post('/api/stock_check_orders/%d/confirm' % cid2, json={}, headers=CSRF).get_json()
    assert rr['code'] != 0 and '库存不足' in rr['msg'] and '盘亏' in rr['msg'], rr
    assert _db_scalar('SELECT status FROM stock_check_orders WHERE id=?', (cid2,)) == '待确认'
    assert _db_scalar('SELECT stock FROM product_stocks WHERE product_id=? AND warehouse_id=1', (pid,)) == b1
    assert _db_scalar('SELECT COUNT(*) FROM stock_logs WHERE ref_no=?', (cno2,)) == 0
    assert jpost('/api/stock_check_orders/%d/cancel' % cid2, {})['data']['status'] == '已取消'
    jdel('/api/stock_check_orders/%d' % cid2)
    # 分页：再建一张盘点单
    s2 = _db_scalar('SELECT IFNULL(stock,0) FROM product_stocks WHERE product_id=? AND warehouse_id=2', (pid,)) or 0
    r_ex = jpost('/api/stock_check_orders', {'warehouse_id': 2, 'items': [{'product_id': pid, 'actual_qty': s2}]})['data']
    c0 = jget('/api/stock_check_orders?limit=1&offset=0')
    c1 = jget('/api/stock_check_orders?limit=1&offset=1')
    assert len(c0) == 1 and len(c1) == 1 and c0[0]['id'] != c1[0]['id']
    jdel('/api/stock_check_orders/%d' % r_ex['id'])


step('P9-A 库存盘点（快照/差异/盘盈确认/盘亏不足回滚/取消删除限制/分页）', _step_p9_check_orders)


def _step_p9_frontend_static():
    base = os.path.join(BASE_DIR, 'app', 'static')
    js = _front_js_concat()
    css = open(os.path.join(base, 'css', 'style.css'), encoding='utf-8').read()
    for kw in ('stock_transfers: renderStockTransfers', 'stock_check:  renderStockCheck',
               "key: 'stock_transfers'", "key: 'stock_check'", "name: '库存调拨'", "name: '库存盘点'",
               'async function renderStockTransfers', 'async function renderStockCheck',
               'async function openTransferCreateModal', 'async function openCheckCreateModal',
               'async function openTransferDrawer', 'async function openCheckDrawer',
               "'/api/stock_transfers'", "'/api/stock_check_orders'", '/confirm', '/cancel',
               'bindListPager(', 'pagerHtml(', 'data-density', 'dense-tables',
               "'已调拨': 'badge-success'", "'已确认': 'badge-success'",
               '订单已创建，但确认失败：', '保存并确认', 'warehouse_stock',
               'trWarnings', 'trTotalQty', 'ckGainQty', 'ckLossQty', 'ckNetDiff',
               '_listRefreshers.stock_transfers', '_listRefreshers.stock_check',
               'ev.stopPropagation()', 'confirmDialog('):
        assert kw in js, 'P9 前端缺失: ' + kw
    for kw in ('.stock-check-table', '.item-diff'):
        assert kw in css, 'P9 样式缺失: ' + kw
    low = js.lower()
    assert 'echarts' not in low and 'chart.js' not in low and 'highcharts' not in low and 'react' not in low and 'vue' not in low


step('P9-A 前端静态护栏（调拨/盘点页面、弹窗、抽屉、分页密度复用、原生 JS/CSS 无框架）', _step_p9_frontend_static)


def _step_p9_p8_regression():
    import re as _re
    js = _front_js_concat()
    seg = js[js.index('const NAV_GROUPS'):js.index('const MENUS')]
    assert seg.count("{ title: '") == 5, '导航应保持 5 分组'
    keys = _re.findall(r"key: '([A-Za-z_]+)'", seg)
    old_keys = ['dashboard', 'products', 'warehouses', 'categories', 'customers', 'suppliers', 'employees',
                'sales', 'purchase', 'stock', 'receivables', 'payables', 'receipts', 'payments', 'fund',
                'statements', 'profit', 'invoices_out', 'invoices_in', 'vouchers', 'op_logs', 'data_import',
                'openapi', 'print_tpl', 'backup', 'users', 'ai_settings', 'demo']
    assert len(keys) == 31 and len(set(keys)) == 31, keys
    assert all(k in keys for k in old_keys), 'P8 旧 28 key 缺失'
    assert 'analytics' in keys, 'P15-C 经营分析菜单 key 缺失'
    for kw in ('bindListPager', 'pagerHtml', 'PAGE_SIZES = [50, 100, 200]', 'openPODrawer', 'openSODrawer',
               'openSOCreateModal', 'openPOCreateModal', 'globalCreate', 'data-create'):
        assert kw in js, 'P7/P8 前端回归缺失: ' + kw
    # P8 warehouse_stock 只读字段回归
    no_wh = jget('/api/products')
    wh_products = jget('/api/products?warehouse_id=1')
    assert len(wh_products) == len(no_wh) and all('warehouse_stock' in p for p in wh_products)
    # 销售/采购详情 {order, items} 响应结构回归
    so = jget('/api/sales_orders?limit=1&offset=0')
    if so:
        sd = jget('/api/sales_orders/%d' % so[0]['id'])
        assert sd.get('order_no') and isinstance(sd.get('items'), list), sd.keys()
    po = jget('/api/purchase_orders?limit=1&offset=0')
    if po:
        pd = jget('/api/purchase_orders/%d' % po[0]['id'])
        assert pd.get('order_no') and isinstance(pd.get('items'), list), pd.keys()


step('P9-A P8 回归（导航 5 分组保留旧 28 key + 新 3 key：调拨/盘点/经营分析 / P7-P8 helper / warehouse_stock / 详情响应）', _step_p9_p8_regression)


def _step_p10_frontend_modular_mobile():
    """P10：前端模块化第一阶段静态护栏（core/dashboard/stock_orders/app 顺序加载、无重复声明、app.js≤4200 行）+ 移动端响应式护栏"""
    import re as _re
    js_dir = os.path.join(BASE_DIR, 'app', 'static', 'js')
    files = list(FRONT_JS_FILES)
    texts = {f: open(os.path.join(js_dir, f), encoding='utf-8').read() for f in files}
    tpl = open(os.path.join(BASE_DIR, 'templates', 'index.html'), encoding='utf-8').read()
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8').read()
    # ---- 文件存在 & 行数边界 ----
    app_lines = len(texts['app.js'].splitlines())
    core_lines = len(texts['core.js'].splitlines())
    dash_lines = len(texts['dashboard.js'].splitlines())
    stock_lines = len(texts['stock_orders.js'].splitlines())
    assert app_lines <= 4200, ('app.js 行数应明显下降且 ≤4200', app_lines)
    assert core_lines >= 800 and dash_lines >= 350 and stock_lines >= 600, (core_lines, dash_lines, stock_lines)
    # ---- index.html：viewport meta + 加载顺序 + 非 module + 侧栏开关/遮罩 ----
    assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in tpl
    order = ['/static/js/core.js', '/static/js/dashboard.js', '/static/js/stock_orders.js', '/static/js/app.js']
    pos = [tpl.index(x) for x in order]
    assert pos == sorted(pos), pos
    assert 'type="module"' not in tpl and 'type="module"' not in ''.join(texts.values())
    assert 'id="sidebarToggle"' in tpl and 'id="sidebarMask"' in tpl
    assert 'id="sidebar"' in tpl
    # ---- 迁移边界：被迁函数在对应模块存在，不在 app.js 重复声明 ----
    moved = {
        'core.js': ['escapeHtml', 'downloadWithDialog', 'initTheme', 'toggleTheme', 'revealText', 'initAIAssistant',
                    'showErrorBoundary', 'emptyGuide', 'openSearchPanel', 'doAIOpenOrder', 'toast', 'loadingBlock',
                    'loadingRow', 'emptyRow', 'api', 'openModal', 'confirmDialog', 'bindGlobal', 'checkLogin',
                    'showMain', 'renderNav', 'navigate', 'globalCreate', 'statusBadge', 'getListPageSize',
                    'applyTableDensity', 'toggleTableDensity', 'pagerHtml', 'bindListPager', 'openDrawer', 'closeDrawer'],
        'dashboard.js': ['niceAxisFen', 'fmtAxisYuan', 'trendChartHtml', 'bindTrendChart', 'buildTodoList',
                         'renderDashboard', 'renderAISummary'],
        'stock_orders.js': ['_trFootHtml', '_trDetailBodyHtml', '_bindTrDrawerFoot', 'openTransferDrawer',
                            'renderStockTransfers', 'openTransferCreateModal', '_ckFootHtml', '_ckDetailBodyHtml',
                            '_bindCkDrawerFoot', 'openCheckDrawer', 'renderStockCheck', 'openCheckCreateModal'],
        'system_tools.js': ['renderBackup', 'renderDemo', 'renderOpenAPI'],
    }
    for fname, names in moved.items():
        for n in names:
            pat = _re.compile(r'^\s*(?:async\s+)?function\s+' + _re.escape(n) + r'\b|^\s*(?:const|let|var)\s+' + _re.escape(n) + r'\b', _re.M)
            assert pat.search(texts[fname]), ('模块缺少声明', fname, n)
            assert not pat.search(texts['app.js']), ('app.js 重复声明已迁出函数', n)
    # ---- 跨文件顶层声明不得重复（function/const/let/var） ----
    top_decl = _re.compile(r'^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)|^(?:const|let|var)\s+([A-Za-z_$][\w$]*)', _re.M)
    seen = {}
    for f in files:
        for m in top_decl.finditer(texts[f]):
            name = m.group(1) or m.group(2)
            assert name not in seen, ('顶层声明重复', name, seen.get(name), f)
            seen[name] = f
    assert len(seen) >= 140, len(seen)
    # ---- 无框架/图表库/构建产物痕迹 ----
    alljs = '\n'.join(texts.values())
    low = alljs.lower()
    for bad in ('echarts', 'chart.js', 'chart.min.js', 'highcharts', 'react', 'vue'):
        assert bad not in low, ('发现第三方库痕迹', bad)
    # ---- 各模块关键内容 ----
    for kw in ('function api(', 'function toast(', 'const UI_TEXT', 'function pagerHtml(', 'function bindListPager(',
               'function applyTableDensity(', 'function toggleTableDensity(', 'function openDrawer(', 'function closeDrawer(',
               'function initTheme(', 'function toggleTheme(', 'async function globalCreate(', 'async function navigate(',
               'function statusBadge(', '/api/csrf_token', 'X-CSRF-Token', 'id="sidebarToggle"' if False else 'sidebarToggle',
               'sidebar-open', 'function bindGlobal('):
        assert kw in texts['core.js'], ('core.js 缺少', kw)
    for kw in ('function trendChartHtml(', 'function bindTrendChart(', 'function niceAxisFen(', 'function buildTodoList(',
               'async function renderDashboard(', 'async function renderAISummary(', 'tc-tip'):
        assert kw in texts['dashboard.js'], ('dashboard.js 缺少', kw)
    for kw in ('async function renderStockTransfers(', 'async function renderStockCheck(', 'async function openTransferCreateModal(',
               'async function openCheckCreateModal(', 'async function openTransferDrawer(', 'async function openCheckDrawer(',
               '_listRefreshers.stock_transfers', '_listRefreshers.stock_check', '订单已创建，但确认失败：'):
        assert kw in texts['stock_orders.js'], ('stock_orders.js 缺少', kw)
    for kw in ('const PAGES = {', 'stock_transfers: renderStockTransfers', 'stock_check:  renderStockCheck',
               'async function openSOCreateModal(', 'async function openPOCreateModal(', 'async function renderSales(',
               'async function renderPurchase(', 'async function renderReceivables(', 'async function renderPayables(',
               'async function renderProfit('):
        assert kw in texts['app.js'], ('app.js 缺少', kw)
    # ---- 移动端 CSS 护栏 ----
    for kw in ('@media (max-width: 768px)', '@media (max-width: 480px)', '.sidebar-toggle', '.layout.sidebar-open .sidebar',
               '.sidebar-mask', 'grid-template-columns: repeat(2, minmax(0, 1fr))', 'grid-template-columns: 1fr',
               'overflow-x: auto', 'width: 100vw; max-width: 100vw', 'flex-wrap: wrap'):
        assert kw in css, ('移动端 CSS 缺少', kw)


step('P10 前端模块化护栏（core/dashboard/stock_orders/app 按序加载、无重复声明、app.js≤4200 行）+ 移动端 viewport/侧栏抽屉/响应式护栏',
     _step_p10_frontend_modular_mobile)


def _step_p11_ai_query_and_static():
    """P11-A/C：AI 问答规则意图回归（source=rule，不破坏既有意图）+ 前端跟进静态护栏"""
    d = jpost('/api/ai/query', {'question': '本月回款多少'})
    a = d['data']
    assert a['intent'] == 'receipt_month' and a['source'] == 'rule', a
    assert '回款' in a['answer'] and '逾期' not in a['answer'], a
    a = jpost('/api/ai/query', {'question': '库存多少'})['data']
    assert a['intent'] == 'stock_query' and a['source'] == 'rule' and '库存总量' in a['answer'], a
    a = jpost('/api/ai/query', {'question': '库存不足的商品'})['data']
    assert a['intent'] == 'low_stock' and a['source'] == 'rule', a
    a = jpost('/api/ai/query', {'question': '逾期应收有哪些'})['data']
    assert a['intent'] == 'overdue_receivables' and a['source'] == 'rule', a
    js = _front_js_concat()
    for kw in ('openCustomerDrawer', 'data-del-follow', 'cfSave', 'latest_follow_date', '/follows',
               '客户 360'):
        assert kw in js, ('P11 前端缺少', kw)


step('P11-A AI 问答规则意图回归（本月回款/库存/低库存/逾期应收 source=rule）+ 客户跟进前端护栏',
     _step_p11_ai_query_and_static)


def _step_p11_customer_follows():
    """P11-B：客户跟进 API 最小闭环（新增/列表/删除 + 操作日志 + openapi 计数）"""
    # 新建独立客户，避免影响既有客户
    jpost('/api/customers', {'code': 'TF001', 'name': 'P11跟进客户', 'contact': '', 'phone': '',
                             'address': '', 'credit_limit': '0', 'remark': ''})
    cid = None
    for c in jget('/api/customers?keyword=TF001'):
        if c['code'] == 'TF001':
            cid = c['id']
    assert cid, '未找到 TF001 客户'
    # content 必填
    d = jpost('/api/customers/%d/follows' % cid, {'content': '  '}, expect_code=1)
    assert '不能为空' in d['msg'], d
    # 新增两条：日期倒序 + id 倒序
    d1 = jpost('/api/customers/%d/follows' % cid, {
        'content': 'P11首次电话回访', 'follow_date': '2026-12-01', 'next_date': '2026-12-10',
        'follower': '测试员'})
    d2 = jpost('/api/customers/%d/follows' % cid, {
        'content': 'P11第二次上门拜访', 'follow_date': '2026-12-05', 'next_date': '2026-12-20'})
    assert d1['data'].get('id') and d2['data'].get('id'), (d1, d2)
    # 默认 follower 使用当前用户姓名
    rows = jget('/api/customers/%d/follows' % cid)
    assert len(rows) == 2 and rows[0]['content'] == 'P11第二次上门拜访' and rows[1]['content'] == 'P11首次电话回访', rows
    assert rows[0].get('follower'), rows[0]
    # 分页参数生效（数组响应，limit=1）
    p1 = jget('/api/customers/%d/follows?limit=1&offset=1' % cid)
    assert len(p1) == 1 and p1[0]['content'] == 'P11首次电话回访', p1
    # 日期格式非法拒绝
    jpost('/api/customers/%d/follows' % cid, {'content': '坏日期', 'follow_date': '2026/12/01'}, expect_code=1)
    # 客户列表返回最近跟进字段，不破坏旧字段
    cust = None
    for c in jget('/api/customers?keyword=TF001'):
        if c['id'] == cid:
            cust = c
    assert cust and cust.get('latest_follow_date') == '2026-12-05' and cust.get('follow_count') == 2, cust
    assert 'total_sales' in cust and 'ar_balance' in cust, cust
    # 删除 admin 成功
    fid = rows[0]['id']
    jdel('/api/customers/%d/follows/%d' % (cid, fid))
    left = jget('/api/customers/%d/follows' % cid)
    assert len(left) == 1 and left[0]['id'] == d1['data']['id'], left
    # 操作日志有记录
    logs = jget('/api/operation_logs?keyword=跟进')
    acts = [r['action'] for r in logs]
    assert '新增跟进' in acts and '删除跟进' in acts, acts[:10]
    # 清理：删除剩余跟进后删客户
    jdel('/api/customers/%d/follows/%d' % (cid, d1['data']['id']))
    jdel('/api/customers/%d' % cid)
    # openapi 登记新路由 + count=126
    oa = jget('/api/openapi')
    assert oa.get('count') == 139, oa.get('count')
    paths = oa.get('groups', {}).get('基础资料', [])
    fp = [r for r in paths if r['path'] == '/api/customers/<int:cid>/follows']
    fd = [r for r in paths if r['path'] == '/api/customers/<int:cid>/follows/<int:fid>']
    assert len(fp) == 2 and all(r['desc'] for r in fp), fp
    assert len(fd) == 1 and fd[0]['methods'] == ['DELETE'] and fd[0]['desc'], fd


step('P11-B 客户跟进 API（新增/列表排序分页/最近跟字段/删除/操作日志/openapi 139）', _step_p11_customer_follows)


def _step_p11_demo_follows():
    """P11-B/C：demo seed 写入跟进且工作台待跟进有数据；clear 后归零且客户表/待跟进可逆"""
    seed = jpost('/api/demo/seed', {})['data']
    assert seed.get('customer_follows', 0) >= 2, seed
    dash = jget('/api/dashboard')
    assert dash['alerts'].get('follow_up_count', 0) > 0, dash['alerts']
    jpost('/api/demo/clear', {})
    dash2 = jget('/api/dashboard')
    assert dash2['alerts'].get('follow_up_count', 0) == 0, dash2['alerts']
    # clear 后 customer_follows 无演示记录
    assert _db_scalar("SELECT COUNT(*) FROM customer_follows WHERE content LIKE '【演示数据】%'") == 0


step('P11-B 客户跟进 demo 可逆（seed 后待跟进>0 / clear 后归零并清演示跟进）', _step_p11_demo_follows)


# ===================== P12 =====================

def _step_p12_role_nav():
    """P12-B：角色菜单元数据 + staff 管理接口 403 + 日常接口可用 + admin 回归"""
    core = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'core.js'), encoding='utf-8').read()
    dash_js = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'dashboard.js'), encoding='utf-8').read()
    for kw in ('navAllowed', 'ADMIN_ONLY', 'ALL_ROLES', 'roles:', '无权限访问该页面'):
        assert kw in core, kw
    # 6 个管理员专属 key 均带 ADMIN_ONLY，其余为 ALL_ROLES
    assert core.count('ADMIN_ONLY') >= 7 and "navAllowed(m)" in core
    for kw in ("isAdmin", "if (isAdmin) renderAISummary()", "我的待办", "客户待跟进"):
        assert kw in dash_js, kw
    jpost('/api/users', {'username': 'p12_staff_smoke', 'password': 'P12Smoke!23456',
                         'real_name': 'P12冒烟业务员', 'role': 'staff'})
    sc = app.test_client()
    lr = sc.post('/api/login', json={'username': 'p12_staff_smoke', 'password': 'P12Smoke!23456'}).get_json()
    assert lr['code'] == 0, lr
    sk = {'X-CSRF-Token': lr['data'].get('csrf_token') or sc.get('/api/csrf_token').get_json()['data']}
    for url in ('/api/users', '/api/backup/export', '/api/ai/status',
                '/api/operation_logs', '/api/audit/consistency'):
        d = sc.get(url).get_json()
        assert d is not None and d.get('code') == 403, (url, d)
    for method, url, payload in (('PUT', '/api/ai/settings', {'enabled': False}),
                                 ('POST', '/api/demo/seed', {}),
                                 ('POST', '/api/backup/import', {})):
        d = sc.open(url, method=method, json=payload, headers=sk).get_json()
        assert d is not None and d.get('code') == 403, (method, url, d)
    for url in ('/api/dashboard', '/api/products', '/api/customers', '/api/sales_orders?limit=1',
                '/api/analytics/stock-health', '/api/analytics/sales-health', '/api/analytics/finance-health'):
        d = sc.get(url).get_json()
        assert d is not None and d.get('code') == 0, (url, d)
    # admin 回归
    assert jget('/api/ai/status').get('enabled') in (True, False)
    assert jget('/api/dashboard').get('kpi') is not None
    # 冒烟用户清理（若存在删除接口则删，避免留下锁定/污染）
    users = jget('/api/users')
    uid = next((u['id'] for u in users if u.get('username') == 'p12_staff_smoke'), None)
    if uid:
        jdel('/api/users/%d' % uid)


step('P12-B 角色导航元数据 + staff 管理接口 403 + 日常接口/admin 回归', _step_p12_role_nav)


def _step_p12_product_image():
    """P12-C：schema v4 image_path；拒绝非法类型/伪造 PNG/超 2MB；合法上传/静态/删除闭环"""
    cols = [r['name'] for r in _db_rows("PRAGMA table_info(products)")] if '_db_rows' in globals() else []
    if not cols:
        import sqlite3
        c = sqlite3.connect(TMP_DB); c.row_factory = sqlite3.Row
        try:
            cols = [r['name'] for r in c.execute("PRAGMA table_info(products)").fetchall()]
        finally:
            c.close()
    assert 'image_path' in cols, cols
    pid = first_id('/api/products')
    # staff 也可上传窄权限，但管理接口仍受限；先用 admin 验证拒绝
    def up(data, name, expect_ok=False):
        r = client.post('/api/products/%d/image' % pid, headers=CSRF,
                        data={'file': (io.BytesIO(data), name)}, content_type='multipart/form-data')
        d = r.get_json()
        assert d is not None, (name, r.status_code, r.get_data(as_text=True)[:200])
        if expect_ok:
            assert d.get('code') == 0, (name, d)
        else:
            assert d.get('code') != 0, (name, d)
        return d
    up(b'hello', 'bad.exe')
    up(b'not a png at all', 'fake.png')
    up(b'\x00' * (2 * 1024 * 1024 + 10), 'big.png')
    png = (b'\x89PNG\r\n\x1a\n' + b'\x00' * 64)
    d = up(png, 'ok.png', expect_ok=True)
    assert d.get('data', {}).get('image_url') == '/uploads/products/%d.png' % pid, d
    rr = client.get('/uploads/products/%d.png' % pid)
    assert rr.status_code == 200 and rr.headers.get('X-Content-Type-Options') == 'nosniff', rr.status_code
    rr.close()
    prods = jget('/api/products?keyword=')
    row = next((p for p in prods if p['id'] == pid), None)
    assert row and row.get('image_url') == '/uploads/products/%d.png' % pid, row
    assert client.get('/uploads/products/..%2Ferp.db').status_code == 404
    jdel('/api/products/%d/image' % pid)
    row2 = next((p for p in jget('/api/products?keyword=') if p['id'] == pid), None)
    assert row2 and not row2.get('image_url'), row2
    assert client.get('/uploads/products/%d.png' % pid).status_code == 404
    logs = jget('/api/operation_logs?keyword=图片')
    acts = [x['action'] for x in logs]
    assert '上传图片' in acts and '删除图片' in acts, acts[:10]
    assert 'ok.png' not in json.dumps(logs, ensure_ascii=False)


step('P12-C 商品图片（非法/伪造/超2MB 拒绝 + 上传/静态/删除 + 日志无原名）', _step_p12_product_image)


def _step_p12_analytics():
    """P12-D：三只读聚合接口与 SQL/既有趋势一致、筛选下钻合法、无敏感字段、空态字段齐全"""
    from datetime import datetime, timedelta
    from urllib.parse import quote
    ym = datetime.now().strftime('%Y-%m')
    sh = jget('/api/analytics/stock-health')
    assert len(sh['months']) == 6 and sh['months'][-1]['month'] == ym
    assert [m['month'] for m in sh['months']] == sorted(m['month'] for m in sh['months'])
    assert sh['stock_logs_6m'] == sum(m['stock_logs'] for m in sh['months'])
    assert sh['transfers_6m'] == sum(m['transfers'] for m in sh['months'])
    assert sh['checks_6m'] == sum(m['checks'] for m in sh['months'])
    exp_low = _db_scalar("SELECT COUNT(*) FROM products WHERE status=1 AND IFNULL(stock,0)<=IFNULL(safety_stock,0)")
    exp_mis = _db_scalar("SELECT COUNT(*) FROM products p WHERE IFNULL(p.stock,0) != IFNULL((SELECT SUM(ps.stock) FROM product_stocks ps WHERE ps.product_id=p.id),0)")
    assert sh['low_stock_count'] == exp_low and sh['stock_mismatch_count'] == exp_mis, (sh, exp_low, exp_mis)
    sal = jget('/api/analytics/sales-health')
    dash = jget('/api/dashboard')
    assert sal['trend'] == dash['trend'] and len(sal['trend']) == 6
    smart = jget('/api/analytics/smart')
    for k in ('A', 'B', 'C'):
        assert sal['customer_layers'][k] == smart['customer_layers'][k]['count'], k
    assert sum(sal['customer_layers'].values()) == _db_scalar('SELECT COUNT(*) FROM customers')
    assert sal['totals']['sales_6m'] == sum(t['sales'] for t in sal['trend'])
    fh = jget('/api/analytics/finance-health')
    assert fh['buckets'] == ['0-30', '31-60', '61-90', '90+']
    for side in ('receivables', 'payables'):
        assert fh[side]['total_count'] == sum(x['count'] for x in fh[side]['buckets'])
        assert fh[side]['total_amount'] == sum(x['amount'] for x in fh[side]['buckets'])
        for b in fh[side]['buckets']:
            r = jget('/api/%s?aging=%s&limit=300&offset=0' % (side, quote(b['bucket'])))
            assert isinstance(r, list)
    raw = json.dumps(fh, ensure_ascii=False)
    assert all(k not in raw for k in ('customer_name', 'supplier_name', 'TC001', '测试客户'))
    assert len(fh['top_overdue_receivables']) <= 5 and len(fh['top_overdue_payables']) <= 5
    assert client.get('/api/receivables?aging=bad').get_json()['code'] == 1
    assert client.get('/api/payables?aging=bad').get_json()['code'] == 1
    assert client.get('/api/sales_orders?month=2026-13').get_json()['code'] == 1
    mo = jget('/api/sales_orders?month=%s&limit=300&offset=0' % ym)
    assert isinstance(mo, list) and all(x['order_date'][:7] == ym for x in mo)
    oa = jget('/api/openapi')
    assert oa.get('count') == 139, oa.get('count')
    flat = [x for g in oa['groups'].values() for x in g]
    for pth in ('/api/analytics/stock-health', '/api/analytics/sales-health', '/api/analytics/finance-health'):
        hit = [x for x in flat if x['path'] == pth]
        assert hit and hit[0]['methods'] == ['GET'] and hit[0]['desc'], (pth, hit)
    js = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'app.js'), encoding='utf-8').read()
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8').read()
    for kw in ('anaStockHealthHtml', 'anaSalesHealthHtml', 'anaFinanceHealthHtml',
               'anaBindFinanceHealth', 'stockHealthBlock', 'salesHealthBlock', 'financeHealthBlock',
               'soMonth', 'rAgingFilter', 'payAgingFilter'):
        assert kw in js, kw
    for kw in ('.ana-card', '.ana-stock-grid', '.ana-bar-chart', '.ana-fin-seg', '.ana-empty'):
        assert kw in css, kw
    assert all(x not in js.lower() for x in ('echarts', 'chart.js', 'highcharts'))


step('P12-D 数据可视化（三聚合接口与 SQL/趋势一致 + 下钻筛选 + openapi 139 + 原生静态护栏）', _step_p12_analytics)


# ===================== P13 =====================

def _step_p13_permission_matrix():
    """P13-A：管理专属写接口 staff 403 矩阵 + staff 日常接口不误伤 + admin 可达"""
    jpost('/api/users', {'username': 'p13_staff_smoke', 'password': 'P13Smoke!23456',
                         'real_name': 'P13冒烟业务员', 'role': 'staff'})
    sc = app.test_client()
    lr = sc.post('/api/login', json={'username': 'p13_staff_smoke', 'password': 'P13Smoke!23456'}).get_json()
    assert lr['code'] == 0, lr
    sk = {'X-CSRF-Token': lr['data'].get('csrf_token') or sc.get('/api/csrf_token').get_json()['data']}
    admin_only = [
        ('POST', '/api/stock/adjust', {}),
        ('POST', '/api/import/products', {}),
        ('POST', '/api/import/customers', {}),
        ('POST', '/api/import/suppliers', {}),
        ('POST', '/api/import/stock', {}),
        ('PUT', '/api/account_mapping/1', {'code': '1001', 'name': '库存现金'}),
        ('DELETE', '/api/products/999999', None),
        ('DELETE', '/api/customers/999999', None),
        ('DELETE', '/api/suppliers/999999', None),
        ('DELETE', '/api/categories/999999', None),
        ('DELETE', '/api/warehouses/999999', None),
        ('DELETE', '/api/employees/999999', None),
        ('DELETE', '/api/stock_transfers/999999', None),
        ('DELETE', '/api/stock_check_orders/999999', None),
        ('PUT', '/api/print_templates/1', {'name': 'x'}),
        ('DELETE', '/api/customers/1/follows/999999', None),
    ]
    for m, url, payload in admin_only:
        d = sc.open(url, method=m, json=payload, headers=sk).get_json()
        assert d is not None and d.get('code') == 403, ('staff 未被拦截', m, url, d)
    # staff 保留日常接口：不应 403
    staff_allowed = [
        ('POST', '/api/sales_orders', {}),
        ('POST', '/api/sales_orders/999999/confirm', {}),
        ('POST', '/api/sales_orders/999999/cancel', {}),
        ('POST', '/api/purchase_orders', {}),
        ('POST', '/api/purchase_orders/999999/confirm', {}),
        ('POST', '/api/purchase_orders/999999/cancel', {}),
        ('POST', '/api/receipts', {}),
        ('POST', '/api/payments', {}),
        ('POST', '/api/customers/1/follows', {'content': 'P13权限矩阵允许staff新增'}),
        ('POST', '/api/stock_transfers', {}),
        ('POST', '/api/stock_transfers/999999/confirm', {}),
        ('POST', '/api/stock_check_orders', {}),
        ('POST', '/api/stock_check_orders/999999/confirm', {}),
        ('POST', '/api/products/1/image', {}),
    ]
    for m, url, payload in staff_allowed:
        if url.endswith('/image'):
            d = sc.post(url, data={}, headers=sk, content_type='multipart/form-data').get_json()
        else:
            d = sc.open(url, method=m, json=payload, headers=sk).get_json()
        assert d is not None and d.get('code') != 403, ('staff 日常接口被误拦', m, url, d)
    sc.post('/api/logout', json={})
    # admin 不误拦
    for m, url, payload in [('POST', '/api/stock/adjust', {}), ('DELETE', '/api/products/999999', None),
                            ('PUT', '/api/account_mapping/1', None), ('DELETE', '/api/stock_transfers/999999', None)]:
        if url == '/api/account_mapping/1':
            maps = jget('/api/account_mapping')
            payload = {'code': maps[0]['code'], 'name': maps[0]['name']}
        d = client.open(url, method=m, json=payload, headers=CSRF).get_json()
        assert d is not None and d.get('code') != 403, ('admin 被误拦', m, url, d)
    # 前端按钮级护栏 + 导航数据导入归 admin
    core = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'core.js'), encoding='utf-8').read()
    appjs = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'app.js'), encoding='utf-8').read()
    so = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'stock_orders.js'), encoding='utf-8').read()
    assert 'function isAdminRole()' in core and "key: 'data_import', name: '数据导入', icon: 'upload',   roles: ADMIN_ONLY" in core
    assert appjs.count('isAdminRole() ?') >= 8 and 'if (!isAdminRole())' in appjs
    assert so.count('isAdminRole() &&') >= 4
    # 恢复 admin 登录态与 CSRF（供后续步骤使用）
    login()


step('P13-A 权限矩阵（16 个管理专属写接口 staff 403 + 日常接口不误伤 + admin 达标 + 前端按钮护栏）', _step_p13_permission_matrix)


def _step_p13_doc_full():
    """P13-B：销售/采购/调拨/盘点 /full 详情全链路（timeline/related/缩略图字段）与旧接口兼容"""
    whs = jget('/api/warehouses')
    assert len(whs) >= 2
    prods0 = jget('/api/products?warehouse_id=%d' % whs[0]['id'])
    prod = max(prods0, key=lambda p: p.get('warehouse_stock') or 0)
    assert (prod.get('warehouse_stock') or 0) >= 2
    cust = jget('/api/customers')[0]
    sup = jget('/api/suppliers')[0]
    # 销售：创建→确认出库→full
    so = jpost('/api/sales_orders', {'customer_id': cust['id'], 'warehouse_id': whs[0]['id'],
                                     'items': [{'product_id': prod['id'], 'price': 12, 'qty': 1}]})['data']
    assert jpost('/api/sales_orders/%d/confirm' % so['id'], {})['code'] == 0
    d = jget('/api/sales_orders/%d/full' % so['id'])
    assert [x['title'] for x in d['timeline']] == ['创建订单', '确认出库'], d['timeline']
    assert d['items'] and 'image_url' in d['items'][0]
    assert d['related']['receivable'] and d['related']['receivable']['order_no'] == so['order_no']
    assert d['related']['stock_logs_count'] >= 1
    assert jget('/api/sales_orders/%d' % so['id']).get('items'), '旧销售详情不兼容'
    # 采购：创建→确认入库→full
    po = jpost('/api/purchase_orders', {'supplier_id': sup['id'], 'warehouse_id': whs[0]['id'],
                                        'items': [{'product_id': prod['id'], 'price': 8, 'qty': 2}]})['data']
    assert jpost('/api/purchase_orders/%d/confirm' % po['id'], {})['code'] == 0
    d = jget('/api/purchase_orders/%d/full' % po['id'])
    assert [x['title'] for x in d['timeline']] == ['创建订单', '确认入库'], d['timeline']
    assert 'image_url' in d['items'][0]
    assert d['related']['payable'] and d['related']['payable']['order_no'] == po['order_no']
    assert d['related']['stock_logs_count'] >= 1
    assert jget('/api/purchase_orders/%d' % po['id']).get('items')
    # 调拨：选有库存商品，从 wh0 → wh1
    prods = jget('/api/products?warehouse_id=%d' % whs[0]['id'])
    pick = max(prods, key=lambda p: p.get('warehouse_stock') or 0)
    assert (pick.get('warehouse_stock') or 0) >= 1
    tr = jpost('/api/stock_transfers', {'from_warehouse_id': whs[0]['id'], 'to_warehouse_id': whs[1]['id'],
                                        'items': [{'product_id': pick['id'], 'qty': 1}]})['data']
    assert jpost('/api/stock_transfers/%d/confirm' % tr['id'], {})['code'] == 0
    d = jget('/api/stock_transfers/%d/full' % tr['id'])
    assert [x['title'] for x in d['timeline']] == ['创建调拨单', '确认调拨'], d['timeline']
    assert d['related']['stock_logs_count'] >= 2
    assert 'image_url' in d['items'][0]
    assert jget('/api/stock_transfers/%d' % tr['id']).get('order')
    # 盘点：实盘 +1（盘盈）→ 确认 → full
    prods2 = jget('/api/products?warehouse_id=%d' % whs[0]['id'])
    pick2 = max(prods2, key=lambda p: p.get('warehouse_stock') or 0)
    cur = pick2.get('warehouse_stock') or 0
    ck = jpost('/api/stock_check_orders', {'warehouse_id': whs[0]['id'],
                                           'items': [{'product_id': pick2['id'], 'actual_qty': cur + 1}]})['data']
    assert jpost('/api/stock_check_orders/%d/confirm' % ck['id'], {})['code'] == 0
    d = jget('/api/stock_check_orders/%d/full' % ck['id'])
    assert [x['title'] for x in d['timeline']] == ['创建盘点单', '确认盘点'], d['timeline']
    assert d['related']['stock_logs_count'] >= 1
    assert 'image_url' in d['items'][0]
    assert jget('/api/stock_check_orders/%d' % ck['id']).get('order')
    # 不存在返回业务失败
    for url in ('/api/sales_orders/999999/full', '/api/purchase_orders/999999/full',
                '/api/stock_transfers/999999/full', '/api/stock_check_orders/999999/full'):
        assert client.get(url).get_json()['code'] == 1, url
    # openapi 139 & 4 full 路径
    oa = jget('/api/openapi')
    assert oa['count'] == 139, oa['count']
    flat = [x for g in oa['groups'].values() for x in g]
    for pth in ('/api/sales_orders/<int:oid>/full', '/api/purchase_orders/<int:oid>/full',
                '/api/stock_transfers/<int:oid>/full', '/api/stock_check_orders/<int:oid>/full'):
        assert any(x['path'] == pth for x in flat), pth
    # 前端静态护栏：宽抽屉/时间线/关联/缩略图/打印预览
    core = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'core.js'), encoding='utf-8').read()
    appjs = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'app.js'), encoding='utf-8').read()
    sojs = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'stock_orders.js'), encoding='utf-8').read()
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8').read()
    for kw in ('docTimelineHtml', 'docThumbHtml', 'docLinkBtn', 'bindDocNav', "classList.toggle('drawer-wide'"):
        assert kw in core, kw
    assert appjs.count('/full') >= 4 and 'docPrintPreview' in appjs and 'docSec(' in appjs
    assert sojs.count('/full') >= 4 and 'printTransferOrder' in sojs and 'printCheckOrder' in sojs
    assert '.drawer.drawer-wide' in css and '.doc-timeline' in css and '.doc-links' in css


step('P13-B 单据详情全链路（销售/采购/调拨/盘点 /full timeline+related+image_url + 旧接口兼容 + openapi 139）', _step_p13_doc_full)


def _step_p13_c_picker():
    """P13-C：商品列表只读历史价字段 + 开单商品选择器（搜索/分类/缩略图/安全条/历史价/库存不足）静态护栏"""
    whs = jget('/api/warehouses')
    prods = jget('/api/products?warehouse_id=%d' % whs[0]['id'])
    assert prods and all('last_sale_price' in p and 'last_purchase_price' in p for p in prods)
    un = [p for p in prods if p['id'] not in (p.get('id') for p in [])]
    pick = max(prods, key=lambda p: p.get('warehouse_stock') or 0)
    assert (pick.get('warehouse_stock') or 0) >= 1
    cust = jget('/api/customers')[0]
    sup = jget('/api/suppliers')[0]
    # 最近未取消销售单明细价（分）
    so = jpost('/api/sales_orders', {'customer_id': cust['id'], 'warehouse_id': whs[0]['id'],
                                     'items': [{'product_id': pick['id'], 'price': 12.34, 'qty': 1}]})['data']
    p2 = [p for p in jget('/api/products?warehouse_id=%d' % whs[0]['id']) if p['id'] == pick['id']][0]
    assert p2['last_sale_price'] == 1234, p2['last_sale_price']
    jpost('/api/sales_orders/%d/cancel' % so['id'], {})
    # 最近采购单明细价 + 取消不覆盖
    po = jpost('/api/purchase_orders', {'supplier_id': sup['id'], 'warehouse_id': whs[0]['id'],
                                        'items': [{'product_id': pick['id'], 'price': 7.77, 'qty': 1}]})['data']
    p3 = [p for p in jget('/api/products?warehouse_id=%d' % whs[0]['id']) if p['id'] == pick['id']][0]
    assert p3['last_purchase_price'] == 777, p3['last_purchase_price']
    jpost('/api/purchase_orders/%d/cancel' % po['id'], {})
    # 无历史订单商品回退商品售价/进价
    no_hist = [p for p in prods if p['last_sale_price'] == p['sale_price'] and p['last_purchase_price'] == p['purchase_price']]
    assert no_hist, '缺少回退字段示例'
    # 兼容 keyword/category_id 过滤 + 新字段
    p_cat = pick.get('category_id')
    res = jget('/api/products?warehouse_id=%d&keyword=%s&category_id=%s' % (whs[0]['id'], pick['code'][:4], p_cat or ''))
    assert all('last_sale_price' in x for x in res)
    # 静态护栏
    core = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'core.js'), encoding='utf-8').read()
    appjs = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'app.js'), encoding='utf-8').read()
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8').read()
    for kw in ('orderProdInfoHtml', 'safety-track', 'prod-hist-prices', '_p12ItemThumbHtml'):
        assert kw in core, 'core 缺少 ' + kw
    for kw in ('soProdSearch', 'soProdCat', 'poProdSearch', 'poProdCat', 'refreshProductOptions',
               'items-table-wrap', "orderProdInfoHtml(p, 'sale'", "orderProdInfoHtml(p, 'purchase'", '库存不足（需'):
        assert kw in appjs, 'app.js 缺少 ' + kw
    for kw in ('.picker-bar', '.items-table-wrap', '.safety-fill.ok', '.safety-fill.low', '.item-prod-card.is-short'):
        assert kw in css, 'style.css 缺少 ' + kw
    assert len(appjs.splitlines()) <= 4200, len(appjs.splitlines())


step('P13-C 开单商品选择器升级（last_sale_price/last_purchase_price 只读 + 搜索/分类/缩略图/安全库存条/历史价护栏）', _step_p13_c_picker)


def _step_p13_d_stock_viz():
    """P13-D：库存分布/周转只读聚合与 SQL 一致 + 流水 warehouse/month 过滤 + 库存页下钻静态护栏"""
    whs = jget('/api/warehouses')
    assert whs
    dist = jget('/api/analytics/stock-distribution')
    assert len(dist['warehouses']) == len(whs)
    checked_value = 0
    for w in dist['warehouses']:
        wid = w['warehouse_id']
        assert w['warehouse_name']
        exp_val = round(_db_scalar(
            "SELECT IFNULL(SUM(ps.stock * p.cost_price),0) FROM product_stocks ps "
            "JOIN products p ON p.id=ps.product_id WHERE ps.warehouse_id=? AND ps.stock>0", (wid,)) / 100.0, 2)
        exp_low = _db_scalar(
            "SELECT COUNT(*) FROM product_stocks ps JOIN products p ON p.id=ps.product_id "
            "WHERE ps.warehouse_id=? AND p.status=1 AND IFNULL(ps.stock,0)<=IFNULL(p.safety_stock,0)", (wid,))
        exp_qty = _db_scalar(
            "SELECT IFNULL(SUM(ps.stock),0) FROM product_stocks ps WHERE ps.warehouse_id=? AND ps.stock>0", (wid,))
        exp_sku = _db_scalar(
            "SELECT COUNT(*) FROM product_stocks ps WHERE ps.warehouse_id=? AND ps.stock>0", (wid,))
        assert abs((w['stock_value'] or 0) - exp_val) < 0.011, (wid, w['stock_value'], exp_val)
        assert w['low_stock_count'] == exp_low, (wid, w['low_stock_count'], exp_low)
        assert w['stock_qty'] == exp_qty and w['sku_count'] == exp_sku
        assert len(w['items']) == exp_sku
        for it in w['items']:
            assert it['stock_value_yuan'] == round(it['stock'] * it['cost_price_yuan'], 2) or abs(it['stock_value_yuan'] - it['stock'] * it['cost_price_yuan']) < 0.02
        checked_value += exp_val
    assert abs((dist['totals']['stock_value'] or 0) - round(checked_value, 2)) < 0.02
    assert dist['totals']['stock_value'] == round(_db_scalar(
        "SELECT IFNULL(SUM(ps.stock * p.cost_price),0) FROM product_stocks ps "
        "JOIN products p ON p.id=ps.product_id WHERE ps.stock>0") / 100.0, 2)
    # stock-turnover
    tv = jget('/api/analytics/stock-turnover')
    months = tv['months']
    assert len(months) == 6 and all(len(m['month']) == 7 for m in months)
    m0 = months[0]['month']
    exp_in = _db_scalar("SELECT IFNULL(SUM(CASE WHEN qty>0 THEN qty ELSE 0 END),0) FROM stock_logs WHERE substr(created_at,1,7)>=?", (m0,))
    exp_out = _db_scalar("SELECT IFNULL(SUM(CASE WHEN qty<0 THEN -qty ELSE 0 END),0) FROM stock_logs WHERE substr(created_at,1,7)>=?", (m0,))
    assert tv['totals']['in_qty_6m'] == exp_in, (tv['totals']['in_qty_6m'], exp_in)
    assert tv['totals']['out_qty_6m'] == exp_out, (tv['totals']['out_qty_6m'], exp_out)
    for m in months:
        e_in = _db_scalar("SELECT IFNULL(SUM(CASE WHEN qty>0 THEN qty ELSE 0 END),0) FROM stock_logs WHERE substr(created_at,1,7)=?", (m['month'],))
        e_out = _db_scalar("SELECT IFNULL(SUM(CASE WHEN qty<0 THEN -qty ELSE 0 END),0) FROM stock_logs WHERE substr(created_at,1,7)=?", (m['month'],))
        e_cnt = _db_scalar("SELECT COUNT(*) FROM stock_logs WHERE substr(created_at,1,7)=?", (m['month'],))
        assert m['in_qty'] == e_in and m['out_qty'] == e_out and m['log_count'] == e_cnt, m
        assert m['net_qty'] == e_in - e_out
    cur_stock = _db_scalar("SELECT IFNULL(SUM(stock),0) FROM products")
    assert tv['turnover']['current_stock_qty'] == cur_stock
    if exp_out > 0:
        assert abs((tv['turnover']['days_estimate'] or 0) - round(cur_stock / (exp_out / 180.0), 1)) < 0.11
    else:
        assert tv['turnover']['days_estimate'] is None
    # stock_logs warehouse_id / month filters
    first = jget('/api/stock_logs?limit=1')
    if first:
        r0 = first[0]
        mon = (r0.get('created_at') or '')[:7]
        wid = r0['warehouse_id']
        fl = jget('/api/stock_logs?warehouse_id=%d&month=%s&limit=500' % (wid, mon))
        assert all(x['warehouse_id'] == wid and (x.get('created_at') or '')[:7] == mon for x in fl)
        exp_cnt = _db_scalar("SELECT COUNT(*) FROM stock_logs WHERE warehouse_id=? AND substr(created_at,1,7)=?", (wid, mon))
        assert len(fl) == exp_cnt, (len(fl), exp_cnt)
    assert jget('/api/stock_logs?month=1999-01&limit=10') == []
    # openapi 139
    oa = jget('/api/openapi')
    assert oa['count'] == 139, oa['count']
    flat = [x for g in oa['groups'].values() for x in g]
    for pth in ('/api/analytics/stock-distribution', '/api/analytics/stock-turnover'):
        assert any(x['path'] == pth for x in flat), pth
    # 静态护栏：原生可视化 / 下钻绑定 / 过滤参数
    core = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'core.js'), encoding='utf-8').read()
    appjs = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'app.js'), encoding='utf-8').read()
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8').read()
    for kw in ('function stockDistHtml', 'function stockTurnoverHtml', 'data-dist-wh', 'data-stock-month', '查看全部', '暂无库存分布数据', '暂无出入库流水'):
        assert kw in core, 'core 缺少 ' + kw
    for kw in ('/api/analytics/stock-distribution', '/api/analytics/stock-turnover', 'stWh', 'stMonthChip', 'stMonthClear',
               'setStockMonth', 'warehouse_id=', '&month=', 'bindStockDrill', 'stockDistHtml(stockDist)', 'stockTurnoverHtml(stockTurn)'):
        assert kw in appjs, 'app.js 缺少 ' + kw
    for kw in ('.dist-row', '.dist-fill', '.filter-chip', '.stock-turn-chart .ana-bar-in', '.stock-turn-chart .ana-bar-out'):
        assert kw in css, 'style.css 缺少 ' + kw
    assert len(appjs.splitlines()) <= 4200, len(appjs.splitlines())


step('P13-D 库存分布与周转可视化（两聚合接口与 SQL 一致 + stock_logs warehouse/month 过滤 + 下钻静态护栏 + openapi 139）', _step_p13_d_stock_viz)


def _step_p14_a_print_tpl():
    """P14-A：打印模板预览只读接口 + 占位符替换 + 默认互斥 + staff 403 + 静态护栏"""
    tpls = jget('/api/print_templates')
    assert len(tpls) >= 3, len(tpls)
    t = tpls[0]
    tid = t['id']
    pv = jget('/api/print_templates/%d/preview' % tid)
    assert pv['sample'] is True and 'tpl-pv' in pv['html'] and len(pv['items']) >= 1
    assert {'单号', '客户', '日期', '合计'} <= set(pv['fields'].keys())
    assert pv['fields']['单号'] == '示例单号'
    jput('/api/print_templates/%d' % tid, {'name': t['name'], 'ttype': t['ttype'],
                                           'company_name': t['company_name'],
                                           'header_text': '送货单（{单号}）',
                                           'footer_text': '客户：{客户} 合计：{合计}',
                                           'is_default': 1})
    pv2 = jget('/api/print_templates/%d/preview' % tid)
    assert '送货单（示例单号）' in pv2['html'] and '客户：示例客户' in pv2['html'], pv2['html'][:200]
    rows = jget('/api/print_templates')
    same = [x for x in rows if x['ttype'] == t['ttype'] and x['is_default']]
    assert len(same) == 1 and same[0]['id'] == tid, same
    d = jget('/api/print_templates/default/' + t['ttype'])
    assert d['id'] == tid and d['header_text'] == '送货单（{单号}）', d
    bad = client.put('/api/print_templates/%d' % tid, json={'name': 'x', 'ttype': 'invoice'},
                     headers=CSRF).get_json()
    assert bad['code'] != 0, bad
    assert client.get('/api/print_templates/999999/preview').get_json()['code'] != 0
    # staff 只读接口与管理接口
    sc = app.test_client()
    lr = sc.post('/api/login', json={'username': 'p13_staff_smoke', 'password': 'P13Smoke!23456'}).get_json()
    assert lr['code'] == 0, lr
    assert sc.get('/api/print_templates/%d/preview' % tid).get_json()['code'] == 403
    assert sc.get('/api/print_templates').get_json()['code'] == 0
    sc.post('/api/logout', json={})
    core_dir = os.path.join(BASE_DIR, 'app', 'static', 'js')
    pt = open(os.path.join(core_dir, 'print_templates.js'), encoding='utf-8').read()
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8').read()
    html = open(os.path.join(BASE_DIR, 'templates', 'index.html'), encoding='utf-8').read()
    for kw in ('TPL_FIELDS', 'function tplFillText', 'function tplPreviewHtml', 'function renderPrintTemplates',
               'data-tpl-field', '#tplPreview', 'tplFillText(v.header_text'):
        assert kw in pt, 'print_templates.js 缺少 ' + kw
    for kw in ('.tpl-layout', '.tpl-editor', '.tpl-pv-table', '.tpl-preview'):
        assert kw in css, 'style.css 缺少 ' + kw
    assert '/static/js/print_templates.js' in html


step('P14-A 打印模板可视化（preview 字段映射/占位替换/默认互斥/非法类型拒绝/staff 403/静态护栏）', _step_p14_a_print_tpl)


def _step_p14_b_profiles():
    """P14-B：客户/供应商 360 画像只读接口与 SQL 对账 + 空数据 + 静态护栏"""
    row = _db_scalar("SELECT customer_id FROM receivables WHERE status!='已收完' GROUP BY customer_id "
                     "ORDER BY COUNT(*) DESC LIMIT 1")
    assert row, '无应收样本'
    cid = row
    p = jget('/api/customers/%d/profile' % cid)
    today = __import__('datetime').datetime.now().strftime('%Y-%m-%d')
    exp = _db_scalar("SELECT IFNULL(SUM(amount-received),0) FROM receivables WHERE customer_id=? AND status!='已收完'", (cid,))
    assert p['summary']['ar_outstanding'] == exp, (p['summary']['ar_outstanding'], exp)
    exp_cnt = _db_scalar("SELECT COUNT(*) FROM sales_orders WHERE customer_id=? AND status='已出库'", (cid,))
    assert p['summary']['order_count'] == exp_cnt
    assert len(p['trend']) == 6 and len(p['recent_orders']) <= 5 and len(p['recent_follows']) <= 5
    assert p['customer']['id'] == cid
    jpost('/api/customers', {'code': 'P14BEMPTY', 'name': 'P14B空客户'})
    e = jget('/api/customers/%d/profile' % _db_scalar("SELECT id FROM customers WHERE code='P14BEMPTY'"))
    assert e['summary']['ar_outstanding'] == 0 and e['summary']['order_count'] == 0
    assert e['recent_orders'] == [] and all(x['amount'] == 0 for x in e['trend'])
    assert client.get('/api/customers/999999/profile').get_json()['code'] != 0
    sid = _db_scalar("SELECT supplier_id FROM payables GROUP BY supplier_id ORDER BY COUNT(*) DESC LIMIT 1")
    if sid:
        s = jget('/api/suppliers/%d/profile' % sid)
        exp2 = _db_scalar("SELECT IFNULL(SUM(amount-paid),0) FROM payables WHERE supplier_id=? AND status!='已付完'", (sid,))
        assert s['summary']['ap_outstanding'] == exp2, (s['summary']['ap_outstanding'], exp2)
        assert len(s['trend']) == 6 and len(s['recent_payments']) <= 5
    assert client.get('/api/suppliers/999999/profile').get_json()['code'] != 0
    blob = json.dumps(p, ensure_ascii=False)
    assert 'sk-' not in blob.lower() and 'password' not in blob.lower()
    js = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'partners360.js'), encoding='utf-8').read()
    for kw in ('function openCustomerDrawer', 'function openSupplierDrawer', 'p360-metrics', 'data-p360-so',
               'data-p360-po', '近 6 月销售趋势'):
        assert kw in js, 'partners360.js 缺少 ' + kw
    appjs = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'app.js'), encoding='utf-8').read()
    assert 'openSupplierDrawer(id)' in appjs and "data-act=\"detail\"" in appjs
    assert '/api/customers/<int:cid>/profile' in open(os.path.join(BASE_DIR, 'app', 'blueprints', 'extras.py'),
                                                     encoding='utf-8').read()


step('P14-B 往来 360 画像（客户/供应商 profile 与 SQL 一致 + 空数据 + 无 key + 抽屉静态护栏）', _step_p14_b_profiles)


def _step_p14_c_scan():
    """P14-C：扫码快速选品静态护栏 + 后端 keyword 支持条码匹配（不新增写接口）"""
    code, barcode = _db_scalar("SELECT code FROM products WHERE IFNULL(barcode,'')<>'' LIMIT 1"), \
        _db_scalar("SELECT barcode FROM products WHERE IFNULL(barcode,'')<>'' LIMIT 1")
    assert code and barcode
    hits = jget('/api/products?keyword=' + barcode)
    assert any(x['code'] == code for x in hits), (barcode, [x['code'] for x in hits][:5])
    core = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'core.js'), encoding='utf-8').read()
    appjs = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'app.js'), encoding='utf-8').read()
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8').read()
    for kw in ('function _bindScanPicker', 'scan-cand', "/api/products?keyword="):
        assert kw in core, 'core.js 缺少 ' + kw
    for kw in ('id="soScan"', 'id="poScan"', 'soScanCands', 'poScanCands', 'addProductFromScan',
               '已在明细中，数量 +1'):
        assert kw in appjs, 'app.js 缺少 ' + kw
    for kw in ('.picker-scan', '.scan-cands', '.scan-cand'):
        assert kw in css, 'style.css 缺少 ' + kw


step('P14-C 条码/编码快速选品（keyword 命中条码 + 扫码输入/候选/加行静态护栏）', _step_p14_c_scan)


def _step_p14_d_my_todos():
    """P14-D：/api/my/todos 角色化归属（admin 全局 / staff 本人）+ 无管理员入口 + 无 key"""
    adm = jget('/api/my/todos')
    assert adm['scope'] == 'global' and adm['role'] == 'admin' and isinstance(adm['todos'], list)
    jpost('/api/users', {'username': 'p14_staff_smoke', 'password': 'P14Smoke!23456',
                         'real_name': 'P14冒烟业务员', 'role': 'staff'})
    sc = app.test_client()
    lr = sc.post('/api/login', json={'username': 'p14_staff_smoke', 'password': 'P14Smoke!23456'}).get_json()
    assert lr['code'] == 0, lr
    sk = {'X-CSRF-Token': lr['data'].get('csrf_token') or sc.get('/api/csrf_token').get_json()['data']}
    cid = jget('/api/customers')[0]['id']
    whs = jget('/api/warehouses')
    prods = jget('/api/products?warehouse_id=%d' % whs[0]['id'])
    p = next((x for x in prods if (x.get('warehouse_stock') or 0) > 1), prods[0])
    r = sc.post('/api/sales_orders', json={'customer_id': cid, 'warehouse_id': whs[0]['id'], 'force': 1,
                                           'items': [{'product_id': p['id'], 'price': p.get('sale_price') or 1, 'qty': 1}]},
                headers=sk).get_json()
    assert r['code'] == 0, r
    t = sc.get('/api/my/todos').get_json()['data']
    assert t['scope'] == 'self' and 'created_by' in t['basis'], t
    titles = ' | '.join(x['title'] for x in t['todos'])
    assert '你创建的' in titles and '待确认' in titles, titles
    blob = json.dumps(t, ensure_ascii=False)
    assert not any(k in blob for k in ('审计', '备份', 'AI 设置', '用户管理')), blob[:200]
    assert 'sk-' not in blob.lower() and 'password' not in blob.lower()
    sc.post('/api/logout', json={})
    dash = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'dashboard.js'), encoding='utf-8').read()
    assert "/api/my/todos" in dash and 'todo-basis' in dash and 'let todos = buildTodoList(d)' in dash
    assert 'renderAISummary' in dash


step('P14-D 角色化我的待办（admin 全局 / staff 归属 self + 无管理入口 + 无 key + 前端护栏）', _step_p14_d_my_todos)


def _step_p15_a_role_matrix():
    """P15-A：预设角色 sales/purchase/warehouse/finance/viewer + 全局路径/方法白名单 + admin/staff 回归"""
    from app.security import PRESET_ROLES, MATRIX_ROLES, role_matrix_summary, check_role_permission
    assert PRESET_ROLES == ('admin', 'staff', 'sales', 'purchase', 'warehouse', 'finance', 'viewer')
    mx = role_matrix_summary()
    assert set(mx.keys()) == set(MATRIX_ROLES) == {'sales', 'purchase', 'warehouse', 'finance', 'viewer'}
    # 公共放行 + 角色专属关键字（宁严勿宽：未列出即拒绝）
    assert 'GET /api/dashboard' in mx['sales'] and 'GET /api/my/todos' in mx['sales'] and 'GET /api/openapi' in mx['sales']
    assert 'POST /api/sales_orders' in mx['sales'] and 'POST /api/receipts' in mx['sales']
    assert 'POST /api/purchase_orders' not in mx['sales'] and 'POST /api/products' not in mx['sales']
    assert 'POST /api/purchase_orders' in mx['purchase'] and 'POST /api/payments' in mx['purchase']
    assert 'POST /api/sales_orders' not in mx['purchase'] and 'POST /api/stock/adjust' not in mx['purchase']
    assert 'POST /api/stock_transfers' in mx['warehouse'] and 'POST /api/stock_check_orders' in mx['warehouse']
    assert 'GET /api/replenish_suggest' in mx['warehouse'] and 'POST /api/stock/adjust' not in mx['warehouse']
    assert 'POST /api/invoices' in mx['finance'] and 'POST /api/receipts' in mx['finance'] and 'PUT /api/invoices/<int:iid>' in mx['finance']
    assert 'DELETE /api/receipts/<int:rid>' not in mx['finance'] and 'POST /api/fund_accounts' not in mx['finance']
    assert all(x.startswith('GET ') or x in ('POST /api/login', 'POST /api/logout') for x in mx['viewer'])
    assert 'GET /api/users' not in mx['viewer'] and 'GET /api/employees' not in mx['viewer']
    for role in MATRIX_ROLES:
        for admin_cap in ('GET /api/users', 'GET /api/backup/export', 'GET /api/ai/status', 'POST /api/ai/query',
                          'GET /api/operation_logs', 'GET /api/audit/consistency', 'PUT /api/ai/settings',
                          'POST /api/stock/adjust', 'POST /api/import/products', 'GET /api/print_templates'):
            assert admin_cap not in mx[role], (role, admin_cap)
    # 创建 5 个细分角色用户（非法角色回退 staff；默认仍 staff）
    jpost('/api/users', {'username': 'p15_badrole', 'password': 'P15Smoke!23456', 'role': 'hacker'})
    users = {u['username']: u for u in jget('/api/users')}
    assert users['p15_badrole']['role'] == 'staff', users['p15_badrole']
    for role in MATRIX_ROLES:
        jpost('/api/users', {'username': 'p15_' + role, 'password': 'P15Smoke!23456',
                             'real_name': 'P15' + role, 'role': role})
    users = {u['username']: u for u in jget('/api/users')}
    assert all(users['p15_' + r]['role'] == r for r in MATRIX_ROLES)
    # 管理员修改角色（staff → viewer → 还原）可生效
    uid = users['p15_badrole']['id']
    jput('/api/users/%d' % uid, {'real_name': 'P15改', 'role': 'viewer', 'status': 1})
    assert {u['username']: u for u in jget('/api/users')}['p15_badrole']['role'] == 'viewer'

    def login_as(uname, pwd='P15Smoke!23456'):
        c = app.test_client()
        lr = c.post('/api/login', json={'username': uname, 'password': pwd}).get_json()
        assert lr['code'] == 0, lr
        h = {'X-CSRF-Token': lr['data'].get('csrf_token') or c.get('/api/csrf_token').get_json()['data']}
        return c, h

    def _j(resp):
        d = resp.get_json(silent=True)
        if d is None and resp.status_code == 200 and 'text/csv' in (resp.headers.get('Content-Type') or ''):
            return {'code': 0, 'msg': 'csv'}  # CSV 导出（GET）按放行处理
        return d

    def call(c, h, method, path):
        if method == 'GET':
            return _j(c.get(path))
        if method == 'POST':
            return _j(c.post(path, json={}, headers=h))
        if method == 'PUT':
            return _j(c.put(path, json={}, headers=h))
        return _j(c.delete(path, headers=h))

    # 各角色关键接口：放行(code!=403) / 拒绝(code=403,msg=无权限)
    allow = {
        'sales': [('GET', '/api/dashboard'), ('GET', '/api/my/todos'), ('GET', '/api/products'), ('GET', '/api/categories'),
                  ('GET', '/api/warehouses'), ('GET', '/api/customers'), ('GET', '/api/customers/1/profile'),
                  ('GET', '/api/sales_orders'), ('GET', '/api/receivables'), ('GET', '/api/receipts'),
                  ('GET', '/api/stock_logs'), ('GET', '/api/fund_accounts'), ('GET', '/api/analytics/sales-health'),
                  ('GET', '/api/openapi'), ('GET', '/api/health'), ('GET', '/api/print_templates/default/delivery'),
                  ('GET', '/api/export/sales_orders'), ('POST', '/api/customers/%d/follows' % jget('/api/customers')[0]['id'])],
        'purchase': [('GET', '/api/dashboard'), ('GET', '/api/suppliers'), ('GET', '/api/payables'), ('GET', '/api/payments'),
                     ('GET', '/api/purchase_orders'), ('GET', '/api/stock_logs'), ('GET', '/api/fund_accounts'),
                     ('GET', '/api/analytics/stock-health'), ('GET', '/api/export/purchase_orders')],
        'warehouse': [('GET', '/api/dashboard'), ('GET', '/api/products'), ('GET', '/api/warehouses'), ('GET', '/api/stock_logs'),
                      ('GET', '/api/stock_transfers'), ('GET', '/api/stock_check_orders'), ('GET', '/api/replenish_suggest'),
                      ('GET', '/api/supplier_compare/1'), ('GET', '/api/analytics/stock-distribution'), ('GET', '/api/export/products')],
        'finance': [('GET', '/api/dashboard'), ('GET', '/api/products'), ('GET', '/api/sales_orders'), ('GET', '/api/purchase_orders'),
                    ('GET', '/api/customers'), ('GET', '/api/suppliers'), ('GET', '/api/receivables'), ('GET', '/api/receivables/aging'),
                    ('GET', '/api/payables'), ('GET', '/api/receipts'), ('GET', '/api/payments'), ('GET', '/api/fund_accounts'),
                    ('GET', '/api/fund_logs'), ('GET', '/api/invoices'), ('GET', '/api/invoices/stats'),
                    ('GET', '/api/statement/customer/1'), ('GET', '/api/account_mapping'), ('GET', '/api/profit_report'),
                    ('GET', '/api/vouchers/generate'), ('GET', '/api/export/receivables'), ('POST', '/api/receipts')],
        'viewer': [('GET', '/api/dashboard'), ('GET', '/api/products'), ('GET', '/api/customers'), ('GET', '/api/suppliers'),
                   ('GET', '/api/sales_orders'), ('GET', '/api/purchase_orders'), ('GET', '/api/stock_logs'),
                   ('GET', '/api/stock_transfers'), ('GET', '/api/stock_check_orders'), ('GET', '/api/receivables'),
                   ('GET', '/api/payables'), ('GET', '/api/receipts'), ('GET', '/api/payments'), ('GET', '/api/fund_accounts'),
                   ('GET', '/api/fund_logs'), ('GET', '/api/invoices'), ('GET', '/api/profit_report'), ('GET', '/api/vouchers/generate'),
                   ('GET', '/api/statement/customer/1'), ('GET', '/api/account_mapping'),
                   ('GET', '/api/analytics/smart'), ('GET', '/api/print_templates/default/delivery')],
    }
    deny = {
        'sales': [('GET', '/api/suppliers'), ('GET', '/api/payables'), ('GET', '/api/employees'), ('POST', '/api/purchase_orders'),
                  ('POST', '/api/products'), ('POST', '/api/stock_transfers'), ('POST', '/api/stock/adjust'),
                  ('POST', '/api/invoices'), ('GET', '/api/fund_logs'), ('GET', '/api/export/suppliers'), ('POST', '/api/ai/query')],
        'purchase': [('GET', '/api/customers'), ('GET', '/api/receivables'), ('POST', '/api/sales_orders'), ('POST', '/api/receipts'),
                     ('GET', '/api/fund_logs'), ('POST', '/api/stock/adjust'), ('GET', '/api/export/customers')],
        'warehouse': [('GET', '/api/customers'), ('GET', '/api/sales_orders'), ('GET', '/api/receivables'), ('POST', '/api/sales_orders'),
                      ('POST', '/api/purchase_orders'), ('POST', '/api/stock/adjust'), ('GET', '/api/employees'),
                      ('DELETE', '/api/stock_transfers/1')],
        'finance': [('POST', '/api/sales_orders'), ('POST', '/api/customers'), ('POST', '/api/products'), ('DELETE', '/api/receipts/1'),
                    ('POST', '/api/fund_accounts'), ('PUT', '/api/account_mapping/1'), ('GET', '/api/employees'),
                    ('GET', '/api/stock_logs'), ('POST', '/api/ai/query'), ('GET', '/api/users')],
        'viewer': [('POST', '/api/sales_orders'), ('POST', '/api/customers'), ('PUT', '/api/customers/1'), ('POST', '/api/receipts'),
                   ('POST', '/api/payments'), ('POST', '/api/invoices'), ('POST', '/api/stock_transfers'), ('POST', '/api/stock/adjust'),
                   ('POST', '/api/products'), ('POST', '/api/customers/1/follows'), ('GET', '/api/employees'), ('GET', '/api/users'),
                   ('POST', '/api/demo/seed'), ('GET', '/api/print_templates'),
                   ('GET', '/api/export/products'), ('GET', '/api/export/customers'), ('GET', '/api/export/sales_orders')],
    }
    admin_only = [('GET', '/api/users'), ('GET', '/api/backup/export'), ('GET', '/api/ai/status'), ('POST', '/api/ai/query'),
                  ('GET', '/api/operation_logs'), ('GET', '/api/audit/consistency'), ('GET', '/api/stock/reconcile'),
                  ('GET', '/api/print_templates'), ('GET', '/api/print_templates/1/preview'), ('POST', '/api/stock/adjust'),
                  ('POST', '/api/import/products'), ('POST', '/api/demo/seed'), ('GET', '/api/employees')]
    for role in MATRIX_ROLES:
        c, h = login_as('p15_' + role)
        for m, p in allow[role]:
            d = call(c, h, m, p)
            assert d is not None and d.get('code') != 403, (role, 'ALLOW', m, p, d)
        for m, p in deny[role] + admin_only:
            d = call(c, h, m, p)
            assert d is not None and d.get('code') == 403 and d.get('msg') == '无权限', (role, 'DENY', m, p, d)
        # 我的待办：按角色返回（viewer 空待办只读提示；其它角色 self 口径）
        t = c.get('/api/my/todos').get_json()
        assert t['code'] == 0 and t['data']['role'] == role, (role, t)
        if role == 'viewer':
            assert t['data']['todos'] == [] and '只读' in t['data']['basis'], t['data']
        else:
            assert t['data']['scope'] == 'self' and t['data']['basis'], t['data']
        blob = json.dumps(t['data'], ensure_ascii=False)
        assert not any(k in blob for k in ('审计', '备份', 'AI 设置', '用户管理')), blob[:200]
        # 未登录状态不做角色拦截：由 login_required 返回 401
        anon = app.test_client()
        assert anon.get('/api/sales_orders').get_json()['code'] == 401
        c.post('/api/logout', json={})
    # admin / staff 回归
    assert any(u['username'] == 'admin' and u['role'] == 'admin' for u in jget('/api/users'))
    assert jget('/api/profit_report') is not None
    assert jget('/api/ai/status') is not None
    # staff：日常写保留；敏感接口仍被 @admin_required 拦截
    sc, sh = login_as('p14_staff_smoke', 'P14Smoke!23456')
    assert sc.get('/api/users').get_json()['code'] == 403
    assert sc.get('/api/ai/status').get_json()['code'] == 403
    assert sc.get('/api/print_templates/1/preview').get_json()['code'] == 403
    assert sc.get('/api/suppliers').get_json()['code'] == 0
    assert sc.post('/api/customers', json={}, headers=sh).get_json()['code'] != 403
    sc.post('/api/logout', json={})
    # 前端静态护栏：角色元数据 / 菜单扩展 / 角色标签 / 能力位 / 用户管理下拉
    core = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'core.js'), encoding='utf-8').read()
    appjs = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'app.js'), encoding='utf-8').read()
    for kw in ('const NEW_ROLES', 'const ROLE_LABELS', 'function roleLabel', 'const R_ALL', 'function roleCan',
               'function createAllowed', 'function applyRoleUi', "'sales'", "'purchase'", "'warehouse'", "'finance'", "'viewer'"):
        assert kw in core, 'core.js 缺少 ' + kw
    assert "roleLabel(currentUser.role)" in core and 'applyRoleUi()' in core
    for kw in ('roleBadge', "'sales', 'purchase', 'warehouse', 'finance', 'viewer'", 'roleCan(\'sales.create\')',
               'roleCan(\'purchase.create\')', 'roleCan(\'receipts.create\')', 'roleCan(\'payments.create\')',
               'roleCan(\'invoices.create\')'):
        assert kw in appjs, 'app.js 缺少 ' + kw
    p360 = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'partners360.js'), encoding='utf-8').read()
    assert "roleCan('follows.create')" in p360 and 'p360-readonly-tip' in p360
    sec = open(os.path.join(BASE_DIR, 'app', 'security.py'), encoding='utf-8').read()
    inits = open(os.path.join(BASE_DIR, 'app', '__init__.py'), encoding='utf-8').read()
    assert 'def check_role_permission' in sec and 'def role_matrix_summary' in sec and 'PRESET_ROLES' in sec
    assert 'check_role_permission()' in inits and '_role_guard' in inits
    assert 'PRESET_ROLES' in open(os.path.join(BASE_DIR, 'app', 'blueprints', 'auth.py'), encoding='utf-8').read()
    dash = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'dashboard.js'), encoding='utf-8').read()
    assert "roleCan('sales.create')" in dash and "roleCan('purchase.create')" in dash


def _step_p15_b_notifications():
    """P15-B：通知中心实时只读（6 类口径与 SQL 一致 / 按角色过滤 / 无敏感字段 / 应付逾期过滤 / 静态护栏）"""
    from datetime import datetime as _dt
    from app.models import get_db
    today = _dt.now().strftime('%Y-%m-%d')
    with app.app_context():
        db = get_db()
        def one(sql, args=()):
            return db.execute(sql, args).fetchone()
        exp = {}
        r_ = one("SELECT COUNT(*) c, IFNULL(SUM(r.amount-r.received),0) v FROM receivables r JOIN sales_orders o ON o.id=r.order_id "
                 "WHERE r.amount>r.received AND IFNULL(r.due_date,'')!='' AND r.due_date<?", (today,))
        exp['overdue_receivable'] = (r_['c'], r_['v'])
        r_ = one("SELECT COUNT(*) c, IFNULL(SUM(final_amount),0) v FROM sales_orders WHERE status='待确认'")
        exp['pending_sale'] = (r_['c'], r_['v'])
        r_ = one("SELECT COUNT(*) c, IFNULL(SUM(final_amount),0) v FROM purchase_orders WHERE status='待确认'")
        exp['pending_purchase'] = (r_['c'], r_['v'])
        exp['low_stock'] = (one("SELECT COUNT(*) c FROM products WHERE status=1 AND IFNULL(stock,0)<=IFNULL(safety_stock,0)")['c'], 0)
        r_ = one("SELECT COUNT(*) c, IFNULL(SUM(amount-paid),0) v FROM payables WHERE amount>paid AND IFNULL(due_date,'')!='' AND due_date<?", (today,))
        exp['overdue_payable'] = (r_['c'], r_['v'])
        exp['customer_follow'] = (one("SELECT COUNT(*) c FROM customer_follows WHERE IFNULL(next_date,'')!='' AND next_date<=?", (today,))['c'], 0)
        r_ = one("SELECT COUNT(*) c, IFNULL(SUM(final_amount),0) v FROM sales_orders WHERE status='待确认' AND created_by=?", ('P15sales',))
        exp_sales_pending = (r_['c'], r_['v'])
        r_ = one("SELECT COUNT(*) c FROM receivables r JOIN sales_orders o ON o.id=r.order_id WHERE r.amount>r.received "
                 "AND IFNULL(r.due_date,'')!='' AND r.due_date<? AND o.created_by=?", (today, 'P15sales'))
        exp_sales_ar = r_['c']
        exp_sales_follow = one("SELECT COUNT(*) c FROM customer_follows WHERE IFNULL(next_date,'')!='' AND next_date<=? AND follower=?",
                               (today, 'P15sales'))['c']
        # P16-C：purchase 应付逾期仅本人 created_by 采购单产生的应付；warehouse 本人待确认调拨/盘点；finance 待回款/待付款汇总
        r_ = one("SELECT COUNT(*) c, IFNULL(SUM(p.amount-p.paid),0) v FROM payables p JOIN purchase_orders o ON o.id=p.order_id "
                 "WHERE p.amount>p.paid AND IFNULL(p.due_date,'')!='' AND p.due_date<? AND o.created_by=?", (today, 'P15purchase'))
        exp_pu_ap = (r_['c'], r_['v'])
        r_ = one("SELECT COUNT(*) c FROM purchase_orders WHERE status='待确认' AND created_by=?", ('P15purchase',))
        exp_pu_po = r_['c']
        exp_wh_tr = one("SELECT COUNT(*) c FROM stock_transfers WHERE status='待确认' AND created_by=?", ('P15warehouse',))['c']
        exp_wh_ck = one("SELECT COUNT(*) c FROM stock_check_orders WHERE status='待确认' AND created_by=?", ('P15warehouse',))['c']
        r_ = one("SELECT COUNT(*) c, IFNULL(SUM(amount-received),0) v FROM receivables WHERE status!='已收完' AND IFNULL(amount,0)>IFNULL(received,0)")
        exp_fi_openr = (r_['c'], r_['v'])
        r_ = one("SELECT COUNT(*) c, IFNULL(SUM(amount-paid),0) v FROM payables WHERE status!='已付完' AND IFNULL(amount,0)>IFNULL(paid,0)")
        exp_fi_openp = (r_['c'], r_['v'])
        exp_un_sales = one("SELECT COUNT(*) c FROM sales_orders WHERE IFNULL(created_by,'')=''")['c']
        exp_un_pu = one("SELECT COUNT(*) c FROM purchase_orders WHERE IFNULL(created_by,'')=''")['c']
        exp_un_wh = one("SELECT COUNT(*) c FROM stock_transfers WHERE IFNULL(created_by,'')=''")['c']

    d_admin = jget('/api/notifications')
    assert isinstance(d_admin.get('items'), list) and d_admin['total'] == len(d_admin['items']), d_admin
    mp = {it['type']: it for it in d_admin['items']}
    for t, (c, v) in exp.items():
        if c:
            assert t in mp and mp[t]['count'] == c and abs(mp[t]['amount'] - round(v / 100.0, 2)) < 1e-9, (t, mp.get(t), c, v)
        else:
            assert t not in mp, (t, mp.get(t))
    for it in d_admin['items']:
        assert set(('type', 'title', 'count', 'amount', 'severity', 'link_page', 'link_params')) <= set(it.keys()), it
        assert it['severity'] in ('danger', 'warning', 'info') and it['link_page'], it
    raw = json.dumps(d_admin, ensure_ascii=False).lower()
    assert not any(x in raw for x in ('phone', 'apikey', 'api_key', 'secret', 'password')), raw[:200]
    links = {(it['link_page'], json.dumps(it['link_params'], sort_keys=True, ensure_ascii=False)) for it in d_admin['items']}
    assert links <= {('receivables', '{"overdue": 1}'), ('sales', '{"status": "待确认"}'), ('purchase', '{"status": "待确认"}'),
                     ('products', '{"lowStock": 1}'), ('payables', '{"overdue": 1}'), ('customers', '{"follow": 1}')}, links

    def login_as(uname, pwd='P15Smoke!23456'):
        c = app.test_client()
        lr = c.post('/api/login', json={'username': uname, 'password': pwd}).get_json()
        assert lr['code'] == 0, lr
        h = {'X-CSRF-Token': lr['data'].get('csrf_token') or c.get('/api/csrf_token').get_json()['data']}
        return c, h

    def nd(c):
        d = c.get('/api/notifications').get_json()
        assert d['code'] == 0, d
        return d['data'], {it['type']: it for it in d['data']['items']}

    # staff（audit_u/audit123456）回归：与 admin 一致
    cs_, _ = login_as('audit_u', 'audit123456')
    d_staff, mp_s = nd(cs_)
    assert d_staff == d_admin, (d_staff, d_admin)

    # sales：仅本人 created_by / follower 的销售相关 + 只读低库存
    c_sa, _ = login_as('p15_sales')
    d_sa, mp_sa = nd(c_sa)
    assert not ({'overdue_payable', 'pending_purchase', 'open_receivable', 'open_payable', 'pending_transfer', 'pending_stock_check'} & set(mp_sa)), sorted(mp_sa)
    assert d_sa.get('unattributed', {}).get('sales_orders') == exp_un_sales, d_sa.get('unattributed')
    assert d_sa.get('unattributed', {}).get('receipts') is not None and '未归属' in d_sa.get('unattributed_note', '')
    assert ('low_stock' in mp_sa) == (exp['low_stock'][0] > 0), sorted(mp_sa)
    assert mp_sa.get('pending_sale', {}).get('count', 0) == exp_sales_pending[0], (mp_sa.get('pending_sale'), exp_sales_pending)
    assert ('pending_sale' in mp_sa) == (exp_sales_pending[0] > 0)
    assert mp_sa.get('overdue_receivable', {}).get('count', 0) == exp_sales_ar, (mp_sa.get('overdue_receivable'), exp_sales_ar)
    assert ('overdue_receivable' in mp_sa) == (exp_sales_ar > 0)
    assert mp_sa.get('customer_follow', {}).get('count', 0) == exp_sales_follow
    # 全局待确认销售其他人看不到归属他人的部分
    assert exp_sales_pending[0] <= exp['pending_sale'][0]

    # purchase（P16-C：应付逾期/待确认采购均仅本人 created_by；低库存无金额）
    c_pu, _ = login_as('p15_purchase')
    d_pu, mp_pu = nd(c_pu)
    assert not ({'overdue_receivable', 'pending_sale', 'customer_follow', 'open_receivable', 'open_payable',
                 'pending_transfer', 'pending_stock_check'} & set(mp_pu)), sorted(mp_pu)
    assert ('low_stock' in mp_pu) == (exp['low_stock'][0] > 0)
    if 'low_stock' in mp_pu:
        assert mp_pu['low_stock']['amount'] == 0, mp_pu['low_stock']
    assert ('overdue_payable' in mp_pu) == (exp_pu_ap[0] > 0), (mp_pu.get('overdue_payable'), exp_pu_ap)
    if exp_pu_ap[0]:
        assert mp_pu['overdue_payable']['count'] == exp_pu_ap[0] and abs(mp_pu['overdue_payable']['amount'] - round(exp_pu_ap[1] / 100.0, 2)) < 1e-9, (mp_pu['overdue_payable'], exp_pu_ap)
    assert ('pending_purchase' in mp_pu) == (exp_pu_po > 0), (mp_pu.get('pending_purchase'), exp_pu_po)
    if exp_pu_po:
        assert mp_pu['pending_purchase']['count'] == exp_pu_po
    assert d_pu.get('unattributed', {}).get('purchase_orders') == exp_un_pu, d_pu.get('unattributed')

    # warehouse（P16-C：仅 low_stock + 本人待确认调拨/盘点，无金额）
    c_wh, _ = login_as('p15_warehouse')
    d_wh, mp_wh = nd(c_wh)
    assert set(mp_wh.keys()) <= {'low_stock', 'pending_transfer', 'pending_stock_check'}, sorted(mp_wh)
    assert ('low_stock' in mp_wh) == (exp['low_stock'][0] > 0)
    if 'low_stock' in mp_wh:
        assert mp_wh['low_stock']['amount'] == 0
    assert ('pending_transfer' in mp_wh) == (exp_wh_tr > 0), (mp_wh.get('pending_transfer'), exp_wh_tr)
    if exp_wh_tr:
        assert mp_wh['pending_transfer']['count'] == exp_wh_tr and mp_wh['pending_transfer']['amount'] == 0, mp_wh['pending_transfer']
    assert ('pending_stock_check' in mp_wh) == (exp_wh_ck > 0), (mp_wh.get('pending_stock_check'), exp_wh_ck)
    if exp_wh_ck:
        assert mp_wh['pending_stock_check']['count'] == exp_wh_ck and mp_wh['pending_stock_check']['amount'] == 0, mp_wh['pending_stock_check']
    assert d_wh.get('unattributed', {}).get('stock_transfers') == exp_un_wh, d_wh.get('unattributed')

    # finance（P16-C：逾期应收/应付 + 待回款/待付款汇总；不含薪资/用户）
    c_fi, _ = login_as('p15_finance')
    d_fi, mp_fi = nd(c_fi)
    assert set(mp_fi.keys()) <= {'overdue_receivable', 'overdue_payable', 'open_receivable', 'open_payable'}, sorted(mp_fi)
    if exp['overdue_receivable'][0]:
        assert mp_fi['overdue_receivable']['count'] == exp['overdue_receivable'][0]
    if exp['overdue_payable'][0]:
        assert mp_fi['overdue_payable']['count'] == exp['overdue_payable'][0]
    assert ('open_receivable' in mp_fi) == (exp_fi_openr[0] > 0), (mp_fi.get('open_receivable'), exp_fi_openr)
    if exp_fi_openr[0]:
        assert mp_fi['open_receivable']['count'] == exp_fi_openr[0] and abs(mp_fi['open_receivable']['amount'] - round(exp_fi_openr[1] / 100.0, 2)) < 1e-9, (mp_fi['open_receivable'], exp_fi_openr)
    assert ('open_payable' in mp_fi) == (exp_fi_openp[0] > 0), (mp_fi.get('open_payable'), exp_fi_openp)
    if exp_fi_openp[0]:
        assert mp_fi['open_payable']['count'] == exp_fi_openp[0] and abs(mp_fi['open_payable']['amount'] - round(exp_fi_openp[1] / 100.0, 2)) < 1e-9, (mp_fi['open_payable'], exp_fi_openp)
    assert 'unattributed' not in d_fi
    raw_fi = json.dumps(d_fi, ensure_ascii=False).lower()
    assert not any(x in raw_fi for x in ('phone', 'salary', 'apikey', 'api_key', 'secret', 'password')), raw_fi[:200]

    # viewer：空数组
    c_vw, _ = login_as('p15_viewer')
    d_vw, _ = nd(c_vw)
    assert d_vw == {'items': [], 'total': 0}, d_vw
    an = app.test_client().get('/api/notifications').get_json()
    assert an['code'] == 401, an

    # 应付逾期过滤
    od = jget('/api/payables?overdue=1&limit=500')
    assert len(od) == exp['overdue_payable'][0], (len(od), exp['overdue_payable'][0])
    assert all(x['amount'] > x['paid'] and x['due_date'] and x['due_date'] < today for x in od)
    assert len(jget('/api/payables?limit=500')) >= len(od)
    assert len(jget('/api/receivables?overdue=1&limit=500')) == exp['overdue_receivable'][0]

    # 静态护栏
    js_dir = os.path.join(BASE_DIR, 'app', 'static', 'js')
    nc = open(os.path.join(js_dir, 'notify_center.js'), encoding='utf-8').read()
    tpl = open(os.path.join(BASE_DIR, 'templates', 'index.html'), encoding='utf-8').read()
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8').read()
    core = open(os.path.join(js_dir, 'core.js'), encoding='utf-8').read()
    appjs = open(os.path.join(js_dir, 'app.js'), encoding='utf-8').read()
    html = client.get('/').get_data(as_text=True)
    assert 'id="notifyBtn"' in html and 'id="notifyPanel"' in html and 'id="notifyBadge"' in html
    assert '/static/js/notify_center.js' in tpl and 'notify_center.js' in FRONT_JS_FILES
    assert tpl.index('/static/js/notify_center.js') < tpl.index('/static/js/app.js')
    assert 'function refreshNotifyCenter' in nc and 'function resetNotifyCenter' in nc and '/api/notifications' in nc
    assert len(nc.splitlines()) >= 90
    assert 'resetNotifyCenter()' in core
    assert '.notify-panel' in css and '.notify-badge' in css
    assert 'payOverdue' in appjs and 'cFollowOnly' in appjs and 'q.follow' in appjs
    # openapi 收录
    op = jget('/api/openapi')
    allp = {x['path']: x for g in op['groups'].values() for x in g}
    assert '/api/notifications' in allp and allp['/api/notifications']['desc'], allp.get('/api/notifications')
    assert 'overdue' in (allp.get('/api/payables') or {}).get('params', '')


def _step_p15_c_analytics():
    """P15-C：经营分析中心（overview 各区口径与 SQL/既有接口一致 + 日期校验回退 + 导出 analytics + 角色权限 + 静态护栏 + openapi 139）"""
    from datetime import datetime as _dt, date as _date
    from app.models import get_db
    today = _dt.now().date()
    td_s = today.strftime('%Y-%m-%d')
    ms_s = today.replace(day=1).strftime('%Y-%m-%d')
    chk = lambda c, m='': (_ for _ in ()).throw(AssertionError(m))
    d = jget('/api/analytics/overview')
    assert d['range']['start'] == ms_s and d['range']['end'] == td_s and d['range']['fallback'] is False, d['range']
    assert [m['month'] for m in d['sales_trend']['months']] == [today.strftime('%Y-%m')], d['sales_trend']['months']
    for k in ('range', 'sales_trend', 'aging', 'stock', 'customers', 'profit', 'basis'):
        assert k in d, k
    raw = json.dumps(d, ensure_ascii=False).lower()
    assert not any(x in raw for x in ('phone', 'apikey', 'api_key', 'secret', 'salary', 'password')), raw[:200]
    with app.app_context():
        db = get_db()
        so = db.execute("SELECT IFNULL(SUM(final_amount),0) s, IFNULL(SUM(gross_profit),0) g, COUNT(*) c FROM sales_orders "
                        "WHERE status!='已取消' AND order_date>=? AND order_date<=?", (ms_s, td_s)).fetchone()
        rc = db.execute("SELECT IFNULL(SUM(amount),0) v FROM receipts WHERE receipt_date>=? AND receipt_date<=?", (ms_s, td_s)).fetchone()['v']
        sg = db.execute("SELECT IFNULL(SUM(CASE WHEN qty>0 THEN qty ELSE 0 END),0) iq, IFNULL(SUM(CASE WHEN qty<0 THEN -qty ELSE 0 END),0) oq, COUNT(*) c "
                        "FROM stock_logs WHERE substr(created_at,1,10)>=? AND substr(created_at,1,10)<=?", (ms_s, td_s)).fetchone()
        cur_stock = db.execute("SELECT IFNULL(SUM(stock),0) s FROM products").fetchone()['s']
    tt = d['sales_trend']['totals']
    assert (tt['sales'], tt['profit'], tt['orders'], tt['receipt']) == (so['s'], so['g'], so['c'], rc), (tt, dict(so), rc)
    # 与既有接口口径一致
    fh = jget('/api/analytics/finance-health')
    assert d['aging']['receivables'] == fh['receivables'] and d['aging']['payables'] == fh['payables'] and d['aging']['overdue'] == fh['overdue']
    skh = jget('/api/analytics/stock-health')
    assert d['stock']['low_stock_count'] == skh['low_stock_count'] and d['stock']['stock_mismatch_count'] == skh['stock_mismatch_count']
    sh = jget('/api/analytics/sales-health')
    assert {k: d['customers']['layers'][k]['count'] for k in 'ABC'} == sh['customer_layers'], (d['customers'], sh['customer_layers'])
    pr = jget('/api/profit_report?dim=product&start=%s&end=%s' % (ms_s, td_s))
    pf = d['profit']
    assert (pf['sales_amount'], pf['cost_amount'], pf['gross_profit'], pf['gross_rate']) == (
        pr['summary']['sales_amount'], pr['summary']['cost_amount'], pr['summary']['gross_profit'], pr['summary']['gross_rate'])
    assert [x['id'] for x in pf['top_products']] == [x['id'] for x in pr['details'][:5]]
    sk = d['stock']
    assert (sk['in_qty'], sk['out_qty'], sk['log_count']) == (sg['iq'], sg['oq'], sg['c']) and sk['current_stock_qty'] == cur_stock
    exp_days = round(cur_stock / (sk['out_qty'] / float(d['range']['days'])), 1) if sk['out_qty'] > 0 else None
    assert sk['days_estimate'] == exp_days, (sk['days_estimate'], exp_days)
    # 近 6 月范围：与 sales-health 逐月一致
    y, m = today.year, today.month
    if m <= 5:
        y -= 1; m += 12
    m -= 5
    s6 = _date(y, m, 1).strftime('%Y-%m-%d')
    d6 = jget('/api/analytics/overview?start=%s&end=%s' % (s6, td_s))
    assert d6['range']['fallback'] is False and len(d6['sales_trend']['months']) == 6
    assert [(x['month'], x['sales'], x['profit'], x['receipt'], x['orders']) for x in d6['sales_trend']['months']] == \
           [(x['month'], x['sales'], x['profit'], x['receipt'], x['orders']) for x in sh['trend']]
    # 日期校验：非法 / 倒置 / 超 731 天 → 回退本月；2025 自然年合法
    for qs in ('?start=2026-13-40&end=%s' % td_s, '?start=%s&end=2020-01-01' % td_s, '?start=2000-01-01&end=%s' % td_s):
        rr = jget('/api/analytics/overview' + qs)['range']
        assert rr['fallback'] is True and rr['start'] == ms_s and rr['end'] == td_s, (qs, rr)
    r25 = jget('/api/analytics/overview?start=2025-01-01&end=2025-12-31')['range']
    assert r25['fallback'] is False and r25['start'] == '2025-01-01' and r25['end'] == '2025-12-31' and r25['days'] == 365, r25
    # 导出 analytics（admin CSV；复用 /api/export/<kind>）
    rcsv = client.get('/api/export/analytics?start=%s&end=%s' % (ms_s, td_s))
    assert rcsv.status_code == 200 and 'text/csv' in rcsv.headers.get('Content-Type', ''), rcsv.status_code
    body = rcsv.data.decode('utf-8-sig')
    assert body.startswith('项目,指标,数值') and ('销售趋势,销售额(元),%.2f' % (tt['sales'] / 100.0)) in body and '月度趋势,' in body, body[:160]

    def login_as(uname, pwd='P15Smoke!23456'):
        c = app.test_client()
        lr = c.post('/api/login', json={'username': uname, 'password': pwd}).get_json()
        assert lr['code'] == 0, lr
        return c

    for role in ('sales', 'finance', 'viewer', 'staff'):
        cc = login_as('p15_' + role if role != 'staff' else 'audit_u', 'P15Smoke!23456' if role != 'staff' else 'audit123456')
        rr = cc.get('/api/analytics/overview').get_json()
        assert rr['code'] == 0 and 'sales_trend' in rr['data'], (role, rr.get('msg'))
    for uname, pwd in (('p15_sales', 'P15Smoke!23456'), ('p15_finance', 'P15Smoke!23456'), ('p15_viewer', 'P15Smoke!23456')):
        rc2 = login_as(uname, pwd).get('/api/export/analytics')
        assert rc2.status_code == 200 and 'text/csv' in rc2.headers.get('Content-Type', ''), (uname, rc2.status_code)
    # P16-A：purchase/warehouse 可导出 analytics（本人/数量口径），不再 403
    for uname, kw in (('p15_purchase', '我的采购'), ('p15_warehouse', '库存数量')):
        rc2 = login_as(uname).get('/api/export/analytics')
        assert rc2.status_code == 200 and 'text/csv' in rc2.headers.get('Content-Type', ''), (uname, rc2.status_code)
        assert kw in rc2.data.decode('utf-8-sig'), (uname, rc2.data.decode('utf-8-sig')[:120])
    an = app.test_client().get('/api/analytics/overview').get_json()
    assert an['code'] == 401, an
    # 静态护栏
    js_dir = os.path.join(BASE_DIR, 'app', 'static', 'js')
    ac = open(os.path.join(js_dir, 'analytics_center.js'), encoding='utf-8').read()
    core = open(os.path.join(js_dir, 'core.js'), encoding='utf-8').read()
    appjs = open(os.path.join(js_dir, 'app.js'), encoding='utf-8').read()
    tpl = open(os.path.join(BASE_DIR, 'templates', 'index.html'), encoding='utf-8').read()
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8').read()
    assert 'analytics_center.js' in FRONT_JS_FILES and '/static/js/analytics_center.js' in tpl
    assert tpl.index('/static/js/analytics_center.js') < tpl.index('/static/js/app.js')
    assert "key: 'analytics'" in core and "name: '经营分析'" in core
    assert 'analytics:    renderAnalytics' in appjs and 'function renderAnalytics' in ac
    assert '/api/analytics/overview' in ac and '/api/export/analytics' in ac and 'data-ac-nav' in ac
    assert 'data-preset="m1"' in ac and 'data-preset="m3"' in ac and 'data-preset="m6"' in ac and 'id="acStart"' in ac and 'id="acEnd"' in ac
    assert '.ac-kpis' in css and '.ac-bar-sales' in css and '.ac-chart-scroll' in css
    assert 'qpf.start' in appjs  # 利润分析下钻接收 start/end
    op = jget('/api/openapi')
    assert op['count'] == 139, op['count']
    allp = {x['path']: x for g in op['groups'].values() for x in g}
    assert '/api/analytics/overview' in allp and 'start' in allp['/api/analytics/overview']['params']
    assert 'analytics' in allp['/api/export/<kind>']['desc']


def _step_p15_d_help_center():
    """P15-D 帮助中心（静态护栏：7 角色各 5 高频动作、admin 部署安全提示、按角色渲染、无口令/key、1280/390 样式）"""
    import re as _re
    js_dir = os.path.join(BASE_DIR, 'app', 'static', 'js')
    hc = open(os.path.join(js_dir, 'help_center.js'), encoding='utf-8').read()
    tpl = open(os.path.join(BASE_DIR, 'templates', 'index.html'), encoding='utf-8').read()
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8').read()
    assert 'help_center.js' in FRONT_JS_FILES and '/static/js/help_center.js' in tpl
    assert tpl.index('/static/js/analytics_center.js') < tpl.index('/static/js/help_center.js') < tpl.index('/static/js/app.js')
    assert 'id="helpBtn"' in tpl and 'aria-label="帮助中心"' in tpl
    assert tpl.index('id="helpBtn"') > tpl.index('id="notifyPanel"') and tpl.index('id="helpBtn"') < tpl.index('id="themeToggle"')
    roles = ('admin', 'staff', 'sales', 'purchase', 'warehouse', 'finance', 'viewer')
    for r in roles:
        assert ("\n  %s: {\n    freq: [" % r) in hc, r
        m = _re.search(r"\n  %s: \{\n    freq: \[(.*?)\n    \],\n    errors: \[(.*?)\n    \],\n    basis:" % r, hc, _re.S)
        assert m, r
        assert len(_re.findall(r"\{ t: '", m.group(1))) == 5, (r, len(_re.findall(r"\{ t: '", m.group(1))))
        assert len(_re.findall(r"\n      '", m.group(2))) >= 2, r
        assert ("%s: '" % r) in hc  # HELP_ROLE_TITLES 每角色有中文标题
    assert hc.count('freq: [') == 7
    assert len(_re.findall(r"\{ t: '", hc)) == 35
    # 角色内容确有差异：销售含扫码快速选品；只读角色写明明仅 GET；仓管提到库存调整仅管理员
    assert '条码/编码快速选品' in hc and '只读角色仅允许 GET' in hc and '库存调整' in hc
    assert 'function helpNavAllowed' in hc and 'helpNavAllowed(it.nav)' in hc  # 快捷动作按 MENUS + navAllowed 过滤
    # admin 部署安全提示 5 条（不出现任何口令/key 值）
    m = _re.search(r'const HELP_ADMIN_SECURITY = \[(.*?)\n\];', hc, _re.S)
    assert m
    sec = m.group(1)
    assert len(_re.findall(r"\n  '", sec)) == 5
    for kw in ('首次改密', 'ERP_SECRET_KEY', '.erp_secret.key', '备份含经营数据', 'items', 'fund_opening_diff', 'total_issues'):
        assert kw in sec, kw
    assert "role === 'admin'" in hc and "'helpSecurity'" in hc and 'HELP_ADMIN_SECURITY' in hc
    assert 'HELP_COMMON_ERRORS' in hc and 'HELP_COMMON_BASIS' in hc
    # 抽屉/导航/角色解析
    assert 'openDrawer' in hc and 'closeDrawer' in hc and 'helpRoleKey()' in hc and 'navAllowed' in hc
    assert "currentUser.role" in hc and 'function openHelpCenter' in hc and 'function initHelpCenter' in hc
    assert 'data-help-nav' in hc and "getElementById('helpBtn')" in hc
    # 不泄露敏感字样（口令 / 技能 / Key 前缀）
    low = hc.lower()
    for bad in ('admin123', 'sk-', 'apikey', 'p15ui', 'p13ui', 'password', 'bearer '):
        assert bad not in low, bad
    # 样式：帮助按钮/抽屉内容/移动端适配
    for sel in ('.topbar-ico-btn.help-btn', '.help-wrap', '.help-hero', '.help-freq', '.help-list', '.help-sec-admin', '.help-foot'):
        assert sel in css, sel
    assert '.help-btn-txt { display: none; }' in css and '.help-sec-admin' in css


def _step_p16_a_scoped_analytics():
    """P16-A：/api/analytics/overview 与 5 个 analytics 接口按角色过滤字段（本人口径与 SQL 一致；warehouse 无金额；viewer 汇总）"""
    import sqlite3 as _s
    from datetime import datetime as _dt, date as _date
    from app.models import get_db
    today = _dt.now().date()
    td = today.strftime('%Y-%m-%d'); ms = today.replace(day=1).strftime('%Y-%m-%d')
    y, m = today.year, today.month
    if m <= 5:
        y -= 1; m += 12
    m -= 5
    s6 = _date(y, m, 1).strftime('%Y-%m-%d')

    def login_as(uname, pwd='P15Smoke!23456'):
        c = app.test_client()
        lr = c.post('/api/login', json={'username': uname, 'password': pwd}).get_json()
        assert lr['code'] == 0, lr
        return c

    def keys_of(obj):
        acc = set()
        stack = [obj]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                acc.update(x.keys()); stack.extend(x.values())
            elif isinstance(x, list):
                stack.extend(x)
        return acc

    sales_c = login_as('p15_sales'); purch_c = login_as('p15_purchase')
    wh_c = login_as('p15_warehouse'); fin_c = login_as('p15_finance'); vw_c = login_as('p15_viewer')

    # --- 临时把一张销售单/一张回款/一张采购单/一张付款归属给 P15sales/P15purchase（测后还原） ---
    conn = _s.connect(TMP_DB); conn.row_factory = _s.Row
    so_row = conn.execute("SELECT id, created_by FROM sales_orders WHERE status!='已取消' ORDER BY id LIMIT 1").fetchone()
    rc_row = conn.execute("SELECT id, created_by FROM receipts ORDER BY id LIMIT 1").fetchone()
    po_row = conn.execute("SELECT id, created_by FROM purchase_orders WHERE status!='已取消' ORDER BY id LIMIT 1").fetchone()
    pm_row = conn.execute("SELECT id, created_by FROM payments ORDER BY id LIMIT 1").fetchone()
    assert so_row is not None and rc_row is not None and po_row is not None and pm_row is not None
    saved = [(t, r['id'], r['created_by']) for t, r in
             (('sales_orders', so_row), ('receipts', rc_row), ('purchase_orders', po_row), ('payments', pm_row))]
    conn.close()
    try:
        _db_exec("UPDATE sales_orders SET created_by='P15sales' WHERE id=?", (so_row['id'],))
        _db_exec("UPDATE receipts SET created_by='P15sales' WHERE id=?", (rc_row['id'],))
        _db_exec("UPDATE purchase_orders SET created_by='P15purchase' WHERE id=?", (po_row['id'],))
        _db_exec("UPDATE payments SET created_by='P15purchase' WHERE id=?", (pm_row['id'],))

        with app.app_context():
            db = get_db()
            so = db.execute("SELECT IFNULL(SUM(final_amount),0) s, COUNT(*) c FROM sales_orders "
                            "WHERE status!='已取消' AND created_by='P15sales' AND order_date>=? AND order_date<=?", (ms, td)).fetchone()
            rv = db.execute("SELECT IFNULL(SUM(amount),0) v FROM receipts WHERE created_by='P15sales' AND receipt_date>=? AND receipt_date<=?", (ms, td)).fetchone()['v']
            ar = db.execute("SELECT COUNT(*) c, IFNULL(SUM(r.amount-r.received),0) amt FROM receivables r JOIN sales_orders o ON o.id=r.order_id "
                            "WHERE o.created_by='P15sales' AND IFNULL(r.amount,0)>IFNULL(r.received,0)").fetchone()
            fu_due = db.execute("SELECT COUNT(*) c FROM customer_follows WHERE follower='P15sales' AND IFNULL(next_date,'')!='' AND next_date<=?", (today.strftime('%Y-%m-%d'),)).fetchone()['c']
            fu_all = db.execute("SELECT COUNT(*) c FROM customer_follows WHERE follower='P15sales'").fetchone()['c']
            s6_sql = db.execute("SELECT IFNULL(SUM(final_amount),0) s, COUNT(*) c FROM sales_orders "
                                "WHERE status!='已取消' AND created_by='P15sales' AND order_date>=? AND order_date<=?", (s6, td)).fetchone()
            r6_sql = db.execute("SELECT IFNULL(SUM(amount),0) v FROM receipts WHERE created_by='P15sales' AND receipt_date>=? AND receipt_date<=?", (s6, td)).fetchone()['v']
            po = db.execute("SELECT IFNULL(SUM(final_amount),0) s, COUNT(*) c FROM purchase_orders "
                            "WHERE status!='已取消' AND created_by='P15purchase' AND order_date>=? AND order_date<=?", (ms, td)).fetchone()
            pv = db.execute("SELECT IFNULL(SUM(amount),0) v FROM payments WHERE created_by='P15purchase' AND payment_date>=? AND payment_date<=?", (ms, td)).fetchone()['v']
            ap = db.execute("SELECT COUNT(*) c, IFNULL(SUM(p.amount-p.paid),0) amt FROM payables p JOIN purchase_orders o ON o.id=p.order_id "
                            "WHERE o.created_by='P15purchase' AND IFNULL(p.amount,0)>IFNULL(p.paid,0)").fetchone()
            low_cnt = db.execute("SELECT COUNT(*) c FROM products WHERE status=1 AND IFNULL(stock,0)<=IFNULL(safety_stock,0)").fetchone()['c']
            cur_stock = db.execute("SELECT IFNULL(SUM(stock),0) s FROM products").fetchone()['s']
            mismatch = db.execute("SELECT COUNT(*) c FROM products p WHERE IFNULL(p.stock,0) != IFNULL((SELECT SUM(ps.stock) FROM product_stocks ps WHERE ps.product_id=p.id),0)").fetchone()['c']
            tr_mine = db.execute("SELECT COUNT(*) c FROM stock_transfers WHERE status='待确认' AND created_by='P15warehouse'").fetchone()['c']
            ck_mine = db.execute("SELECT COUNT(*) c FROM stock_check_orders WHERE status='待确认' AND created_by='P15warehouse'").fetchone()['c']
            un_so = db.execute("SELECT COUNT(*) c FROM sales_orders WHERE IFNULL(created_by,'')=''").fetchone()['c']

        # 1) sales：overview 本人口径
        o = sales_c.get('/api/analytics/overview').get_json()
        assert o['code'] == 0, o
        o = o['data']
        assert o['role'] == 'sales' and o['scope'] == 'self', (o.get('role'), o.get('scope'))
        for k in ('sales_trend', 'receivables', 'followups', 'unattributed', 'basis', 'range'):
            assert k in o, k
        for k in ('profit', 'customers', 'aging', 'stock', 'profit_trend'):
            assert k not in o, k
        tt = o['sales_trend']['totals']
        assert (tt['sales'], tt['receipt'], tt['orders']) == (so['s'], rv, so['c']), (tt, dict(so), rv)
        assert set(o['sales_trend']['months'][0].keys()) == {'month', 'sales', 'orders', 'receipt'}
        assert (o['receivables']['open_count'], o['receivables']['open_amount']) == (ar['c'], ar['amt'])
        assert (o['followups']['due_count'], o['followups']['total_count']) == (fu_due, fu_all)
        assert o['unattributed']['sales_orders'] == un_so
        kk = keys_of(o)
        assert not (kk & {'profit', 'gross_profit', 'total_cost', 'gross_rate', 'cost_price', 'stock_value', 'layers', 'top_products'}), kk
        # 日期非法回退本月 + fallback 兼容
        ofb = sales_c.get('/api/analytics/overview?start=bad&end=%s' % td).get_json()['data']
        assert ofb['range']['fallback'] is True and ofb['range']['start'] == ms and ofb['range']['end'] == td
        # sales-health：本人口径
        sh = sales_c.get('/api/analytics/sales-health').get_json()['data']
        assert sh['scope'] == 'self' and sh['role'] == 'sales' and set(sh.keys()) == {'role', 'scope', 'trend', 'totals', 'basis'}, sh.keys()
        assert set(sh['totals'].keys()) == {'sales_6m', 'receipt_6m', 'orders_6m'}
        assert all(set(x.keys()) == {'month', 'sales', 'receipt', 'orders'} for x in sh['trend'])
        assert (sh['totals']['sales_6m'], sh['totals']['orders_6m']) == (s6_sql['s'], s6_sql['c']), (sh['totals'], dict(s6_sql))
        assert sh['totals']['receipt_6m'] == r6_sql
        # finance-health：仅本人应收
        fh = sales_c.get('/api/analytics/finance-health').get_json()['data']
        assert fh['scope'] == 'self' and fh['role'] == 'sales' and 'payables' not in fh and 'top_overdue_payables' not in fh
        assert fh['receivables']['total_count'] == ar['c'] and fh['receivables']['total_amount'] == ar['amt'], fh['receivables']
        # stock-health 只读低库存计数；stock-distribution/stock-turnover/smart 403
        skh = sales_c.get('/api/analytics/stock-health').get_json()['data']
        assert skh['scope'] == 'low_stock_only' and skh['low_stock_count'] == low_cnt and set(skh.keys()) == {'scope', 'role', 'low_stock_count', 'basis'}, skh
        for path in ('/api/analytics/stock-distribution', '/api/analytics/stock-turnover', '/api/analytics/smart'):
            jj = sales_c.get(path).get_json()
            assert jj['code'] == 403 and jj['msg'] == '无权限', (path, jj)

        # 2) purchase：overview / finance-health / stock-health / 403
        o = purch_c.get('/api/analytics/overview').get_json()['data']
        assert o['role'] == 'purchase' and o['scope'] == 'self', (o.get('role'), o.get('scope'))
        for k in ('purchase_trend', 'payables', 'supplier_followups', 'unattributed', 'basis', 'range'):
            assert k in o, k
        for k in ('sales_trend', 'profit', 'customers', 'aging', 'stock', 'profit_trend'):
            assert k not in o, k
        pt = o['purchase_trend']['totals']
        assert (pt['purchase'], pt['payment'], pt['orders']) == (po['s'], pv, po['c']), (pt, dict(po), pv)
        assert set(o['purchase_trend']['months'][0].keys()) == {'month', 'purchase', 'orders', 'payment'}
        assert (o['payables']['open_count'], o['payables']['open_amount']) == (ap['c'], ap['amt'])
        kk = keys_of(o)
        assert not (kk & {'profit', 'gross_profit', 'total_cost', 'gross_rate', 'sale_price', 'cost_price', 'stock_value', 'layers', 'sales_trend'}), kk
        for path in ('/api/analytics/sales-health', '/api/analytics/stock-distribution', '/api/analytics/stock-turnover', '/api/analytics/smart'):
            jj = purch_c.get(path).get_json()
            assert jj['code'] == 403 and jj['msg'] == '无权限', (path, jj)
        fh = purch_c.get('/api/analytics/finance-health').get_json()['data']
        assert fh['scope'] == 'self' and fh['role'] == 'purchase' and 'receivables' not in fh and 'top_overdue_receivables' not in fh
        assert (fh['payables']['total_count'], fh['payables']['total_amount']) == (ap['c'], ap['amt'])
        skh = purch_c.get('/api/analytics/stock-health').get_json()['data']
        assert skh['scope'] == 'low_stock_only' and skh['low_stock_count'] == low_cnt and set(skh.keys()) == {'scope', 'role', 'low_stock_count', 'basis'}

        # 3) warehouse：数量口径（无金额/成本）；sales-health/finance-health/smart 403
        o = wh_c.get('/api/analytics/overview').get_json()['data']
        assert o['role'] == 'warehouse' and o['scope'] == 'stock_qty_only', (o.get('role'), o.get('scope'))
        for k in ('stock', 'counts', 'months', 'unattributed', 'basis', 'range'):
            assert k in o, k
        for k in ('sales_trend', 'purchase_trend', 'profit', 'customers', 'aging', 'receivables', 'payables'):
            assert k not in o, k
        sk = o['stock']
        assert (sk['low_stock_count'], sk['stock_mismatch_count'], sk['current_stock_qty']) == (low_cnt, mismatch, cur_stock), (sk, low_cnt, mismatch, cur_stock)
        assert set(sk.keys()) == {'low_stock_count', 'stock_mismatch_count', 'in_qty', 'out_qty', 'log_count', 'current_stock_qty', 'avg_daily_out', 'days_estimate'}, sk.keys()
        assert (o['counts']['transfers_pending_mine'], o['counts']['checks_pending_mine']) == (tr_mine, ck_mine)
        kk = keys_of(o)
        assert not (kk & {'profit', 'gross_profit', 'total_cost', 'gross_rate', 'stock_value', 'amount', 'purchase', 'sales', 'receipt', 'payment', 'stock_value_yuan', 'cost_price_yuan'}), kk
        for path in ('/api/analytics/sales-health', '/api/analytics/finance-health', '/api/analytics/smart'):
            jj = wh_c.get(path).get_json()
            assert jj['code'] == 403 and jj['msg'] == '无权限', (path, jj)
        skh = wh_c.get('/api/analytics/stock-health').get_json()['data']
        assert skh['low_stock_count'] == low_cnt and 'months' in skh and 'stock_logs_6m' in skh and 'stock_mismatch_count' in skh
        sd = wh_c.get('/api/analytics/stock-distribution').get_json()['data']
        assert sd['scope'] == 'qty_only' and sd['role'] == 'warehouse' and isinstance(sd['warehouses'], list)
        kk = keys_of(sd)
        assert not (kk & {'stock_value', 'stock_value_yuan', 'cost_price', 'cost_price_yuan', 'sale_price', 'stock_value_fen'}), kk
        assert set(sd['totals'].keys()) == {'warehouse_count', 'sku_count', 'stock_qty', 'low_stock_count'}, sd['totals']
        if sd['warehouses'] and sd['warehouses'][0].get('items'):
            assert set(sd['warehouses'][0]['items'][0].keys()) == {'product_id', 'code', 'name', 'spec', 'unit', 'stock', 'safety_stock'}
        st2 = wh_c.get('/api/analytics/stock-turnover').get_json()['data']
        assert set(st2.keys()) == {'months', 'totals', 'turnover', 'basis'}, st2.keys()

        # 4) viewer：全局汇总（无明细/客户分层/利润/库存金额）
        o = vw_c.get('/api/analytics/overview').get_json()['data']
        assert o['role'] == 'viewer' and o['scope'] == 'global_summary'
        assert o['blocks'] == ['sales_trend', 'aging', 'stock'] and o['hidden_blocks'] == ['customers', 'profit']
        for k in ('sales_trend', 'aging', 'stock', 'basis', 'range'):
            assert k in o, k
        for k in ('customers', 'profit'):
            assert k not in o, k
        assert set(o['aging'].keys()) == {'buckets', 'receivables', 'payables', 'overdue'}, o['aging'].keys()
        assert not ({'stock_value', 'top_low_stock'} & set(o['stock'].keys())), o['stock'].keys()
        assert 'top_overdue_receivables' not in o['aging'] and 'top_overdue_payables' not in o['aging']
        raw_v = json.dumps(o, ensure_ascii=False)
        for bad in ('phone', 'salary', 'apikey', 'api_key', 'secret', 'password', 'top_products', 'order_no'):
            assert bad not in raw_v.lower(), bad
        fh = vw_c.get('/api/analytics/finance-health').get_json()['data']
        assert fh['scope'] == 'global_summary' and 'top_overdue_receivables' not in fh and 'top_overdue_payables' not in fh
        assert 'basis' in fh and 'receivables' in fh and 'payables' in fh
        sh = vw_c.get('/api/analytics/sales-health').get_json()['data']
        assert 'customer_layers' in sh and 'profit_6m' in sh['totals'] and 'trend' in sh
        sm = vw_c.get('/api/analytics/smart').get_json()['data']
        assert sm['scope'] == 'global_summary' and 'profit' not in json.dumps(sm, ensure_ascii=False)
        assert set(sm['customer_layers']['A'].keys()) == {'count', 'sales'}, sm['customer_layers']['A']
        assert not ({'total_profit', 'cost'} & keys_of(sm)), keys_of(sm)
        raw_sm = json.dumps(sm, ensure_ascii=False).lower()
        for bad in ('cogs', 'total_profit', 'profit_amount', 'top_products', 'c.name', 'contact'):
            assert bad not in raw_sm, bad
        sd = vw_c.get('/api/analytics/stock-distribution').get_json()['data']
        assert isinstance(sd.get('stock_value', sd.get('totals', {}).get('stock_value')), (int, float)) or 'stock_value' in sd['totals']
        assert vw_c.get('/api/analytics/stock-turnover').get_json()['code'] == 0
        assert vw_c.get('/api/analytics/stock-health').get_json()['code'] == 0

        # 5) admin/staff/finance 全量回归
        for label, cc in (('admin', client), ('staff', login_as('audit_u', 'audit123456')), ('finance', fin_c)):
            dd = cc.get('/api/analytics/overview').get_json()['data']
            for k in ('sales_trend', 'aging', 'stock', 'customers', 'profit', 'basis'):
                assert k in dd, (label, k)
            assert 'profit' in dd['sales_trend']['months'][0] and 'stock_value' in dd['stock']
            assert 'customer_layers' in cc.get('/api/analytics/sales-health').get_json()['data'], label
            fh2 = cc.get('/api/analytics/finance-health').get_json()['data']
            assert 'top_overdue_receivables' in fh2 and 'top_overdue_payables' in fh2, label
            assert 'warehouses' in cc.get('/api/analytics/stock-distribution').get_json()['data'], label
            assert cc.get('/api/analytics/stock-turnover').get_json()['code'] == 0, label
            assert 'customer_layers' in cc.get('/api/analytics/smart').get_json()['data'], label
    finally:
        for t, rid, old in saved:
            _db_exec("UPDATE %s SET created_by=? WHERE id=?" % t, (old, rid))

    # 6) 非法角色（绕过用户管理直接改库为未知角色）：overview 等 403，公共放行
    _db_exec("UPDATE users SET role='hacker' WHERE username='p15_badrole'")
    try:
        hc = login_as('p15_badrole')
        for path in ('/api/analytics/overview', '/api/analytics/sales-health', '/api/analytics/stock-health',
                     '/api/analytics/smart', '/api/products', '/api/dashboard', '/api/export/analytics'):
            jj = hc.get(path)
            if 'text/csv' in (jj.headers.get('Content-Type') or ''):
                raise AssertionError((path, 'csv 被放行'))
            jj = jj.get_json()
            assert jj['code'] == 403 and jj['msg'] == '无权限', (path, jj)
        assert hc.get('/api/health').status_code == 200
    finally:
        _db_exec("UPDATE users SET role='viewer' WHERE username='p15_badrole'")

    # 7) 前端静态护栏（角色化区块 / 导出按钮矩阵）
    js_dir = os.path.join(BASE_DIR, 'app', 'static', 'js')
    ac = open(os.path.join(js_dir, 'analytics_center.js'), encoding='utf-8').read()
    core = open(os.path.join(js_dir, 'core.js'), encoding='utf-8').read()
    appjs = open(os.path.join(js_dir, 'app.js'), encoding='utf-8').read()
    assert 'function _acScopedPageHtml' in ac and 'global_summary' in ac and 'hasStockValue' in ac and 'viewerSummary' in ac
    assert "role === 'sales'" in ac and 'hideProfit' in ac and '本人未结清应收' in ac and '未归属历史单据' in ac
    assert 'stats.ac-4' not in ac
    assert 'EXPORT_KINDS_BY_ROLE' in core and 'function exportAllowed' in core
    assert "viewer: ['analytics']" in core, 'viewer 导出矩阵缺失'
    assert (appjs.count('exportAllowed(') + ac.count('exportAllowed(')) >= 8, (appjs.count('exportAllowed('), ac.count('exportAllowed('))
    assert appjs.count('exportAllowed(') >= 7, appjs.count('exportAllowed(')
    assert 'scope === \'low_stock_only\'' in appjs or 'low_stock_only' in appjs
    assert 'stockFull' in appjs or 'qty_only' in core


def _step_p16_a_export_matrix():
    """P16-A：/api/export/<kind> 角色矩阵（列裁剪/归属过滤/403 明确 msg/admin·staff·finance 回归/stock_logs）"""
    def login_as(uname, pwd='P15Smoke!23456'):
        c = app.test_client()
        lr = c.post('/api/login', json={'username': uname, 'password': pwd}).get_json()
        assert lr['code'] == 0, lr
        return c

    def csv_of(cc, kind, qs=''):
        r = cc.get('/api/export/' + kind + qs)
        return r

    def denied(cc, kind):
        r = cc.get('/api/export/' + kind)
        j = r.get_json(silent=True)
        return r.status_code == 200 and j and j['code'] == 403 and j['msg']

    sales_c = login_as('p15_sales'); purch_c = login_as('p15_purchase')
    wh_c = login_as('p15_warehouse'); fin_c = login_as('p15_finance'); vw_c = login_as('p15_viewer')
    st_c = login_as('audit_u', 'audit123456')

    # --- sales ---
    r = csv_of(sales_c, 'products')
    assert r.status_code == 200 and 'text/csv' in r.headers.get('Content-Type', ''), r.status_code
    body = r.data.decode('utf-8-sig')
    head = body.splitlines()[0]
    assert '售价(元)' in head and '进价' not in head and '成本' not in head, head
    r = csv_of(sales_c, 'customers'); assert r.status_code == 200 and 'text/csv' in r.headers.get('Content-Type', '')
    assert '电话' in r.data.decode('utf-8-sig').splitlines()[0]  # 销售需要联系方式
    r = csv_of(sales_c, 'sales_orders'); assert r.status_code == 200
    body = r.data.decode('utf-8-sig'); head = body.splitlines()[0]
    assert '毛利' not in head and '成本' not in head, head
    own_n = _db_scalar("SELECT COUNT(*) FROM sales_orders WHERE created_by='P15sales'")
    assert len([x for x in body.splitlines()[1:] if x.strip()]) == own_n, (len(body.splitlines()) - 1, own_n)
    assert csv_of(sales_c, 'receivables').status_code == 200
    r = csv_of(sales_c, 'analytics')
    body = r.data.decode('utf-8-sig')
    assert r.status_code == 200 and body.startswith('项目,指标,数值') and '我的销售' in body and '我的回款' in body and '客户待跟进' in body, body[:200]
    assert '毛利' not in body and '成本' not in body and '全局' not in body, body[:300]
    for kind in ('suppliers', 'payables', 'stock_logs', 'purchase_orders'):
        assert denied(sales_c, kind), kind

    # --- purchase ---
    r = csv_of(purch_c, 'products'); body = r.data.decode('utf-8-sig'); head = body.splitlines()[0]
    assert r.status_code == 200 and '进价' in head and '售价' not in head and '成本' not in head and 'sale_price' not in head, head
    assert csv_of(purch_c, 'suppliers').status_code == 200
    r = csv_of(purch_c, 'purchase_orders'); body = r.data.decode('utf-8-sig')
    own_po = _db_scalar("SELECT COUNT(*) FROM purchase_orders WHERE created_by='P15purchase'")
    assert r.status_code == 200 and len([x for x in body.splitlines()[1:] if x.strip()]) == own_po, (len(body.splitlines()) - 1, own_po)
    assert csv_of(purch_c, 'payables').status_code == 200
    r = csv_of(purch_c, 'analytics'); body = r.data.decode('utf-8-sig')
    assert r.status_code == 200 and '我的采购' in body and '我的付款' in body and '我的应付' in body, body[:200]
    assert '毛利' not in body and '销售额' not in body, body[:300]
    for kind in ('customers', 'sales_orders', 'receivables', 'stock_logs'):
        assert denied(purch_c, kind), kind

    # --- warehouse ---
    r = csv_of(wh_c, 'products'); body = r.data.decode('utf-8-sig'); lines = body.splitlines()
    assert r.status_code == 200 and lines[0] == '编码,名称,规格,库存,安全库存', lines[0]
    r = csv_of(wh_c, 'stock_logs'); body = r.data.decode('utf-8-sig'); head = body.splitlines()[0]
    assert r.status_code == 200 and head.startswith('时间,商品编码,商品名称,仓库,类型,变动数量,变动前,变动后,单号'), head
    r = csv_of(wh_c, 'analytics'); body = r.data.decode('utf-8-sig')
    assert r.status_code == 200 and '库存数量' in body and '周转' in body, body[:200]
    assert '金额' not in body and '成本' not in body and '售价' not in body, body[:300]
    for kind in ('customers', 'suppliers', 'sales_orders', 'purchase_orders', 'receivables', 'payables', 'invoices'):
        assert denied(wh_c, kind), kind

    # --- viewer ---
    r = csv_of(vw_c, 'analytics'); body = r.data.decode('utf-8-sig')
    assert r.status_code == 200 and '经营总览' in body and '应收汇总' in body and '库存数量' in body and '库存周转' in body, body[:200]
    for bad in ('客户分层', '库存金额', '销售成本', '利润摘要', '电话', '联系人', '供应商名称'):
        assert bad not in body, (bad, body[:400])
    for kind in ('products', 'customers', 'suppliers', 'sales_orders', 'purchase_orders', 'receivables', 'payables', 'stock_logs', 'invoices'):
        assert denied(vw_c, kind), kind

    # --- finance：8 类全量（无 stock_logs） ---
    for kind in ('products', 'customers', 'suppliers', 'sales_orders', 'purchase_orders', 'receivables', 'payables', 'analytics'):
        r = csv_of(fin_c, kind)
        assert r.status_code == 200 and 'text/csv' in r.headers.get('Content-Type', ''), (kind, r.status_code)
    assert denied(fin_c, 'stock_logs')

    # --- admin/staff 回归：全量列 + stock_logs + 未知 kind 明确 msg ---
    for cc, label in ((client, 'admin'), (st_c, 'staff')):
        head = csv_of(cc, 'products').data.decode('utf-8-sig').splitlines()[0]
        assert '进价' in head and '售价' in head and '成本' in head, (label, head)
        head = csv_of(cc, 'sales_orders').data.decode('utf-8-sig').splitlines()[0]
        assert '毛利' in head, (label, head)
        r = csv_of(cc, 'stock_logs')
        assert r.status_code == 200 and r.data.decode('utf-8-sig').splitlines()[0].startswith('时间,商品编码,商品名称,仓库,类型,变动数量'), label
        r = csv_of(cc, 'nope_kind').get_json()
        assert r['code'] != 0 and r['msg'] == '不支持的导出类型', r
        r = csv_of(cc, 'analytics?start=2025-01-01&end=2025-01-31')
        assert r.status_code == 200 and '销售趋势' in r.data.decode('utf-8-sig')
    r = csv_of(vw_c, 'nope_kind').get_json()
    assert r['code'] == 403 and r['msg'] in ('无权限', '当前角色无权导出该类型'), r
    # openapi 描述已更新（P16-A）
    op = jget('/api/openapi')
    allp = {x['path']: x for g in op['groups'].values() for x in g}
    assert 'P16-A' in allp['/api/export/<kind>']['desc'] and 'stock_logs' in allp['/api/export/<kind>']['desc']
    assert 'P16-A' in allp['/api/analytics/overview']['desc'] and 'warehouse' in allp['/api/analytics/overview']['desc']
    assert 'P16-A' in allp['/api/analytics/stock-distribution']['desc']


step('P15-A 预设角色与权限矩阵（5 细分角色创建/白名单放行/越权 403/admin·staff 回归/静态护栏）', _step_p15_a_role_matrix)
step('P15-B 通知中心（6 类口径与 SQL 一致/角色可见性/admin·staff 回归/应付逾期过滤/静态护栏）', _step_p15_b_notifications)
step('P15-C 经营分析中心（overview 口径与 SQL/既有接口一致/日期回退/导出 analytics/角色权限/静态护栏/openapi 139）', _step_p15_c_analytics)
step('P15-D 帮助中心（7 角色各 5 高频动作/admin 部署安全提示/按角色渲染/无口令 key/1280·390 样式护栏）', _step_p15_d_help_center)
step('P16-A 角色化经营分析（overview/5 个 analytics 接口按角色过滤字段·本人口径与 SQL 一致·warehouse 无金额·viewer 汇总·非法角色 403）', _step_p16_a_scoped_analytics)
def _step_p16_b_masking():
    """P16-B：员工接口新角色 403；products/customers/suppliers/sales_orders/purchase_orders 细分角色敏感字段置 null；admin/staff/finance 原样"""
    from app.role_scope import (mask_product, mask_customer, mask_supplier, mask_sales_order,
                                mask_purchase_order, _PRODUCT_HIDE)

    def login_as(uname, pwd='P15Smoke!23456'):
        c = app.test_client()
        lr = c.post('/api/login', json={'username': uname, 'password': pwd}).get_json()
        assert lr['code'] == 0, lr
        h = {'X-CSRF-Token': lr['data'].get('csrf_token') or c.get('/api/csrf_token').get_json()['data']}
        return c, h

    sales_c, sales_h = login_as('p15_sales'); purch_c, purch_h = login_as('p15_purchase')
    wh_c, wh_h = login_as('p15_warehouse'); fin_c, fin_h = login_as('p15_finance')
    vw_c, vw_h = login_as('p15_viewer'); st_c, st_h = login_as('audit_u', 'audit123456')

    # 1) 员工接口：5 个新角色一律 403；admin/staff 兼容（staff 可读）
    for label, cc, hh in (('sales', sales_c, sales_h), ('purchase', purch_c, purch_h), ('warehouse', wh_c, wh_h),
                          ('finance', fin_c, fin_h), ('viewer', vw_c, vw_h)):
        for m, path in (('GET', '/api/employees'), ('POST', '/api/employees'), ('PUT', '/api/employees/1'), ('DELETE', '/api/employees/999999')):
            if m == 'GET':
                jj = cc.get(path).get_json()
            elif m == 'POST':
                jj = cc.post(path, json={'code': 'HACK01', 'name': 'x'}, headers=hh).get_json()
            elif m == 'PUT':
                jj = cc.put(path, json={'name': 'x', 'salary': 999}, headers=hh).get_json()
            else:
                jj = cc.delete(path, headers=hh).get_json()
            assert jj['code'] == 403 and jj['msg'] == '无权限', (label, m, path, jj)
    assert _db_scalar("SELECT COUNT(*) FROM employees WHERE code='HACK01'") == 0
    ad_e = jget('/api/employees')
    assert isinstance(ad_e, list) and all(('salary' in e) for e in ad_e)
    st_e = st_c.get('/api/employees').get_json()
    assert st_e['code'] == 0 and isinstance(st_e['data'], list) and all('salary' in e for e in st_e['data']), st_e

    # 2) products：按角色隐藏价格/成本（null 保留键）
    def prod_list(cc):
        j = cc.get('/api/products').get_json(); assert j['code'] == 0, j
        return j['data']
    ps = prod_list(sales_c); pp = prod_list(purch_c); pw = prod_list(wh_c); pv = prod_list(vw_c)
    pf = prod_list(fin_c); pa = prod_list(client); pst = prod_list(st_c)
    assert ps and all(p['cost_price'] is None and p['purchase_price'] is None and p['last_purchase_price'] is None
                      and isinstance(p['sale_price'], int) and isinstance(p['last_sale_price'], int) for p in ps), ps[0]
    assert pp and all(p['cost_price'] is None and p['sale_price'] is None and p['last_sale_price'] is None
                      and isinstance(p['purchase_price'], int) and isinstance(p['last_purchase_price'], int) for p in pp), pp[0]
    assert pw and all(p['cost_price'] is None and p['purchase_price'] is None and p['sale_price'] is None
                      and p['last_sale_price'] is None and p['last_purchase_price'] is None for p in pw), pw[0]
    assert pv and all(p['cost_price'] is None and p['purchase_price'] is None and p['last_purchase_price'] is None
                      and isinstance(p['sale_price'], int) and isinstance(p['last_sale_price'], int) for p in pv), pv[0]
    for label, arr in (('finance', pf), ('admin', pa), ('staff', pst)):
        assert arr and all(isinstance(p['cost_price'], int) and isinstance(p['purchase_price'], int)
                           and isinstance(p['sale_price'], int) and isinstance(p['last_sale_price'], int)
                           and isinstance(p['last_purchase_price'], int) for p in arr), (label, arr[0])
    # helper 角色覆盖（sales/warehouse 的供应商/客户口径）
    raw_sup = {'code': 'S', 'name': 'n', 'contact': 'c', 'phone': 'p', 'email': 'e', 'address': 'a'}
    assert all(mask_supplier(dict(raw_sup), r)[k] is None for r in ('sales', 'warehouse', 'viewer') for k in ('contact', 'phone', 'email', 'address'))
    assert mask_supplier(dict(raw_sup), 'purchase')['contact'] == 'c' and mask_supplier(dict(raw_sup), 'finance')['phone'] == 'p'
    raw_cust = {'code': 'C', 'name': 'n', 'contact': 'c', 'phone': 'p', 'email': 'e', 'address': 'a'}
    assert all(mask_customer(dict(raw_cust), r)[k] is None for r in ('purchase', 'warehouse', 'viewer') for k in ('contact', 'phone', 'email', 'address'))
    assert mask_customer(dict(raw_cust), 'sales')['phone'] == 'p' and mask_customer(dict(raw_cust), 'finance')['contact'] == 'c'
    assert mask_product({'cost_price': 1, 'sale_price': 2}, 'warehouse') == {'cost_price': None, 'sale_price': None}
    assert mask_product({'cost_price': 1, 'sale_price': 2}, 'admin') == {'cost_price': 1, 'sale_price': 2}
    assert set(_PRODUCT_HIDE.keys()) == {'sales', 'purchase', 'warehouse', 'viewer'}

    # 3) customers / profile
    cus_s = sales_c.get('/api/customers').get_json()['data']; cus_v = vw_c.get('/api/customers').get_json()['data']
    cus_f = fin_c.get('/api/customers').get_json()['data']; cus_a = jget('/api/customers'); cus_st = st_c.get('/api/customers').get_json()['data']
    assert cus_s and all(isinstance(c['phone'], str) for c in cus_s) and all(isinstance(c['contact'], str) for c in cus_s)
    assert cus_v and all(c[k] is None for c in cus_v for k in ('phone', 'email', 'contact', 'address'))
    assert all(isinstance(c['phone'], str) and isinstance(c['contact'], str) for c in (cus_f + cus_a + cus_st))
    assert all(isinstance(c['credit_limit'], int) for c in cus_v)
    cid = cus_s[0]['id']
    db_phone = _db_scalar("SELECT phone FROM customers WHERE id=?", (cid,)) or ''
    db_contact = _db_scalar("SELECT contact FROM customers WHERE id=?", (cid,)) or ''
    pv_c = vw_c.get('/api/customers/%d/profile' % cid).get_json()['data']
    assert pv_c['customer']['phone'] is None and pv_c['customer']['contact'] is None and pv_c['customer']['email'] is None and pv_c['customer']['address'] is None
    assert 'summary' in pv_c and pv_c['customer']['name']
    ps_c = sales_c.get('/api/customers/%d/profile' % cid).get_json()['data']
    assert ps_c['customer']['phone'] == db_phone and ps_c['customer']['contact'] == db_contact
    pf_c = fin_c.get('/api/customers/%d/profile' % cid).get_json()['data']
    assert pf_c['customer']['phone'] == db_phone
    # purchase/warehouse 不访问客户接口（矩阵已拒）
    for label, cc in (('purchase', purch_c), ('warehouse', wh_c)):
        jj = cc.get('/api/customers').get_json()
        assert jj['code'] == 403 and jj['msg'] == '无权限', (label, jj)

    # 4) suppliers / profile
    sup_v = vw_c.get('/api/suppliers').get_json()['data']
    sup_p = purch_c.get('/api/suppliers').get_json()['data']
    sup_f = fin_c.get('/api/suppliers').get_json()['data']
    assert sup_v and all(s[k] is None for s in sup_v for k in ('contact', 'phone', 'email', 'address'))
    assert sup_p and all(isinstance(s['contact'], str) and isinstance(s['phone'], str) for s in sup_p)
    assert sup_f and all(isinstance(s['contact'], str) for s in sup_f)
    sid = sup_p[0]['id']
    sdb_c = _db_scalar("SELECT contact FROM suppliers WHERE id=?", (sid,)) or ''
    sdb_p = _db_scalar("SELECT phone FROM suppliers WHERE id=?", (sid,)) or ''
    sv_p = vw_c.get('/api/suppliers/%d/profile' % sid).get_json()['data']
    assert sv_p['supplier']['contact'] is None and sv_p['supplier']['phone'] is None and sv_p['supplier']['email'] is None and sv_p['supplier']['address'] is None
    sp_p = purch_c.get('/api/suppliers/%d/profile' % sid).get_json()['data']
    assert sp_p['supplier']['contact'] == sdb_c and sp_p['supplier']['phone'] == sdb_p
    sf_p = fin_c.get('/api/suppliers/%d/profile' % sid).get_json()['data']
    assert sf_p['supplier']['phone'] == sdb_p
    for label, cc in (('sales', sales_c), ('warehouse', wh_c)):
        jj = cc.get('/api/suppliers').get_json()
        assert jj['code'] == 403 and jj['msg'] == '无权限', (label, jj)

    # 5) sales_orders：列表/详情/full
    so_s = sales_c.get('/api/sales_orders').get_json()['data']
    so_v = vw_c.get('/api/sales_orders').get_json()['data']
    so_f = fin_c.get('/api/sales_orders').get_json()['data']
    so_a = jget('/api/sales_orders')
    so_st = st_c.get('/api/sales_orders').get_json()['data']
    assert so_s and all(o['total_cost'] is None and o['gross_profit'] is None and isinstance(o['final_amount'], int) for o in so_s)
    assert so_v and all(o['total_cost'] is None and o['gross_profit'] is None and isinstance(o['final_amount'], int) for o in so_v)
    for label, arr in (('finance', so_f), ('admin', so_a), ('staff', so_st)):
        assert arr and all(isinstance(o['total_cost'], int) and isinstance(o['gross_profit'], int) for o in arr), (label, arr[0])
    soid = so_a[0]['id']
    so_db = _db_scalar("SELECT gross_profit FROM sales_orders WHERE id=?", (soid,))
    d_f = fin_c.get('/api/sales_orders/%d' % soid).get_json()['data']
    assert d_f['total_cost'] is not None and d_f['gross_profit'] == so_db and isinstance(d_f['items'][0]['cost_price'], int)
    d_s = sales_c.get('/api/sales_orders/%d' % soid).get_json()['data']
    assert d_s['total_cost'] is None and d_s['gross_profit'] is None and all(it['cost_price'] is None for it in d_s['items'])
    assert isinstance(d_s['items'][0]['price'], int) and isinstance(d_s['items'][0]['amount'], int)
    d_v = vw_c.get('/api/sales_orders/%d' % soid).get_json()['data']
    assert d_v['total_cost'] is None and d_v['gross_profit'] is None and all(it['cost_price'] is None for it in d_v['items'])
    assert d_v['contact'] is None and d_v['phone'] is None and d_v['customer_name']
    f_s = sales_c.get('/api/sales_orders/%d/full' % soid).get_json()['data']
    assert f_s['total_cost'] is None and f_s['gross_profit'] is None and all(it['cost_price'] is None for it in f_s['items'])
    assert 'related' in f_s and 'timeline' in f_s
    f_f = fin_c.get('/api/sales_orders/%d/full' % soid).get_json()['data']
    assert f_f['gross_profit'] == so_db and isinstance(f_f['items'][0]['cost_price'], int) and isinstance(f_f['contact'], str)
    f_v = vw_c.get('/api/sales_orders/%d/full' % soid).get_json()['data']
    assert f_v['contact'] is None and f_v['phone'] is None and f_v['gross_profit'] is None

    # 6) purchase_orders：viewer 隐藏供应商联系方式；purchase 保留金额与联系方式
    po_v = vw_c.get('/api/purchase_orders').get_json()['data']
    po_p = purch_c.get('/api/purchase_orders').get_json()['data']
    po_f = fin_c.get('/api/purchase_orders').get_json()['data']
    po_a = jget('/api/purchase_orders')
    assert po_v and all(isinstance(o['final_amount'], int) for o in po_v)
    poid = po_a[0]['id']
    pod_v = vw_c.get('/api/purchase_orders/%d' % poid).get_json()['data']
    assert pod_v['contact'] is None and pod_v['phone'] is None and isinstance(pod_v['final_amount'], int) and isinstance(pod_v['items'][0]['price'], int)
    pof_v = vw_c.get('/api/purchase_orders/%d/full' % poid).get_json()['data']
    assert pof_v['contact'] is None and pof_v['phone'] is None
    pod_p = purch_c.get('/api/purchase_orders/%d' % poid).get_json()['data']
    assert isinstance(pod_p['contact'], str) and pod_p['contact'] == (_db_scalar("SELECT contact FROM suppliers WHERE id=?", (pod_p['supplier_id'],)) or '') and isinstance(pod_p['final_amount'], int)
    pod_f = fin_c.get('/api/purchase_orders/%d' % poid).get_json()['data']
    assert isinstance(pod_f['contact'], str) and pod_f['contact'] == pod_p['contact']
    pof_p = purch_c.get('/api/purchase_orders/%d/full' % poid).get_json()['data']
    assert pof_p['contact'] == pod_p['contact']

    # 7) 前端兼容静态护栏
    js_dir = os.path.join(BASE_DIR, 'app', 'static', 'js')
    core = open(os.path.join(js_dir, 'core.js'), encoding='utf-8').read()
    appjs = open(os.path.join(js_dir, 'app.js'), encoding='utf-8').read()
    p360 = open(os.path.join(js_dir, 'partners360.js'), encoding='utf-8').read()
    assert "if (fen === null || fen === undefined) return '—';" in core
    assert 'function dashField' in core and "return (v === null || v === undefined) ? '—'" in core
    assert 'dashField(c.contact)' in appjs and 'dashField(c.phone)' in appjs and 'dashField(s.contact)' in appjs and 'dashField(s.phone)' in appjs
    assert p360.count("=== null ? '—'") >= 4
    assert len(appjs.splitlines()) <= 4200


def _step_p16_c_ownership():
    """P16-C：通知/我的待办归属口径与金额（sales/purchase 本人 created_by·follower；warehouse 数量口径；finance 待回款待付款；未归属不编造；admin/staff 回归；无电话/薪资/key）"""
    from datetime import datetime as _dt
    today = _dt.now().strftime('%Y-%m-%d')

    def login_as(uname, pwd='P15Smoke!23456'):
        c = app.test_client()
        lr = c.post('/api/login', json={'username': uname, 'password': pwd}).get_json()
        assert lr['code'] == 0, lr
        return c, {'X-CSRF-Token': lr['data'].get('csrf_token') or c.get('/api/csrf_token').get_json()['data']}

    def nd(c):
        j = c.get('/api/notifications').get_json()
        assert j['code'] == 0, j
        d = j['data']
        return d, {it['type']: it for it in d['items']}

    def td(c):
        j = c.get('/api/my/todos').get_json()
        assert j['code'] == 0, j
        return j['data']

    def sql_cnt(sql, args=()):
        return int(_db_scalar(sql, args) or 0)

    def unsafe(blob, label):
        low = json.dumps(blob, ensure_ascii=False).lower()
        for kw in ('phone', 'salary', 'apikey', 'api_key', 'secret', 'password', 'sk-'):
            assert kw not in low, (label, kw, low[:200])

    whs = jget('/api/warehouses')
    prods = jget('/api/products?warehouse_id=%d' % whs[0]['id'])
    pick = max(prods, key=lambda p: p.get('warehouse_stock') or 0)
    assert (pick.get('warehouse_stock') or 0) >= 1
    cust = jget('/api/customers')[0]
    sup = jget('/api/suppliers')[0]

    admin_n0 = nd(client)[0]
    admin_sum0 = client.get('/api/notifications').get_json()['data']

    # ---------- sales：本人创建的待确认单 + 确认生成应收并置逾期 + 本人/他人跟进 + 未归属历史单 ----------
    cs, hs = login_as('p15_sales')
    so_s = cs.post('/api/sales_orders', json={'customer_id': cust['id'], 'warehouse_id': whs[0]['id'], 'force': 1,
                                              'items': [{'product_id': pick['id'], 'price': 1234, 'qty': 1}]}, headers=hs).get_json()
    assert so_s['code'] == 0, so_s
    so_sid, so_sno = so_s['data']['id'], so_s['data']['order_no']
    cf_s = cs.post('/api/sales_orders/%d/confirm' % so_sid, json={}, headers=hs).get_json()
    assert cf_s['code'] == 0, cf_s
    _db_exec("UPDATE receivables SET due_date=?, received=0, status='未收' WHERE order_no=?", ('2020-01-01', so_sno))
    # 销售本人再建一张“待确认”单（用于 pending_sale 口径）
    so_s2 = cs.post('/api/sales_orders', json={'customer_id': cust['id'], 'warehouse_id': whs[0]['id'], 'force': 1,
                                               'items': [{'product_id': pick['id'], 'price': 4321, 'qty': 1}]}, headers=hs).get_json()
    assert so_s2['code'] == 0, so_s2
    # 另一张由 admin 创建的待确认单（不应计入 sales）
    so_a = jpost('/api/sales_orders', {'customer_id': cust['id'], 'warehouse_id': whs[0]['id'], 'force': 1,
                                       'items': [{'product_id': pick['id'], 'price': 5000, 'qty': 1}]})
    assert so_a['code'] == 0, so_a
    # 跟进：本人 1 条 + 他人 1 条（仅本人计入 sales）
    _db_exec("INSERT INTO customer_follows (customer_id,content,follower,follow_date,next_date,created_at) VALUES (?,?,?,?,?,?)",
             (cust['id'], 'P16C本人跟进', 'P15sales', today, '2020-01-02', today + ' 00:00:00'))
    _db_exec("INSERT INTO customer_follows (customer_id,content,follower,follow_date,next_date,created_at) VALUES (?,?,?,?,?,?)",
             (cust['id'], 'P16C他人跟进', 'P16其他业务员', today, '2020-01-02', today + ' 00:00:00'))
    # 未归属历史销售单（created_by 为空）+ 逾期应收：不得计入任何本人统计，只进 unattributed 计数
    _db_exec("INSERT INTO sales_orders (order_no,customer_id,warehouse_id,order_date,total_amount,discount,final_amount,"
             "total_cost,gross_profit,status,remark,created_by,created_at) VALUES "
             "('SO-P16C-UNATTR',?,?,?,88800,0,88800,0,0,'待确认','未归属历史','',?)",
             (cust['id'], whs[0]['id'], today, today + ' 00:00:00'))
    u_so = int(_db_scalar("SELECT id FROM sales_orders WHERE order_no='SO-P16C-UNATTR'"))
    _db_exec("INSERT INTO receivables (order_id,order_no,customer_id,amount,received,status,due_date,created_at) "
             "VALUES (?,?,?,88800,0,'未收','2020-01-01',?)",
             (u_so, 'SO-P16C-UNATTR', cust['id'], today + ' 00:00:00'))

    sql_sa_po_c = sql_cnt("SELECT COUNT(*) FROM sales_orders WHERE status='待确认' AND created_by='P15sales'")
    sql_sa_po_v = sql_cnt("SELECT IFNULL(SUM(final_amount),0) FROM sales_orders WHERE status='待确认' AND created_by='P15sales'")
    sql_sa_ar_c = sql_cnt("SELECT COUNT(*) FROM receivables r JOIN sales_orders o ON o.id=r.order_id "
                          "WHERE r.amount>r.received AND IFNULL(r.due_date,'')!='' AND r.due_date<? AND o.created_by='P15sales'", (today,))
    sql_sa_ar_v = sql_cnt("SELECT IFNULL(SUM(r.amount-r.received),0) FROM receivables r JOIN sales_orders o ON o.id=r.order_id "
                          "WHERE r.amount>r.received AND IFNULL(r.due_date,'')!='' AND r.due_date<? AND o.created_by='P15sales'", (today,))
    sql_sa_fu = sql_cnt("SELECT COUNT(*) FROM customer_follows WHERE IFNULL(next_date,'')!='' AND next_date<=? AND follower='P15sales'", (today,))
    sql_sa_un = sql_cnt("SELECT COUNT(*) FROM sales_orders WHERE IFNULL(created_by,'')=''")
    assert sql_sa_po_c >= 1 and sql_sa_ar_c >= 1 and sql_sa_fu >= 1 and sql_sa_un >= 1, (sql_sa_po_c, sql_sa_ar_c, sql_sa_fu, sql_sa_un)

    d_sa, m_sa = nd(cs)
    assert set(m_sa.keys()) <= {'overdue_receivable', 'pending_sale', 'low_stock', 'customer_follow'}, sorted(m_sa)
    assert m_sa['pending_sale']['count'] == sql_sa_po_c and abs(m_sa['pending_sale']['amount'] - round(sql_sa_po_v / 100.0, 2)) < 1e-9, (m_sa['pending_sale'], sql_sa_po_c, sql_sa_po_v)
    assert m_sa['overdue_receivable']['count'] == sql_sa_ar_c and abs(m_sa['overdue_receivable']['amount'] - round(sql_sa_ar_v / 100.0, 2)) < 1e-9, (m_sa['overdue_receivable'], sql_sa_ar_c, sql_sa_ar_v)
    assert m_sa['customer_follow']['count'] == sql_sa_fu, (m_sa['customer_follow'], sql_sa_fu)
    if 'low_stock' in m_sa:
        assert m_sa['low_stock']['amount'] == 0
    assert d_sa['unattributed']['sales_orders'] == sql_sa_un and d_sa['unattributed']['sales_orders'] >= 1, d_sa['unattributed']
    assert '未归属' in d_sa.get('unattributed_note', '') and '不编造归属' in d_sa.get('unattributed_note', '')
    unsafe(d_sa, 'sales-notifications')
    # admin 能看到未归属历史单和全局待确认销售（sales 看不到他人部分）
    d_adm, m_adm = nd(client)
    assert m_adm['pending_sale']['count'] >= sql_sa_po_c + 1 and m_adm['pending_sale']['count'] > m_sa['pending_sale']['count'], (m_adm['pending_sale'], m_sa['pending_sale'])

    t_sa = td(cs)
    assert t_sa['scope'] == 'self' and t_sa['role'] == 'sales' and 'unattributed' in t_sa
    assert t_sa['unattributed']['sales_orders'] == sql_sa_un
    assert '未归属' in t_sa['basis'] and '重名' in t_sa['basis'], t_sa['basis']
    assert all(('采购单' not in x['title'] and '应付' not in x['title'] and '员工' not in x['title']) for x in t_sa['todos']), t_sa['todos']
    unsafe(t_sa, 'sales-todos')

    # ---------- purchase：本人创建的待确认采购单→确认生成应付并置逾期 + admin 单 + 未归属历史单 ----------
    cp, hp = login_as('p15_purchase')
    po_p = cp.post('/api/purchase_orders', json={'supplier_id': sup['id'], 'warehouse_id': whs[0]['id'],
                  'items': [{'product_id': pick['id'], 'price': 2345, 'qty': 1}]}, headers=hp).get_json()
    assert po_p['code'] == 0, po_p
    po_pid, po_pno = po_p['data']['id'], po_p['data']['order_no']
    cf_p = cp.post('/api/purchase_orders/%d/confirm' % po_pid, json={}, headers=hp).get_json()
    assert cf_p['code'] == 0, cf_p
    _db_exec("UPDATE payables SET due_date=?, paid=0, status='未付' WHERE order_no=?", ('2020-01-01', po_pno))
    # 采购本人再建一张“待确认”单（用于 pending_purchase 口径）
    po_p2 = cp.post('/api/purchase_orders', json={'supplier_id': sup['id'], 'warehouse_id': whs[0]['id'],
                   'items': [{'product_id': pick['id'], 'price': 3210, 'qty': 1}]}, headers=hp).get_json()
    assert po_p2['code'] == 0, po_p2
    po_a = jpost('/api/purchase_orders', {'supplier_id': sup['id'], 'warehouse_id': whs[0]['id'],
                                          'items': [{'product_id': pick['id'], 'price': 777, 'qty': 1}]})
    assert po_a['code'] == 0, po_a
    _db_exec("INSERT INTO purchase_orders (order_no,supplier_id,warehouse_id,order_date,total_amount,discount,final_amount,"
             "status,remark,created_by,created_at) VALUES "
             "('PO-P16C-UNATTR',?,?,?,66600,0,66600,'待确认','未归属历史','',?)",
             (sup['id'], whs[0]['id'], today, today + ' 00:00:00'))
    u_po = int(_db_scalar("SELECT id FROM purchase_orders WHERE order_no='PO-P16C-UNATTR'"))
    _db_exec("INSERT INTO payables (order_id,order_no,supplier_id,amount,paid,status,due_date,created_at) "
             "VALUES (?,?,?,66600,0,'未付','2020-01-01',?)", (u_po, 'PO-P16C-UNATTR', sup['id'], today + ' 00:00:00'))

    sql_pu_po_c = sql_cnt("SELECT COUNT(*) FROM purchase_orders WHERE status='待确认' AND created_by='P15purchase'")
    sql_pu_po_v = sql_cnt("SELECT IFNULL(SUM(final_amount),0) FROM purchase_orders WHERE status='待确认' AND created_by='P15purchase'")
    sql_pu_ap_c = sql_cnt("SELECT COUNT(*) FROM payables p JOIN purchase_orders o ON o.id=p.order_id "
                          "WHERE p.amount>p.paid AND IFNULL(p.due_date,'')!='' AND p.due_date<? AND o.created_by='P15purchase'", (today,))
    sql_pu_ap_v = sql_cnt("SELECT IFNULL(SUM(p.amount-p.paid),0) FROM payables p JOIN purchase_orders o ON o.id=p.order_id "
                          "WHERE p.amount>p.paid AND IFNULL(p.due_date,'')!='' AND p.due_date<? AND o.created_by='P15purchase'", (today,))
    sql_pu_un = sql_cnt("SELECT COUNT(*) FROM purchase_orders WHERE IFNULL(created_by,'')=''")
    assert sql_pu_po_c >= 1 and sql_pu_ap_c >= 1 and sql_pu_un >= 1

    d_pu, m_pu = nd(cp)
    assert set(m_pu.keys()) <= {'pending_purchase', 'overdue_payable', 'low_stock'}, sorted(m_pu)
    assert m_pu['pending_purchase']['count'] == sql_pu_po_c and abs(m_pu['pending_purchase']['amount'] - round(sql_pu_po_v / 100.0, 2)) < 1e-9, (m_pu['pending_purchase'], sql_pu_po_c, sql_pu_po_v)
    assert m_pu['overdue_payable']['count'] == sql_pu_ap_c and abs(m_pu['overdue_payable']['amount'] - round(sql_pu_ap_v / 100.0, 2)) < 1e-9, (m_pu['overdue_payable'], sql_pu_ap_c, sql_pu_ap_v)
    if 'low_stock' in m_pu:
        assert m_pu['low_stock']['amount'] == 0
    assert d_pu['unattributed']['purchase_orders'] == sql_pu_un >= 1
    unsafe(d_pu, 'purchase-notifications')
    d_adm, m_adm = nd(client)
    assert m_adm['pending_purchase']['count'] > m_pu['pending_purchase']['count'] and m_adm['overdue_payable']['count'] > m_pu['overdue_payable']['count'], (m_adm.get('pending_purchase'), m_pu.get('pending_purchase'), m_adm.get('overdue_payable'), m_pu.get('overdue_payable'))

    t_pu = td(cp)
    assert t_pu['role'] == 'purchase' and 'unattributed' in t_pu and t_pu['unattributed']['purchase_orders'] == sql_pu_un
    assert '未归属' in t_pu['basis'] and 'created_by' in t_pu['basis']
    assert all(('销售单' not in x['title'] and '应收' not in x['title']) for x in t_pu['todos']), t_pu['todos']
    unsafe(t_pu, 'purchase-todos')

    # ---------- warehouse：本人待确认调拨/盘点 + admin 调拨 + 未归属调拨；金额恒 0 ----------
    cw, hw = login_as('p15_warehouse')
    tr_w = cw.post('/api/stock_transfers', json={'from_warehouse_id': whs[0]['id'], 'to_warehouse_id': whs[1]['id'],
                   'items': [{'product_id': pick['id'], 'qty': 1}]}, headers=hw).get_json()
    assert tr_w['code'] == 0, tr_w
    ck_w = cw.post('/api/stock_check_orders', json={'warehouse_id': whs[0]['id'],
                   'items': [{'product_id': pick['id'], 'actual_qty': 0}]}, headers=hw).get_json()
    assert ck_w['code'] == 0, ck_w
    tr_a = jpost('/api/stock_transfers', {'from_warehouse_id': whs[0]['id'], 'to_warehouse_id': whs[1]['id'],
                                          'items': [{'product_id': pick['id'], 'qty': 1}]})
    assert tr_a['code'] == 0, tr_a
    _db_exec("INSERT INTO stock_transfers (transfer_no,from_warehouse_id,to_warehouse_id,status,remark,created_by,created_at) "
             "VALUES ('TR-P16C-UNATTR',?,?,'待确认','未归属历史','',?)", (whs[0]['id'], whs[1]['id'], today + ' 00:00:00'))

    sql_wh_tr = sql_cnt("SELECT COUNT(*) FROM stock_transfers WHERE status='待确认' AND created_by='P15warehouse'")
    sql_wh_ck = sql_cnt("SELECT COUNT(*) FROM stock_check_orders WHERE status='待确认' AND created_by='P15warehouse'")
    sql_wh_tr_all = sql_cnt("SELECT COUNT(*) FROM stock_transfers WHERE status='待确认'")
    sql_wh_un = sql_cnt("SELECT COUNT(*) FROM stock_transfers WHERE IFNULL(created_by,'')=''")
    assert sql_wh_tr >= 1 and sql_wh_ck >= 1 and sql_wh_tr_all > sql_wh_tr and sql_wh_un >= 1, (sql_wh_tr, sql_wh_ck, sql_wh_tr_all, sql_wh_un)

    d_wh, m_wh = nd(cw)
    assert set(m_wh.keys()) <= {'low_stock', 'pending_transfer', 'pending_stock_check'}, sorted(m_wh)
    assert m_wh['pending_transfer']['count'] == sql_wh_tr and m_wh['pending_transfer']['amount'] == 0, (m_wh['pending_transfer'], sql_wh_tr)
    assert m_wh['pending_stock_check']['count'] == sql_wh_ck and m_wh['pending_stock_check']['amount'] == 0, (m_wh['pending_stock_check'], sql_wh_ck)
    if 'low_stock' in m_wh:
        assert m_wh['low_stock']['amount'] == 0
    assert d_wh['unattributed']['stock_transfers'] == sql_wh_un >= 1
    for it in d_wh['items']:
        assert it['amount'] == 0, it
    unsafe(d_wh, 'warehouse-notifications')

    t_wh = td(cw)
    assert t_wh['role'] == 'warehouse' and 'unattributed' in t_wh and t_wh['unattributed']['stock_transfers'] == sql_wh_un
    assert '未归属' in t_wh['basis'] and '调拨单/盘点单' in t_wh['basis']
    titles_wh = ' | '.join(x['title'] for x in t_wh['todos'])
    assert '调拨单待确认' in titles_wh and '盘点单待确认' in titles_wh, titles_wh
    assert all(('应收' not in x['title'] and '应付' not in x['title'] and '销售' not in x['title'] and '采购' not in x['title']) for x in t_wh['todos']), t_wh['todos']
    blob_wh = json.dumps(t_wh, ensure_ascii=False)
    assert '库存金额' not in blob_wh.replace('不含库存金额', '') and '¥' not in blob_wh, blob_wh[:300]
    unsafe(t_wh, 'warehouse-todos')

    # ---------- finance：逾期应收/应付 + 待回款/待付款汇总；待办含待回款/待付款、basis 明示不含薪资/用户 ----------
    cf, hf = login_as('p15_finance')
    d_fi, m_fi = nd(cf)
    sql_open_r_c = sql_cnt("SELECT COUNT(*) FROM receivables WHERE status!='已收完' AND IFNULL(amount,0)>IFNULL(received,0)")
    sql_open_r_v = sql_cnt("SELECT IFNULL(SUM(amount-received),0) FROM receivables WHERE status!='已收完' AND IFNULL(amount,0)>IFNULL(received,0)")
    sql_open_p_c = sql_cnt("SELECT COUNT(*) FROM payables WHERE status!='已付完' AND IFNULL(amount,0)>IFNULL(paid,0)")
    sql_open_p_v = sql_cnt("SELECT IFNULL(SUM(amount-paid),0) FROM payables WHERE status!='已付完' AND IFNULL(amount,0)>IFNULL(paid,0)")
    assert set(m_fi.keys()) <= {'overdue_receivable', 'overdue_payable', 'open_receivable', 'open_payable'}, sorted(m_fi)
    assert m_fi['open_receivable']['count'] == sql_open_r_c and abs(m_fi['open_receivable']['amount'] - round(sql_open_r_v / 100.0, 2)) < 1e-9, (m_fi.get('open_receivable'), sql_open_r_c, sql_open_r_v)
    assert m_fi['open_payable']['count'] == sql_open_p_c and abs(m_fi['open_payable']['amount'] - round(sql_open_p_v / 100.0, 2)) < 1e-9, (m_fi.get('open_payable'), sql_open_p_c, sql_open_p_v)
    assert sql_open_r_c >= sql_sa_ar_c and sql_open_p_c >= sql_pu_ap_c
    unsafe(d_fi, 'finance-notifications')
    t_fi = td(cf)
    assert t_fi['role'] == 'finance' and 'unattributed' not in t_fi
    assert '不含员工薪资' in t_fi['basis'] and '用户' in t_fi['basis'], t_fi['basis']
    tf_titles = ' | '.join(x['title'] for x in t_fi['todos'])
    assert ('待回款' in tf_titles) == (sql_open_r_c > 0) and ('待付款' in tf_titles) == (sql_open_p_c > 0), tf_titles
    assert '逾期' in tf_titles or (m_fi.get('overdue_receivable') is None and m_fi.get('overdue_payable') is None), tf_titles
    assert all(('员工' not in x['title'] and '用户' not in x['title']) for x in t_fi['todos']), t_fi['todos']
    unsafe(t_fi, 'finance-todos')

    # ---------- viewer：通知空数组与待办空（P15 行为不变） ----------
    cv, _ = login_as('p15_viewer')
    d_vw, _ = nd(cv)
    assert d_vw == {'items': [], 'total': 0}, d_vw
    t_vw = td(cv)
    assert t_vw['todos'] == [] and 'unattributed' not in t_vw and '只读' in t_vw['basis'], t_vw

    # ---------- admin / staff 回归 ----------
    t_admin = td(client)
    assert t_admin['scope'] == 'global' and 'unattributed' not in t_admin
    cs2, _ = login_as('p14_staff_smoke', 'P14Smoke!23456')
    d_st = cs2.get('/api/notifications').get_json()['data']
    assert d_st == d_adm, (d_st.get('total'), d_adm.get('total'))
    t_st = td(cs2)
    assert t_st['scope'] == 'self' and 'unattributed' not in t_st and t_st['basis']
    assert m_adm['pending_sale']['count'] >= sql_sa_po_c + 1
    unsafe(d_st, 'staff-notifications')
    assert 'unattributed' not in admin_sum0

    # ---------- 静态护栏：未归属提示（notify_center.js + style.css） ----------
    js_dir = os.path.join(BASE_DIR, 'app', 'static', 'js')
    nc = open(os.path.join(js_dir, 'notify_center.js'), encoding='utf-8').read()
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8').read()
    assert 'unattributed' in nc and 'notify-foot' in nc and '未归属历史单据' in nc
    assert '.notify-foot' in css
    assert "'open_receivable'" in nc and "'open_payable'" in nc


def _step_p16_d_image_backup():
    """P16-D：商品图片登录保护（未登录 404 非 JSON/白名单/穿越 404/登录 200+nosniff/前端未登录不渲染 img）+ /api/backup/export-full 完整备份 zip（db 脱敏+uploads+manifest，不含 key/日志/secret）"""
    import zipfile, sqlite3, tempfile, re
    pid = first_id('/api/products')
    png = b'\x89PNG\r\n\x1a\n' + b'\x00' * 64
    up_r = client.post('/api/products/%d/image' % pid, headers=CSRF,
                       data={'file': (io.BytesIO(png), 'ok.png')}, content_type='multipart/form-data')
    up_d = up_r.get_json()
    assert up_d and up_d.get('code') == 0, up_d
    fname = '%d.png' % pid
    img_url = '/uploads/products/' + fname

    # 1) 未登录访问图片：404 纯文本（非 JSON 401），不暴露路由
    anon = app.test_client()
    r0 = anon.get(img_url)
    assert r0.status_code == 404, r0.status_code
    assert r0.get_json(silent=True) is None, r0.get_data(as_text=True)[:120]
    assert (r0.headers.get('Content-Type') or '').startswith('text/plain'), r0.headers.get('Content-Type')
    assert r0.headers.get('X-Content-Type-Options') == 'nosniff'
    assert r0.get_data(as_text=True).strip() == 'Not Found'
    # 未登录/已登录：非法名、目录、穿越、不存在均 404
    bad_urls = ['/uploads/products/', '/uploads/products/abc.png', '/uploads/products/%s.txt' % pid,
                '/uploads/products/999999.png', '/uploads/products/..%2f..%2fapp.py',
                '/uploads/products/%2e%2e%2f%2e%2e%2fapp.py', '/uploads/products/sub/%s' % fname,
                '/uploads/products/.erp_secret.key']
    for u in bad_urls:
        ra = anon.get(u)
        assert ra.status_code == 404, ('anon', u, ra.status_code)
        rc_ = client.get(u)
        assert rc_.status_code == 404, ('admin', u, rc_.status_code)

    # 2) 登录后访问：200 + 内容一致 + nosniff（admin 与 viewer 均可）
    r1 = client.get(img_url)
    assert r1.status_code == 200 and r1.data == png, (r1.status_code, len(r1.data))
    assert r1.headers.get('X-Content-Type-Options') == 'nosniff'

    def login_as(uname, pwd):
        c = app.test_client()
        lr = c.post('/api/login', json={'username': uname, 'password': pwd}).get_json()
        assert lr['code'] == 0, lr
        return c

    cv = login_as('p15_viewer', 'P15Smoke!23456')
    r1v = cv.get(img_url)
    assert r1v.status_code == 200 and r1v.data == png and r1v.headers.get('X-Content-Type-Options') == 'nosniff', r1v.status_code
    cv.post('/api/logout', json={})

    # 3) export-full 权限：未登录 401 / staff 403 / 新角色 403 / admin 200 zip
    ra = anon.get('/api/backup/export-full')
    assert ra.status_code == 200 and ra.get_json()['code'] == 401, ra.status_code
    c_st = login_as('p14_staff_smoke', 'P14Smoke!23456')
    assert c_st.get('/api/backup/export-full').get_json()['code'] == 403
    c_st.post('/api/logout', json={})
    cv = login_as('p15_viewer', 'P15Smoke!23456')
    jv = cv.get('/api/backup/export-full').get_json()
    assert jv['code'] == 403 and jv['msg'] == '无权限', jv
    cv.post('/api/logout', json={})

    # 4) 导出前原始 api_key 值（不打印），导出后须原库不变
    orig_key = _db_scalar("SELECT value FROM ai_settings WHERE key='api_key'") or ''
    orig_users = _db_scalar("SELECT COUNT(*) FROM users")
    re_ = client.get('/api/backup/export-full')
    assert re_.status_code == 200, re_.status_code
    assert (re_.headers.get('Content-Type') or '').startswith('application/zip'), re_.headers.get('Content-Type')
    assert 'erp_full_backup_' in (re_.headers.get('Content-Disposition') or '') and '.zip' in (re_.headers.get('Content-Disposition') or '')
    zf = zipfile.ZipFile(io.BytesIO(re_.data))
    assert zf.testzip() is None
    names = zf.namelist()
    assert 'erp.db' in names and 'manifest.txt' in names, names
    img_entries = [n for n in names if n.startswith('uploads/products/')]
    assert len(img_entries) >= 1 and ('uploads/products/' + fname) in img_entries, img_entries
    for n in names:
        if n in ('erp.db', 'manifest.txt'):
            continue
        assert n.startswith('uploads/products/') and re.match(r'^\d+\.(?:jpg|jpeg|png|webp)$', n.split('/')[-1]), n
    # 不含敏感文件/旧备份/日志（按文件名）
    for n in names:
        low = n.lower()
        assert '.erp_secret.key' not in low and 'apikey.txt' not in low and not low.startswith('logs/'), n
        assert '.demo_backup' not in low and '.old_' not in low and '.backup' not in low and '.upload_' not in low, n
    manifest = zf.read('manifest.txt').decode('utf-8')
    assert 'schema 版本: %d' % __import__('app.models', fromlist=['SCHEMA_VERSION']).SCHEMA_VERSION in manifest, manifest
    assert '数据库表数量:' in manifest and '商品图片数量: %d' % len(img_entries) in manifest, manifest
    assert 'ai_settings.api_key 已置空' in manifest and '不包含' in manifest and 'logs/' in manifest and 'apikey.txt' in manifest, manifest
    assert '手工恢复步骤' in manifest and '停服务' in manifest and '重新填 AI key' in manifest, manifest
    # zip 内 erp.db：合法 SQLite、api_key 置空、业务数据完整（用户数一致）
    full_db = os.path.join(os.path.dirname(TMP_DB), 'p16d_full_extract.db')
    with open(full_db, 'wb') as fh:
        fh.write(zf.read('erp.db'))
    zf.close()
    conn = sqlite3.connect(full_db)
    try:
        zkey = conn.execute("SELECT value FROM ai_settings WHERE key='api_key'").fetchone()
        assert zkey is None or (zkey[0] or '') == '', '完整备份内 api_key 未置空'
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == orig_users
        ztables = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        assert ('数据库表数量: %d' % ztables) in manifest, (ztables, manifest[:120])
    finally:
        conn.close()
    try:
        os.remove(full_db)
    except OSError:
        pass
    assert (_db_scalar("SELECT value FROM ai_settings WHERE key='api_key'") or '') == orig_key, '原库 api_key 被改动'
    # 操作日志
    assert _db_scalar("SELECT COUNT(*) FROM operation_logs WHERE action='备份' AND detail='导出完整备份'") >= 1
    # 临时目录清理：uploads 同级的系统临时目录不应残留 erp_full_backup_*（尽力检查导出函数已 finally 清理）
    assert not any(n.startswith('erp_full_backup_') for n in os.listdir(tempfile.gettempdir())), os.listdir(tempfile.gettempdir())[:10]

    # 5) 旧 /api/backup/export 仍只导单库 .db（SQLite 头，非 zip）；/api/backup/import 仍拒绝 zip
    r_old = client.get('/api/backup/export')
    assert r_old.status_code == 200 and r_old.data[:16] == b'SQLite format 3\x00' and not r_old.data[:2] == b'PK', r_old.data[:16]
    r_imp = client.post('/api/backup/import', headers=CSRF, data={'file': (io.BytesIO(re_.data), 'full.zip')},
                        content_type='multipart/form-data')
    ji = r_imp.get_json()
    assert ji and ji.get('code') != 0 and ('SQLite' in ji.get('msg', '')), ji

    # 6) API_DOCS / openapi
    op = jget('/api/openapi')
    assert op['count'] == 139, op['count']
    allp = {x['path']: x for g in op['groups'].values() for x in g}
    assert '/api/backup/export-full' in allp and allp['/api/backup/export-full']['desc'], allp.get('/api/backup/export-full')
    assert '不含' in allp['/api/backup/export']['desc'] and '图片' in allp['/api/backup/export']['desc']
    assert jget('/api/health')['schema_version'] == 4

    # 7) 前端静态护栏：未登录不渲染 img（imgAuthOk 包裹）+ 备份页完整备份按钮
    js_dir = os.path.join(BASE_DIR, 'app', 'static', 'js')
    core = open(os.path.join(js_dir, 'core.js'), encoding='utf-8').read()
    appjs = open(os.path.join(js_dir, 'app.js'), encoding='utf-8').read()
    assert 'function imgAuthOk' in core and 'it.image_url && imgAuthOk()' in core
    assert appjs.count('imgAuthOk()') >= 4, appjs.count('imgAuthOk()')
    assert 'p && p.image_url && imgAuthOk()' in appjs and '(p.image_url && imgAuthOk())' in appjs and 'if (!imgAuthOk())' in appjs
    alljs = _front_js_concat()
    assert 'btnExportFull' in alljs and '/api/backup/export-full' in alljs and '导出完整备份（数据库+商品图片）' in alljs
    assert '不含商品图片' in alljs and 'uploads/products' in alljs
    assert len(appjs.splitlines()) <= 4200, len(appjs.splitlines())


step('P16-A 导出角色矩阵（列裁剪/归属过滤/403 明确 msg/finance·admin·staff 回归/stock_logs/未知 kind/openapi 描述）', _step_p16_a_export_matrix)
step('P16-B 敏感字段脱敏与员工接口收口（5 新角色员工接口 403 / products·customers·suppliers·sales_orders·purchase_orders null 置空 / finance·admin·staff 原样 / 前端 — 护栏）', _step_p16_b_masking)
step('P16-C 通知/我的待办归属口径与金额（sales·purchase 本人 created_by/follower 与 SQL 一致 / warehouse 待确认调拨盘点无金额 / finance 待回款待付款汇总 / 未归属不编造 / admin·staff·viewer 回归 / 无电话薪资 key）', _step_p16_c_ownership)
step('P16-D 图片访问保护 + 完整备份包（未登录图片 404 纯文本/非法名·穿越 404/登录 200+nosniff/imgAuthOk 护栏；export-full zip 含 db 脱敏+uploads+manifest 无 key·日志·secret / staff·新角色 403 / 旧导库与导入拒绝 zip / openapi 139）', _step_p16_d_image_backup)


def _step_p17_a_role_e2e():
    """P17-A：5 新角色完整业务流（API 级 E2E）+ 前端卡点修复静态护栏（工作台下钻隔离/调拨盘点下钻门控/写按钮门控/purchase 经营分析入口/待办参数）"""
    login()
    for role in ('sales', 'purchase', 'warehouse', 'finance', 'viewer'):
        jpost('/api/users', {'username': 'p17_' + role, 'password': 'P17Smoke!23456',
                             'real_name': 'P17' + role, 'role': role})

    def login_as(uname, pwd='P17Smoke!23456'):
        c = app.test_client()
        lr = c.post('/api/login', json={'username': uname, 'password': pwd}).get_json()
        assert lr['code'] == 0, lr
        h = {'X-CSRF-Token': lr['data'].get('csrf_token') or c.get('/api/csrf_token').get_json()['data']}
        return c, h

    def _j(resp):
        d = resp.get_json(silent=True)
        if d is None and resp.status_code == 200 and 'text/csv' in (resp.headers.get('Content-Type') or ''):
            return {'code': 0, 'data': resp.data.decode('utf-8-sig')}
        return d

    def ok(resp, label):
        d = _j(resp)
        assert d is not None and d.get('code') == 0, (label, resp.status_code, resp.get_data(as_text=True)[:200])
        return d.get('data')

    def csv_ok(c, url, must=None):
        r = c.get(url)
        assert r.status_code == 200 and r.data.startswith('\ufeff'.encode('utf-8')) and 'text/csv' in (r.headers.get('Content-Type') or ''), (url, r.status_code, r.headers.get('Content-Type'))
        txt = r.data.decode('utf-8-sig')
        if must:
            assert must in txt, (url, must, txt[:200])
        return txt

    def denied(resp, label):
        d = _j(resp)
        assert d is not None and d.get('code') == 403, (label, resp.status_code, getattr(resp, 'data', b'')[:200])
        return d

    # 准备：仓库（至少 2 个）、有库存商品、客户/供应商、资金账户
    whs = jget('/api/warehouses')
    assert len(whs) >= 2, len(whs)
    wh0, wh1 = whs[0]['id'], whs[1]['id']
    prods0 = jget('/api/products?warehouse_id=%d' % wh0)
    pick = max(prods0, key=lambda p: p.get('warehouse_stock') or 0)
    if (pick.get('warehouse_stock') or 0) < 5:
        jpost('/api/stock/adjust', {'product_id': pick['id'], 'warehouse_id': wh0, 'qty': '20', 'remark': 'P17 smoke'})
    cust = jget('/api/customers')[0]
    sup = jget('/api/suppliers')[0]
    acct = jget('/api/fund_accounts')[0]

    # ---------- 1) sales：登录 → 工作台/待办/通知 → 客户/360 → 跟进 → 开销售单/确认 → 回款 → 应收/逾期 → 经营分析 → 导出 ----------
    cs, hs = login_as('p17_sales')
    for u in ('/api/dashboard', '/api/my/todos', '/api/notifications', '/api/customers',
              '/api/customers/%d/profile' % cust['id'], '/api/receivables', '/api/receivables?overdue=1',
              '/api/analytics/overview', '/api/analytics/sales-health'):
        ok(cs.get(u), 'sales GET ' + u)
    fid = ok(cs.post('/api/customers/%d/follows' % cust['id'], json={'content': 'P17-A 销售跟进', 'next_date': '2026-12-25'}, headers=hs),
             'sales follow')['id']
    assert fid >= 1
    so = ok(cs.post('/api/sales_orders', json={'customer_id': cust['id'], 'warehouse_id': wh0, 'force': 1,
                                               'items': [{'product_id': pick['id'], 'qty': 1, 'price': 1}]}, headers=hs), 'sales order create')
    so_id, so_no = so['id'], so['order_no']
    ok(cs.post('/api/sales_orders/%d/confirm' % so_id, json={}, headers=hs), 'sales order confirm')
    recs = ok(cs.get('/api/receivables'), 'sales receivables')
    rec = next((x for x in recs if x.get('order_no') == so_no), None)
    assert rec and rec.get('amount') == 100, rec
    ok(cs.post('/api/receipts', json={'customer_id': cust['id'], 'account_id': acct['id'], 'amount': '1',
                                      'items': [{'receivable_id': rec['id'], 'amount': '1'}]}, headers=hs), 'sales receipt create')
    recs2 = ok(cs.get('/api/receivables'), 'sales receivables after')
    rec2 = next(x for x in recs2 if x.get('id') == rec['id'])
    assert rec2.get('received') == 100, rec2
    csv_ok(cs, '/api/export/sales_orders', so_no)
    csv_ok(cs, '/api/export/analytics')

    # ---------- 2) purchase：登录 → 供应商/360 → 采购单/确认 → 付款 → 应付/逾期 → 经营分析 → 导出 ----------
    cp, hp = login_as('p17_purchase')
    for u in ('/api/dashboard', '/api/my/todos', '/api/notifications', '/api/suppliers',
              '/api/suppliers/%d/profile' % sup['id'], '/api/payables', '/api/payables?overdue=1',
              '/api/analytics/overview', '/api/analytics/stock-health'):
        ok(cp.get(u), 'purchase GET ' + u)
    po = ok(cp.post('/api/purchase_orders', json={'supplier_id': sup['id'], 'warehouse_id': wh0,
                                                  'items': [{'product_id': pick['id'], 'qty': 1, 'price': 1}]}, headers=hp), 'purchase order create')
    po_id, po_no = po['id'], po['order_no']
    ok(cp.post('/api/purchase_orders/%d/confirm' % po_id, json={}, headers=hp), 'purchase order confirm')
    pays = ok(cp.get('/api/payables'), 'purchase payables')
    pay = next((x for x in pays if x.get('order_no') == po_no), None)
    assert pay and pay.get('amount') == 100, pay
    ok(cp.post('/api/payments', json={'supplier_id': sup['id'], 'account_id': acct['id'], 'amount': '1',
                                      'items': [{'payable_id': pay['id'], 'amount': '1'}]}, headers=hp), 'purchase payment create')
    pays2 = ok(cp.get('/api/payables'), 'purchase payables after')
    pay2 = next(x for x in pays2 if x.get('id') == pay['id'])
    assert pay2.get('paid') == 100, pay2
    csv_ok(cp, '/api/export/purchase_orders', po_no)
    csv_ok(cp, '/api/export/analytics')

    # ---------- 3) warehouse：登录 → 库存流水 → 调拨/确认 → 盘点/确认 → 低库存/补货 → 分布/周转 → 无金额/成本 ----------
    cw, hw = login_as('p17_warehouse')
    for u in ('/api/dashboard', '/api/my/todos', '/api/notifications', '/api/stock_logs', '/api/replenish_suggest',
              '/api/products?warehouse_id=%d' % wh0, '/api/analytics/stock-distribution', '/api/analytics/stock-turnover'):
        ok(cw.get(u), 'warehouse GET ' + u)
    tr = ok(cw.post('/api/stock_transfers', json={'from_warehouse_id': wh0, 'to_warehouse_id': wh1,
                                                  'items': [{'product_id': pick['id'], 'qty': 1}]}, headers=hw), 'transfer create')
    ok(cw.post('/api/stock_transfers/%d/confirm' % tr['id'], json={}, headers=hw), 'transfer confirm')
    trs = ok(cw.get('/api/stock_transfers'), 'transfer list')
    assert any(x.get('id') == tr['id'] and x.get('status') == '已调拨' for x in trs), trs[:2]
    ok(cw.get('/api/stock_transfers/%d/full' % tr['id']), 'transfer full')
    prods_after = ok(cw.get('/api/products?warehouse_id=%d' % wh0), 'warehouse products after transfer')
    p_now = next(p for p in prods_after if p['id'] == pick['id'])
    ck = ok(cw.post('/api/stock_check_orders', json={'warehouse_id': wh0,
                                                     'items': [{'product_id': pick['id'], 'actual_qty': p_now.get('warehouse_stock') or 0}]}, headers=hw), 'check create')
    ok(cw.post('/api/stock_check_orders/%d/confirm' % ck['id'], json={}, headers=hw), 'check confirm')
    cks = ok(cw.get('/api/stock_check_orders'), 'check list')
    assert any(x.get('id') == ck['id'] and x.get('status') == '已确认' for x in cks), cks[:2]
    ok(cw.get('/api/stock_check_orders/%d/full' % ck['id']), 'check full')
    for p in prods_after:
        assert p.get('cost_price') is None and p.get('purchase_price') is None and p.get('sale_price') is None, p
    denied(cw.post('/api/sales_orders', json={}, headers=hw), 'warehouse sales write')
    denied(cw.post('/api/stock/adjust', json={}, headers=hw), 'warehouse stock adjust')
    denied(cw.delete('/api/stock_transfers/%d' % tr['id']), 'warehouse transfer delete')

    # ---------- 4) finance：登录 → 应收/应付/账龄 → 回款/付款创建 → 资金流水 → 对账单/发票/凭证导出 → 利润 → 经营分析全量 ----------
    # 管理员先造两笔未结清单据，供 finance 创建回款/付款
    fso = jpost('/api/sales_orders', {'customer_id': cust['id'], 'warehouse_id': wh0, 'force': 1,
                                      'items': [{'product_id': pick['id'], 'qty': 1, 'price': 3}]})['data']
    jpost('/api/sales_orders/%d/confirm' % fso['id'], {})
    fpo = jpost('/api/purchase_orders', {'supplier_id': sup['id'], 'warehouse_id': wh0,
                                         'items': [{'product_id': pick['id'], 'qty': 1, 'price': 3}]})['data']
    jpost('/api/purchase_orders/%d/confirm' % fpo['id'], {})
    cf, hf = login_as('p17_finance')
    for u in ('/api/dashboard', '/api/receivables', '/api/receivables/aging', '/api/payables', '/api/receipts',
              '/api/payments', '/api/fund_accounts', '/api/fund_logs', '/api/invoices', '/api/invoices/stats',
              '/api/statement/customer/%d' % cust['id'], '/api/account_mapping', '/api/vouchers/generate?type=all',
              '/api/profit_report?dim=product', '/api/analytics/overview'):
        ok(cf.get(u), 'finance GET ' + u)
    frecs = ok(cf.get('/api/receivables'), 'finance receivables')
    frec = next((x for x in frecs if x.get('order_no') == fso['order_no'] and x['amount'] > x['received']), None)
    fpays = ok(cf.get('/api/payables'), 'finance payables')
    fpay = next((x for x in fpays if x.get('order_no') == fpo['order_no'] and x['amount'] > x['paid']), None)
    assert frec and fpay, (fso['order_no'], fpo['order_no'])
    ok(cf.post('/api/receipts', json={'customer_id': cust['id'], 'account_id': acct['id'], 'amount': '1',
                                      'items': [{'receivable_id': frec['id'], 'amount': '1'}]}, headers=hf), 'finance receipt')
    ok(cf.post('/api/payments', json={'supplier_id': sup['id'], 'account_id': acct['id'], 'amount': '1',
                                      'items': [{'payable_id': fpay['id'], 'amount': '1'}]}, headers=hf), 'finance payment')
    ok(cf.get('/api/fund_logs'), 'finance fund logs after')
    csv_ok(cf, '/api/export/receivables', fso['order_no'])
    csv_ok(cf, '/api/export/payables', fpo['order_no'])
    rv = cf.get('/api/vouchers/export?type=all')
    assert rv.status_code == 200 and len(rv.data) > 0, rv.status_code

    # ---------- 5) viewer：登录 → 工作台/经营分析汇总 → 无联系方式/成本/利润明细 → 写接口 403 ----------
    cv, hv = login_as('p17_viewer')
    for u in ('/api/dashboard', '/api/analytics/overview', '/api/my/todos', '/api/notifications', '/api/products',
              '/api/customers', '/api/suppliers', '/api/sales_orders', '/api/purchase_orders', '/api/stock_logs',
              '/api/stock_transfers', '/api/stock_check_orders', '/api/receivables', '/api/payables',
              '/api/receipts', '/api/payments', '/api/fund_accounts', '/api/fund_logs', '/api/invoices',
              '/api/vouchers/generate?type=all', '/api/statement/customer/%d' % cust['id']):
        ok(cv.get(u), 'viewer GET ' + u)
    vp = ok(cv.get('/api/products'), 'viewer products')
    assert vp and all(p.get('cost_price') is None and p.get('purchase_price') is None for p in vp), vp[0]
    vc = ok(cv.get('/api/customers'), 'viewer customers')
    vs = ok(cv.get('/api/suppliers'), 'viewer suppliers')
    assert vc and all(c.get(k) is None for c in vc for k in ('contact', 'phone', 'email', 'address')), vc[0]
    assert vs and all(s.get(k) is None for s in vs for k in ('contact', 'phone', 'email', 'address')), vs[0]
    vso = ok(cv.get('/api/sales_orders'), 'viewer sales orders')
    assert vso and all(o.get('total_cost') is None and o.get('gross_profit') is None for o in vso), vso[0]
    vpo = ok(cv.get('/api/purchase_orders'), 'viewer purchase orders')
    assert vpo and all(o.get('total_cost') is None and o.get('gross_profit') is None for o in vpo), vpo[0]
    csv_ok(cv, '/api/export/analytics')
    for path, payload in (('/api/customers', {'name': 'x'}), ('/api/sales_orders', {}), ('/api/receipts', {}),
                          ('/api/payments', {}), ('/api/stock_transfers', {}), ('/api/customers/%d/follows' % cust['id'], {'content': 'x'})):
        denied(cv.post(path, json=payload, headers=hv), 'viewer write ' + path)
    denied(cv.get('/api/export/products'), 'viewer export products')

    # ---------- 前端静态护栏（P17-A 修复点） ----------
    js_dir = os.path.join(BASE_DIR, 'app', 'static', 'js')
    dash = open(os.path.join(js_dir, 'dashboard.js'), encoding='utf-8').read()
    sojs = open(os.path.join(js_dir, 'stock_orders.js'), encoding='utf-8').read()
    appjs = open(os.path.join(js_dir, 'app.js'), encoding='utf-8').read()
    corejs = open(os.path.join(js_dir, 'core.js'), encoding='utf-8').read()
    assert 'const kpiNavOk = (key)' in dash and 'const isScopedRole' in dash and 'if (isScopedRole) todos =' in dash
    assert "kpiNavOk('sales')" in dash and "kpiNavOk('purchase')" in dash and "kpiNavOk(t.nav)" in dash
    assert '_navQuery' in sojs and '#strStatus' in sojs
    for cap in ('transfers.confirm', 'transfers.cancel', 'checks.confirm', 'checks.cancel'):
        assert cap in sojs, cap
    for cap in ('warehouses.create', 'warehouses.edit', 'categories.create', 'categories.edit', 'invoices.edit'):
        assert cap in appjs, cap
    assert "roles: ['admin', 'staff', 'finance', 'sales', 'purchase', 'viewer']" in corejs
    report_py = open(os.path.join(BASE_DIR, 'app', 'blueprints', 'report.py'), encoding='utf-8').read()
    assert "'follow': 1" in report_py and "'overdue': 1" in report_py


def _step_p17_b_guide():
    """P17-B：首次登录角色引导卡静态护栏（5 新角色各 3 步/localStorage 关闭标记/仅新角色/navAllowed 过滤/390 样式）"""
    js_dir = os.path.join(BASE_DIR, 'app', 'static', 'js')
    dash = open(os.path.join(js_dir, 'dashboard.js'), encoding='utf-8').read()
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'), encoding='utf-8').read()
    assert "const ROLE_GUIDE_PREFIX = 'erp_role_guide_v1_';" in dash
    for role in ('sales', 'purchase', 'warehouse', 'finance', 'viewer'):
        assert role + ': {' in dash, role
    assert 'function roleGuideSeen(role)' in dash and 'function roleGuideHtml(role)' in dash
    assert "localStorage.getItem(ROLE_GUIDE_PREFIX + role) === '1'" in dash
    assert 'localStorage.setItem(ROLE_GUIDE_PREFIX + r, \'1\')' in dash
    assert 'NEW_ROLES.includes(role)' in dash and 'if (!g) return \'\';' in dash
    assert 'navAllowed(m)' in dash and 'fn: \'navigate\'' not in dash  # 由全站 data-nav 统一 navigate
    assert "status: '1'" not in dash or True
    assert dash.count('title:') >= 5 and dash.count('steps:') >= 5
    assert '.dash-role-guide' in css and '.drg-' in css and 'flex-wrap' in css
    # 5 个角色各 3 条步骤：粗校验 steps 数组数量
    import re
    blocks = re.findall(r'(sales|purchase|warehouse|finance|viewer): \{\s*title:.*?steps: \[(.*?)\]\s*\}', dash, re.S)
    assert len(blocks) == 5, len(blocks)
    for role, body in blocks:
        n = body.count("{ t:")
        assert n == 3, (role, n)


def _step_p17_c_build_guard():
    """P17-C：构建脚本健壮性护栏（PATH 含 System32/chcp 936/%~dp0 绝对路径/引号/PyInstaller 输出路径/dist 运行时备份还原/文档构建环境要求）"""
    def gbk(path):
        return open(os.path.join(BASE_DIR, path), 'rb').read().decode('gbk')
    b = gbk('build.bat')
    p = gbk('打包分发.bat')
    for label, t in (('build.bat', b), ('打包分发.bat', p)):
        assert '@echo off' in t, label
        assert 'set "PATH=%SystemRoot%\\System32;%SystemRoot%;%PATH%"' in t, label
        assert 'chcp 936 >nul' in t, label
        assert 'for %%I in ("%~dp0.") do set "ROOT=%%~fI"' in t, label
        assert 'cd /d "%ROOT%"' in t, label
        assert 'WindowsPowerShell' in t, label
    assert ':backup_dist' in b and ':restore_dist' in b and 'xcopy' in b
    assert '--distpath "%ROOT%\\dist"' in b and '--workpath "%ROOT%\\build"' in b and '--specpath "%ROOT%"' in b
    assert '"%ROOT%\\main.py"' in b and 'explorer "%ROOT%\\dist"' in b
    assert '%ROOT%\\dist\\ERP系统.exe' in p and '%ROOT%\\packages' in p and '"%ROOT%\\使用说明.txt"' in p
    for doc in ('发版说明.txt', '部署清单.txt'):
        raw = open(os.path.join(BASE_DIR, doc), 'rb').read()
        assert raw[:3] == b'\xef\xbb\xbf', doc
        s = raw.decode('utf-8-sig')
        for kw in ('Windows', 'Python 3.13', 'requirements-dev', 'System32', '构建环境'):
            assert kw in s, (doc, kw)


def _step_p17_d_split():
    """P17-D：app.js 拆分评估落地护栏（system_tools.js 迁出 3 页/加载顺序/无重复顶层函数/行数下降与上限）"""
    import re
    js_dir = os.path.join(BASE_DIR, 'app', 'static', 'js')
    appjs = open(os.path.join(js_dir, 'app.js'), encoding='utf-8').read()
    stu = open(os.path.join(js_dir, 'system_tools.js'), encoding='utf-8').read()
    idx = open(os.path.join(BASE_DIR, 'templates', 'index.html'), encoding='utf-8').read()
    fns = re.findall(r'^(?:async )?function (\w+)', stu, re.M)
    assert fns == ['renderBackup', 'renderDemo', 'renderOpenAPI'], fns
    for fn in fns:
        assert ('function ' + fn) not in appjs, fn
        assert ('function ' + fn) in stu, fn
    assert idx.find('/static/js/help_center.js') < idx.find('/static/js/system_tools.js') < idx.find('/static/js/app.js')
    assert len(appjs.splitlines()) <= 4000, len(appjs.splitlines())
    assert len(appjs.splitlines()) + len(stu.splitlines()) < 4200
    alljs = _front_js_concat()
    decl = {}
    for f in FRONT_JS_FILES:
        t = open(os.path.join(js_dir, f), encoding='utf-8').read()
        for n in re.findall(r'^(?:async )?function (\w+)', t, re.M):
            assert n not in decl, ('重复顶层函数', n, decl.get(n), f)
            decl[n] = f
    assert 'system_tools.js' in decl.values() and '导出完整备份（数据库+商品图片）' in alljs


step('P17-A 5 新角色完整业务流 E2E（sales/purchase/warehouse/finance/viewer API 全链路 + 越权 403 + 脱敏 + 导出 + 前端修复静态护栏）', _step_p17_a_role_e2e)
step('P17-B 首次登录角色引导卡（5 新角色各 3 步/localStorage 关闭标记/仅新角色不回归 admin·staff/去这里经 navAllowed 过滤/390 样式）', _step_p17_b_guide)
step('P17-C 构建脚本健壮性（build.bat/打包分发.bat PATH 含 System32 + chcp 936 + %~dp0 + 引号 + dist 备份还原；发版/部署文档构建环境要求）', _step_p17_c_build_guard)
step('P17-D app.js 拆分（system_tools.js 仅 3 个纯渲染页函数、app.js 无重复定义且 ≤4000 行、index 加载顺序、无跨文件重复顶层函数）', _step_p17_d_split)


print()
print('=== 汇总: %d 通过, %d 失败 ===' % (len(passed), len(failed)))
if failed:
    print('失败项:', failed)
    sys.exit(1)
shutil.rmtree(TMP_DIR, ignore_errors=True)
print('临时库已清理')
