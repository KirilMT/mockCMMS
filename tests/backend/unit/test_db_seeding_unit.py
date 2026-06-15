import logging
from unittest.mock import MagicMock, patch

from src.services.db_seeding import (
    _assign_technician_teams,
    _create_field_definitions,
    _create_maintenance_orders,
    _create_settings,
    _get_or_create,
    _resolve_mo_assignees,
    get_seeding_base_date,
    populate_dummy_data,
)
from src.services.db_utils import (
    Asset,
    FieldDefinition,
    MaintenanceOrder,
    Role,
    Setting,
    Skill,
    Team,
    User,
    db,
)


def _drop_column_portable(model, column_name):
    """Recreate ``model``'s table without ``column_name``.

    Portable across SQLite versions: ``ALTER TABLE ... DROP COLUMN`` requires
    SQLite >= 3.35, which is unavailable in some sandboxes/older engines. The
    rebuilt table only needs to lack the target column so the additive-migration
    helper under test can re-add it.
    """
    from sqlalchemy import Column, MetaData, Table

    engine = db.engine
    model.__table__.drop(engine)
    meta = MetaData()
    kept = [
        Column(
            col.name,
            col.type,
            nullable=col.nullable,
            primary_key=col.primary_key,
        )
        for col in model.__table__.columns
        if col.name != column_name
    ]
    Table(model.__tablename__, meta, *kept).create(engine)


class TestDBSeeding:
    """Consolidated tests for database seeding logic."""

    def test_populate_dummy_data_success(self, app):
        """Test full population of dummy data."""
        with app.app_context():
            logger = logging.getLogger("test_seeding")
            populate_dummy_data(logger)

            # Verify data exists
            assert Role.query.count() > 0
            assert User.query.count() > 0
            assert Asset.query.count() > 0

    def test_populate_idempotency(self, app):
        """Test that populate doesn't duplicate if run twice."""
        with app.app_context():
            logger = logging.getLogger("test_seeding_idem")
            populate_dummy_data(logger)
            c1 = User.query.count()

            # Run again
            populate_dummy_data(logger)
            c2 = User.query.count()

            assert c1 == c2

    def test_populate_dummy_data_uses_core_seed_prefix_when_skipping(self, app):
        """Core seeding logs should include the standard prefix."""
        with app.app_context():
            mock_logger = MagicMock()
            existing_role = Role(name="ExistingSeedRole")
            db.session.add(existing_role)
            db.session.commit()

            populate_dummy_data(mock_logger)

            mock_logger.log.assert_any_call(
                logging.INFO,
                "[SEED][CORE] Checking if database needs to be populated.",
            )
            mock_logger.log.assert_any_call(
                logging.INFO,
                "[SEED][CORE] Database already contains data. "
                "Skipping main population.",
            )

    def test_load_dummy_data_graceful_error(self, app):
        """Test handling of missing dummy data file (graceful skip)."""
        with app.app_context():
            with patch("builtins.open", side_effect=FileNotFoundError):
                # Ensure DB is empty to force load attempt
                Role.query.delete()
                User.query.delete()
                db.session.commit()

                mock_logger = MagicMock()
                populate_dummy_data(mock_logger)
                # Verify logger was called on error but didn't crash
                mock_logger.log.assert_any_call(
                    logging.ERROR,
                    "[SEED][CORE] Dummy data file not found",
                )

    def test_get_or_create_existing(self, app):
        """Test _get_or_create returns existing instance."""
        with app.app_context():
            role = Role(name="ExistingRole")
            db.session.add(role)
            db.session.commit()

            instance, created = _get_or_create(Role, name="ExistingRole")
            assert instance.id == role.id
            assert created is False

    def test_create_field_definitions_seeds_defaults(self, app):
        """Default field definitions are created on first seed run."""
        with app.app_context():
            logger = MagicMock()
            _create_field_definitions(logger)
            assert FieldDefinition.query.count() > 0
            logger.info.assert_called()

    def test_create_field_definitions_idempotent(self, app):
        """Re-running field definition seeding does not duplicate rows."""
        with app.app_context():
            logger = MagicMock()
            _create_field_definitions(logger)
            count_after_first = FieldDefinition.query.count()
            _create_field_definitions(logger)
            assert FieldDefinition.query.count() == count_after_first

    def test_create_field_definitions_seeds_planning_fields(self, app):
        """Built-in planning fields are seeded as system fields."""
        with app.app_context():
            _create_field_definitions(MagicMock())
            rows = FieldDefinition.query.filter_by(module="planning").all()
            assert rows, "no field definitions seeded for planning"
            assert all(row.is_system for row in rows)
            expected_keys = {"name", "start_date", "end_date", "planning_status"}
            assert expected_keys.issubset({row.field_key for row in rows})

    def test_create_field_definitions_seeds_no_reporting_fields(self, app):
        """Reporting is code-driven: it seeds no FieldDefinition artifacts.

        Report generate forms are coded templates, not FieldDefinition-rendered,
        so the reporting module must not mirror them as pseudo custom fields.
        """
        with app.app_context():
            _create_field_definitions(MagicMock())
            rows = FieldDefinition.query.filter_by(module="reporting").all()
            assert rows == []

    def test_ensure_field_definition_columns_is_idempotent(self, app):
        """The additive-column migration is safe to run when columns exist."""
        from src.services.db_seeding import _ensure_field_definition_columns

        with app.app_context():
            # Tables already created with all columns; running must not raise.
            _ensure_field_definition_columns(MagicMock())
            _ensure_field_definition_columns(MagicMock())

    def test_ensure_field_definition_columns_adds_missing(self, app):
        """A pre-existing table missing a newer column gets it added."""
        from sqlalchemy import inspect

        from src.services.db_seeding import _ensure_field_definition_columns

        with app.app_context():
            table = FieldDefinition.__tablename__
            _drop_column_portable(FieldDefinition, "depends_on")
            before = {c["name"] for c in inspect(db.engine).get_columns(table)}
            assert "depends_on" not in before

            _ensure_field_definition_columns(MagicMock())

            after = {c["name"] for c in inspect(db.engine).get_columns(table)}
            assert "depends_on" in after

    def test_create_field_definitions_seeds_linked_system_fields(self, app):
        """Relational form fields are seeded as system reference fields."""
        with app.app_context():
            _create_field_definitions(MagicMock())
            expected = {
                ("maintenance_orders", "asset_id"): "assets",
                ("maintenance_orders", "assignees"): "users",
                ("users", "team_id"): "teams",
                ("users", "satellite_point_id"): "satellite_points",
                ("users", "roles"): "roles",
            }
            for (module, key), target in expected.items():
                row = FieldDefinition.query.filter_by(
                    module=module, field_key=key
                ).first()
                assert row is not None, f"{module}.{key} not seeded"
                assert row.field_type == "reference"
                assert row.setting_category == target
                assert row.is_system is True

    def test_create_field_definitions_seeds_conditional_metadata(self, app):
        """Built-in conditional fields carry depends_on metadata matching forms."""
        with app.app_context():
            _create_field_definitions(MagicMock())
            expected = {
                ("maintenance_orders", "schedule_name"): ("order_type", "PM"),
                ("maintenance_orders", "frequency"): ("order_type", "PM"),
                ("maintenance_orders", "downtime_duration"): (
                    "order_type",
                    "Reactive",
                ),
            }
            for (module, key), (parent, value) in expected.items():
                row = FieldDefinition.query.filter_by(
                    module=module, field_key=key
                ).first()
                assert row is not None, f"{module}.{key} not seeded"
                assert row.depends_on == parent
                assert row.depends_on_value == value

    def test_create_settings_owns_availability_under_users(self, app):
        """availability_status is seeded under the Users module."""
        with app.app_context():
            _create_settings(MagicMock())
            rows = Setting.query.filter_by(category="availability_status").all()
            assert rows
            assert all(row.module == "users" for row in rows)

    def test_create_settings_seeds_justification_under_mo(self, app):
        """Justification is seeded as a Maintenance Orders dropdown category."""
        with app.app_context():
            _create_settings(MagicMock())
            rows = Setting.query.filter_by(category="justification").all()
            assert rows
            assert all(row.module == "maintenance_orders" for row in rows)
            values = {row.value for row in rows}
            assert "Safety Inspection" in values

    def test_create_field_definitions_justification_is_select(self, app):
        """The justification system field is a select backed by its category."""
        with app.app_context():
            _create_field_definitions(MagicMock())
            row = FieldDefinition.query.filter_by(
                module="maintenance_orders", field_key="justification"
            ).first()
            assert row is not None
            assert row.field_type == "select"
            assert row.setting_category == "justification"
            assert row.is_system is True

    def test_create_settings_realigns_moved_category_module(self, app):
        """A pre-existing availability row under simulation is realigned to users."""
        with app.app_context():
            db.session.add(
                Setting(
                    module="simulation",
                    category="availability_status",
                    value="Available",
                    display_name="Available",
                )
            )
            db.session.commit()
            _create_settings(MagicMock())
            row = Setting.query.filter_by(
                category="availability_status", value="Available"
            ).first()
            assert row.module == "users"

    def test_create_settings_seeds_protected_managed_enums(self, app):
        """Planning/reporting managed enums are seeded as protected options."""
        with app.app_context():
            _create_settings(MagicMock())
            expected = {
                ("planning_status", "Draft"),
                ("planning_status", "Locked"),
                ("report_type", "shift_report"),
                ("report_type", "weekend_report"),
                ("shift_name", "Early"),
                ("weekend_shift", "Night"),
            }
            for category, value in expected:
                row = Setting.query.filter_by(category=category, value=value).first()
                assert row is not None, f"missing {category}/{value}"
                assert row.is_protected is True

    def test_create_settings_keeps_human_labels_for_managed_enums(self, app):
        """Managed-enum display labels match the values shown on the forms."""
        with app.app_context():
            _create_settings(MagicMock())
            report_type = Setting.query.filter_by(
                category="report_type", value="shift_report"
            ).first()
            shift = Setting.query.filter_by(
                category="shift_name", value="Early"
            ).first()
            assert report_type.display_name == "Shift Production Report"
            assert shift.display_name == "Early (06:00 - 18:00)"

    def test_create_settings_reprotects_existing_managed_option(self, app):
        """An existing managed option seeded before protection is reprotected."""
        with app.app_context():
            db.session.add(
                Setting(
                    module="planning",
                    category="planning_status",
                    value="Draft",
                    display_name="Draft",
                    is_protected=False,
                )
            )
            db.session.commit()
            _create_settings(MagicMock())
            row = Setting.query.filter_by(
                category="planning_status", value="Draft"
            ).first()
            assert row.is_protected is True

    def test_ensure_setting_columns_is_idempotent(self, app):
        """Re-running the column check on an up-to-date table is a no-op."""
        from sqlalchemy import inspect

        from src.services.db_seeding import _ensure_setting_columns

        with app.app_context():
            _ensure_setting_columns(MagicMock())
            _ensure_setting_columns(MagicMock())
            cols = {c["name"] for c in inspect(db.engine).get_columns("setting")}
            assert "is_protected" in cols

    def test_ensure_setting_columns_adds_missing(self, app):
        """A pre-existing setting table missing is_protected gets it added."""
        from sqlalchemy import inspect

        from src.services.db_seeding import _ensure_setting_columns

        with app.app_context():
            table = Setting.__tablename__
            _drop_column_portable(Setting, "is_protected")
            before = {c["name"] for c in inspect(db.engine).get_columns(table)}
            assert "is_protected" not in before

            _ensure_setting_columns(MagicMock())

            after = {c["name"] for c in inspect(db.engine).get_columns(table)}
            assert "is_protected" in after

    def test_create_maintenance_orders_logic(self, app):
        """Test specific logic for mapping assets and skills in MO seeding."""
        with app.app_context():
            asset = Asset(name="SeedingAsset", asset_code="SA-001")
            db.session.add(asset)
            skill = Skill(name="SeedingSkill")
            db.session.add(skill)
            db.session.commit()

            orders_data = [
                {
                    "asset": "SeedingAsset",
                    "description": "Seeding Test MO",
                    "required_skills": ["SeedingSkill"],
                    "due_days_from_now": 2,
                    "order_type": "PM",
                    "status": "Open",
                    "priority": "Medium",
                }
            ]

            _create_maintenance_orders(
                orders_data,
                {"SeedingAsset": asset},
                {"SeedingSkill": skill},
                MagicMock(),
            )
            mo = MaintenanceOrder.query.filter_by(description="Seeding Test MO").first()
            assert mo is not None
            assert len(mo.required_skills) == 1

    def test_assign_technician_teams_logic(self, app):
        """Test logic for complex technician skill/team assignment."""
        with app.app_context():
            user = User(username="TechSeeding", email="tech@seeding.com")
            user.set_password("pass")
            team = Team(name="SeedingTeam")
            db.session.add_all([user, team])
            db.session.commit()

            tech_data = [
                {
                    "name": "TechSeeding",
                    "shift_team": "SeedingTeam",
                    "skills": [{"skill": "SkillX", "level": 4}],
                }
            ]

            _assign_technician_teams(tech_data, MagicMock())
            db.session.refresh(user)
            assert user.team.name == "SeedingTeam"
            assert user.skills[0].skill.name == "SkillX"

    def test_create_maintenance_orders_with_assignees(self, app):
        """Assignees from dummy data tokens should populate relationship and JSON."""
        with app.app_context():
            unique_description = "Seeded with assignee unique"
            asset = Asset(name="AssigneeAsset", asset_code="AA-001")
            team = Team(name="AssigneeTeam")
            user = User(username="assignee.user", email="assignee@example.com")
            user.set_password("pass")
            user.team = team
            db.session.add_all([asset, team, user])
            db.session.commit()

            orders_data = [
                {
                    "asset": "AssigneeAsset",
                    "description": unique_description,
                    "order_type": "Reactive",
                    "status": "In Progress",
                    "priority": "High",
                    "assignees": ["user:assignee.user"],
                }
            ]

            _create_maintenance_orders(
                orders_data, {"AssigneeAsset": asset}, {}, MagicMock()
            )
            db.session.commit()

            mo = (
                MaintenanceOrder.query.filter_by(description=unique_description)
                .order_by(MaintenanceOrder.id.desc())
                .first()
            )
            assert mo is not None
            assert mo.assignees_json is not None
            assert "user:assignee.user" in mo.assignees_json
            assert len(mo.assignees) == 1
            assert mo.assignees[0].username == "assignee.user"

    def test_get_seeding_base_date_with_invalid_env_falls_back_to_now(
        self, app, monkeypatch
    ):
        with app.app_context():
            monkeypatch.setenv("FIXED_DATE_SEEDING", "not-a-date")
            base_date = get_seeding_base_date()
            assert base_date.tzinfo is not None

    def test_get_seeding_base_date_with_valid_env(self, app, monkeypatch):
        with app.app_context():
            monkeypatch.setenv("FIXED_DATE_SEEDING", "2026-03-09")
            base_date = get_seeding_base_date()
            assert base_date.strftime("%Y-%m-%d %H:%M") == "2026-03-09 12:00"

    def test_resolve_mo_assignees_user_and_team_tokens(self, app):
        with app.app_context():
            with (
                patch("src.services.db_seeding.User") as mock_user,
                patch("src.services.db_seeding.Team") as mock_team,
            ):
                direct_user = MagicMock(id=11)
                team_user_a = MagicMock(id=21)
                team_user_b = MagicMock(id=22)

                mock_user.query.filter_by.return_value.first.return_value = direct_user
                mock_team.query.filter_by.return_value.first.return_value = MagicMock(
                    id=5
                )
                mock_user.query.filter_by.return_value.all.return_value = [
                    team_user_a,
                    team_user_b,
                ]

                resolved = _resolve_mo_assignees(
                    ["user:direct.user", "team:Team C", "", None]
                )

                assert [u.id for u in resolved] == [11, 21, 22]
