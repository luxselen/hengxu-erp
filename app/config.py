# -*- coding: utf-8 -*-
import os
import sys


def get_db_path():
    """打包后数据库放在 exe 同级目录，方便用户备份"""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(os.path.dirname(sys.executable), 'erp.db')
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'erp.db')


def _load_secret_key():
    env = os.environ.get('ERP_SECRET_KEY')
    if env:
        return env
    key_file = os.path.join(os.path.dirname(get_db_path()), '.erp_secret.key')
    try:
        if os.path.exists(key_file):
            with open(key_file, 'r', encoding='utf-8') as f:
                v = f.read().strip()
                if v:
                    return v
    except Exception:
        pass
    import secrets
    key = secrets.token_hex(32)
    try:
        with open(key_file, 'w', encoding='utf-8') as f:
            f.write(key)
    except Exception:
        pass
    return key


class Config:
    SECRET_KEY = _load_secret_key()
    SESSION_TIMEOUT = 7200
    DB_PATH = get_db_path()
    DEBUG = False
    MAX_LOGIN_FAILS = 5
    LOCKOUT_SECONDS = 300
    # 会话 Cookie 加固（P2-D1）：禁止脚本读取、跨站请求不携带。
    # 局域网http访问，故不设 SESSION_COOKIE_SECURE，否则登录态无法保存。
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'