# tests/backend/unit/test_settings.py
"""Unit tests for the Setting model and settings service."""

import pytest

from src.services.db_utils import (
    Asset,
    FieldDefinition,
    FieldValue,
    MaintenanceOrder,
    Setting,
    db,
)
from src.services.settings_service import (
    ALLOWED_SETTING_MODULES,
    FIELD_SUPPORTING_MODULES,
    SETTINGS_MODULE_DEFINITIONS,
    count_setting_value_usage,
    generate_setting_value,
    get_settings_for_category,
    get_settings_for_module,
    get_settings_page_modules,
    is_allowed_setting_category,
    module_supports_fields,
    slugify_setting_value,
)


class TestSettingModel:
    """Tests for the Setting model."""

    def test_create_setting(self, app):
        """Test creating a setting record."""
        with app.app_context():
            setting = Setting(
                category="asset_type",
                value="conveyor",
                display_name="Conveyor",
                sort_order=5,
                is_active=True,
                module="assets",
            )
            db.session.add(setting)
            db.session.commit()

            assert setting.id is not None
            assert setting.category == "asset_type"
            assert setting.value == "conveyor"
            assert setting.display_name == "Conveyor"
            assert setting.sort_order == 5
            assert setting.is_active is True
            assert setting.module == "assets"

    def test_to_dict(self, app):
        """Test Setting.to_dict serialisation."""
        with app.app_context():
            setting = Setting(
                category="priority",
                value="Critical",
                display_name="Critical",
                sort_order=4,
                is_active=True,
                module="maintenance_orders",
            )
            db.session.add(setting)
            db.session.commit()

            d = setting.to_dict()
            assert d["category"] == "priority"
            assert d["value"] == "Critical"
            assert d["display_name"] == "Critical"
            assert d["sort_order"] == 4
            assert d["is_active"] is True
            assert d["module"] == "maintenance_orders"
            assert "id" in d

    def test_unique_constraint(self, app):
        """Test that category+value uniqueness is enforced."""
        with app.app_context():
            s1 = Setting(
                category="asset_type",
                value="robot",
                display_name="Robot",
                module="assets",
            )
            db.session.add(s1)
            db.session.commit()

            s2 = Setting(
                category="asset_type",
                value="robot",
                display_name="Robot Duplicate",
                module="assets",
            )
            db.session.add(s2)
            with pytest.raises(Exception):
                db.session.commit()
            db.session.rollback()

    def test_defaults(self, app):
        """Test default values for sort_order and is_active."""
        with app.app_context():
            setting = Setting(
                category="test_cat",
                value="test_val",
                display_name="Test",
                module="test",
            )
            db.session.add(setting)
            db.session.commit()

            assert setting.sort_order == 0
            assert setting.is_active is True


class TestSettingsService:
    """Tests for the settings_service helper functions."""

    def test_module_supports_fields(self):
        """Simulation opts out of custom fields; entity modules keep them."""
        assert module_supports_fields("assets") is True
        assert module_supports_fields("reporting") is True
        assert module_supports_fields("planning") is True
        assert module_supports_fields("simulation") is False
        assert "simulation" not in FIELD_SUPPORTING_MODULES
        assert "assets" in FIELD_SUPPORTING_MODULES

    def test_allowed_modules_match_definitions(self):
        """Canonical module IDs stay in sync with page definitions."""
        assert ALLOWED_SETTING_MODULES == {m["id"] for m in SETTINGS_MODULE_DEFINITIONS}

    def test_is_allowed_setting_category(self):
        """Category allowlist rejects unknown keys per module."""
        assert is_allowed_setting_category("assets", "asset_type") is True
        assert is_allowed_setting_category("assets", "bogus") is False
        assert is_allowed_setting_category("reporting", "anything") is False

    def test_organization_module_surfaces_entities(self):
        """The Organization module exposes entity-backed reference data and has no
        dropdown categories or custom fields."""
        org = next(m for m in SETTINGS_MODULE_DEFINITIONS if m["id"] == "organization")
        keys = {entity["key"] for entity in org["entities"]}
        assert keys == {"roles", "teams", "satellite_points"}
        assert org["categories"] == []
        assert module_supports_fields("organization") is False

    def test_justification_is_managed_mo_category(self):
        """Justification is a managed Maintenance Orders dropdown category."""
        mo_module = next(
            m for m in SETTINGS_MODULE_DEFINITIONS if m["id"] == "maintenance_orders"
        )
        assert "justification" in mo_module["categories"]
        assert (
            is_allowed_setting_category("maintenance_orders", "justification") is True
        )

    def test_get_settings_page_modules_respects_flags(self):
        """Optional apps are omitted when their feature flag is off."""

        def all_off(_flag, _default):
            return False

        modules = get_settings_page_modules(all_off)
        ids = {m["id"] for m in modules}
        assert "reporting" not in ids
        assert "planning" not in ids
        assert "assets" in ids

    def test_slugify_setting_value(self):
        """Slugify normalises display names into stable internal keys."""
        assert slugify_setting_value("Heavy Conveyor") == "heavy_conveyor"
        assert slugify_setting_value("  ") == "value"

    def test_generate_setting_value_unique_suffix(self, app, sample_setting):
        """Auto-generated values append a suffix when the base slug exists."""
        with app.app_context():
            assert generate_setting_value("asset_type", "Robot") == "robot_2"

    def test_generate_setting_value_raises_after_max_attempts(self, app):
        """Value generation stops after a bounded number of collision retries."""
        with app.app_context():
            for i in range(101):
                db.session.add(
                    Setting(
                        category="slug_cap",
                        value="dup" if i == 0 else "dup_{}".format(i + 1),
                        display_name="Dup {}".format(i),
                        module="assets",
                    )
                )
            db.session.commit()
            with pytest.raises(ValueError, match="100 attempts"):
                generate_setting_value("slug_cap", "Dup")

    def test_get_settings_for_category(self, app, sample_settings):
        """Test fetching active settings for a category."""
        with app.app_context():
            results = get_settings_for_category("asset_type")
            assert len(results) == 2
            assert results[0].value == "robot"
            assert results[1].value == "line"

    def test_get_settings_for_category_respects_active(self, app, sample_settings):
        """Test that inactive settings are excluded."""
        with app.app_context():
            results = get_settings_for_category("priority")
            assert len(results) == 1
            assert results[0].value == "High"

    def test_get_settings_for_category_empty(self, app):
        """Test that an empty list is returned for unknown categories."""
        with app.app_context():
            results = get_settings_for_category("nonexistent")
            assert results == []

    def test_get_settings_for_category_ordered(self, app):
        """Test that settings are returned in sort_order."""
        with app.app_context():
            s1 = Setting(
                category="order_test",
                value="c",
                display_name="C",
                sort_order=2,
                module="test",
            )
            s2 = Setting(
                category="order_test",
                value="a",
                display_name="A",
                sort_order=0,
                module="test",
            )
            s3 = Setting(
                category="order_test",
                value="b",
                display_name="B",
                sort_order=1,
                module="test",
            )
            db.session.add_all([s1, s2, s3])
            db.session.commit()

            results = get_settings_for_category("order_test")
            assert [r.value for r in results] == ["a", "b", "c"]

    def test_get_settings_for_module(self, app, sample_settings):
        """Test fetching active settings grouped by category for a module."""
        with app.app_context():
            grouped = get_settings_for_module("assets")
            assert "asset_type" in grouped
            assert "cost_center" in grouped
            assert len(grouped["asset_type"]) == 2
            assert len(grouped["cost_center"]) == 1

    def test_get_settings_for_module_excludes_inactive(self, app, sample_settings):
        """Test that inactive settings are excluded from module results."""
        with app.app_context():
            grouped = get_settings_for_module("maintenance_orders")
            assert "priority" in grouped
            assert len(grouped["priority"]) == 1


class TestCountSettingValueUsage:
    """Tests for ``count_setting_value_usage`` (in-use awareness)."""

    def _setting(self, category="asset_type", value="robot", module="assets"):
        setting = Setting(
            category=category,
            value=value,
            display_name=value.title(),
            module=module,
        )
        db.session.add(setting)
        db.session.commit()
        return setting

    def test_zero_when_value_unused(self, app):
        """An option no record references reports zero usage."""
        with app.app_context():
            setting = self._setting()
            assert count_setting_value_usage(setting) == 0

    def test_counts_built_in_column_usage(self, app):
        """Records storing the value in a built-in model column are counted."""
        with app.app_context():
            setting = self._setting()
            db.session.add_all(
                [
                    Asset(name="A1", asset_code="A-1", asset_type="robot"),
                    Asset(name="A2", asset_code="A-2", asset_type="robot"),
                    Asset(name="A3", asset_code="A-3", asset_type="line"),
                ]
            )
            db.session.commit()

            assert count_setting_value_usage(setting) == 2

    def test_counts_justification_column_usage(self, app):
        """Maintenance orders storing a justification value are counted so the option
        cannot be hard-deleted while in use."""
        with app.app_context():
            setting = self._setting(
                category="justification",
                value="Safety Inspection",
                module="maintenance_orders",
            )
            asset = Asset(name="A1", asset_code="A-1", asset_type="robot")
            db.session.add(asset)
            db.session.commit()
            db.session.add_all(
                [
                    MaintenanceOrder(
                        asset_id=asset.id,
                        description="MO1",
                        order_type="PM",
                        justification="Safety Inspection",
                    ),
                    MaintenanceOrder(
                        asset_id=asset.id,
                        description="MO2",
                        order_type="PM",
                        justification="Operator Report",
                    ),
                ]
            )
            db.session.commit()

            assert count_setting_value_usage(setting) == 1

    def test_counts_custom_field_eav_usage(self, app):
        """Custom-field values stored in the EAV table are counted."""
        with app.app_context():
            setting = self._setting(category="assets__region", value="north")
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
            db.session.add_all(
                [
                    FieldValue(
                        entity_type="assets",
                        entity_id=1,
                        field_key="region",
                        value="north",
                    ),
                    FieldValue(
                        entity_type="assets",
                        entity_id=2,
                        field_key="region",
                        value="south",
                    ),
                ]
            )
            db.session.commit()

            assert count_setting_value_usage(setting) == 1

    def test_ignores_system_field_definitions(self, app):
        """System field definitions never contribute EAV usage."""
        with app.app_context():
            setting = self._setting()
            db.session.add(
                FieldDefinition(
                    module="assets",
                    field_key="asset_type",
                    label="Type",
                    field_type="select",
                    setting_category="asset_type",
                    is_system=True,
                )
            )
            db.session.add(
                FieldValue(
                    entity_type="assets",
                    entity_id=1,
                    field_key="asset_type",
                    value="robot",
                )
            )
            db.session.commit()

            assert count_setting_value_usage(setting) == 0
