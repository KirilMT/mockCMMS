# tests/backend/functional/test_field_definitions_api.py
"""Functional tests for the Field Definitions API endpoints."""

import json
from unittest.mock import patch

from sqlalchemy.exc import SQLAlchemyError

from src.services.db_utils import FieldDefinition, Setting, db


class TestGetFieldDefinitions:
    """Tests for GET /api/v1/field-definitions."""

    def test_requires_module_parameter(self, client, app):
        """Missing module query param returns 400."""
        with app.app_context():
            response = client.get("/api/v1/field-definitions")
            assert response.status_code == 400

    def test_get_by_module(self, client, app, sample_field_definition):
        """Test listing field definitions for a module."""
        with app.app_context():
            response = client.get("/api/v1/field-definitions?module=assets")
            assert response.status_code == 200
            data = response.get_json()
            assert len(data) == 1
            assert data[0]["field_key"] == "asset_code"

    def test_invalid_module(self, client, app):
        """Unknown module returns 400."""
        with app.app_context():
            response = client.get("/api/v1/field-definitions?module=invalid")
            assert response.status_code == 400

    def test_active_only_filter(self, client, app):
        """active_only=true returns only active field definitions."""
        with app.app_context():
            db.session.add_all(
                [
                    FieldDefinition(
                        module="assets",
                        field_key="active_one",
                        label="Active",
                        field_type="text",
                        is_active=True,
                    ),
                    FieldDefinition(
                        module="assets",
                        field_key="inactive_one",
                        label="Inactive",
                        field_type="text",
                        is_active=False,
                    ),
                ]
            )
            db.session.commit()
            response = client.get(
                "/api/v1/field-definitions?module=assets&active_only=true"
            )
            assert response.status_code == 200
            keys = [item["field_key"] for item in response.get_json()]
            assert keys == ["active_one"]


class TestGetFieldDefinition:
    """Tests for GET /api/v1/field-definitions/<id>."""

    def test_get_by_id(self, client, app, sample_field_definition):
        """Test retrieving a single field definition."""
        with app.app_context():
            response = client.get(
                f"/api/v1/field-definitions/{sample_field_definition.id}"
            )
            assert response.status_code == 200
            assert response.get_json()["label"] == "Asset Code"

    def test_get_nonexistent(self, client, app):
        """404 for missing field definition."""
        with app.app_context():
            response = client.get("/api/v1/field-definitions/99999")
            assert response.status_code == 404


class TestCreateFieldDefinition:
    """Tests for POST /api/v1/field-definitions."""

    def test_create_text_field(self, client, app, logged_in_user):
        """Create a text field with auto-generated key."""
        with app.app_context():
            response = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "assets",
                        "label": "Serial Number",
                        "field_type": "text",
                        "sort_order": 10,
                        "is_required": False,
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 201
            data = response.get_json()
            assert data["field_key"] == "serial_number"
            assert data["label"] == "Serial Number"

    def test_create_select_field(self, client, app, logged_in_user):
        """Create a select field linked to a settings category."""
        with app.app_context():
            response = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "assets",
                        "label": "Custom Type",
                        "field_type": "select",
                        "setting_category": "asset_type",
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 201
            assert response.get_json()["setting_category"] == "asset_type"

    def test_create_select_without_category_auto_creates(
        self, client, app, logged_in_user
    ):
        """Select fields without a category get a dedicated one auto-created."""
        with app.app_context():
            response = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "assets",
                        "label": "Custom Region",
                        "field_type": "select",
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 201
            data = response.get_json()
            assert data["setting_category"] == "assets__custom_region"
            assert data["is_system"] is False

    def test_create_reference_field(self, client, app, logged_in_user):
        """Create a linked (reference) field targeting another entity."""
        with app.app_context():
            response = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "maintenance_orders",
                        "label": "Primary Asset",
                        "field_type": "reference",
                        "setting_category": "assets",
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 201
            data = response.get_json()
            assert data["field_type"] == "reference"
            assert data["setting_category"] == "assets"

    def test_create_reference_field_requires_target(self, client, app, logged_in_user):
        """A reference field without a link target is rejected."""
        with app.app_context():
            response = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "maintenance_orders",
                        "label": "Broken Link",
                        "field_type": "reference",
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 400
            assert (
                response.get_json()["error"] == "Choose what this linked field links to"
            )

    def test_create_reference_field_rejects_unknown_target(
        self, client, app, logged_in_user
    ):
        """A reference field with an invalid target is rejected."""
        with app.app_context():
            response = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "maintenance_orders",
                        "label": "Bad Link",
                        "field_type": "reference",
                        "setting_category": "not_a_table",
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 400
            assert response.get_json()["error"] == "Invalid link target"

    def test_create_conditional_field(self, client, app, logged_in_user):
        """Create a field that is shown only when a sibling field matches."""
        with app.app_context():
            parent = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "assets",
                        "label": "Has Warranty",
                        "field_type": "checkbox",
                    }
                ),
                content_type="application/json",
            )
            parent_key = parent.get_json()["field_key"]

            response = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "assets",
                        "label": "Warranty Provider",
                        "field_type": "text",
                        "depends_on": parent_key,
                        "depends_on_value": "true",
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 201
            data = response.get_json()
            assert data["depends_on"] == parent_key
            assert data["depends_on_value"] == "true"

    def test_create_conditional_field_requires_value(
        self, client, app, logged_in_user, sample_field_definition
    ):
        """A condition field without a value is rejected."""
        with app.app_context():
            response = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "assets",
                        "label": "Conditional",
                        "field_type": "text",
                        "depends_on": "asset_code",
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 400
            assert response.get_json()["error"] == "A condition value is required"

    def test_create_conditional_field_unknown_parent(self, client, app, logged_in_user):
        """A condition referencing a missing field is rejected."""
        with app.app_context():
            response = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "assets",
                        "label": "Conditional",
                        "field_type": "text",
                        "depends_on": "does_not_exist",
                        "depends_on_value": "x",
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 400
            assert response.get_json()["error"] == "Unknown condition field"

    def test_create_duplicate_key(
        self, client, app, logged_in_user, sample_field_definition
    ):
        """Duplicate module+field_key returns 409."""
        with app.app_context():
            response = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "assets",
                        "field_key": "asset_code",
                        "label": "Duplicate",
                        "field_type": "text",
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 409

    def test_create_requires_auth(self, client, app):
        """POST requires authentication."""
        with app.app_context():
            response = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "assets",
                        "label": "X",
                        "field_type": "text",
                    }
                ),
                content_type="application/json",
            )
            assert response.status_code == 401

    def test_create_missing_required_fields(self, client, app, logged_in_user):
        """POST rejects payloads missing required keys."""
        with app.app_context():
            response = client.post(
                "/api/v1/field-definitions",
                data=json.dumps({"module": "assets"}),
                content_type="application/json",
            )
            assert response.status_code == 400

    def test_create_generate_key_failure(self, client, app, logged_in_user):
        """Key generation exhaustion returns 409."""
        with app.app_context():
            with patch(
                "src.routes.api.generate_field_key",
                side_effect=ValueError("Could not generate a unique field key"),
            ):
                response = client.post(
                    "/api/v1/field-definitions",
                    data=json.dumps(
                        {
                            "module": "assets",
                            "label": "Overflow",
                            "field_type": "text",
                        }
                    ),
                    content_type="application/json",
                )
                assert response.status_code == 409

    def test_create_rejects_invalid_boolean_and_sort_order(
        self, client, app, logged_in_user
    ):
        """POST validates is_required, is_active, and sort_order types."""
        with app.app_context():
            for payload, expected_error in (
                (
                    {
                        "module": "assets",
                        "label": "Bad Required",
                        "field_type": "text",
                        "is_required": "yes",
                    },
                    "is_required must be a boolean",
                ),
                (
                    {
                        "module": "assets",
                        "label": "Bad Active",
                        "field_type": "text",
                        "is_active": "yes",
                    },
                    "is_active must be a boolean",
                ),
                (
                    {
                        "module": "assets",
                        "label": "Bad Sort",
                        "field_type": "text",
                        "sort_order": True,
                    },
                    "sort_order must be an integer",
                ),
            ):
                response = client.post(
                    "/api/v1/field-definitions",
                    data=json.dumps(payload),
                    content_type="application/json",
                )
                assert response.status_code == 400
                assert response.get_json()["error"] == expected_error


class TestUpdateFieldDefinition:
    """Tests for PUT /api/v1/field-definitions/<id>."""

    def test_update_field(self, client, app, logged_in_user, sample_field_definition):
        """Update label and required flag."""
        with app.app_context():
            response = client.put(
                f"/api/v1/field-definitions/{sample_field_definition.id}",
                data=json.dumps({"label": "Updated Label", "is_required": False}),
                content_type="application/json",
            )
            assert response.status_code == 200
            data = response.get_json()
            assert data["label"] == "Updated Label"
            assert data["is_required"] is False

    def test_update_invalid_field_type(
        self, client, app, logged_in_user, sample_field_definition
    ):
        """Invalid field type is rejected."""
        with app.app_context():
            response = client.put(
                f"/api/v1/field-definitions/{sample_field_definition.id}",
                data=json.dumps({"field_type": "invalid"}),
                content_type="application/json",
            )
            assert response.status_code == 400

    def test_update_not_found(self, client, app, logged_in_user):
        """PUT returns 404 for unknown field definitions."""
        with app.app_context():
            response = client.put(
                "/api/v1/field-definitions/99999",
                data=json.dumps({"label": "Missing"}),
                content_type="application/json",
            )
            assert response.status_code == 404

    def test_update_invalid_json(
        self, client, app, logged_in_user, sample_field_definition
    ):
        """PUT rejects empty JSON bodies."""
        with app.app_context():
            response = client.put(
                f"/api/v1/field-definitions/{sample_field_definition.id}",
                data="",
                content_type="application/json",
            )
            assert response.status_code == 400

    def test_update_select_field_category_logic(
        self, client, app, logged_in_user, sample_field_definition
    ):
        """PUT handles explicit and implicit setting_category updates."""
        with app.app_context():
            field_id = sample_field_definition.id
            field_def = db.session.get(FieldDefinition, field_id)
            field_def.field_type = "select"
            field_def.setting_category = "asset_type"
            db.session.commit()

            response = client.put(
                f"/api/v1/field-definitions/{field_id}",
                data=json.dumps({"setting_category": "cost_center"}),
                content_type="application/json",
            )
            assert response.status_code == 200
            assert response.get_json()["setting_category"] == "cost_center"

            response = client.put(
                f"/api/v1/field-definitions/{field_id}",
                data=json.dumps({"label": "Still Select"}),
                content_type="application/json",
            )
            assert response.status_code == 200
            assert response.get_json()["setting_category"] == "cost_center"

            response = client.put(
                f"/api/v1/field-definitions/{field_id}",
                data=json.dumps({"field_type": "text"}),
                content_type="application/json",
            )
            assert response.status_code == 200
            assert response.get_json()["setting_category"] is None

    def test_update_reference_field_preserves_target(
        self, client, app, logged_in_user, sample_field_definition
    ):
        """Editing a reference field without re-sending the target keeps it."""
        with app.app_context():
            field_id = sample_field_definition.id
            field_def = db.session.get(FieldDefinition, field_id)
            field_def.field_type = "reference"
            field_def.setting_category = "assets"
            db.session.commit()

            response = client.put(
                f"/api/v1/field-definitions/{field_id}",
                data=json.dumps({"label": "Linked Asset"}),
                content_type="application/json",
            )
            assert response.status_code == 200
            assert response.get_json()["setting_category"] == "assets"

    def test_update_clears_dependency(self, client, app, logged_in_user):
        """Sending an empty depends_on clears a field's condition."""
        with app.app_context():
            parent = FieldDefinition(
                module="assets",
                field_key="toggle",
                label="Toggle",
                field_type="checkbox",
            )
            child = FieldDefinition(
                module="assets",
                field_key="conditional_note",
                label="Conditional Note",
                field_type="text",
                depends_on="toggle",
                depends_on_value="true",
            )
            db.session.add_all([parent, child])
            db.session.commit()
            child_id = child.id

            response = client.put(
                f"/api/v1/field-definitions/{child_id}",
                data=json.dumps({"depends_on": "", "depends_on_value": ""}),
                content_type="application/json",
            )
            assert response.status_code == 200
            data = response.get_json()
            assert data["depends_on"] is None
            assert data["depends_on_value"] is None

    def test_update_rejects_invalid_boolean_and_sort_order(
        self, client, app, logged_in_user, sample_field_definition
    ):
        """PUT validates is_required, is_active, and sort_order types."""
        with app.app_context():
            field_id = sample_field_definition.id
            for payload, expected_error in (
                ({"sort_order": True}, "sort_order must be an integer"),
                ({"is_required": "no"}, "is_required must be a boolean"),
                ({"is_active": "no"}, "is_active must be a boolean"),
            ):
                response = client.put(
                    f"/api/v1/field-definitions/{field_id}",
                    data=json.dumps(payload),
                    content_type="application/json",
                )
                assert response.status_code == 400
                assert response.get_json()["error"] == expected_error

    def test_update_commit_failure(
        self, client, app, logged_in_user, sample_field_definition
    ):
        """DB commit failure on update returns 500."""
        with app.app_context():
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=SQLAlchemyError("fail"),
            ):
                response = client.put(
                    f"/api/v1/field-definitions/{sample_field_definition.id}",
                    data=json.dumps({"label": "Fail"}),
                    content_type="application/json",
                )
                assert response.status_code == 500


class TestDeleteFieldDefinition:
    """Tests for DELETE /api/v1/field-definitions/<id>."""

    def test_delete_field(self, client, app, logged_in_user, sample_field_definition):
        """Delete an existing field definition."""
        with app.app_context():
            field_id = sample_field_definition.id
            response = client.delete(f"/api/v1/field-definitions/{field_id}")
            assert response.status_code == 200
            assert FieldDefinition.query.get(field_id) is None

    def test_delete_select_field_purges_orphaned_dropdown_options(
        self, client, app, logged_in_user
    ):
        """Deleting a custom select field removes its orphaned dropdown options."""
        with app.app_context():
            created = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "assets",
                        "label": "Custom Region",
                        "field_type": "select",
                    }
                ),
                content_type="application/json",
            )
            field = created.get_json()
            category = field["setting_category"]
            db.session.add(
                Setting(
                    module="assets",
                    category=category,
                    value="north",
                    display_name="North",
                )
            )
            db.session.commit()
            assert Setting.query.filter_by(category=category).count() == 1

            response = client.delete(f"/api/v1/field-definitions/{field['id']}")
            assert response.status_code == 200
            assert Setting.query.filter_by(category=category).count() == 0

    def test_delete_select_field_keeps_shared_fixed_category_values(
        self, client, app, logged_in_user
    ):
        """Deleting a select field on a fixed category leaves shared values intact."""
        with app.app_context():
            created = client.post(
                "/api/v1/field-definitions",
                data=json.dumps(
                    {
                        "module": "assets",
                        "label": "Another Type",
                        "field_type": "select",
                        "setting_category": "asset_type",
                    }
                ),
                content_type="application/json",
            )
            field = created.get_json()
            db.session.add(
                Setting(
                    module="assets",
                    category="asset_type",
                    value="robot",
                    display_name="Robot",
                )
            )
            db.session.commit()

            response = client.delete(f"/api/v1/field-definitions/{field['id']}")
            assert response.status_code == 200
            assert Setting.query.filter_by(category="asset_type").count() == 1

    def test_delete_requires_auth(self, client, app, sample_field_definition):
        """DELETE requires authentication."""
        with app.app_context():
            response = client.delete(
                f"/api/v1/field-definitions/{sample_field_definition.id}"
            )
            assert response.status_code == 401

    def test_delete_not_found(self, client, app, logged_in_user):
        """DELETE returns 404 for unknown field definitions."""
        with app.app_context():
            response = client.delete("/api/v1/field-definitions/99999")
            assert response.status_code == 404

    def test_delete_commit_failure(
        self, client, app, logged_in_user, sample_field_definition
    ):
        """DB commit failure on delete returns 500."""
        with app.app_context():
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=SQLAlchemyError("fail"),
            ):
                response = client.delete(
                    f"/api/v1/field-definitions/{sample_field_definition.id}"
                )
                assert response.status_code == 500


class TestFieldDefinitionErrorPaths:
    """Error-path tests for field definition API."""

    def test_create_commit_failure(self, client, app, logged_in_user):
        """DB commit failure returns 500."""
        with app.app_context():
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=SQLAlchemyError("fail"),
            ):
                response = client.post(
                    "/api/v1/field-definitions",
                    data=json.dumps(
                        {
                            "module": "assets",
                            "label": "Fail",
                            "field_type": "text",
                        }
                    ),
                    content_type="application/json",
                )
                assert response.status_code == 500
