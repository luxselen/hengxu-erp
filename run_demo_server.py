# -*- coding: utf-8 -*-
"""录屏专用启动脚本：以演示库(erp_demo.db)启动服务器模式，端口 5000
用法：.venv\\Scripts\\python run_demo_server.py
浏览器访问 http://127.0.0.1:5000  admin / admin123
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import create_app
from app.models import init_db

app = create_app()
app.config['DB_PATH'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'erp_demo.db')

with app.app_context():
    init_db()
print('=' * 56)
print('  录屏演示服务 - 演示库模式')
print('  数据库 : erp_demo.db（不碰真实数据）')
print('  访问   : http://127.0.0.1:5000')
print('  账号   : admin / admin123')
print('=' * 56)
app.run(host='127.0.0.1', port=5000, debug=False, use_reloader=False, threaded=True)
