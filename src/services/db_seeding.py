# src/services/db_seeding.py
"""Database seeding helper functions."""

import json
import logging
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import inspect, text

from .db_utils import (
    Asset,
    FieldDefinition,
    MaintenanceOrder,
    Role,
    Setting,
    Skill,
    SparePart,
    Team,
    User,
    UserSkill,
    db,
)

_CORE_SEED_PREFIX = "[SEED][CORE]"


class _SeedLoggerAdapter(logging.LoggerAdapter):
    """Attach a stable core seeding prefix to log messages."""

    def process(self, msg, kwargs):
        return f"{self.extra['seed_prefix']} {msg}", kwargs


def _get_seed_logger(logger):
    """Return a logger that prefixes core seeding messages consistently."""
    if (
        isinstance(logger, logging.LoggerAdapter)
        and logger.extra.get("seed_prefix") == _CORE_SEED_PREFIX
    ):
        return logger
    return _SeedLoggerAdapter(logger, {"seed_prefix": _CORE_SEED_PREFIX})


def _load_dummy_data(logger):
    """Load and parse the dummy data JSON file."""
    dummy_data_path = ""
    current_dir = os.path.dirname(os.path.abspath(__file__))
    dummy_data_path = os.path.join(
        current_dir, "..", "..", "test_data", "dummy_data.json"
    )
    try:
        with open(dummy_data_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        logger.error("Dummy data file not found")
    except json.JSONDecodeError:
        logger.error("Error decoding dummy data JSON")
    return None


def _get_or_create(model, **kwargs):
    """Fetches a database object or creates it if it doesn't exist."""
    instance = db.session.query(model).filter_by(**kwargs).first()
    if instance:
        return instance, False
    instance = model(**kwargs)
    db.session.add(instance)
    return instance, True


def _create_roles(roles_data, logger):
    """Create roles from data, ensuring no duplicates."""
    roles = {}
    for role_info in roles_data:
        role, created = _get_or_create(Role, name=role_info["name"])
        if created:
            role.description = role_info.get("description", "")
        roles[role.name] = role
    logger.info(f"Loaded {len(roles)} roles.")
    return roles


def _create_teams(teams_data, logger):
    """Create shift teams."""
    teams = {}
    for team_info in teams_data:
        team, _ = _get_or_create(Team, name=team_info["name"])
        teams[team.name] = team
    logger.info(f"Loaded {len(teams)} teams.")
    return teams


def _create_users(users_data, roles, teams, logger):
    """Create users and assign roles and teams."""
    for user_info in users_data:
        user, created = _get_or_create(User, username=user_info["username"])
        if created:
            user.email = user_info["email"]
            user.set_password(user_info["password"])
            user.team = teams.get(user_info.get("team"))
            for role_name in user_info.get("roles", []):
                if role_name in roles and roles[role_name] not in user.roles:
                    user.roles.append(roles[role_name])
    logger.info(f"Processed {len(users_data)} users.")
    return users_data  # Return users_data to access 'team' info later if needed


def _assign_technician_teams(technicians_data, logger):
    """Assign teams and skills to technicians based on extended technician data."""
    team_count = 0
    skill_count = 0
    for tech_info in technicians_data:
        user = User.query.filter_by(username=tech_info["name"]).first()
        if not user:
            continue

        # Assign Team
        if tech_info.get("shift_team"):
            team = Team.query.filter_by(name=tech_info["shift_team"]).first()
            if team:
                user.team = team
                team_count += 1

        # Assign Skills
        skills_list = tech_info.get("skills", [])
        if skills_list:
            for skill_data in skills_list:
                skill_name = skill_data.get("skill")
                skill_level = skill_data.get("level", 1)

                if skill_name:
                    skill, _ = _get_or_create(Skill, name=skill_name)
                    user_skill, created = _get_or_create(
                        UserSkill, user=user, skill=skill
                    )
                    user_skill.skill_level = skill_level
                    if created:
                        skill_count += 1

    logger.info(
        f"Assigned teams to {team_count} technicians and processed "
        f"{skill_count} new skill associations."
    )


def _create_skills(skills_data, logger):
    """Create skills and associate them with users."""
    skills = {}
    for skill_info in skills_data:
        skill, _ = _get_or_create(Skill, name=skill_info["name"])
        skills[skill.name] = skill
        for user_skill_info in skill_info.get("users", []):
            user = User.query.filter_by(username=user_skill_info["username"]).first()
            if user:
                user_skill, created = _get_or_create(UserSkill, user=user, skill=skill)
                if created:
                    user_skill.skill_level = user_skill_info.get("level", 1)
    logger.info(f"Loaded {len(skills)} skills and their user associations.")
    return skills


def _create_assets(assets_data, logger):
    """Create assets."""
    assets = {}
    for i, asset_info in enumerate(assets_data):
        asset, _ = _get_or_create(Asset, name=asset_info["name"])
        asset.asset_code = asset_info.get("asset_code", f"AST-{i + 1:04d}")
        asset.description = asset_info.get("description", "")
        asset.asset_type = asset_info.get("asset_type", "equipment")
        asset.cost_center = asset_info.get("cost_center", "general")
        asset.status = asset_info.get("status", "Operational")
        assets[asset.name] = asset
    logger.info(f"Processed {len(assets_data)} assets.")
    return assets


def get_seeding_base_date():
    """Get the base date for seeding data.

    If FIXED_DATE_SEEDING env var is set, use that date (parsed as YYYY-MM-DD).
    Otherwise, use current UTC time.
    """
    fixed_date_str = os.environ.get("FIXED_DATE_SEEDING")
    if fixed_date_str:
        try:
            # Parse YYYY-MM-DD and set time to ~mid-day UTC for stability
            dt = datetime.strptime(fixed_date_str, "%Y-%m-%d")
            return dt.replace(
                hour=12, minute=0, second=0, microsecond=0, tzinfo=timezone.utc
            )
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def _resolve_mo_assignees(assignee_tokens):
    """Resolve assignee tokens like user:<username> or team:<team_name> to users."""
    resolved_users = []
    seen_user_ids = set()

    for token in assignee_tokens or []:
        if not isinstance(token, str):
            continue
        value = token.strip()
        if not value:
            continue

        if value.startswith("user:"):
            username = value.split(":", 1)[1].strip()
            user = User.query.filter_by(username=username).first()
            if user and user.id not in seen_user_ids:
                resolved_users.append(user)
                seen_user_ids.add(user.id)
            continue

        if value.startswith("team:"):
            team_name = value.split(":", 1)[1].strip()
            team = Team.query.filter_by(name=team_name).first()
            if not team:
                continue
            for user in User.query.filter_by(team_id=team.id).all():
                if user.id not in seen_user_ids:
                    resolved_users.append(user)
                    seen_user_ids.add(user.id)

    return resolved_users


def _create_maintenance_orders(orders_data, assets, skills, logger):
    """Create maintenance orders."""
    base_now = get_seeding_base_date()

    for mo_info in orders_data:
        asset = assets.get(mo_info["asset"])
        if asset:
            due_date = None
            created_at = base_now

            if mo_info.get("due_date"):
                due_date = datetime.fromisoformat(mo_info["due_date"])
                if due_date.tzinfo is None:
                    due_date = due_date.replace(tzinfo=timezone.utc)
            elif mo_info.get("due_days_from_now") is not None:
                due_date = base_now + timedelta(days=mo_info["due_days_from_now"])
            elif mo_info.get("due_days_from_weekend") is not None:
                days_until_saturday = (5 - base_now.weekday()) % 7
                next_saturday = base_now + timedelta(days=days_until_saturday)
                due_date = next_saturday + timedelta(
                    days=mo_info["due_days_from_weekend"]
                )

            if mo_info.get("created_at"):
                created_at = datetime.fromisoformat(mo_info["created_at"])
                if created_at.tzinfo is None:
                    created_at = created_at.replace(tzinfo=timezone.utc)
            elif mo_info.get("created_hours_ago") is not None:
                created_at = base_now - timedelta(hours=mo_info["created_hours_ago"])

            mo, _ = _get_or_create(
                MaintenanceOrder, description=mo_info["description"], asset=asset
            )
            mo.title = mo_info.get("title")  # New field
            mo.category = mo_info.get("category")  # New field
            mo.order_type = mo_info.get("order_type", "PM")
            mo.status = mo_info.get("status", "Open")
            mo.due_date = due_date
            mo.created_at = created_at
            mo.priority = mo_info.get("priority", "Medium")
            mo.schedule_name = mo_info.get("schedule_name")
            mo.frequency = mo_info.get("frequency")
            mo.estimated_completion_time = mo_info.get("estimated_completion_time", 60)
            mo.labour_count = mo_info.get("labour_count", 1)
            mo.justification = mo_info.get("justification")

            # Breakdown-specific fields (for Reactive MOs)
            mo.downtime_duration = mo_info.get("downtime_duration")
            mo.root_cause = mo_info.get("root_cause")
            mo.recovery = mo_info.get("recovery")

            assignee_tokens = mo_info.get("assignees", [])
            mo.assignees_json = json.dumps(assignee_tokens) if assignee_tokens else None
            mo.assignees = _resolve_mo_assignees(assignee_tokens)

            for skill_name in mo_info.get("required_skills", []):
                if (
                    skill_name in skills
                    and skills[skill_name] not in mo.required_skills
                ):
                    mo.required_skills.append(skills[skill_name])
    logger.info(f"Processed {len(orders_data)} maintenance orders.")


def _create_spare_parts(parts_data, logger):
    """Create spare parts."""
    for part_info in parts_data:
        part, _ = _get_or_create(SparePart, description=part_info["description"])
        part.manufacturer = part_info.get("manufacturer", "")
        part.manufacturer_part_id = part_info.get("manufacturer_part_id", "")
        part.stock_quantity = part_info.get("quantity", 0)
        part.location = part_info.get("location", "")
        part.min_quantity = part_info.get("min_quantity", 0)
    logger.info(f"Processed {len(parts_data)} spare parts.")


_DEFAULT_SETTINGS = [
    # Assets module
    {
        "category": "asset_type",
        "module": "assets",
        "values": [
            ("department", "Department"),
            ("location", "Location"),
            ("line", "Line"),
            ("station", "Station"),
            ("tooling", "Tooling"),
            ("robot", "Robot"),
        ],
    },
    {
        "category": "cost_center",
        "module": "assets",
        "values": [
            ("paint", "Paint"),
            ("assembly", "Assembly"),
            ("biw", "BIW"),
        ],
    },
    {
        "category": "asset_status",
        "module": "assets",
        "values": [
            ("Operational", "Operational"),
            ("Under Maintenance", "Under Maintenance"),
            ("Down", "Down"),
            ("Retired", "Retired"),
        ],
    },
    # Maintenance Orders module
    {
        "category": "order_type",
        "module": "maintenance_orders",
        "values": [
            ("PM", "PM (Preventive Maintenance)"),
            ("Reactive", "Reactive"),
            ("Corrective", "Corrective"),
        ],
    },
    {
        "category": "mo_category",
        "module": "maintenance_orders",
        "values": [
            ("Engineering", "Engineering"),
            ("General", "General"),
            ("Safety", "Safety"),
            ("Quality", "Quality"),
        ],
    },
    {
        "category": "mo_status",
        "module": "maintenance_orders",
        "values": [
            ("Open", "Open"),
            ("In Progress", "In Progress"),
            ("Scheduled", "Scheduled"),
            ("Completed", "Completed"),
            ("Cancelled", "Cancelled"),
        ],
    },
    {
        "category": "priority",
        "module": "maintenance_orders",
        "values": [
            ("Undefined", "Undefined"),
            ("Low", "Low"),
            ("Medium", "Medium"),
            ("High", "High"),
            ("Critical", "Critical"),
        ],
    },
    {
        "category": "frequency",
        "module": "maintenance_orders",
        "values": [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("quarterly", "Quarterly"),
            ("yearly", "Yearly"),
            ("one-time", "One-time"),
        ],
    },
    # Spare Parts module
    {
        "category": "manufacturer",
        "module": "spare_parts",
        "values": [
            ("Industrial Parts Co.", "Industrial Parts Co."),
            ("Global Spares", "Global Spares"),
            ("Tech Components Ltd.", "Tech Components Ltd."),
            ("Precision Engineering", "Precision Engineering"),
            ("Reliable Motors Inc.", "Reliable Motors Inc."),
        ],
    },
    {
        "category": "part_location",
        "module": "spare_parts",
        "values": [
            ("Warehouse A", "Warehouse A"),
            ("Warehouse B", "Warehouse B"),
            ("Shelf 1", "Shelf 1"),
            ("Shelf 2", "Shelf 2"),
            ("Bin 101", "Bin 101"),
            ("Bin 202", "Bin 202"),
        ],
    },
    # Users module. ``availability_status`` is a User attribute (the Technician
    # Availability simulation and the Users page read the same list), so it is
    # owned here rather than under Simulation. Category+value is globally unique,
    # so it must not be duplicated per module.
    {
        "category": "user_role",
        "module": "users",
        "values": [
            ("Admin", "Admin"),
            ("Manager", "Manager"),
            ("Supervisor", "Supervisor"),
            ("Technician", "Technician"),
            ("Planner", "Planner"),
            ("Viewer", "Viewer"),
            ("Operator", "Operator"),
        ],
    },
    {
        "category": "availability_status",
        "module": "users",
        "values": [
            ("Available", "Available"),
            ("Busy", "Busy"),
            ("Sick", "Sick"),
            ("Vacation", "Vacation"),
            ("Training", "Training"),
            ("On Call", "On Call"),
        ],
    },
    # Planning module. ``planning_status`` is a managed lifecycle enum: the
    # backend branches on the machine ``value`` (Draft/Planned/Published/Locked),
    # so those options are protected (cannot be deleted/deactivated and the value
    # is immutable) while their display labels remain editable. The stored value
    # equals the label used historically, so existing schedules keep rendering.
    {
        "category": "planning_status",
        "module": "planning",
        "protected": True,
        "values": [
            ("Draft", "Draft"),
            ("Planned", "Planned"),
            ("Published", "Published"),
            ("Locked", "Locked"),
        ],
    },
    # Reporting module. ``report_type`` drives heavy backend branching and the
    # form's conditional sections, so its options are protected. The display
    # labels match the text shown on the Generate Report form so relabelling is
    # possible without breaking those code paths or visual baselines.
    {
        "category": "report_type",
        "module": "reporting",
        "protected": True,
        "values": [
            ("shift_report", "Shift Production Report"),
            ("weekend_report", "Weekend Task Report"),
        ],
    },
    # Shift options for the shift report. The backend derives shift time windows
    # from the machine value (Early/Night), so they are protected. Display labels
    # carry the human-readable time ranges shown on the form.
    {
        "category": "shift_name",
        "module": "reporting",
        "protected": True,
        "values": [
            ("Early", "Early (06:00 - 18:00)"),
            ("Night", "Night (18:00 - 06:00)"),
        ],
    },
    # Shift options for the weekend report (a distinct field/category from the
    # shift report's). Same protected machine values, ordered as on the form.
    {
        "category": "weekend_shift",
        "module": "reporting",
        "protected": True,
        "values": [
            ("Night", "Night (18:00 - 06:00)"),
            ("Early", "Early (06:00 - 18:00)"),
        ],
    },
]

# Each field tuple:
# (field_key, label, field_type, setting_category, sort_order, is_required)
# Conditional fields append two more elements:
# (..., depends_on, depends_on_value) — the field is only shown when the sibling
# field ``depends_on`` equals ``depends_on_value`` (mirrors the form behaviour).
_DEFAULT_FIELD_DEFINITIONS = [
    {
        "module": "assets",
        "fields": [
            ("asset_code", "Asset Code", "text", None, 0, True),
            ("name", "Name", "text", None, 1, True),
            ("asset_type", "Asset Type", "select", "asset_type", 2, True),
            ("cost_center", "Cost Center", "select", "cost_center", 3, True),
            ("description", "Description", "textarea", None, 4, False),
            ("status", "Status", "select", "asset_status", 5, True),
        ],
    },
    {
        # Maintenance order form fields. ``asset_id`` and ``assignees`` are
        # linked (reference) fields pointing at the Asset and User tables; the
        # breakdown (``downtime_duration``..) and PM (``schedule_name``..) fields
        # are shown conditionally by the form based on ``order_type``.
        "module": "maintenance_orders",
        "fields": [
            ("asset_id", "Asset", "reference", "assets", 0, True),
            ("title", "Title", "text", None, 1, True),
            ("description", "Description", "textarea", None, 2, True),
            ("order_type", "Order Type", "select", "order_type", 3, True),
            ("category", "Category", "select", "mo_category", 4, False),
            ("priority", "Priority", "select", "priority", 5, True),
            ("due_date", "Due Date", "date", None, 6, False),
            ("justification", "Justification", "textarea", None, 7, False),
            ("status", "Status", "select", "mo_status", 8, False),
            ("assignees", "Assignees", "reference", "users", 9, False),
            ("labour_count", "Labour Count", "number", None, 10, False),
            (
                "downtime_duration",
                "Downtime Duration (minutes)",
                "number",
                None,
                11,
                False,
                "order_type",
                "Reactive",
            ),
            (
                "root_cause",
                "Root Cause",
                "textarea",
                None,
                12,
                False,
                "order_type",
                "Reactive",
            ),
            (
                "recovery",
                "Recovery/Resolution",
                "textarea",
                None,
                13,
                False,
                "order_type",
                "Reactive",
            ),
            (
                "schedule_name",
                "Schedule Name",
                "text",
                None,
                14,
                False,
                "order_type",
                "PM",
            ),
            (
                "frequency",
                "Frequency",
                "select",
                "frequency",
                15,
                False,
                "order_type",
                "PM",
            ),
            (
                "estimated_completion_time",
                "Estimated Time (minutes)",
                "number",
                None,
                16,
                False,
                "order_type",
                "PM",
            ),
        ],
    },
    {
        "module": "spare_parts",
        "fields": [
            ("description", "Description", "textarea", None, 0, True),
            ("manufacturer", "Manufacturer", "select", "manufacturer", 1, False),
            ("manufacturer_part_id", "Manufacturer Part ID", "text", None, 2, False),
            ("stock_quantity", "Stock Quantity", "number", None, 3, True),
            ("location", "Location", "select", "part_location", 4, False),
            ("min_quantity", "Minimum Quantity", "number", None, 5, False),
        ],
    },
    {
        # User form fields. ``team_id``, ``satellite_point_id`` and ``roles`` are
        # linked (reference) fields pointing at the Team, Satellite Point and Role
        # tables respectively.
        "module": "users",
        "fields": [
            ("username", "Username", "text", None, 0, True),
            ("email", "Email", "text", None, 1, True),
            ("password", "Password", "text", None, 2, False),
            ("team_id", "Shift Team", "reference", "teams", 3, False),
            (
                "satellite_point_id",
                "Satellite Point",
                "reference",
                "satellite_points",
                4,
                False,
            ),
            ("roles", "Roles", "reference", "roles", 5, False),
            ("is_active", "Is Active", "checkbox", None, 6, False),
        ],
    },
    {
        # Schedule record fields shown on the planning "Create/Edit Schedule"
        # form. ``planning_status`` is a fixed lifecycle enum, so it carries no
        # managed dropdown category.
        "module": "planning",
        "fields": [
            ("name", "Schedule Name", "text", None, 0, True),
            ("start_date", "Start Date", "date", None, 1, True),
            ("end_date", "End Date", "date", None, 2, True),
            ("planning_status", "Status", "select", "planning_status", 3, False),
        ],
    },
    {
        # Report record fields shown on the reporting "Generate Report" form.
        # ``report_type`` is a fixed enum the backend branches on; the shift_*
        # and weekend_* fields are shown conditionally based on it. ``team_id``
        # is a linked (reference) field pointing at the Team table.
        "module": "reporting",
        "fields": [
            ("title", "Title", "text", None, 0, False),
            ("report_type", "Report Type", "select", "report_type", 1, True),
            ("team_id", "Team", "reference", "teams", 2, False),
            (
                "shift_date",
                "Shift Date",
                "date",
                None,
                3,
                False,
                "report_type",
                "shift_report",
            ),
            (
                "shift_name",
                "Shift (Shift Report)",
                "select",
                "shift_name",
                4,
                False,
                "report_type",
                "shift_report",
            ),
            (
                "handover_from_previous",
                "Handover from Previous Shift",
                "textarea",
                None,
                5,
                False,
                "report_type",
                "shift_report",
            ),
            (
                "handover_to_next",
                "Handover to Next Shift",
                "textarea",
                None,
                6,
                False,
                "report_type",
                "shift_report",
            ),
            (
                "weekend_date",
                "Weekend Date",
                "date",
                None,
                7,
                False,
                "report_type",
                "weekend_report",
            ),
            (
                "weekend_shift",
                "Shift (Weekend Report)",
                "select",
                "weekend_shift",
                8,
                False,
                "report_type",
                "weekend_report",
            ),
        ],
    },
]


def _ensure_field_definition_columns(logger):
    """Add newer FieldDefinition columns to pre-existing tables if missing.

    The project has no migration framework (schema is created via
    ``db.create_all``), so a database created before a column was introduced
    would lack it. This performs an idempotent ``ALTER TABLE ... ADD COLUMN``
    for additive, nullable columns. ``ADD COLUMN`` is standard SQL supported by
    both SQLite (dev) and PostgreSQL (prod).
    """
    table = FieldDefinition.__tablename__
    try:
        existing = {col["name"] for col in inspect(db.engine).get_columns(table)}
    except Exception as exc:  # pragma: no cover - inspection failure is rare
        logger.warning(f"Could not inspect {table} columns: {exc}")
        return
    additive_columns = {
        "depends_on": "VARCHAR(100)",
        "depends_on_value": "VARCHAR(255)",
    }
    for name, ddl in additive_columns.items():
        if name in existing:
            continue
        try:
            db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
            db.session.commit()
            logger.info(f"Added missing column {table}.{name}.")
        except Exception as exc:  # pragma: no cover - defensive
            db.session.rollback()
            logger.warning(f"Could not add column {table}.{name}: {exc}")


def _create_field_definitions(logger):
    """Upsert default field definitions for module forms."""
    _ensure_field_definition_columns(logger)
    count = 0
    for group in _DEFAULT_FIELD_DEFINITIONS:
        module = group["module"]
        for field in group["fields"]:
            (
                field_key,
                label,
                field_type,
                setting_category,
                sort_order,
                is_required,
            ) = field[:6]
            depends_on = field[6] if len(field) > 6 else None
            depends_on_value = field[7] if len(field) > 7 else None
            field_def, created = _get_or_create(
                FieldDefinition, module=module, field_key=field_key
            )
            field_def.label = label
            field_def.field_type = field_type
            field_def.setting_category = setting_category
            field_def.sort_order = sort_order
            field_def.is_required = is_required
            field_def.is_active = True
            field_def.is_system = True
            field_def.depends_on = depends_on
            field_def.depends_on_value = depends_on_value
            if created:
                count += 1
    if count:
        db.session.commit()
        logger.info(f"Seeded {count} default field definitions.")
    else:
        db.session.commit()
        logger.info("Default field definitions up to date.")


def _ensure_setting_columns(logger):
    """Add newer Setting columns to pre-existing tables if missing.

    Mirrors :func:`_ensure_field_definition_columns`: the project creates schema
    via ``db.create_all`` (no migrations), so a database seeded before a column
    existed would lack it. Performs an idempotent, additive ``ADD COLUMN``.
    """
    table = Setting.__tablename__
    try:
        existing = {col["name"] for col in inspect(db.engine).get_columns(table)}
    except Exception as exc:  # pragma: no cover - inspection failure is rare
        logger.warning(f"Could not inspect {table} columns: {exc}")
        return
    additive_columns = {"is_protected": "BOOLEAN"}
    for name, ddl in additive_columns.items():
        if name in existing:
            continue
        try:
            db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
            db.session.commit()
            logger.info(f"Added missing column {table}.{name}.")
        except Exception as exc:  # pragma: no cover - defensive
            db.session.rollback()
            logger.warning(f"Could not add column {table}.{name}: {exc}")


def _create_settings(logger):
    """Upsert default settings, adding any missing category/value pairs.

    Existing rows are realigned to their canonical module so a category that
    moves between modules (for example ``availability_status`` moving from
    Simulation to Users) is reflected on databases seeded before the move. The
    ``is_protected`` flag is kept in sync so managed enums (planning status,
    report type, shift) are guarded on databases seeded before protection
    existed.
    """
    _ensure_setting_columns(logger)
    count = 0
    realigned = 0
    reprotected = 0
    for group in _DEFAULT_SETTINGS:
        category = group["category"]
        module = group["module"]
        protected = bool(group.get("protected", False))
        for sort_order, (value, display_name) in enumerate(group["values"]):
            setting, created = _get_or_create(Setting, category=category, value=value)
            if created:
                setting.display_name = display_name
                setting.sort_order = sort_order
                setting.module = module
                setting.is_protected = protected
                count += 1
            else:
                if setting.module != module:
                    setting.module = module
                    realigned += 1
                if bool(setting.is_protected) != protected:
                    setting.is_protected = protected
                    reprotected += 1
    if count or realigned or reprotected:
        db.session.commit()
        logger.info(
            f"Seeded {count} default settings "
            f"({realigned} realigned, {reprotected} reprotected)."
        )
    else:
        logger.info("Default settings up to date.")


def populate_dummy_data(logger):
    """Populates the database with initial dummy data."""
    logger = _get_seed_logger(logger)

    # Settings and field metadata are seeded even on pre-populated DBs
    _create_settings(logger)
    _create_field_definitions(logger)

    logger.info("Checking if database needs to be populated.")
    first_role = Role.query.first()
    if first_role or User.query.first():
        logger.info("Database already contains data. Skipping main population.")
        return

    logger.info("Populating database with dummy data.")
    data = _load_dummy_data(logger)
    if not data:
        return

    with db.session.begin_nested():
        roles = _create_roles(data.get("roles", []), logger)
        teams = _create_teams(data.get("teams", []), logger)
        _create_users(data.get("users", []), roles, teams, logger)
        _assign_technician_teams(data.get("technicians", []), logger)
        skills = _create_skills(data.get("skills", []), logger)
        assets = _create_assets(data.get("assets", []), logger)
        _create_maintenance_orders(
            data.get("maintenance_orders", []), assets, skills, logger
        )
        _create_spare_parts(data.get("spare_parts", []), logger)

    db.session.commit()
    logger.info("Dummy data population complete.")
