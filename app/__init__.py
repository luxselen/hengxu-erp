# -*- coding: utf-8 -*-
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import re
import sqlite3
import sys
import time

from flask import Flask, render_template, jsonify, request, g, send_from_directory, abort, session
from .config import Config
from . import models
from .security import generate_csrf_token, check_role_permission

# ============================================================
# 结构化日志配置（S 级标准：JSON 格式，可被 ELK/Loki 采集）
# ============================================================
class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            'ts': self.formatTime(record, '%Y-%m-%d %H:%M:%S'),
            'level': record.levelname,
            'module': record.module,
            'func': record.funcName,
            'line': record.lineno,
            'msg': record.getMessage(),
        }
        if hasattr(record, 'duration_ms'):
            payload['duration_ms'] = record.duration_ms
        if hasattr(record, 'path'):
            payload['path'] = record.path
        if hasattr(record, 'status_code'):
            payload['status_code'] = record.status_code
        if record.exc_info:
            payload['exc'] = self.formatException(record.exc_info)[:500]
        return json.dumps(payload, ensure_ascii=False)


def _setup_logging(app):
    log_dir = os.path.join(os.path.dirname(app.config['DB_PATH']), 'logs')
    os.makedirs(log_dir, exist_ok=True)
    handler = RotatingFileHandler(os.path.join(log_dir, 'erp.log'), maxBytes=5 * 1024 * 1024,
                                  backupCount=5, encoding='utf-8')
    # 日志轮转（P3-B1）：单文件 5MB，最多保留 5 个历史文件（erp.log.1 ~ erp.log.5）
    handler.setFormatter(JsonFormatter())
    handler.setLevel(logging.INFO)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    # 避免重复添加 handler（reload 场景）
    if not any(isinstance(h, JsonFormatter) or getattr(h, '_erp_json', False) for h in root.handlers):
        handler._erp_json = True
        root.addHandler(handler)
    app.logger.setLevel(logging.INFO)


def resource_path(relative):
    """兼容 PyInstaller 打包后的资源路径"""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), relative)


def create_app():
    template_dir = resource_path('templates')
    static_dir = resource_path(os.path.join('app', 'static'))

    app = Flask(__name__,
                template_folder=template_dir,
                static_folder=static_dir)
    app.config.from_object(Config)
    app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024  # 上传最大 20MB
    app.teardown_appcontext(models.close_db)
    _setup_logging(app)

    from .blueprints.auth import bp as auth_bp
    from .blueprints.base import bp as base_bp
    from .blueprints.sales import bp as sales_bp
    from .blueprints.purchase import bp as purchase_bp
    from .blueprints.finance import bp as finance_bp
    from .blueprints.stock import bp as stock_bp
    from .blueprints.stock_orders import bp as stock_orders_bp
    from .blueprints.report import bp as report_bp
    from .blueprints.invoice import bp as invoice_bp
    from .blueprints.voucher import bp as voucher_bp
    from .blueprints.advanced import bp as advanced_bp
    from .blueprints.ai import bp as ai_bp
    from .blueprints.extras import bp as extras_bp
    from .blueprints.audit import bp as audit_bp

    app.register_blueprint(auth_bp, url_prefix='/api')
    app.register_blueprint(base_bp, url_prefix='/api')
    app.register_blueprint(sales_bp, url_prefix='/api')
    app.register_blueprint(purchase_bp, url_prefix='/api')
    app.register_blueprint(finance_bp, url_prefix='/api')
    app.register_blueprint(stock_bp, url_prefix='/api')
    app.register_blueprint(stock_orders_bp, url_prefix='/api')
    app.register_blueprint(report_bp, url_prefix='/api')
    app.register_blueprint(invoice_bp, url_prefix='/api')
    app.register_blueprint(voucher_bp, url_prefix='/api')
    app.register_blueprint(advanced_bp, url_prefix='/api')
    app.register_blueprint(ai_bp, url_prefix='/api')
    app.register_blueprint(extras_bp, url_prefix='/api')
    app.register_blueprint(audit_bp, url_prefix='/api')

    @app.route('/')
    def index():
        return render_template('index.html')

    # ---- P12-C / P16-D：商品图片静态服务（必须登录；仅白名单后缀、固定文件名；失败一律纯文本 404 不暴露路由） ----
    @app.route('/uploads/products/<path:filename>')
    def uploaded_product_image(filename):
        def _img_404():
            r = app.response_class('Not Found', status=404, mimetype='text/plain')
            r.headers['X-Content-Type-Options'] = 'nosniff'
            return r
        # P16-D：未登录返回 404（不返回 JSON 401，避免暴露路由存在）
        if not session.get('user_id'):
            return _img_404()
        # 文件名白名单：仅 数字.ext（jpg/jpeg/png/webp），拒绝目录/多级/穿越/其它后缀
        if not re.match(r'^\d+\.(?:jpg|jpeg|png|webp)$', filename or ''):
            return _img_404()
        updir = os.path.join(os.path.dirname(app.config['DB_PATH']), 'uploads', 'products')
        full = os.path.join(updir, filename)
        if not os.path.isfile(full):
            return _img_404()
        resp = send_from_directory(updir, filename)
        resp.headers['X-Content-Type-Options'] = 'nosniff'
        return resp

    @app.route('/api/csrf_token')
    def csrf_token():
        return jsonify({'code': 0, 'msg': 'ok', 'data': generate_csrf_token()})

    # ---- 健康检查（P3-C2 / P4-D）：公开最小信息，不含用户/路径/key/表名/库内容，不写日志 ----
    @app.route('/api/health')
    def health():
        # 只读探测：只查 sqlite_master 表数量，不建表、不写入、不暴露任何库内信息
        db_ok = False
        try:
            db_path = app.config.get('DB_PATH')
            if db_path and os.path.exists(db_path):
                conn = sqlite3.connect(db_path, timeout=2)
                try:
                    conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()
                    db_ok = True
                finally:
                    conn.close()
        except Exception:
            db_ok = False
        return jsonify({'code': 0, 'msg': 'ok', 'data': {
            'status': 'ok' if db_ok else 'degraded',
            'schema_version': models.SCHEMA_VERSION,
            'db_ok': db_ok,
        }})

    # ---- 数据库写锁兜底（P3-A2）：仅把 database is locked 转为可读失败，其它异常照常上抛 ----
    @app.errorhandler(sqlite3.OperationalError)
    def _handle_sqlite_op_error(e):
        if 'database is locked' not in str(e).lower():
            # 非锁类 OperationalError 不吞：按未预期异常处理（记录堆栈并返回 500）
            app.logger.exception('unhandled_sqlite_error: %s', e)
            return jsonify({'code': 500, 'msg': '服务器内部错误', 'data': None}), 500
        # 回滚当前请求中的连接，避免把锁/半截事务留给后续请求
        db = g.get('db')
        if db is not None:
            try:
                db.rollback()
            except Exception:
                pass
        # 只记方法与路径，不记录 SQL 与参数
        app.logger.warning('sqlite_locked: %s %s', request.method, request.path)
        return jsonify({'code': 1, 'msg': '系统繁忙，请稍后重试', 'data': None})

    # ---- 统一 JSON 错误响应，避免前端拿到 HTML 报错页 ----
    @app.errorhandler(404)
    def not_found(e):
        return jsonify({'code': 404, 'msg': '接口不存在', 'data': None}), 404

    @app.errorhandler(405)
    def method_not_allowed(e):
        return jsonify({'code': 405, 'msg': '请求方式不允许', 'data': None}), 405

    @app.errorhandler(413)
    def request_too_large(e):
        return jsonify({'code': 413, 'msg': '文件过大', 'data': None}), 413

    @app.errorhandler(500)
    def server_error(e):
        return jsonify({'code': 500, 'msg': '服务器内部错误', 'data': None}), 500

    # ---- API 响应禁用缓存，防止退出登录后页面残留旧数据 ----
    @app.after_request
    def no_cache_api(resp):
        if request.path.startswith('/api/'):
            resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate'
            resp.headers['Pragma'] = 'no-cache'
        return resp

    # ---- 请求耗时记录（S 级可观测性：慢请求可追踪） ----
    @app.before_request
    def _start_timer():
        g._start_time = time.time()

    # ---- P15-A：细分预设角色（sales/purchase/warehouse/finance/viewer）全局路径/方法白名单 ----
    # admin/staff 不经过此校验（保持原行为）；未列入白名单的 /api/* 返回 {code:403,msg:"无权限"}
    @app.before_request
    def _role_guard():
        return check_role_permission()

    @app.after_request
    def _log_request(resp):
        if request.path.startswith('/api/') and hasattr(g, '_start_time'):
            duration_ms = int((time.time() - g._start_time) * 1000)
            if duration_ms > 1000:  # 只记录慢请求（>1s），避免日志爆炸
                app.logger.info(
                    'slow_request',
                    extra={'duration_ms': duration_ms, 'path': request.path,
                           'status_code': resp.status_code,
                           'method': request.method})
        return resp

    # ---- 500 错误记录完整堆栈 ----
    @app.errorhandler(Exception)
    def _handle_unexpected(e):
        app.logger.exception('unhandled_exception: %s', e)
        return jsonify({'code': 500, 'msg': '服务器内部错误', 'data': None}), 500

    return app