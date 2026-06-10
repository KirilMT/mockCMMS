# tests/backend/unit/test_settings.py
"""Unit tests for the Setting model and settings service."""

import pytest

from src.services.db_utils import Setting, db
from src.services.settings_service import (
    get_settings_for_category,
    get_settings_for_module,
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
