# src/services/settings_service.py
"""Service helpers and canonical metadata for the Setting model."""

import re
from typing import Any

from .db_utils import (
    Asset,
    FieldDefinition,
    FieldValue,
    MaintenanceOrder,
    Setting,
    SparePart,
    User,
    db,
)

_MAX_VALUE_GENERATION_ATTEMPTS = 100

# Single source of truth for settings modules shown on /settings and validated
# by the settings API. ``categories`` defines display order on the page and the
# allowlist for POST /api/v1/settings. ``flag``/``default`` gate modular apps.
SETTINGS_MODULE_DEFINITIONS: list[dict[str, Any]] = [
    {
        "id": "assets",
        "label": "Assets",
        "icon": "fa-cubes",
        "categories": ["asset_type", "cost_center", "asset_status"],
    },
    {
        "id": "maintenance_orders",
        "label": "Maintenance Orders",
        "icon": "fa-clipboard-list",
        "categories": [
            "order_type",
            "mo_category",
            "mo_status",
            "priority",
            "frequency",
            "justification",
        ],
    },
    {
        "id": "spare_parts",
        "label": "Spare Parts",
        "icon": "fa-boxes",
        "categories": ["manufacturer", "part_location"],
    },
    {
        "id": "users",
        "label": "Users",
        "icon": "fa-users",
        # Roles live in the Organization tab (the Role table is the source of
        # truth), so only the availability dropdown is managed here.
        "categories": ["availability_status"],
    },
    {
        "id": "reporting",
        "label": "Reporting",
        "icon": "fa-chart-line",
        # ``report_type`` and the two shift lists are managed enums with
        # protected system values: labels and ordering are editable but the
        # backend-critical machine values cannot be deleted or deactivated.
        "categories": ["report_type", "shift_name", "weekend_shift"],
        "flag": "REPORTING_ENABLED",
        "default": "false",
    },
    {
        "id": "planning",
        "label": "Planning",
        "icon": "fa-project-diagram",
        # ``planning_status`` is a managed lifecycle enum with protected system
        # values (Draft/Planned/Published/Locked).
        "categories": ["planning_status"],
        "flag": "PLANNING_ENABLED",
        "default": "true",
    },
    {
        "id": "simulation",
        "label": "Simulation",
        "icon": "fa-vial",
        # ``availability_status`` now lives under Users (it is a User attribute the
        # Technician Availability tool also consumes). Simulation has no dropdowns
        # of its own and no per-record entity for custom fields.
        "categories": [],
        "supports_fields": False,
    },
    {
        "id": "organization",
        "label": "Organization",
        "icon": "fa-sitemap",
        # Entity-backed reference data managed directly against its own tables
        # (the source of truth), not via the Setting model. Hence no dropdown
        # categories and no custom fields.
        "categories": [],
        "supports_fields": False,
        "entities": [
            {
                "key": "roles",
                "label": "Roles",
                "endpoint": "/api/v1/roles",
                "has_description": True,
            },
            {
                "key": "teams",
                "label": "Teams",
                "endpoint": "/api/v1/teams",
                "has_description": False,
            },
            {
                "key": "satellite_points",
                "label": "Satellite Points",
                "endpoint": "/api/v1/satellite-points",
                "has_description": False,
            },
        ],
    },
]

ALLOWED_SETTING_MODULES = frozenset(m["id"] for m in SETTINGS_MODULE_DEFINITIONS)

# Modules that expose the "Fields" (custom field definitions) capability. A
# module opts out by setting ``"supports_fields": False`` in its definition.
FIELD_SUPPORTING_MODULES = frozenset(
    m["id"] for m in SETTINGS_MODULE_DEFINITIONS if m.get("supports_fields", True)
)


def module_supports_fields(module):
    """Return True when a module exposes user-defined custom fields."""
    return module in FIELD_SUPPORTING_MODULES


ALLOWED_CATEGORIES_BY_MODULE = {
    m["id"]: frozenset(m["categories"]) for m in SETTINGS_MODULE_DEFINITIONS
}


def is_allowed_setting_category(module, category):
    """Return True when ``category`` is valid for the given settings module."""
    allowed = ALLOWED_CATEGORIES_BY_MODULE.get(module)
    if allowed is None:
        return False
    return category in allowed


def slugify_setting_value(text):
    """Build a lowercase, underscore-delimited key from free text."""
    slug = re.sub(r"[^a-z0-9]+", "_", (text or "").strip().lower()).strip("_")
    return slug or "value"


def generate_setting_value(category, display_name):
    """Derive a unique internal ``value`` for a category from a display name.

    The ``value`` is an immutable machine key (like an auto-assigned ID): users
    only provide a display name and the key is generated here, staying unique
    within its category.
    """
    base = slugify_setting_value(display_name)
    candidate = base
    suffix = 2
    while Setting.query.filter_by(category=category, value=candidate).first():
        if suffix > _MAX_VALUE_GENERATION_ATTEMPTS:
            raise ValueError(
                "Could not generate a unique setting value after {} attempts".format(
                    _MAX_VALUE_GENERATION_ATTEMPTS
                )
            )
        candidate = "{}_{}".format(base, suffix)
        suffix += 1
    return candidate


def get_settings_page_modules(is_enabled):
    """Return module definitions visible on the settings page.

    Args:
        is_enabled: Callable ``(flag_name, default) -> bool`` (e.g. get_env_bool).
    """
    modules = []
    for module_def in SETTINGS_MODULE_DEFINITIONS:
        flag = module_def.get("flag")
        if flag and not is_enabled(flag, module_def.get("default", "false")):
            continue
        modules.append(module_def)
    return modules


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


# Maps a managed dropdown category to the built-in model column that stores the
# chosen value, so removing an option can detect records it would orphan.
# Categories absent here are not single-column-backed (for example entity-backed
# reference data, or protected cross-module enums that cannot be removed anyway)
# and contribute no column usage.
_USAGE_COLUMNS = {
    "asset_type": Asset.asset_type,
    "cost_center": Asset.cost_center,
    "asset_status": Asset.status,
    "order_type": MaintenanceOrder.order_type,
    "mo_category": MaintenanceOrder.category,
    "mo_status": MaintenanceOrder.status,
    "priority": MaintenanceOrder.priority,
    "frequency": MaintenanceOrder.frequency,
    "justification": MaintenanceOrder.justification,
    "manufacturer": SparePart.manufacturer,
    "part_location": SparePart.location,
    "availability_status": User.availability_status,
}


def count_setting_value_usage(setting):
    """Count records currently using a setting's value.

    Sums usage across the built-in model column that stores the value (when the
    category is column-backed) and the EAV ``FieldValue`` rows for any custom
    field that sources its options from the same category. Used to stop a hard
    delete from silently orphaning existing records.
    """
    total = 0

    column = _USAGE_COLUMNS.get(setting.category)
    if column is not None:
        total += db.session.query(column).filter(column == setting.value).count()

    # Custom select/reference fields store values in the EAV table keyed by the
    # field's module (entity_type) + field_key. Built-in (system) fields persist
    # to model columns instead, so they are excluded here to avoid double counts.
    field_defs = FieldDefinition.query.filter_by(
        setting_category=setting.category, is_system=False
    ).all()
    for field_def in field_defs:
        total += FieldValue.query.filter_by(
            entity_type=field_def.module,
            field_key=field_def.field_key,
            value=setting.value,
        ).count()

    return total
