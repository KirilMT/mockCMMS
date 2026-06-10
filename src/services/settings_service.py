# src/services/settings_service.py
"""Service helpers for the Setting model."""

from .db_utils import Setting


def get_settings_for_category(category):
    """Fetch active settings for a given category, ordered by sort_order."""
    return (
        Setting.query.filter_by(category=category, is_active=True)
        .order_by(Setting.sort_order)
        .all()
    )


def get_settings_for_module(module):
    """Fetch all active settings for a module, grouped by category."""
    settings = (
        Setting.query.filter_by(module=module, is_active=True)
        .order_by(Setting.category, Setting.sort_order)
        .all()
    )
    grouped = {}
    for s in settings:
        grouped.setdefault(s.category, []).append(s)
    return grouped
