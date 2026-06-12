# src/services/field_values_service.py
"""Service helpers for custom field values stored in the EAV table.

Built-in fields persist to their own model columns; user-defined (custom) fields
declared via :class:`FieldDefinition` store their per-record values as
:class:`FieldValue` rows keyed by ``entity_type`` + ``entity_id`` + ``field_key``.
"""

from .db_utils import FieldValue, db

# Form input names for custom fields are namespaced to avoid clashing with the
# built-in form fields (e.g. ``name``, ``status``).
CUSTOM_FIELD_PREFIX = "cf_"


def custom_field_input_name(field_key):
    """Return the HTML form input name used for a custom field."""
    return CUSTOM_FIELD_PREFIX + field_key


def get_field_values(entity_type, entity_id):
    """Return ``{field_key: value}`` for a single record."""
    if entity_id is None:
        return {}
    rows = FieldValue.query.filter_by(
        entity_type=entity_type, entity_id=entity_id
    ).all()
    return {row.field_key: row.value for row in rows}


def get_field_values_bulk(entity_type, entity_ids):
    """Return ``{entity_id: {field_key: value}}`` for many records at once."""
    ids = [eid for eid in (entity_ids or []) if eid is not None]
    if not ids:
        return {}
    rows = FieldValue.query.filter(
        FieldValue.entity_type == entity_type,
        FieldValue.entity_id.in_(ids),
    ).all()
    result = {}
    for row in rows:
        result.setdefault(row.entity_id, {})[row.field_key] = row.value
    return result


def set_field_values(entity_type, entity_id, values, commit=False):
    """Upsert custom field values for a record.

    Args:
        entity_type: The field's module (e.g. ``"assets"``).
        entity_id: The record primary key.
        values: Mapping of ``field_key`` -> value (string or ``None``).
        commit: When ``True``, commit the session; otherwise the caller commits.
    """
    if entity_id is None:
        return
    existing = {
        row.field_key: row
        for row in FieldValue.query.filter_by(
            entity_type=entity_type, entity_id=entity_id
        ).all()
    }
    for field_key, value in values.items():
        row = existing.get(field_key)
        if row is not None:
            row.value = value
        else:
            db.session.add(
                FieldValue(
                    entity_type=entity_type,
                    entity_id=entity_id,
                    field_key=field_key,
                    value=value,
                )
            )
    if commit:
        db.session.commit()


def delete_field_values(entity_type, entity_id, commit=False):
    """Delete all custom field values for a record (e.g. on entity delete)."""
    if entity_id is None:
        return
    FieldValue.query.filter_by(entity_type=entity_type, entity_id=entity_id).delete()
    if commit:
        db.session.commit()


def extract_form_values(field_defs, form):
    """Read custom field values from a submitted form.

    Args:
        field_defs: Iterable of custom :class:`FieldDefinition` rows.
        form: A ``request.form``-like multidict.

    Returns:
        dict: ``{field_key: value}`` ready for :func:`set_field_values`.
    """
    values = {}
    for field_def in field_defs:
        input_name = custom_field_input_name(field_def.field_key)
        if field_def.field_type == "checkbox":
            values[field_def.field_key] = "true" if form.get(input_name) else "false"
        else:
            raw = form.get(input_name)
            values[field_def.field_key] = raw if raw not in ("", None) else None
    return values
