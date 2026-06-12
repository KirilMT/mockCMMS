"""Functional tests for custom fields on the planning and reporting apps."""

from datetime import datetime
from unittest.mock import patch

from apps.planning.src.services.planning_models import Schedule
from apps.reporting.src import models as report_models
from src.services.db_utils import FieldDefinition, FieldValue, Setting, db


def _values_for(entity_type, entity_id):
    """Return ``{field_key: value}`` for an entity's stored custom values."""
    return {
        row.field_key: row.value
        for row in FieldValue.query.filter_by(
            entity_type=entity_type, entity_id=entity_id
        ).all()
    }


def _seed_module_fields(app, module):
    """Create one text and one select custom field for a module."""
    with app.app_context():
        db.session.add_all(
            [
                FieldDefinition(
                    module=module,
                    field_key="owner",
                    label="Owner",
                    field_type="text",
                    sort_order=10,
                    is_system=False,
                ),
                FieldDefinition(
                    module=module,
                    field_key="zone",
                    label="Zone",
                    field_type="select",
                    setting_category=f"{module}__zone",
                    sort_order=11,
                    is_system=False,
                ),
                Setting(
                    category=f"{module}__zone",
                    value="eu",
                    display_name="Europe",
                    module=module,
                    is_active=True,
                ),
            ]
        )
        db.session.commit()


class TestPlanningCustomFields:
    """Custom fields render and persist through the planning schedule routes."""

    def _make_schedule(self, app, name="Sched"):
        with app.app_context():
            schedule = Schedule(
                name=name,
                start_date=datetime(2026, 1, 1),
                end_date=datetime(2026, 1, 2),
                planning_status="Draft",
            )
            db.session.add(schedule)
            db.session.commit()
            return schedule.id

    def test_create_persists_custom_values(self, auth_client, app):
        """Creating a schedule stores submitted custom values."""
        _seed_module_fields(app, "planning")
        response = auth_client.post(
            "/planning/schedules/create",
            data={
                "name": "Weekend Plan",
                "start_date": "2026-01-10",
                "end_date": "2026-01-11",
                "cf_owner": "Alice",
                "cf_zone": "eu",
            },
        )
        assert response.status_code == 302
        with app.app_context():
            schedule = Schedule.query.filter_by(name="Weekend Plan").first()
            assert schedule is not None
            assert _values_for("planning", schedule.id) == {
                "owner": "Alice",
                "zone": "eu",
            }

    def test_edit_form_renders_custom_fields(self, auth_client, app):
        """The edit form includes the custom field inputs."""
        _seed_module_fields(app, "planning")
        schedule_id = self._make_schedule(app)
        response = auth_client.get(f"/planning/schedules/{schedule_id}/edit")
        assert response.status_code == 200
        assert b"cf_owner" in response.data
        assert b"cf_zone" in response.data

    def test_edit_updates_custom_values(self, auth_client, app):
        """Editing a schedule updates the stored custom values."""
        _seed_module_fields(app, "planning")
        schedule_id = self._make_schedule(app)
        response = auth_client.post(
            f"/planning/schedules/{schedule_id}/edit",
            data={
                "name": "Renamed",
                "start_date": "2026-02-01",
                "end_date": "2026-02-02",
                "planning_status": "Planned",
                "cf_owner": "Bob",
                "cf_zone": "eu",
            },
        )
        assert response.status_code == 302
        with app.app_context():
            assert _values_for("planning", schedule_id)["owner"] == "Bob"
            assert db.session.get(Schedule, schedule_id).planning_status == "Planned"

    def test_list_includes_custom_columns(self, auth_client, app):
        """The schedules list shows custom columns and stored values."""
        _seed_module_fields(app, "planning")
        schedule_id = self._make_schedule(app, name="Listed")
        with app.app_context():
            db.session.add(
                FieldValue(
                    entity_type="planning",
                    entity_id=schedule_id,
                    field_key="owner",
                    value="Carol",
                )
            )
            db.session.commit()
        response = auth_client.get("/planning/")
        assert response.status_code == 200
        assert b"Owner" in response.data
        assert b"Carol" in response.data


class TestReportingCustomFields:
    """Custom fields render and persist through the reporting routes."""

    def _make_report(self, app, title="Report"):
        with app.app_context():
            report = report_models.Report(
                title=title,
                report_type="shift_report",
                parameters={},
                data={"shift_info": {}},
                generated_by=1,
            )
            db.session.add(report)
            db.session.commit()
            return report.id

    @patch(
        "apps.reporting.src.services.data_aggregator.DataAggregator"
        ".get_aggregated_weekend_data"
    )
    def test_generate_persists_custom_values(self, mock_agg, auth_client, app):
        """Generating a report stores submitted custom values."""
        mock_agg.return_value = {"summary": "x", "report_info": {}}
        _seed_module_fields(app, "reporting")
        response = auth_client.post(
            "/reporting/generate",
            data={
                "report_type": "weekend_report",
                "weekend_date": "2026-03-01",
                "cf_owner": "Dana",
                "cf_zone": "eu",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200
        with app.app_context():
            report = (
                report_models.Report.query.filter_by(report_type="weekend_report")
                .order_by(report_models.Report.id.desc())
                .first()
            )
            assert _values_for("reporting", report.id) == {
                "owner": "Dana",
                "zone": "eu",
            }

    def test_detail_shows_custom_value_label(self, auth_client, app):
        """The report detail page renders the stored custom value."""
        _seed_module_fields(app, "reporting")
        report_id = self._make_report(app, title="Detail CF")
        with app.app_context():
            db.session.add(
                FieldValue(
                    entity_type="reporting",
                    entity_id=report_id,
                    field_key="zone",
                    value="eu",
                )
            )
            db.session.commit()
        response = auth_client.get(f"/reporting/{report_id}")
        assert response.status_code == 200
        assert b"Europe" in response.data

    def test_list_includes_custom_columns(self, auth_client, app):
        """The reporting list embeds custom column metadata for the table JS."""
        _seed_module_fields(app, "reporting")
        self._make_report(app, title="Listed CF")
        response = auth_client.get("/reporting/")
        assert response.status_code == 200
        assert b"reporting-custom-columns" in response.data
        assert b"owner" in response.data

    def test_delete_removes_custom_values(self, auth_client, app):
        """Deleting a report removes its custom field values."""
        _seed_module_fields(app, "reporting")
        report_id = self._make_report(app, title="Delete CF")
        with app.app_context():
            db.session.add(
                FieldValue(
                    entity_type="reporting",
                    entity_id=report_id,
                    field_key="owner",
                    value="Z",
                )
            )
            db.session.commit()
        auth_client.post(f"/reporting/{report_id}/delete", follow_redirects=True)
        with app.app_context():
            assert _values_for("reporting", report_id) == {}
