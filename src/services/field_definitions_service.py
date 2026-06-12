# src/services/field_definitions_service.py
"""Service helpers for FieldDefinition metadata."""

from .db_utils import FieldDefinition, Setting
from .reference_data_service import is_allowed_reference_target, resolve_reference_value
from .settings_service import (
    ALLOWED_SETTING_MODULES,
    SETTINGS_MODULE_DEFINITIONS,
    get_settings_for_category,
    module_supports_fields,
    slugify_setting_value,
)

_MODULE_FIXED_CATEGORIES = {
    m["id"]: list(m["categories"]) for m in SETTINGS_MODULE_DEFINITIONS
}

_MAX_FIELD_KEY_ATTEMPTS = 100

ALLOWED_FIELD_TYPES = frozenset(
    {"text", "textarea", "number", "date", "select", "reference", "checkbox"}
)


def is_allowed_field_type(field_type):
    """Return True when ``field_type`` is a supported input type."""
    return field_type in ALLOWED_FIELD_TYPES


def validate_field_definition_payload(module, field_type, setting_category):
    """Validate module and field type.

    Select fields no longer require the user to choose a settings category: each
    custom select field gets a dedicated dropdown category auto-created by the
    API (configured later under Settings -> Dropdown Options). Reference (linked)
    fields require ``setting_category`` to name a valid link target. A category is
    rejected on any other field type.

    Returns:
        tuple: ``(ok, error_message)`` where ``error_message`` is set when invalid.
    """
    if module not in ALLOWED_SETTING_MODULES:
        return False, "Invalid module"

    if not module_supports_fields(module):
        return False, "This module does not support custom fields"

    if not is_allowed_field_type(field_type):
        return False, "Invalid field type"

    if field_type == "reference":
        if not setting_category:
            return False, "Choose what this linked field links to"
        if not is_allowed_reference_target(setting_category):
            return False, "Invalid link target"
        return True, None

    if field_type != "select" and setting_category:
        return False, "setting_category is only allowed for select fields"

    return True, None


def validate_field_dependency(
    module, depends_on, depends_on_value, current_field_key=None
):
    """Validate a conditional-visibility (``depends_on``) configuration.

    A field may be shown only when a sibling field (``depends_on``) in the same
    module equals ``depends_on_value``. Both must be provided together, the
    parent must exist in the module, and a field may not depend on itself.

    Returns:
        tuple: ``(ok, error_message)`` where ``error_message`` is set when
        invalid.
    """
    depends_on = (depends_on or "").strip()
    depends_on_value = depends_on_value if depends_on_value is not None else ""

    if not depends_on and depends_on_value == "":
        return True, None

    if not depends_on:
        return False, "Choose the field this condition depends on"

    if depends_on_value == "":
        return False, "A condition value is required"

    if current_field_key and depends_on == current_field_key:
        return False, "A field cannot depend on itself"

    parent = FieldDefinition.query.filter_by(
        module=module, field_key=depends_on
    ).first()
    if parent is None:
        return False, "Unknown condition field"

    return True, None


def generate_select_category(module, field_key):
    """Return the dedicated dropdown category key for a custom select field."""
    return "{}__{}".format(module, field_key)


def get_custom_fields_for_module(module):
    """Return active, user-defined (non-system) fields for a module, ordered."""
    return (
        FieldDefinition.query.filter_by(module=module, is_active=True, is_system=False)
        .order_by(FieldDefinition.sort_order)
        .all()
    )


def get_custom_select_categories(module):
    """Return ``[{category, label}]`` for active custom select fields.

    These surface in the module's Dropdown Options pane so admins can populate the
    options for each custom select field.
    """
    rows = (
        FieldDefinition.query.filter_by(
            module=module, field_type="select", is_system=False, is_active=True
        )
        .order_by(FieldDefinition.sort_order)
        .all()
    )
    categories = []
    for row in rows:
        category = row.setting_category or generate_select_category(
            module, row.field_key
        )
        categories.append({"category": category, "label": row.label})
    return categories


def is_custom_dropdown_category(module, category):
    """Return True when ``category`` belongs to a custom select field in module.

    Used to authorise managing options for auto-created select categories that are not
    part of the fixed per-module category allow-list.
    """
    if not category:
        return False
    return (
        FieldDefinition.query.filter_by(
            module=module, field_type="select", setting_category=category
        ).first()
        is not None
    )


def get_dropdown_categories_for_module(module):
    """Merge a module's fixed dropdown categories with custom select categories.

    Returns:
        dict: ``{"categories": [ordered keys], "labels": {key: friendly label}}``
        where ``labels`` only contains entries for auto-created custom
        categories (fixed categories are labelled client-side).
    """
    categories = list(_MODULE_FIXED_CATEGORIES.get(module, []))
    labels = {}
    for entry in get_custom_select_categories(module):
        if entry["category"] not in categories:
            categories.append(entry["category"])
        labels[entry["category"]] = entry["label"]
    return {"categories": categories, "labels": labels}


def purge_custom_dropdown_options(module, category):
    """Delete the options of an auto-created custom dropdown category if orphaned.

    When a custom select field is removed, the values stored under its dedicated
    dropdown category become orphaned and would otherwise keep surfacing as a
    ghost card in the module's Dropdown Options pane. Remove them so the category
    disappears with its field. Fixed (built-in) categories and categories still
    referenced by another field definition are intentionally left untouched.

    Returns:
        int: number of ``Setting`` rows deleted.
    """
    if not category:
        return 0
    if category in _MODULE_FIXED_CATEGORIES.get(module, []):
        return 0
    still_referenced = FieldDefinition.query.filter_by(
        module=module, setting_category=category
    ).first()
    if still_referenced is not None:
        return 0
    return Setting.query.filter_by(module=module, category=category).delete()


def resolve_display_value(field_def, value):
    """Return a human-friendly display string for a stored custom value."""
    if value in (None, ""):
        return ""
    if field_def.field_type == "checkbox":
        return "Yes" if str(value) == "true" else "No"
    if field_def.field_type == "select" and field_def.setting_category:
        for setting in get_settings_for_category(field_def.setting_category):
            if setting.value == value:
                return setting.display_name
    if field_def.field_type == "reference" and field_def.setting_category:
        return resolve_reference_value(field_def.setting_category, value)
    return value


def generate_field_key(module, label):
    """Derive a unique ``field_key`` for a module from a label."""
    base = slugify_setting_value(label)
    candidate = base
    suffix = 2
    while FieldDefinition.query.filter_by(module=module, field_key=candidate).first():
        if suffix > _MAX_FIELD_KEY_ATTEMPTS:
            raise ValueError(
                "Could not generate a unique field key after {} attempts".format(
                    _MAX_FIELD_KEY_ATTEMPTS
                )
            )
        candidate = "{}_{}".format(base, suffix)
        suffix += 1
    return candidate


def get_field_definitions_for_module(module, active_only=False):
    """Fetch field definitions for a module ordered by ``sort_order``."""
    query = FieldDefinition.query.filter_by(module=module)
    if active_only:
        query = query.filter_by(is_active=True)
    return query.order_by(FieldDefinition.sort_order).all()
