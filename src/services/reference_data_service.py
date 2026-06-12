# src/services/reference_data_service.py
"""Data sources for linked ("reference") custom fields.

A ``reference`` field links a record to a row in another business-entity table
(for example an Asset, a Team, or a User). The selected record's id is stored as
the field value; this module resolves the allowed link targets, their selectable
options, and the human-friendly label for a stored id.

Reference fields reuse FieldDefinition's ``setting_category`` column to hold the
target key. This is unambiguous because the field's ``field_type`` is
``reference`` (not ``select``), so no schema change is required.
"""

from collections import namedtuple

from .db_utils import (
    Asset,
    MaintenanceOrder,
    Role,
    SatellitePoint,
    SparePart,
    Team,
    User,
    db,
)

# Mirrors the option shape returned by ``get_settings_for_category`` (``.value``
# / ``.display_name``) so templates render reference and select fields the same.
ReferenceOption = namedtuple("ReferenceOption", ["value", "display_name"])


def _asset_label(record):
    return record.name


def _mo_label(record):
    return record.title or "MO #{}".format(record.id)


def _spare_part_label(record):
    return (
        record.manufacturer_part_id
        or record.description
        or "Part #{}".format(record.id)
    )


def _user_label(record):
    return record.username


def _named_label(record):
    return record.name


# Registry of entities a reference field may link to. ``order`` is a model column
# used for stable ordering; ``label_fn`` derives each option's display text.
_REFERENCE_TARGETS = {
    "assets": {
        "label": "Asset",
        "model": Asset,
        "order": Asset.name,
        "label_fn": _asset_label,
    },
    "maintenance_orders": {
        "label": "Maintenance Order",
        "model": MaintenanceOrder,
        "order": MaintenanceOrder.id,
        "label_fn": _mo_label,
    },
    "spare_parts": {
        "label": "Spare Part",
        "model": SparePart,
        "order": SparePart.id,
        "label_fn": _spare_part_label,
    },
    "users": {
        "label": "User",
        "model": User,
        "order": User.username,
        "label_fn": _user_label,
    },
    "teams": {
        "label": "Team",
        "model": Team,
        "order": Team.name,
        "label_fn": _named_label,
    },
    "roles": {
        "label": "Role",
        "model": Role,
        "order": Role.name,
        "label_fn": _named_label,
    },
    "satellite_points": {
        "label": "Satellite Point",
        "model": SatellitePoint,
        "order": SatellitePoint.name,
        "label_fn": _named_label,
    },
}


def is_allowed_reference_target(target):
    """Return True when ``target`` is a supported linkable entity."""
    return target in _REFERENCE_TARGETS


def reference_target_choices():
    """Return ``[{value, label}]`` of allowed link targets for UI selectors."""
    return [
        {"value": key, "label": spec["label"]}
        for key, spec in _REFERENCE_TARGETS.items()
    ]


def reference_target_label(target):
    """Return the friendly label for a target key (or the key when unknown)."""
    spec = _REFERENCE_TARGETS.get(target)
    return spec["label"] if spec else target


def reference_options(target):
    """Return selectable ``ReferenceOption`` rows for a link target.

    Each option's ``value`` is the linked record's id (as a string) and
    ``display_name`` is its friendly label. Returns ``[]`` for unknown targets.
    """
    spec = _REFERENCE_TARGETS.get(target)
    if not spec:
        return []
    rows = spec["model"].query.order_by(spec["order"]).all()
    return [ReferenceOption(str(row.id), spec["label_fn"](row)) for row in rows]


def resolve_reference_value(target, value):
    """Return the linked record's label for a stored id, or the raw value."""
    spec = _REFERENCE_TARGETS.get(target)
    if not spec:
        return value
    try:
        record_id = int(value)
    except (TypeError, ValueError):
        return value
    record = db.session.get(spec["model"], record_id)
    return spec["label_fn"](record) if record else value
