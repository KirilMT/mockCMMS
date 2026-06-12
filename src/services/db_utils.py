# src/services/db_utils.py
"""Database models and utilities for mockCMMS."""

import json
from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
)
from sqlalchemy.orm import relationship
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()

# --- Association Tables ---

user_roles = Table(
    "user_roles",
    db.Model.metadata,  # type: ignore
    Column("user_id", Integer, ForeignKey("user.id"), primary_key=True),
    Column("role_id", Integer, ForeignKey("role.id"), primary_key=True),
)

maintenance_order_skills = Table(
    "maintenance_order_skills",
    db.Model.metadata,  # type: ignore
    Column(
        "maintenance_order_id",
        Integer,
        ForeignKey("maintenance_order.id"),
        primary_key=True,
    ),
    Column("skill_id", Integer, ForeignKey("skill.id"), primary_key=True),
)

maintenance_order_spare_parts = Table(
    "maintenance_order_spare_parts",
    db.Model.metadata,  # type: ignore
    Column(
        "maintenance_order_id",
        Integer,
        ForeignKey("maintenance_order.id"),
        primary_key=True,
    ),
    Column("spare_part_id", Integer, ForeignKey("spare_part.id"), primary_key=True),
    Column("quantity_required", Integer, nullable=False, default=1),
)

maintenance_order_assignees = Table(
    "maintenance_order_assignees",
    db.Model.metadata,  # type: ignore
    Column(
        "maintenance_order_id",
        Integer,
        ForeignKey("maintenance_order.id"),
        primary_key=True,
    ),
    Column("user_id", Integer, ForeignKey("user.id"), primary_key=True),
)

# --- Models ---


class SatellitePoint(db.Model):  # type: ignore
    """Satellite Point model for technicians."""

    # pylint: disable=too-few-public-methods

    __tablename__ = "satellite_points"
    id = Column(Integer, primary_key=True)
    name = Column(String(255), unique=True, nullable=False)

    def to_dict(self):
        """Serialize SatellitePoint to dictionary."""
        return {"id": self.id, "name": self.name}


class User(db.Model):  # type: ignore
    """User model with integrated technician capabilities."""

    id = Column(Integer, primary_key=True)
    username = Column(String(80), unique=True, nullable=False)
    email = Column(String(120), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    availability_status = Column(String(20), default="Available")
    team_id = Column(Integer, ForeignKey("team.id"), nullable=True)
    satellite_point_id = Column(
        Integer, ForeignKey("satellite_points.id"), nullable=True
    )

    roles = relationship("Role", secondary=user_roles, back_populates="users")
    team = relationship("Team", backref="users")
    satellite_point = relationship("SatellitePoint", backref="users")
    skills = relationship(
        "UserSkill", back_populates="user", cascade="all, delete-orphan"
    )

    def set_password(self, password):
        """Set password hash."""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        """Check against password hash."""
        return check_password_hash(self.password_hash, password)

    def to_dict(self, include_roles=False):
        """Serialize User to dictionary."""
        roles_list = [role.name for role in self.roles]
        data = {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat(),
            "availability_status": self.availability_status,
            "team_id": self.team_id,
            "satellite_point_id": self.satellite_point_id,
            "team_name": self.team.name if self.team else None,
            "satellite_point_name": (
                self.satellite_point.name if self.satellite_point else None
            ),
            "is_technician": "Technician" in roles_list,
        }
        if include_roles:
            data["roles_display"] = ", ".join(roles_list) if roles_list else "N/A"
        return data


class Role(db.Model):  # type: ignore
    """Role model for user permissions."""

    # pylint: disable=too-few-public-methods

    id = Column(Integer, primary_key=True)
    name = Column(String(80), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    users = relationship("User", secondary=user_roles, back_populates="roles")

    def to_dict(self):
        """Serialize Role to dictionary."""
        return {"id": self.id, "name": self.name, "description": self.description}


class Team(db.Model):  # type: ignore
    """Team model for shift-based scheduling."""

    # pylint: disable=too-few-public-methods

    id = Column(Integer, primary_key=True)
    name = Column(String(50), unique=True, nullable=False)
    shift_type = Column(String(50), nullable=True)
    rotation_pattern = Column(String(50), nullable=True)

    def to_dict(self):
        """Serialize Team to dictionary."""
        return {"id": self.id, "name": self.name}


class Skill(db.Model):  # type: ignore
    """Skill model for technician capabilities."""

    # pylint: disable=too-few-public-methods

    id = Column(Integer, primary_key=True)
    name = Column(String(255), unique=True, nullable=False)
    users = relationship("UserSkill", back_populates="skill")

    def to_dict(self):
        """Serialize Skill to dictionary."""
        return {"id": self.id, "name": self.name}


class UserSkill(db.Model):  # type: ignore
    """Association model for the User-Skill many-to-many relationship."""

    # pylint: disable=too-few-public-methods

    user_id = Column(Integer, ForeignKey("user.id"), primary_key=True)
    skill_id = Column(Integer, ForeignKey("skill.id"), primary_key=True)
    skill_level = Column(Integer, default=1)
    user = relationship("User", back_populates="skills")
    skill = relationship("Skill", back_populates="users")

    def to_dict(self):
        """Serialize UserSkill to dictionary."""
        return {
            "user_id": self.user_id,
            "skill_id": self.skill_id,
            "skill_level": self.skill_level,
            "user_name": self.user.username if self.user else None,
            "skill_name": self.skill.name if self.skill else None,
        }


class Asset(db.Model):  # type: ignore
    """Asset model for equipment and machinery."""

    # pylint: disable=too-few-public-methods

    id = Column(Integer, primary_key=True)
    asset_code = Column(String(50), unique=True, nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    asset_type = Column(String(100), nullable=True)
    cost_center = Column(String(100), nullable=True)
    status = Column(String(50), default="Operational")
    maintenance_orders = relationship(
        "MaintenanceOrder",
        back_populates="asset",
        lazy=True,
        cascade="all, delete-orphan",
    )

    def to_dict(self):
        """Serialize Asset to dictionary."""
        return {
            "id": self.id,
            "asset_code": self.asset_code,
            "name": self.name,
            "description": self.description,
            "asset_type": self.asset_type,
            "cost_center": self.cost_center,
            "status": self.status,
        }


class MaintenanceOrder(db.Model):  # type: ignore
    """Maintenance order model for work orders."""

    # pylint: disable=too-few-public-methods

    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey("asset.id"), nullable=False)
    title = Column(String(255), nullable=True)  # Added for reporting
    description = Column(Text, nullable=False)
    order_type = Column(String(50), nullable=False)
    category = Column(String(50), nullable=True)  # Added for engineering support
    status = Column(String(50), default="Open")
    due_date = Column(DateTime, nullable=True)
    priority = Column(String(50), default="Undefined")
    schedule_name = Column(String(100), nullable=True)
    frequency = Column(String(50), nullable=True)
    estimated_completion_time = Column(Integer, nullable=True)
    labour_count = Column(Integer, default=1)
    justification = Column(Text, nullable=True)
    # Breakdown-specific fields (for Reactive MOs)
    downtime_duration = Column(Integer, nullable=True)  # Duration in minutes
    root_cause = Column(Text, nullable=True)  # Root cause analysis
    recovery = Column(Text, nullable=True)  # Recovery/resolution notes
    created_by = Column(Integer, ForeignKey("user.id"), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    modified_by = Column(Integer, ForeignKey("user.id"), nullable=True)
    modified_on = Column(DateTime, nullable=True)
    assignees_json = Column(Text, nullable=True)  # Retained for backward compatibility

    asset = relationship("Asset", back_populates="maintenance_orders")
    creator = relationship("User", foreign_keys=[created_by], backref="created_mos")

    required_skills = relationship(
        "Skill", secondary=maintenance_order_skills, backref="maintenance_orders"
    )
    assignees = relationship(
        "User",
        secondary=maintenance_order_assignees,
        backref="assigned_maintenance_orders",
    )

    def _get_assignee_display(self):
        """Return assignee display text from relationship or legacy JSON."""
        if self.assignees:
            return ", ".join(user.username for user in self.assignees if user.username)

        raw_assignees_json = self.assignees_json
        if not raw_assignees_json or not isinstance(raw_assignees_json, str):
            return ""

        try:
            payload = json.loads(raw_assignees_json)
        except (TypeError, json.JSONDecodeError):
            return ""

        display_values = []
        for item in payload if isinstance(payload, list) else []:
            if not isinstance(item, str):
                continue
            token = item.strip()
            if token.startswith("user:"):
                display_values.append(token.split(":", 1)[1])
            elif token.startswith("team:"):
                display_values.append(token.split(":", 1)[1])
            elif token:
                display_values.append(token)

        return ", ".join(display_values)

    def to_dict(self):
        """Serialize MaintenanceOrder to dictionary."""
        return {
            "id": self.id,
            "asset_id": self.asset_id,
            "asset_name": self.asset.name if self.asset else "N/A",
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "order_type": self.order_type,
            "status": self.status,
            "due_date": self.due_date.strftime("%Y-%m-%d") if self.due_date else None,
            "priority": self.priority,
            "schedule_name": self.schedule_name,
            "frequency": self.frequency,
            "estimated_completion_time": self.estimated_completion_time,
            "assignees": self._get_assignee_display(),
            "labour_count": self.labour_count,
            "downtime_duration": self.downtime_duration,
            "root_cause": self.root_cause,
            "recovery": self.recovery,
            "created_by": self.creator.username if self.creator else "N/A",
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M"),
        }


class SparePart(db.Model):  # type: ignore
    """Spare part model for inventory management."""

    # pylint: disable=too-few-public-methods

    id = Column(Integer, primary_key=True)
    description = Column(Text, nullable=False)
    manufacturer = Column(String(255), nullable=True)
    manufacturer_part_id = Column(String(255), nullable=True)
    stock_quantity = Column(Integer, nullable=False, default=0)
    location = Column(String(255), nullable=True)
    min_quantity = Column(Integer, default=0)

    maintenance_orders = relationship(
        "MaintenanceOrder",
        secondary=maintenance_order_spare_parts,
        backref="required_spare_parts",
    )

    def to_dict(self):
        """Serialize SparePart to dictionary."""
        return {
            "id": self.id,
            "description": self.description,
            "manufacturer": self.manufacturer,
            "manufacturer_part_id": self.manufacturer_part_id,
            "stock_quantity": self.stock_quantity,
            "location": self.location,
            "min_quantity": self.min_quantity,
        }


class Setting(db.Model):  # type: ignore
    """Configurable dropdown/reference data for modules."""

    # pylint: disable=too-few-public-methods

    id = Column(Integer, primary_key=True)
    category = Column(String(100), nullable=False)
    value = Column(String(255), nullable=False)
    display_name = Column(String(255), nullable=False)
    sort_order = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    module = Column(String(50), nullable=False)
    # Protected options back a fixed enum the backend branches on (for example a
    # report type or a planning status). Their machine ``value`` and active state
    # are guarded: the option cannot be deleted or deactivated and its value is
    # immutable, but its ``display_name`` and ``sort_order`` stay editable.
    is_protected = Column(Boolean, default=False)

    __table_args__ = (
        db.UniqueConstraint("category", "value", name="uq_setting_category_value"),
    )

    def to_dict(self):
        """Serialize Setting to dictionary."""
        return {
            "id": self.id,
            "category": self.category,
            "value": self.value,
            "display_name": self.display_name,
            "sort_order": self.sort_order,
            "is_active": self.is_active,
            "module": self.module,
            "is_protected": self.is_protected,
        }


class FieldDefinition(db.Model):  # type: ignore
    """Metadata describing an input field on a module form."""

    # pylint: disable=too-few-public-methods

    id = Column(Integer, primary_key=True)
    module = Column(String(50), nullable=False)
    field_key = Column(String(100), nullable=False)
    label = Column(String(255), nullable=False)
    field_type = Column(String(50), nullable=False)
    setting_category = Column(String(100), nullable=True)
    sort_order = Column(Integer, default=0)
    is_required = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    # System fields back hardcoded template inputs (real model columns). Custom
    # fields are user-added and stored as EAV rows in ``FieldValue``.
    is_system = Column(Boolean, default=False)
    # Conditional visibility: this field is only shown when the field named by
    # ``depends_on`` (a sibling field_key in the same module) currently equals
    # ``depends_on_value``. Both are NULL for unconditional fields.
    depends_on = Column(String(100), nullable=True)
    depends_on_value = Column(String(255), nullable=True)

    __table_args__ = (
        db.UniqueConstraint(
            "module", "field_key", name="uq_field_definition_module_key"
        ),
    )

    def to_dict(self):
        """Serialize FieldDefinition to dictionary."""
        return {
            "id": self.id,
            "module": self.module,
            "field_key": self.field_key,
            "label": self.label,
            "field_type": self.field_type,
            "setting_category": self.setting_category,
            "sort_order": self.sort_order,
            "is_required": self.is_required,
            "is_active": self.is_active,
            "is_system": self.is_system,
            "depends_on": self.depends_on,
            "depends_on_value": self.depends_on_value,
        }


class FieldValue(db.Model):  # type: ignore
    """EAV storage for user-defined (custom) field values per record.

    Built-in fields persist to their own model columns; custom fields declared
    via :class:`FieldDefinition` store their per-record values here, keyed by
    ``entity_type`` (the field's module) + ``entity_id`` + ``field_key``.
    """

    # pylint: disable=too-few-public-methods

    id = Column(Integer, primary_key=True)
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(Integer, nullable=False)
    field_key = Column(String(100), nullable=False)
    value = Column(Text, nullable=True)

    __table_args__ = (
        db.UniqueConstraint(
            "entity_type",
            "entity_id",
            "field_key",
            name="uq_field_value_entity_key",
        ),
    )

    def to_dict(self):
        """Serialize FieldValue to dictionary."""
        return {
            "id": self.id,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "field_key": self.field_key,
            "value": self.value,
        }


class TableConfiguration(db.Model):  # type: ignore
    """Table configuration model for user preferences."""

    # pylint: disable=too-few-public-methods

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=False)
    page_name = Column(String(50), nullable=False)
    config_name = Column(String(255), nullable=False)
    column_order = Column(Text)
    hidden_columns = Column(Text)
    filters = Column(Text)
    sort_config = Column(Text)
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    user = relationship("User", backref="table_configurations")

    def to_dict(self):
        """Serialize TableConfiguration to dictionary."""
        return {
            "id": self.id,
            "user_id": self.user_id,
            "page_name": self.page_name,
            "config_name": self.config_name,
            "column_order": self.column_order,
            "hidden_columns": self.hidden_columns,
            "filters": self.filters,
            "sort_config": self.sort_config,
            "is_default": self.is_default,
            "created_at": self.created_at.isoformat(),
        }


def populate_dummy_data(logger):
    """Populates the database with initial dummy data.

    This function delegates to db_seeding.populate_dummy_data to avoid code duplication
    (R0801) and cyclic imports (R0401).
    """
    # pylint: disable=import-outside-toplevel
    from .db_seeding import populate_dummy_data as _populate

    _populate(logger)
