# -*- coding: utf-8 -*-
"""P16-B：细分角色（sales / purchase / warehouse / viewer）JSON 响应敏感字段脱敏 helper。

约定：
- 仅在蓝图返回前调用（不启用全局 after_request，避免误伤 CSV / 文件流 / 登录 / health）。
- 只对 sales / purchase / warehouse / viewer 生效；admin / staff / finance 原样返回（兼容行为不变）。
- 脱敏 = 将敏感字段置 None（保留键，前端金额格式化 null → “—”，不显示 ¥0.00）。
- 其余字段/结构保持原样（不改业务 API 语义）。
"""
from flask import session

SCOPE_ROLES = ('sales', 'purchase', 'warehouse', 'viewer')

# ---- 商品价格/成本（与 CSV 导出列裁剪口径一致） ----
# sales：隐藏成本/进价；purchase：隐藏售价/成本；warehouse：全隐藏价格成本；viewer：隐藏成本/进价（保留售价）
_PRODUCT_HIDE = {
    'sales': ('cost_price', 'purchase_price', 'last_purchase_price'),
    'purchase': ('cost_price', 'sale_price', 'last_sale_price'),
    'warehouse': ('cost_price', 'purchase_price', 'sale_price', 'last_sale_price', 'last_purchase_price'),
    'viewer': ('cost_price', 'purchase_price', 'last_purchase_price'),
}
# ---- 往来单位联系方式 ----
_CUSTOMER_HIDE = ('phone', 'email', 'contact', 'address')
_CUSTOMER_HIDE_ROLES = ('purchase', 'warehouse', 'viewer')   # sales/finance 保留（销售需要联系客户）
_SUPPLIER_HIDE = ('contact', 'phone', 'email', 'address')
_SUPPLIER_HIDE_ROLES = ('sales', 'warehouse', 'viewer')      # purchase/finance 保留
# ---- 销售订单成本/毛利 ----
_SALES_ORDER_HIDE = ('total_cost', 'gross_profit')
_SALES_ORDER_HIDE_ROLES = ('sales', 'viewer')                # finance/admin/staff 保留；purchase/warehouse 不访问
_SALES_ITEM_HIDE = ('cost_price',)
_SALES_ORDER_CONTACT_HIDE_ROLES = ('viewer',)                # viewer 隐藏订单详情内嵌的客户联系方式（contact/phone）
_SALES_ORDER_CONTACT_FIELDS = ('contact', 'phone')
# ---- 采购订单（viewer 隐藏供应商联系方式；金额对 purchase 保留） ----
_PURCHASE_ORDER_CONTACT_HIDE_ROLES = ('viewer',)
_PURCHASE_ORDER_CONTACT_FIELDS = ('contact', 'phone')


def current_role():
    """当前会话角色（未登录返回空串）"""
    return session.get('role') or ''


def is_scoped_role(role=None):
    return (role if role is not None else current_role()) in SCOPE_ROLES


def _nullify(d, fields):
    if isinstance(d, dict):
        for f in fields:
            if f in d:
                d[f] = None
    return d


def mask_product(p, role=None):
    role = role if role is not None else current_role()
    return _nullify(p, _PRODUCT_HIDE.get(role, ()))


def mask_products(items, role=None):
    role = role if role is not None else current_role()
    for p in items or []:
        mask_product(p, role)
    return items


def mask_customer(c, role=None):
    role = role if role is not None else current_role()
    if role in _CUSTOMER_HIDE_ROLES:
        _nullify(c, _CUSTOMER_HIDE)
    return c


def mask_customers(items, role=None):
    role = role if role is not None else current_role()
    for c in items or []:
        mask_customer(c, role)
    return items


def mask_supplier(s, role=None):
    role = role if role is not None else current_role()
    if role in _SUPPLIER_HIDE_ROLES:
        _nullify(s, _SUPPLIER_HIDE)
    return s


def mask_suppliers(items, role=None):
    role = role if role is not None else current_role()
    for s in items or []:
        mask_supplier(s, role)
    return items


def mask_sales_order(o, role=None, with_items=False):
    """销售订单（列表/详情/full）：sales/viewer 隐藏 total_cost/gross_profit；明细 cost_price 置 None；
    viewer 另隐藏内嵌客户联系方式 contact/phone（不隐藏客户名/仓库名/金额字段本身）。"""
    role = role if role is not None else current_role()
    if role in _SALES_ORDER_HIDE_ROLES:
        _nullify(o, _SALES_ORDER_HIDE)
        if with_items:
            for it in o.get('items') or []:
                _nullify(it, _SALES_ITEM_HIDE)
    if role in _SALES_ORDER_CONTACT_HIDE_ROLES:
        _nullify(o, _SALES_ORDER_CONTACT_FIELDS)
    return o


def mask_sales_orders(items, role=None):
    role = role if role is not None else current_role()
    for o in items or []:
        mask_sales_order(o, role, with_items=False)
    return items


def mask_purchase_order(o, role=None):
    """采购订单（列表/详情/full）：viewer 隐藏内嵌供应商联系方式 contact/phone；其余角色原样。"""
    role = role if role is not None else current_role()
    if role in _PURCHASE_ORDER_CONTACT_HIDE_ROLES:
        _nullify(o, _PURCHASE_ORDER_CONTACT_FIELDS)
    return o


def mask_purchase_orders(items, role=None):
    role = role if role is not None else current_role()
    for o in items or []:
        mask_purchase_order(o, role)
    return items