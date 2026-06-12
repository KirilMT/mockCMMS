"""Unit tests for the field_values_service EAV helpers."""

from src.services.db_utils import FieldValue, db
from src.services.field_values_service import (
    custom_field_input_name,
    delete_field_values,
    extract_form_values,
    get_field_values,
    get_field_values_bulk,
    set_field_values,
)


class _Field:
    """Lightweight stand-in for a FieldDefinition row."""

    def __init__(self, field_key, field_type="text"):
        self.field_key = field_key
        self.field_type = field_type


class TestInputName:
    """Tests for custom_field_input_name."""

    def test_namespaced_prefix(self):
        """Input names are prefixed to avoid clashing with built-in fields."""
        assert custom_field_input_name("region") == "cf_region"


class TestGetFieldValues:
    """Tests for reading custom values."""

    def test_returns_empty_for_missing_entity(self, app):
        """A ``None`` entity id yields no values."""
        with app.app_context():
            assert get_field_values("assets", None) == {}

    def test_returns_mapping(self, app):
        """Stored rows are returned as a ``{field_key: value}`` mapping."""
        with app.app_context():
            db.session.add(
                FieldValue(
                    entity_type="assets",
                    entity_id=1,
                    field_key="region",
                    value="EU",
                )
            )
            db.session.commit()
            assert get_field_values("assets", 1) == {"region": "EU"}

    def test_bulk_groups_by_entity(self, app):
        """Bulk fetch groups values per entity id and ignores blanks."""
        with app.app_context():
            db.session.add_all(
                [
                    FieldValue(
                        entity_type="assets",
                        entity_id=1,
                        field_key="region",
                        value="EU",
                    ),
                    FieldValue(
                        entity_type="assets",
                        entity_id=2,
                        field_key="region",
                        value="US",
                    ),
                ]
            )
            db.session.commit()
            result = get_field_values_bulk("assets", [1, 2, None])
            assert result == {1: {"region": "EU"}, 2: {"region": "US"}}

    def test_bulk_empty_ids(self, app):
        """Bulk fetch with no ids returns an empty mapping."""
        with app.app_context():
            assert get_field_values_bulk("assets", []) == {}


class TestSetFieldValues:
    """Tests for upserting custom values."""

    def test_inserts_and_updates(self, app):
        """Values are inserted, then updated in place on subsequent saves."""
        with app.app_context():
            set_field_values("assets", 5, {"region": "EU"}, commit=True)
            assert get_field_values("assets", 5) == {"region": "EU"}

            set_field_values("assets", 5, {"region": "US"}, commit=True)
            assert get_field_values("assets", 5) == {"region": "US"}
            assert FieldValue.query.filter_by(entity_type="assets").count() == 1

    def test_noop_for_missing_entity(self, app):
        """Saving with a ``None`` entity id is a no-op."""
        with app.app_context():
            set_field_values("assets", None, {"region": "EU"}, commit=True)
            assert FieldValue.query.count() == 0


class TestDeleteFieldValues:
    """Tests for deleting custom values."""

    def test_deletes_all_for_entity(self, app):
        """All values for an entity are removed on delete."""
        with app.app_context():
            set_field_values("assets", 7, {"a": "1", "b": "2"}, commit=True)
            delete_field_values("assets", 7, commit=True)
            assert get_field_values("assets", 7) == {}

    def test_noop_for_missing_entity(self, app):
        """Deleting with a ``None`` entity id is a no-op."""
        with app.app_context():
            delete_field_values("assets", None, commit=True)


class TestExtractFormValues:
    """Tests for reading custom values out of a submitted form."""

    def test_text_and_blank(self):
        """Blank text values are normalised to ``None``."""
        fields = [_Field("region"), _Field("note")]
        form = {"cf_region": "EU", "cf_note": ""}
        assert extract_form_values(fields, form) == {"region": "EU", "note": None}

    def test_checkbox(self):
        """Checkboxes resolve to a 'true'/'false' string."""
        fields = [_Field("flag", field_type="checkbox")]
        assert extract_form_values(fields, {"cf_flag": "true"}) == {"flag": "true"}
        assert extract_form_values(fields, {}) == {"flag": "false"}
