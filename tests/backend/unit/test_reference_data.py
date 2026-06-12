# tests/backend/unit/test_reference_data.py
"""Unit tests for the linked ("reference") field data sources."""

from src.services.db_utils import Asset, MaintenanceOrder, SparePart, Team, User, db
from src.services.reference_data_service import (
    is_allowed_reference_target,
    reference_options,
    reference_target_choices,
    reference_target_label,
    resolve_reference_value,
)


class TestReferenceTargets:
    """Tests for the reference target registry helpers."""

    def test_is_allowed_reference_target(self):
        """Known targets are allowed; unknown ones are not."""
        assert is_allowed_reference_target("assets") is True
        assert is_allowed_reference_target("teams") is True
        assert is_allowed_reference_target("not_a_table") is False

    def test_reference_target_choices(self):
        """Choices expose value/label pairs for the modal selector."""
        choices = reference_target_choices()
        values = {choice["value"] for choice in choices}
        assert {"assets", "users", "teams", "roles", "satellite_points"} <= values
        assert all("label" in choice for choice in choices)

    def test_reference_target_label(self):
        """Labels resolve for known targets and fall back to the key."""
        assert reference_target_label("assets") == "Asset"
        assert reference_target_label("mystery") == "mystery"


class TestReferenceOptions:
    """Tests for building selectable options from linked entities."""

    def test_reference_options_for_assets(self, app):
        """Asset options use the asset id and name."""
        with app.app_context():
            asset = Asset(asset_code="A-1", name="Pump 1")
            db.session.add(asset)
            db.session.commit()

            options = reference_options("assets")
            assert (str(asset.id), "Pump 1") in [
                (opt.value, opt.display_name) for opt in options
            ]

    def test_reference_options_for_maintenance_order_fallback_label(self, app):
        """A maintenance order with no title falls back to a synthetic label."""
        with app.app_context():
            asset = Asset(asset_code="A-2", name="Motor")
            db.session.add(asset)
            db.session.commit()
            order = MaintenanceOrder(
                asset_id=asset.id, description="Fix", order_type="Reactive"
            )
            db.session.add(order)
            db.session.commit()

            options = reference_options("maintenance_orders")
            labels = [opt.display_name for opt in options]
            assert "MO #{}".format(order.id) in labels

    def test_reference_options_for_spare_part_fallback_label(self, app):
        """A spare part without a part id falls back to its description."""
        with app.app_context():
            part = SparePart(description="Bearing", stock_quantity=3)
            db.session.add(part)
            db.session.commit()

            labels = [opt.display_name for opt in reference_options("spare_parts")]
            assert "Bearing" in labels

    def test_reference_options_for_users(self, app):
        """User options use the user id and username."""
        with app.app_context():
            user = User(username="tech1", email="tech1@example.com")
            user.set_password("pw")
            db.session.add(user)
            db.session.commit()

            labels = [opt.display_name for opt in reference_options("users")]
            assert "tech1" in labels

    def test_reference_options_unknown_target(self, app):
        """Unknown targets yield no options."""
        with app.app_context():
            assert reference_options("not_a_table") == []


class TestResolveReferenceValue:
    """Tests for resolving a stored reference id to a display label."""

    def test_resolve_known_record(self, app):
        """A valid id resolves to the linked record's label."""
        with app.app_context():
            team = Team(name="Team B")
            db.session.add(team)
            db.session.commit()
            assert resolve_reference_value("teams", str(team.id)) == "Team B"

    def test_resolve_missing_record_returns_value(self, app):
        """An id with no matching record returns the raw value."""
        with app.app_context():
            assert resolve_reference_value("teams", "424242") == "424242"

    def test_resolve_non_integer_value_returns_value(self, app):
        """A non-integer value is returned unchanged."""
        with app.app_context():
            assert resolve_reference_value("teams", "abc") == "abc"

    def test_resolve_unknown_target_returns_value(self, app):
        """An unknown target returns the raw value unchanged."""
        with app.app_context():
            assert resolve_reference_value("not_a_table", "1") == "1"
