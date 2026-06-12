"""Unit tests for the shared custom_fields_service helpers."""

from src.services.custom_fields_service import (
    build_custom_fields,
    custom_columns_for_module,
    save_custom_fields,
)
from src.services.db_utils import Asset, FieldDefinition, FieldValue, Setting, db


def _seed_fields(app):
    """Create a text and a select custom field for the assets module."""
    with app.app_context():
        db.session.add_all(
            [
                FieldDefinition(
                    module="assets",
                    field_key="owner",
                    label="Owner",
                    field_type="text",
                    sort_order=1,
                    is_system=False,
                ),
                FieldDefinition(
                    module="assets",
                    field_key="zone",
                    label="Zone",
                    field_type="select",
                    setting_category="assets__zone",
                    sort_order=2,
                    is_system=False,
                ),
                Setting(
                    category="assets__zone",
                    value="eu",
                    display_name="Europe",
                    module="assets",
                    is_active=True,
                ),
            ]
        )
        db.session.commit()


class TestBuildCustomFields:
    def test_empty_for_add_form_resolves_options(self, app):
        """An add form (no entity_id) has blank values and select options."""
        _seed_fields(app)
        with app.app_context():
            items = build_custom_fields("assets", None)
            assert [i["field"].field_key for i in items] == ["owner", "zone"]
            zone = items[1]
            assert zone["value"] is None
            assert [o.value for o in zone["options"]] == ["eu"]

    def test_reference_field_options_and_display(self, app):
        """A linked (reference) custom field lists records and resolves labels."""
        with app.app_context():
            asset = Asset(asset_code="A-9", name="Conveyor")
            db.session.add(asset)
            db.session.add(
                FieldDefinition(
                    module="maintenance_orders",
                    field_key="linked_asset",
                    label="Linked Asset",
                    field_type="reference",
                    setting_category="assets",
                    sort_order=1,
                    is_system=False,
                )
            )
            db.session.commit()
            db.session.add(
                FieldValue(
                    entity_type="maintenance_orders",
                    entity_id=4,
                    field_key="linked_asset",
                    value=str(asset.id),
                )
            )
            db.session.commit()

            items = build_custom_fields("maintenance_orders", 4)
            linked = next(i for i in items if i["field"].field_key == "linked_asset")
            assert (str(asset.id), "Conveyor") in [
                (o.value, o.display_name) for o in linked["options"]
            ]
            assert linked["display"] == "Conveyor"

    def test_resolves_stored_values(self, app):
        """Stored values are surfaced with their display text."""
        _seed_fields(app)
        with app.app_context():
            db.session.add(
                FieldValue(
                    entity_type="assets",
                    entity_id=7,
                    field_key="zone",
                    value="eu",
                )
            )
            db.session.commit()
            items = build_custom_fields("assets", 7)
            zone = next(i for i in items if i["field"].field_key == "zone")
            assert zone["value"] == "eu"
            assert zone["display"] == "Europe"


class TestSaveCustomFields:
    def test_no_fields_is_a_noop(self, app):
        """Saving for a module with no custom fields does nothing."""
        with app.app_context():
            save_custom_fields("assets", 1, {"cf_owner": "X"})
            db.session.commit()
            assert FieldValue.query.count() == 0

    def test_persists_submitted_values(self, app):
        """Submitted custom values are written as FieldValue rows."""
        _seed_fields(app)
        with app.app_context():
            save_custom_fields("assets", 5, {"cf_owner": "Alice", "cf_zone": "eu"})
            db.session.commit()
            values = {
                r.field_key: r.value
                for r in FieldValue.query.filter_by(
                    entity_type="assets", entity_id=5
                ).all()
            }
            assert values == {"owner": "Alice", "zone": "eu"}


class TestCustomColumnsForModule:
    def test_returns_columns_and_values(self, app):
        """Columns mirror the field metadata and values resolve per entity."""
        _seed_fields(app)
        with app.app_context():
            db.session.add(
                FieldValue(
                    entity_type="assets",
                    entity_id=3,
                    field_key="owner",
                    value="Bob",
                )
            )
            db.session.commit()
            columns, values_by_id = custom_columns_for_module("assets", [3])
            assert {c["key"] for c in columns} == {"owner", "zone"}
            assert values_by_id[3]["owner"] == "Bob"
