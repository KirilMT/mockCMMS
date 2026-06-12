# src/services/custom_fields_service.py
"""Shared helpers for rendering and persisting user-defined custom fields.

These helpers wrap the field-definition and field-value services so that both
core routes (``src/routes``) and modular apps (``apps/*``) render and save
custom fields consistently. Values are stored in a central EAV table keyed by
``(entity_type, entity_id, field_key)``.
"""

from .field_definitions_service import (
    get_custom_fields_for_module,
    resolve_display_value,
)
from .field_values_service import (
    extract_form_values,
    get_field_values,
    get_field_values_bulk,
    set_field_values,
)
from .reference_data_service import reference_options
from .settings_service import get_settings_for_category


def _options_for_field(field):
    """Return selectable options for a dropdown or linked (reference) field."""
    if field.field_type == "select" and field.setting_category:
        return get_settings_for_category(field.setting_category)
    if field.field_type == "reference" and field.setting_category:
        return reference_options(field.setting_category)
    return []


def build_custom_fields(module, entity_id):
    """Return ``[{field, value, options, display}]`` for a module's custom fields.

    Used to render custom field inputs (add/edit) and display values (detail).
    Pass ``entity_id=None`` for an add form (no stored values yet).
    """
    fields = get_custom_fields_for_module(module)
    values = get_field_values(module, entity_id) if entity_id else {}
    items = []
    for field in fields:
        value = values.get(field.field_key)
        options = _options_for_field(field)
        items.append(
            {
                "field": field,
                "value": value,
                "options": options,
                "display": resolve_display_value(field, value),
            }
        )
    return items


def save_custom_fields(module, entity_id, form):
    """Persist submitted custom field values for a record (no commit)."""
    fields = get_custom_fields_for_module(module)
    if not fields:
        return
    set_field_values(module, entity_id, extract_form_values(fields, form))


def custom_columns_for_module(module, entity_ids):
    """Return ``(columns, values_by_id)`` for adding custom fields to a table.

    ``columns`` is ``[{key, label}]`` and ``values_by_id`` maps each entity id to
    ``{field_key: display_value}`` for its custom field values.
    """
    fields = get_custom_fields_for_module(module)
    columns = [{"key": f.field_key, "label": f.label} for f in fields]
    raw = get_field_values_bulk(module, entity_ids)
    values_by_id = {}
    for entity_id in entity_ids:
        stored = raw.get(entity_id, {})
        values_by_id[entity_id] = {
            f.field_key: resolve_display_value(f, stored.get(f.field_key))
            for f in fields
        }
    return columns, values_by_id
