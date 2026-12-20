# -*- coding: utf-8 -*-
"""公共响应与通用工具：供各蓝图复用，消除重复定义"""
from flask import jsonify, request

MAX_PAGE_LIMIT = 500


def ok(data=None, msg='操作成功'):
    return jsonify({'code': 0, 'msg': msg, 'data': data})


def fail(msg='操作失败', code=1):
    return jsonify({'code': code, 'msg': msg, 'data': None})


def _arg_int(name, default, minimum=0, maximum=None):
    """读取整数查询参数；缺省/非法（非数字、超出范围）一律回退默认值。"""
    raw = request.args.get(name)
    if raw is None or str(raw).strip() == '':
        return default
    try:
        val = int(str(raw).strip())
    except (TypeError, ValueError):
        return default
    if val < minimum:
        return default
    if maximum is not None and val > maximum:
        return maximum
    return val


def page_args(default_limit=300, max_limit=MAX_PAGE_LIMIT):
    """解析列表分页参数 ?limit=&offset=（P2-D2）。
    limit 上限 500，offset 非负，非法参数回退默认；响应体仍为数组。"""
    limit = _arg_int('limit', default_limit, minimum=1, maximum=max_limit)
    offset = _arg_int('offset', 0, minimum=0)
    return limit, offset