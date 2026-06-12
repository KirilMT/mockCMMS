# tests/backend/unit/test_field_definitions.py
"""Unit tests for FieldDefinition model and field_definitions_service."""

from unittest.mock import MagicMock, patch

import pytest

from src.services.db_utils import FieldDefinition, db
from src.services.field_definitions_service import (
    ALLOWED_FIELD_TYPES,
    generate_field_key,
    get_field_definitions_for_module,
    is_allowed_field_type,
    validate_field_definition_payload,
)


class TestFieldDefinitionModel:
    """Tests for the FieldDefinition model."""

    def test_create_field_definition(self, app):
        """Test creating a field definition record."""
        with app.app_context():
            field_def = FieldDefinition(
                module="assets",
                field_key="name",
                label="Name",
                field_type="text",
                sort_order=1,
                is_required=True,
                is_active=True,
            )
            db.session.add(field_def)
            db.session.commit()
            assert field_def.id is not None
            assert field_def.field_key == "name"

    def test_to_dict(self, app, sample_field_definition):
        """Test FieldDefinition.to_dict serialisation."""
        with app.app_context():
            data = sample_field_definition.to_dict()
            assert data["module"] == "assets"
            assert data["field_key"] == "asset_code"
            assert data["field_type"] == "text"
            assert data["is_required"] is True

    def test_to_dict_includes_dependency_keys(self, app):
        """to_dict exposes the conditional-visibility fields."""
        with app.app_context():
            field_def = FieldDefinition(
                module="assets",
                field_key="warranty_provider",
                label="Warranty Provider",
                field_type="text",
                depends_on="has_warranty",
                depends_on_value="true",
            )
            data = field_def.to_dict()
            assert data["depends_on"] == "has_warranty"
            assert data["depends_on_value"] == "true"

    def test_unique_module_field_key(self, app, sample_field_definition):
        """Test module+field_key uniqueness is enforced."""
        with app.app_context():
            duplicate = FieldDefinition(
                module="assets",
                field_key="asset_code",
                label="Duplicate",
                field_type="text",
            )
            db.session.add(duplicate)
            with pytest.raises(Exception):
                db.session.commit()
            db.session.rollback()


class TestFieldDefinitionsService:
    """Tests for field_definitions_service helpers."""

    def test_allowed_field_types(self):
        """Supported field types include select and checkbox."""
        assert "select" in ALLOWED_FIELD_TYPES
        assert is_allowed_field_type("text") is True
        assert is_allowed_field_type("invalid") is False

    def test_validate_select_category_optional(self):
        """Select fields accept an optional category (auto-created by the API)."""
        ok, message = validate_field_definition_payload(
            "assets", "select", "asset_type"
        )
        assert ok is True
        assert message is None

        ok, message = validate_field_definition_payload("assets", "select", None)
        assert ok is True
        assert message is None

    def test_validate_category_only_for_select(self):
        """Non-select field types may not carry a settings category."""
        ok, message = validate_field_definition_payload("assets", "text", "asset_type")
        assert ok is False
        assert message == "setting_category is only allowed for select fields"

    def test_validate_reference_requires_target(self):
        """Reference fields must name a link target."""
        ok, message = validate_field_definition_payload(
            "maintenance_orders", "reference", None
        )
        assert ok is False
        assert message == "Choose what this linked field links to"

    def test_validate_reference_rejects_unknown_target(self):
        """Reference fields reject targets outside the allow-list."""
        ok, message = validate_field_definition_payload(
            "maintenance_orders", "reference", "not_a_table"
        )
        assert ok is False
        assert message == "Invalid link target"

    def test_validate_reference_accepts_valid_target(self):
        """Reference fields accept a known link target."""
        ok, message = validate_field_definition_payload(
            "maintenance_orders", "reference", "assets"
        )
        assert ok is True
        assert message is None

    def test_reference_is_an_allowed_field_type(self):
        """The reference (linked) type is a supported field type."""
        assert is_allowed_field_type("reference") is True

    def test_validate_dependency_none_is_ok(self, app):
        """A field with no condition is valid."""
        from src.services.field_definitions_service import validate_field_dependency

        with app.app_context():
            assert validate_field_dependency("assets", "", "") == (True, None)
            assert validate_field_dependency("assets", None, None) == (True, None)

    def test_validate_dependency_requires_value(self, app):
        """A condition field without a value is rejected."""
        from src.services.field_definitions_service import validate_field_dependency

        with app.app_context():
            db.session.add(
                FieldDefinition(
                    module="assets",
                    field_key="parent",
                    label="Parent",
                    field_type="select",
                )
            )
            db.session.commit()
            ok, message = validate_field_dependency("assets", "parent", "")
            assert ok is False
            assert message == "A condition value is required"

    def test_validate_dependency_requires_field(self, app):
        """A condition value without a field is rejected."""
        from src.services.field_definitions_service import validate_field_dependency

        with app.app_context():
            ok, message = validate_field_dependency("assets", "", "yes")
            assert ok is False
            assert message == "Choose the field this condition depends on"

    def test_validate_dependency_rejects_self(self, app):
        """A field cannot depend on itself."""
        from src.services.field_definitions_service import validate_field_dependency

        with app.app_context():
            ok, message = validate_field_dependency("assets", "me", "x", "me")
            assert ok is False
            assert message == "A field cannot depend on itself"

    def test_validate_dependency_rejects_unknown_parent(self, app):
        """A condition referencing a missing field is rejected."""
        from src.services.field_definitions_service import validate_field_dependency

        with app.app_context():
            ok, message = validate_field_dependency("assets", "ghost", "x")
            assert ok is False
            assert message == "Unknown condition field"

    def test_validate_dependency_valid(self, app):
        """A condition referencing an existing sibling field is valid."""
        from src.services.field_definitions_service import validate_field_dependency

        with app.app_context():
            db.session.add(
                FieldDefinition(
                    module="assets",
                    field_key="kind",
                    label="Kind",
                    field_type="select",
                )
            )
            db.session.commit()
            assert validate_field_dependency("assets", "kind", "robot", "child") == (
                True,
                None,
            )

    def test_validate_invalid_module(self):
        """Unknown modules are rejected."""
        ok, message = validate_field_definition_payload("invalid", "text", None)
        assert ok is False
        assert message == "Invalid module"

    def test_validate_module_without_field_support(self):
        """Modules opting out of custom fields (e.g. simulation) are rejected."""
        ok, message = validate_field_definition_payload("simulation", "text", None)
        assert ok is False
        assert message == "This module does not support custom fields"

    def test_generate_select_category(self):
        """Custom select fields derive a module-scoped category key."""
        from src.services.field_definitions_service import generate_select_category

        assert generate_select_category("assets", "region") == "assets__region"

    def test_generate_field_key_unique_suffix(self, app, sample_field_definition):
        """Auto-generated keys append a suffix when the base slug exists."""
        with app.app_context():
            assert generate_field_key("assets", "Asset Code") == "asset_code_2"

    def test_generate_field_key_raises_after_max_attempts(self, app):
        """Key generation fails when every suffix is taken."""
        with app.app_context():
            with patch.object(FieldDefinition, "query") as mock_query:
                mock_query.filter_by.return_value.first.return_value = MagicMock()
                with pytest.raises(ValueError, match="unique field key"):
                    generate_field_key("assets", "Taken")

    def test_get_field_definitions_active_only(self, app):
        """active_only filters out inactive field definitions."""
        with app.app_context():
            db.session.add_all(
                [
                    FieldDefinition(
                        module="assets",
                        field_key="active",
                        label="Active",
                        field_type="text",
                        is_active=True,
                    ),
                    FieldDefinition(
                        module="assets",
                        field_key="inactive",
                        label="Inactive",
                        field_type="text",
                        is_active=False,
                    ),
                ]
            )
            db.session.commit()
            keys = [
                f.field_key
                for f in get_field_definitions_for_module("assets", active_only=True)
            ]
            assert keys == ["active"]

    def test_get_custom_fields_excludes_system(self, app):
        """Only active, non-system fields are returned as custom fields."""
        from src.services.field_definitions_service import get_custom_fields_for_module

        with app.app_context():
            db.session.add_all(
                [
                    FieldDefinition(
                        module="assets",
                        field_key="builtin",
                        label="Builtin",
                        field_type="text",
                        is_system=True,
                    ),
                    FieldDefinition(
                        module="assets",
                        field_key="custom",
                        label="Custom",
                        field_type="text",
                        is_system=False,
                    ),
                ]
            )
            db.session.commit()
            keys = [f.field_key for f in get_custom_fields_for_module("assets")]
            assert keys == ["custom"]

    def test_get_custom_select_categories(self, app):
        """Custom select fields expose their auto-created category + label."""
        from src.services.field_definitions_service import get_custom_select_categories

        with app.app_context():
            db.session.add(
                FieldDefinition(
                    module="assets",
                    field_key="region",
                    label="Region",
                    field_type="select",
                    setting_category="assets__region",
                    is_system=False,
                )
            )
            db.session.commit()
            cats = get_custom_select_categories("assets")
            assert cats == [{"category": "assets__region", "label": "Region"}]

    def test_is_custom_dropdown_category(self, app):
        """Only categories tied to a custom select field are recognised."""
        from src.services.field_definitions_service import is_custom_dropdown_category

        with app.app_context():
            db.session.add(
                FieldDefinition(
                    module="assets",
                    field_key="region",
                    label="Region",
                    field_type="select",
                    setting_category="assets__region",
                    is_system=False,
                )
            )
            db.session.commit()
            assert is_custom_dropdown_category("assets", "assets__region") is True
            assert is_custom_dropdown_category("assets", "asset_type") is False
            assert is_custom_dropdown_category("assets", "") is False

    def test_get_dropdown_categories_merges_fixed_and_custom(self, app):
        """Fixed categories plus custom select categories are merged."""
        from src.services.field_definitions_service import (
            get_dropdown_categories_for_module,
        )

        with app.app_context():
            db.session.add(
                FieldDefinition(
                    module="assets",
                    field_key="region",
                    label="Region",
                    field_type="select",
                    setting_category="assets__region",
                    is_system=False,
                )
            )
            db.session.commit()
            view = get_dropdown_categories_for_module("assets")
            assert "asset_type" in view["categories"]
            assert "assets__region" in view["categories"]
            assert view["labels"]["assets__region"] == "Region"

    def test_purge_custom_dropdown_options_removes_orphans(self, app):
        """Orphaned options of a removed custom select category are deleted."""
        from src.services.db_utils import Setting
        from src.services.field_definitions_service import purge_custom_dropdown_options

        with app.app_context():
            db.session.add(
                Setting(
                    module="assets",
                    category="assets__region",
                    value="north",
                    display_name="North",
                )
            )
            db.session.commit()
            removed = purge_custom_dropdown_options("assets", "assets__region")
            db.session.commit()
            assert removed == 1
            assert Setting.query.filter_by(category="assets__region").count() == 0

    def test_purge_custom_dropdown_options_keeps_fixed_and_referenced(self, app):
        """Fixed and still-referenced categories are never purged."""
        from src.services.db_utils import Setting
        from src.services.field_definitions_service import purge_custom_dropdown_options

        with app.app_context():
            db.session.add_all(
                [
                    Setting(
                        module="assets",
                        category="asset_type",
                        value="robot",
                        display_name="Robot",
                    ),
                    Setting(
                        module="assets",
                        category="assets__region",
                        value="north",
                        display_name="North",
                    ),
                    FieldDefinition(
                        module="assets",
                        field_key="region",
                        label="Region",
                        field_type="select",
                        setting_category="assets__region",
                        is_system=False,
                    ),
                ]
            )
            db.session.commit()
            # Empty category and fixed category are left untouched.
            assert purge_custom_dropdown_options("assets", "") == 0
            assert purge_custom_dropdown_options("assets", "asset_type") == 0
            # A category still referenced by a live field is left untouched.
            assert purge_custom_dropdown_options("assets", "assets__region") == 0
            assert Setting.query.filter_by(category="asset_type").count() == 1
            assert Setting.query.filter_by(category="assets__region").count() == 1

    def test_resolve_display_value(self, app, sample_setting):
        """Display resolution maps checkboxes and select values to labels."""
        from src.services.field_definitions_service import resolve_display_value

        with app.app_context():
            checkbox = FieldDefinition(
                module="assets",
                field_key="flag",
                label="Flag",
                field_type="checkbox",
            )
            assert resolve_display_value(checkbox, "true") == "Yes"
            assert resolve_display_value(checkbox, "false") == "No"
            assert resolve_display_value(checkbox, None) == ""

            text = FieldDefinition(
                module="assets",
                field_key="note",
                label="Note",
                field_type="text",
            )
            assert resolve_display_value(text, "hello") == "hello"

            select = FieldDefinition(
                module="assets",
                field_key="kind",
                label="Kind",
                field_type="select",
                setting_category="asset_type",
            )
            assert resolve_display_value(select, "robot") == "Robot"

    def test_resolve_display_value_reference(self, app):
        """Reference values resolve to the linked record's label."""
        from src.services.db_utils import Team
        from src.services.field_definitions_service import resolve_display_value

        with app.app_context():
            team = Team(name="Team A")
            db.session.add(team)
            db.session.commit()

            ref = FieldDefinition(
                module="maintenance_orders",
                field_key="crew",
                label="Crew",
                field_type="reference",
                setting_category="teams",
            )
            assert resolve_display_value(ref, str(team.id)) == "Team A"
            # Unresolvable id falls back to the stored raw value.
            assert resolve_display_value(ref, "9999") == "9999"

    def test_get_field_definitions_for_module_ordered(self, app):
        """Fields are returned ordered by sort_order."""
        with app.app_context():
            db.session.add_all(
                [
                    FieldDefinition(
                        module="assets",
                        field_key="b",
                        label="B",
                        field_type="text",
                        sort_order=2,
                    ),
                    FieldDefinition(
                        module="assets",
                        field_key="a",
                        label="A",
                        field_type="text",
                        sort_order=1,
                    ),
                ]
            )
            db.session.commit()
            keys = [f.field_key for f in get_field_definitions_for_module("assets")]
            assert keys.index("a") < keys.index("b")
