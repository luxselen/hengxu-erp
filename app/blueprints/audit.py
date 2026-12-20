# -*- coding: utf-8 -*-
"""数据一致性审计接口（P4-A4，只读，管理员）"""
from flask import Blueprint

from ..audit import audit_summary
from ..models import get_db, now_str
from ..security import admin_required, login_required
from ..utils import ok

bp = Blueprint('audit', __name__)


@bp.route('/audit/consistency')
@login_required
@admin_required
def api_audit_consistency():
    """只读审计汇总：各审计项计数与影响金额，不含明细与客户敏感信息"""
    db = get_db()
    data = audit_summary(db)
    data['checked_at'] = now_str()
    return ok(data)