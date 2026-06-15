# tests/backend/functional/test_settings_api.py
"""Functional tests for the Settings API endpoints."""

import json
from unittest.mock import patch

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from src.services.db_utils import Asset, Setting, db


class TestGetSettings:
    """Tests for GET /api/v1/settings."""

    def test_get_all_settings(self, client, app, sample_settings):
        """Test retrieving all settings."""
        with app.app_context():
            response = client.get("/api/v1/settings")
            assert response.status_code == 200
            data = response.get_json()
            assert isinstance(data, list)
            assert len(data) == 5

    def test_filter_by_module(self, client, app, sample_settings):
        """Test filtering settings by module."""
        with app.app_context():
            response = client.get("/api/v1/settings?module=assets")
            assert response.status_code == 200
            data = response.get_json()
            assert all(s["module"] == "assets" for s in data)
            assert len(data) == 3

    def test_filter_by_category(self, client, app, sample_settings):
        """Test filtering settings by category."""
        with app.app_context():
            response = client.get("/api/v1/settings?category=asset_type")
            assert response.status_code == 200
            data = response.get_json()
            assert all(s["category"] == "asset_type" for s in data)
            assert len(data) == 2

    def test_filter_active_only(self, client, app, sample_settings):
        """Test filtering only active settings."""
        with app.app_context():
            response = client.get("/api/v1/settings?active_only=true")
            assert response.status_code == 200
            data = response.get_json()
            assert all(s["is_active"] for s in data)
            assert len(data) == 4

    def test_combined_filters(self, client, app, sample_settings):
        """Test combining module and category filters."""
        with app.app_context():
            response = client.get(
                "/api/v1/settings?module=maintenance_orders&category=priority"
            )
            assert response.status_code == 200
            data = response.get_json()
            assert len(data) == 2


class TestGetSettingCategories:
    """Tests for GET /api/v1/settings/categories."""

    def test_returns_fixed_categories(self, client, app):
        """A module's fixed dropdown categories are returned."""
        with app.app_context():
            response = client.get("/api/v1/settings/categories?module=assets")
            assert response.status_code == 200
            data = response.get_json()
            assert "asset_type" in data["categories"]
            assert "cost_center" in data["categories"]

    def test_includes_custom_select_category(self, client, app):
        """A custom select field's auto-created category is included."""
        from src.services.db_utils import FieldDefinition

        with app.app_context():
            db.session.add(
                FieldDefinition(
                    module="assets",
                    field_key="service_region",
                    label="Service Region",
                    field_type="select",
                    setting_category="assets__service_region",
                    is_system=False,
                )
            )
            db.session.commit()
            response = client.get("/api/v1/settings/categories?module=assets")
            assert response.status_code == 200
            data = response.get_json()
            assert "assets__service_region" in data["categories"]
            assert data["labels"]["assets__service_region"] == "Service Region"

    def test_requires_module(self, client, app):
        """A missing module query parameter is rejected."""
        with app.app_context():
            response = client.get("/api/v1/settings/categories")
            assert response.status_code == 400

    def test_rejects_invalid_module(self, client, app):
        """An unknown module is rejected."""
        with app.app_context():
            response = client.get("/api/v1/settings/categories?module=nope")
            assert response.status_code == 400


class TestGetSetting:
    """Tests for GET /api/v1/settings/<id>."""

    def test_get_setting_by_id(self, client, app, sample_setting):
        """Test retrieving a single setting by ID."""
        with app.app_context():
            response = client.get(f"/api/v1/settings/{sample_setting.id}")
            assert response.status_code == 200
            data = response.get_json()
            assert data["id"] == sample_setting.id
            assert data["value"] == "robot"

    def test_get_nonexistent_setting(self, client, app):
        """Test 404 for a nonexistent setting."""
        with app.app_context():
            response = client.get("/api/v1/settings/99999")
            assert response.status_code == 404


class TestCreateSetting:
    """Tests for POST /api/v1/settings."""

    def test_create_setting_success(self, client, app, logged_in_user):
        """Test creating a new setting."""
        with app.app_context():
            payload = {
                "category": "asset_type",
                "value": "conveyor",
                "display_name": "Conveyor",
                "module": "assets",
                "sort_order": 10,
            }
            response = client.post(
                "/api/v1/settings",
                data=json.dumps(payload),
                content_type="application/json",
            )
            assert response.status_code == 201
            data = response.get_json()
            assert data["value"] == "conveyor"
            assert data["display_name"] == "Conveyor"
            assert data["module"] == "assets"

    def test_create_setting_auto_generates_value(self, client, app, logged_in_user):
        """Value is derived from the display name when not supplied."""
        with app.app_context():
            payload = {
                "category": "asset_type",
                "display_name": "Heavy Conveyor",
                "module": "assets",
            }
            response = client.post(
                "/api/v1/settings",
                data=json.dumps(payload),
                content_type="application/json",
            )
            assert response.status_code == 201
            data = response.get_json()
            assert data["value"] == "heavy_conveyor"
            assert data["display_name"] == "Heavy Conveyor"

    def test_create_setting_auto_value_stays_unique(
        self, client, app, logged_in_user, sample_setting
    ):
        """Auto-generated values get a numeric suffix to stay unique."""
        with app.app_context():
            payload = {
                "category": "asset_type",
                "display_name": "Robot",
                "module": "assets",
            }
            response = client.post(
                "/api/v1/settings",
                data=json.dumps(payload),
                content_type="application/json",
            )
            assert response.status_code == 201
            assert response.get_json()["value"] == "robot_2"

    def test_create_setting_missing_fields(self, client, app, logged_in_user):
        """Test creating a setting with missing required fields."""
        with app.app_context():
            payload = {"category": "asset_type", "value": "test"}
            response = client.post(
                "/api/v1/settings",
                data=json.dumps(payload),
                content_type="application/json",
            )
            assert response.status_code == 400

    def test_create_setting_duplicate(
        self, client, app, logged_in_user, sample_setting
    ):
        """Test creating a duplicate category+value pair."""
        with app.app_context():
            payload = {
                "category": "asset_type",
                "value": "robot",
                "display_name": "Duplicate Robot",
                "module": "assets",
            }
            response = client.post(
                "/api/v1/settings",
                data=json.dumps(payload),
                content_type="application/json",
            )
            assert response.status_code == 409

    def test_create_setting_requires_auth(self, client, app):
        """Test that creating a setting requires authentication."""
        with app.app_context():
            payload = {
                "category": "test",
                "value": "test",
                "display_name": "Test",
                "module": "test",
            }
            response = client.post(
                "/api/v1/settings",
                data=json.dumps(payload),
                content_type="application/json",
            )
            assert response.status_code == 401


class TestUpdateSetting:
    """Tests for PUT /api/v1/settings/<id>."""

    def test_update_setting(self, client, app, logged_in_user, sample_setting):
        """Test updating a setting."""
        with app.app_context():
            payload = {
                "display_name": "Updated Robot",
                "sort_order": 99,
                "is_active": False,
            }
            response = client.put(
                f"/api/v1/settings/{sample_setting.id}",
                data=json.dumps(payload),
                content_type="application/json",
            )
            assert response.status_code == 200
            data = response.get_json()
            assert data["display_name"] == "Updated Robot"
            assert data["sort_order"] == 99
            assert data["is_active"] is False

    def test_update_nonexistent_setting(self, client, app, logged_in_user):
        """Test updating a nonexistent setting."""
        with app.app_context():
            payload = {"display_name": "Ghost"}
            response = client.put(
                "/api/v1/settings/99999",
                data=json.dumps(payload),
                content_type="application/json",
            )
            assert response.status_code == 404

    def test_update_setting_requires_auth(self, client, app, sample_setting):
        """Test that updating a setting requires authentication."""
        with app.app_context():
            payload = {"display_name": "No Auth"}
            response = client.put(
                f"/api/v1/settings/{sample_setting.id}",
                data=json.dumps(payload),
                content_type="application/json",
            )
            assert response.status_code == 401


class TestDeleteSetting:
    """Tests for DELETE /api/v1/settings/<id>."""

    def test_delete_setting_soft_deletes_by_default(
        self, client, app, logged_in_user, sample_setting
    ):
        """A plain DELETE deactivates the option and preserves the row."""
        with app.app_context():
            setting_id = sample_setting.id
            response = client.delete(f"/api/v1/settings/{setting_id}")
            assert response.status_code == 200
            assert response.get_json()["message"] == "Setting deactivated"

            preserved = db.session.get(Setting, setting_id)
            assert preserved is not None
            assert preserved.is_active is False

    def test_hard_delete_removes_unused_setting(
        self, client, app, logged_in_user, sample_setting
    ):
        """``?hard=true`` permanently removes an option that is not in use."""
        with app.app_context():
            setting_id = sample_setting.id
            response = client.delete(f"/api/v1/settings/{setting_id}?hard=true")
            assert response.status_code == 200
            assert response.get_json()["message"] == "Setting deleted"
            assert db.session.get(Setting, setting_id) is None

    def test_hard_delete_blocked_when_value_in_use(
        self, client, app, logged_in_user, sample_setting
    ):
        """``?hard=true`` is refused (409) while records still use the value."""
        with app.app_context():
            setting_id = sample_setting.id
            # sample_setting is asset_type="robot"; create an Asset that uses it.
            db.session.add(
                Asset(name="Bot", asset_code="BOT-1", asset_type=sample_setting.value)
            )
            db.session.commit()

            response = client.delete(f"/api/v1/settings/{setting_id}?hard=true")
            assert response.status_code == 409
            assert "used by" in response.get_json()["error"]
            assert db.session.get(Setting, setting_id) is not None

    def test_delete_nonexistent_setting(self, client, app, logged_in_user):
        """Test deleting a nonexistent setting."""
        with app.app_context():
            response = client.delete("/api/v1/settings/99999")
            assert response.status_code == 404

    def test_delete_setting_requires_auth(self, client, app, sample_setting):
        """Test that deleting a setting requires authentication."""
        with app.app_context():
            response = client.delete(f"/api/v1/settings/{sample_setting.id}")
            assert response.status_code == 401


class TestSettingsErrorPaths:
    """Tests for the error/failure branches of the Settings API."""

    def test_update_setting_invalid_json(
        self, client, app, logged_in_user, sample_setting
    ):
        """An empty/invalid JSON body on PUT returns 400."""
        with app.app_context():
            response = client.put(f"/api/v1/settings/{sample_setting.id}", json={})
            assert response.status_code == 400

    def test_create_setting_commit_failure(self, client, app, logged_in_user):
        """A DB commit failure on create returns 500."""
        with app.app_context():
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=SQLAlchemyError("fail"),
            ):
                response = client.post(
                    "/api/v1/settings",
                    data=json.dumps(
                        {
                            "category": "asset_type",
                            "display_name": "Commit Fail",
                            "module": "assets",
                        }
                    ),
                    content_type="application/json",
                )
                assert response.status_code == 500
                assert response.get_json()["error"] == "Database error occurred"

    def test_create_setting_integrity_error_returns_409(
        self, client, app, logged_in_user
    ):
        """A unique-constraint violation on create returns 409."""
        with app.app_context():
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=IntegrityError("stmt", {}, Exception("dup")),
            ):
                response = client.post(
                    "/api/v1/settings",
                    data=json.dumps(
                        {
                            "category": "asset_type",
                            "display_name": "Duplicate",
                            "module": "assets",
                        }
                    ),
                    content_type="application/json",
                )
                assert response.status_code == 409
                assert "already exists" in response.get_json()["error"]

    def test_create_setting_value_generation_exhausted(
        self, client, app, logged_in_user
    ):
        """When slug generation is exhausted the API returns 409."""
        with app.app_context():
            with patch(
                "src.routes.api.generate_setting_value",
                side_effect=ValueError("Could not generate a unique setting value"),
            ):
                response = client.post(
                    "/api/v1/settings",
                    data=json.dumps(
                        {
                            "category": "asset_type",
                            "display_name": "Too Many",
                            "module": "assets",
                        }
                    ),
                    content_type="application/json",
                )
                assert response.status_code == 409

    def test_create_setting_invalid_category(self, client, app, logged_in_user):
        """An unknown category for a module is rejected with 400."""
        with app.app_context():
            response = client.post(
                "/api/v1/settings",
                data=json.dumps(
                    {
                        "category": "not_a_real_category",
                        "display_name": "Bad",
                        "module": "assets",
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 400
            assert response.get_json()["error"] == "Invalid category for this module"

    def test_create_setting_invalid_module(self, client, app, logged_in_user):
        """An unknown module is rejected with 400."""
        with app.app_context():
            response = client.post(
                "/api/v1/settings",
                data=json.dumps(
                    {
                        "category": "asset_type",
                        "value": "v",
                        "display_name": "D",
                        "module": "not_a_module",
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 400

    def test_update_setting_invalid_sort_order(
        self, client, app, logged_in_user, sample_setting
    ):
        """A non-integer sort_order is rejected with 400."""
        with app.app_context():
            response = client.put(
                f"/api/v1/settings/{sample_setting.id}",
                data=json.dumps({"sort_order": "high"}),
                content_type="application/json",
            )
            assert response.status_code == 400

    def test_update_setting_invalid_is_active(
        self, client, app, logged_in_user, sample_setting
    ):
        """A non-boolean is_active is rejected with 400."""
        with app.app_context():
            response = client.put(
                f"/api/v1/settings/{sample_setting.id}",
                data=json.dumps({"is_active": "yes"}),
                content_type="application/json",
            )
            assert response.status_code == 400

    def test_update_setting_commit_failure(
        self, client, app, logged_in_user, sample_setting
    ):
        """A DB commit failure on update returns 500."""
        with app.app_context():
            with patch(
                "src.routes.api.safe_commit",
                return_value=(False, ({"error": "FAIL"}, 500)),
            ):
                response = client.put(
                    f"/api/v1/settings/{sample_setting.id}",
                    data=json.dumps({"display_name": "X"}),
                    content_type="application/json",
                )
                assert response.status_code == 500

    def test_delete_setting_commit_failure(
        self, client, app, logged_in_user, sample_setting
    ):
        """A DB commit failure on delete returns 500."""
        with app.app_context():
            with patch(
                "src.routes.api.safe_commit",
                return_value=(False, ({"error": "FAIL"}, 500)),
            ):
                response = client.delete(f"/api/v1/settings/{sample_setting.id}")
                assert response.status_code == 500


class TestProtectedSettings:
    """Guards for managed-enum options flagged ``is_protected``."""

    def _make_protected(self):
        """Create and persist a protected setting, returning its id."""
        setting = Setting(
            category="report_type",
            value="shift_report",
            display_name="Shift Production Report",
            module="reporting",
            sort_order=0,
            is_active=True,
            is_protected=True,
        )
        db.session.add(setting)
        db.session.commit()
        return setting.id

    def test_to_dict_exposes_is_protected(self, client, app, logged_in_user):
        """The serialised setting carries the ``is_protected`` flag."""
        with app.app_context():
            setting_id = self._make_protected()
            response = client.get(f"/api/v1/settings/{setting_id}")
            assert response.status_code == 200
            assert response.get_json()["is_protected"] is True

    def test_delete_protected_setting_forbidden(self, client, app, logged_in_user):
        """A protected option cannot be deleted (403) and remains present."""
        with app.app_context():
            setting_id = self._make_protected()
            response = client.delete(f"/api/v1/settings/{setting_id}")
            assert response.status_code == 403
            assert "cannot be deleted" in response.get_json()["error"]
            assert db.session.get(Setting, setting_id) is not None

    def test_deactivate_protected_setting_forbidden(self, client, app, logged_in_user):
        """A protected option cannot be deactivated (403) and stays active."""
        with app.app_context():
            setting_id = self._make_protected()
            response = client.put(
                f"/api/v1/settings/{setting_id}",
                data=json.dumps({"is_active": False}),
                content_type="application/json",
            )
            assert response.status_code == 403
            assert "cannot be disabled" in response.get_json()["error"]
            assert db.session.get(Setting, setting_id).is_active is True

    def test_rename_protected_setting_allowed(self, client, app, logged_in_user):
        """A protected option's label and order remain editable."""
        with app.app_context():
            setting_id = self._make_protected()
            response = client.put(
                f"/api/v1/settings/{setting_id}",
                data=json.dumps({"display_name": "Shift Output", "sort_order": 5}),
                content_type="application/json",
            )
            assert response.status_code == 200
            data = response.get_json()
            assert data["display_name"] == "Shift Output"
            assert data["sort_order"] == 5
            assert data["is_active"] is True


class TestSettingsDrivenPages:
    """Render coverage for routes that pass settings-backed dropdowns."""

    def test_edit_asset_get_renders(self, client, app, logged_in_user, sample_asset):
        """GET /assets/<id>/edit renders with settings dropdowns."""
        with app.app_context():
            response = client.get(f"/assets/{sample_asset.id}/edit")
            assert response.status_code == 200

    def test_add_spare_part_get_renders(self, client, app, logged_in_user):
        """GET /spare_parts/add renders with manufacturer/location dropdowns."""
        with app.app_context():
            response = client.get("/spare_parts/add")
            assert response.status_code == 200

    def test_edit_spare_part_get_renders(
        self, client, app, logged_in_user, sample_spare_part
    ):
        """GET /spare_parts/<id>/edit renders with settings dropdowns."""
        with app.app_context():
            response = client.get(f"/spare_parts/{sample_spare_part.id}/edit")
            assert response.status_code == 200
