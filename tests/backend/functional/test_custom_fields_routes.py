"""Functional tests for custom field rendering and persistence on routes."""

from src.services.db_utils import Asset, FieldDefinition, FieldValue, Setting, db


def _seed_asset_custom_fields(app):
    """Create one text and one select custom field for the assets module."""
    with app.app_context():
        db.session.add_all(
            [
                FieldDefinition(
                    module="assets",
                    field_key="serial_no",
                    label="Serial No",
                    field_type="text",
                    sort_order=10,
                    is_system=False,
                ),
                FieldDefinition(
                    module="assets",
                    field_key="region",
                    label="Region",
                    field_type="select",
                    setting_category="assets__region",
                    sort_order=11,
                    is_system=False,
                ),
                Setting(
                    category="assets__region",
                    value="eu",
                    display_name="Europe",
                    module="assets",
                    is_active=True,
                ),
            ]
        )
        db.session.commit()


class TestAssetCustomFields:
    """Custom fields render and persist through the asset routes."""

    def test_add_form_renders_custom_fields(self, auth_client, app):
        """The add-asset form includes the custom field inputs."""
        _seed_asset_custom_fields(app)
        response = auth_client.get("/assets/add")
        assert response.status_code == 200
        assert b"cf_serial_no" in response.data
        assert b"cf_region" in response.data
        assert b"Serial No" in response.data

    def test_create_persists_custom_values(self, auth_client, app):
        """Submitting the form stores custom values as FieldValue rows."""
        _seed_asset_custom_fields(app)
        response = auth_client.post(
            "/assets/add",
            data={
                "asset_code": "CF-1",
                "name": "Custom Asset",
                "asset_type": "",
                "cost_center": "",
                "status": "Operational",
                "description": "",
                "cf_serial_no": "SN-123",
                "cf_region": "eu",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200
        with app.app_context():
            asset = Asset.query.filter_by(asset_code="CF-1").first()
            assert asset is not None
            values = {
                row.field_key: row.value
                for row in FieldValue.query.filter_by(
                    entity_type="assets", entity_id=asset.id
                ).all()
            }
            assert values == {"serial_no": "SN-123", "region": "eu"}

    def test_detail_shows_custom_value_label(self, auth_client, app):
        """Detail page renders the stored value (select shows display name)."""
        _seed_asset_custom_fields(app)
        with app.app_context():
            asset = Asset(asset_code="CF-2", name="Detail Asset")
            db.session.add(asset)
            db.session.commit()
            db.session.add(
                FieldValue(
                    entity_type="assets",
                    entity_id=asset.id,
                    field_key="region",
                    value="eu",
                )
            )
            db.session.commit()
            asset_id = asset.id
        response = auth_client.get(f"/assets/{asset_id}")
        assert response.status_code == 200
        assert b"Europe" in response.data

    def test_edit_updates_custom_value(self, auth_client, app):
        """Editing the asset updates the stored custom value."""
        _seed_asset_custom_fields(app)
        with app.app_context():
            asset = Asset(asset_code="CF-3", name="Edit Asset", status="Operational")
            db.session.add(asset)
            db.session.commit()
            asset_id = asset.id
        auth_client.post(
            f"/assets/{asset_id}/edit",
            data={
                "asset_code": "CF-3",
                "name": "Edit Asset",
                "asset_type": "",
                "cost_center": "",
                "status": "Operational",
                "description": "",
                "cf_serial_no": "SN-999",
                "cf_region": "eu",
            },
            follow_redirects=True,
        )
        with app.app_context():
            values = get_values_for("assets", asset_id)
            assert values["serial_no"] == "SN-999"

    def test_delete_removes_custom_values(self, auth_client, app):
        """Deleting the asset removes its custom field values."""
        _seed_asset_custom_fields(app)
        with app.app_context():
            asset = Asset(asset_code="CF-4", name="Delete Asset")
            db.session.add(asset)
            db.session.commit()
            asset_id = asset.id
            db.session.add(
                FieldValue(
                    entity_type="assets",
                    entity_id=asset_id,
                    field_key="serial_no",
                    value="X",
                )
            )
            db.session.commit()
        auth_client.post(f"/assets/{asset_id}/delete", follow_redirects=True)
        with app.app_context():
            assert get_values_for("assets", asset_id) == {}

    def test_options_accepted_for_custom_select_category(self, auth_client, app):
        """Values can be added to an auto-created custom select category."""
        _seed_asset_custom_fields(app)
        response = auth_client.post(
            "/api/v1/settings",
            json={
                "module": "assets",
                "category": "assets__region",
                "display_name": "Asia",
            },
        )
        assert response.status_code == 201
        with app.app_context():
            assert (
                Setting.query.filter_by(
                    category="assets__region", display_name="Asia"
                ).first()
                is not None
            )

    def test_options_rejected_for_unknown_category(self, auth_client, app):
        """Unknown categories are still rejected by the settings API."""
        _seed_asset_custom_fields(app)
        response = auth_client.post(
            "/api/v1/settings",
            json={
                "module": "assets",
                "category": "assets__not_real",
                "display_name": "Nope",
            },
        )
        assert response.status_code == 400

    def test_list_includes_custom_columns(self, auth_client, app):
        """The assets list embeds custom column metadata for the table JS."""
        _seed_asset_custom_fields(app)
        response = auth_client.get("/assets")
        assert response.status_code == 200
        assert b"assets-custom-columns" in response.data
        assert b"serial_no" in response.data


def get_values_for(entity_type, entity_id):
    """Helper: return ``{field_key: value}`` for an entity."""
    return {
        row.field_key: row.value
        for row in FieldValue.query.filter_by(
            entity_type=entity_type, entity_id=entity_id
        ).all()
    }
