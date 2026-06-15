import json
from datetime import datetime
from functools import wraps

from flask import Blueprint, jsonify, request, session
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from src.services.db_utils import (
    Asset,
    FieldDefinition,
    MaintenanceOrder,
    Role,
    SatellitePoint,
    Setting,
    Skill,
    SparePart,
    TableConfiguration,
    Team,
    User,
    db,
)
from src.services.field_definitions_service import (
    generate_field_key,
    generate_select_category,
    get_dropdown_categories_for_module,
    get_field_definitions_for_module,
    is_custom_dropdown_category,
    purge_custom_dropdown_options,
    validate_field_definition_payload,
    validate_field_dependency,
)
from src.services.settings_service import (
    ALLOWED_SETTING_MODULES,
    count_setting_value_usage,
    generate_setting_value,
    is_allowed_setting_category,
)

api_bp = Blueprint("api", __name__)


# --- Helper Functions ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"message": "Unauthorized: Login required"}), 401
        return f(*args, **kwargs)

    return decorated_function


def get_entity_or_404(model, entity_id, entity_name="Entity"):
    """Get entity by ID or return 404 error."""
    entity = db.session.get(model, entity_id)
    if not entity:
        return None, (jsonify({"error": f"{entity_name} not found"}), 404)
    return entity, None


def validate_json_data(required_fields=None):
    """Validate JSON request data."""
    data = request.get_json()
    if not data:
        return None, (jsonify({"error": "Invalid JSON"}), 400)

    if required_fields:
        missing = [f for f in required_fields if f not in data]
        if missing:
            return None, (
                jsonify({"error": f"Missing required fields: {', '.join(missing)}"}),
                400,
            )

    return data, None


def safe_commit(integrity_conflict=None):
    """Commit with rollback on error.

    Args:
        integrity_conflict: Optional ``(response, status_code)`` tuple returned
            on ``IntegrityError`` instead of the generic 500 response.
    """
    try:
        db.session.commit()
        return True, None
    except IntegrityError:
        db.session.rollback()
        if integrity_conflict is not None:
            return False, integrity_conflict
        return False, (jsonify({"error": "Database error occurred"}), 500)
    except SQLAlchemyError:
        db.session.rollback()
        return False, (jsonify({"error": "Database error occurred"}), 500)


def parse_datetime_safe(date_str):
    """Parse datetime string safely."""
    if not date_str:
        return None
    try:
        return datetime.fromisoformat(date_str)
    except (ValueError, TypeError):
        return None


def sanitize_like_value(value):
    """Sanitize value for SQL LIKE queries to prevent injection."""
    if not isinstance(value, str):
        return str(value)
    return value.replace("%", "\\%").replace("_", "\\_")


# Task endpoints REMOVED - use MaintenanceOrder endpoints (/v1/mos) instead
# Legacy Task model has been deprecated


# --- Asset Endpoints ---
@api_bp.route("/v1/assets", methods=["GET"])
def get_assets():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 100, type=int)
    assets = Asset.query.paginate(page=page, per_page=per_page, error_out=False)
    return jsonify([asset.to_dict() for asset in assets.items])


@api_bp.route("/v1/assets/<int:asset_id>", methods=["GET"])
def get_asset(asset_id):
    asset, error = get_entity_or_404(Asset, asset_id, "Asset")
    if error:
        return error
    return jsonify(asset.to_dict())


@api_bp.route("/v1/assets", methods=["POST"])
def add_asset():
    data, error = validate_json_data(["name", "asset_code"])
    if error:
        return error

    new_asset = Asset(
        asset_code=data["asset_code"],
        name=data["name"],
        description=data.get("description"),
        asset_type=data.get("asset_type"),
        cost_center=data.get("cost_center"),
        status=data.get("status", "Operational"),
    )
    db.session.add(new_asset)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify(new_asset.to_dict()), 201


@api_bp.route("/v1/assets/<int:asset_id>", methods=["PUT"])
def update_asset(asset_id):
    asset, error = get_entity_or_404(Asset, asset_id, "Asset")
    if error:
        return error

    data, error = validate_json_data()
    if error:
        return error

    asset.name = data.get("name", asset.name)
    asset.description = data.get("description", asset.description)
    asset.asset_type = data.get("asset_type", asset.asset_type)
    asset.cost_center = data.get("cost_center", asset.cost_center)
    asset.status = data.get("status", asset.status)

    success, error = safe_commit()
    if not success:
        return error
    return jsonify(asset.to_dict())


@api_bp.route("/v1/assets/<int:asset_id>", methods=["DELETE"])
def delete_asset(asset_id):
    asset, error = get_entity_or_404(Asset, asset_id, "Asset")
    if error:
        return error

    db.session.delete(asset)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"message": "Asset deleted"}), 200


# --- Maintenance Order Endpoints ---
@api_bp.route("/v1/mos", methods=["GET"])
def get_mos():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 100, type=int)
    mos = MaintenanceOrder.query.paginate(page=page, per_page=per_page, error_out=False)
    return jsonify([mo.to_dict() for mo in mos.items])


@api_bp.route("/v1/mos/<int:mo_id>", methods=["GET"])
def get_mo(mo_id):
    mo, error = get_entity_or_404(MaintenanceOrder, mo_id, "Maintenance Order")
    if error:
        return error
    return jsonify(mo.to_dict())


@api_bp.route("/v1/mos", methods=["POST"])
def add_mo():
    data, error = validate_json_data(["asset_id", "description", "order_type"])
    if error:
        return error

    # Validate asset exists
    asset, error = get_entity_or_404(Asset, data["asset_id"], "Asset")
    if error:
        return error

    # Parse due_date safely
    due_date = None
    if "due_date" in data:
        due_date = parse_datetime_safe(data["due_date"])
        if due_date is None and data["due_date"]:
            return jsonify({"error": "Invalid date format"}), 400

    new_mo = MaintenanceOrder(
        asset_id=data["asset_id"],
        description=data["description"],
        order_type=data["order_type"],
        status=data.get("status", "Open"),
        due_date=due_date,
        priority=data.get("priority", "Undefined"),
    )
    db.session.add(new_mo)

    # Handle required skills
    if "required_skills" in data and isinstance(data["required_skills"], list):
        for skill_name in data["required_skills"]:
            skill = Skill.query.filter_by(name=skill_name).first()
            if not skill:
                skill = Skill(name=skill_name)
                db.session.add(skill)
            new_mo.required_skills.append(skill)

    success, error = safe_commit()
    if not success:
        return error
    return jsonify(new_mo.to_dict()), 201


@api_bp.route("/v1/mos/<int:mo_id>", methods=["PUT"])
def update_mo(mo_id):
    mo, error = get_entity_or_404(MaintenanceOrder, mo_id, "Maintenance Order")
    if error:
        return error

    data, error = validate_json_data()
    if error:
        return error

    mo.description = data.get("description", mo.description)
    mo.order_type = data.get("order_type", mo.order_type)
    mo.status = data.get("status", mo.status)

    if "due_date" in data:
        due_date = parse_datetime_safe(data["due_date"])
        if due_date is None and data["due_date"]:
            return jsonify({"error": "Invalid date format"}), 400
        mo.due_date = due_date

    success, error = safe_commit()
    if not success:
        return error
    return jsonify(mo.to_dict())


@api_bp.route("/v1/mos/<int:mo_id>", methods=["DELETE"])
def delete_mo(mo_id):
    mo, error = get_entity_or_404(MaintenanceOrder, mo_id, "Maintenance Order")
    if error:
        return error

    db.session.delete(mo)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"message": "Maintenance Order deleted"}), 200


# --- Spare Part Endpoints ---
@api_bp.route("/v1/spare_parts", methods=["GET"])
def get_spare_parts():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 100, type=int)
    parts = SparePart.query.paginate(page=page, per_page=per_page, error_out=False)
    return jsonify([part.to_dict() for part in parts.items])


@api_bp.route("/v1/spare_parts/<int:part_id>", methods=["GET"])
def get_spare_part(part_id):
    part, error = get_entity_or_404(SparePart, part_id, "Spare Part")
    if error:
        return error
    return jsonify(part.to_dict())


@api_bp.route("/v1/spare_parts", methods=["POST"])
def add_spare_part():
    data, error = validate_json_data(["description"])
    if error:
        return error

    new_part = SparePart(
        description=data["description"],
        manufacturer=data.get("manufacturer"),
        manufacturer_part_id=data.get("manufacturer_part_id"),
        stock_quantity=data.get("stock_quantity", 0),
        location=data.get("location"),
        min_quantity=data.get("min_quantity", 0),
    )
    db.session.add(new_part)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify(new_part.to_dict()), 201


@api_bp.route("/v1/spare_parts/<int:part_id>", methods=["PUT"])
def update_spare_part(part_id):
    part, error = get_entity_or_404(SparePart, part_id, "Spare Part")
    if error:
        return error

    data, error = validate_json_data()
    if error:
        return error

    part.description = data.get("description", part.description)
    part.manufacturer = data.get("manufacturer", part.manufacturer)
    part.manufacturer_part_id = data.get(
        "manufacturer_part_id", part.manufacturer_part_id
    )
    part.stock_quantity = data.get("stock_quantity", part.stock_quantity)
    part.location = data.get("location", part.location)
    part.min_quantity = data.get("min_quantity", part.min_quantity)

    success, error = safe_commit()
    if not success:
        return error
    return jsonify(part.to_dict())


@api_bp.route("/v1/spare_parts/<int:part_id>", methods=["DELETE"])
def delete_spare_part(part_id):
    part, error = get_entity_or_404(SparePart, part_id, "Spare Part")
    if error:
        return error

    db.session.delete(part)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"message": "Spare Part deleted"}), 200


# --- User and Role Endpoints ---
@api_bp.route("/v1/users", methods=["GET"])
def get_users():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 100, type=int)
    # Eager load roles and team to prevent N+1 queries
    users = User.query.options(
        db.joinedload(User.roles), db.joinedload(User.team)
    ).paginate(page=page, per_page=per_page, error_out=False)
    return jsonify([user.to_dict(include_roles=True) for user in users.items])


@api_bp.route("/v1/users/<int:user_id>", methods=["GET"])
def get_user(user_id):
    user, error = get_entity_or_404(User, user_id, "User")
    if error:
        return error
    return jsonify(user.to_dict(include_roles=True))


@api_bp.route("/v1/users", methods=["POST"])
def register_user():
    data, error = validate_json_data(["username", "email", "password"])
    if error:
        return error

    if (
        User.query.filter_by(username=data["username"]).first()
        or User.query.filter_by(email=data["email"]).first()
    ):
        return jsonify({"error": "Username or email already exists"}), 409

    new_user = User(username=data["username"], email=data["email"])
    new_user.set_password(data["password"])

    if "roles" in data and isinstance(data["roles"], list):
        for role_name in data["roles"]:
            role = Role.query.filter_by(name=role_name).first()
            if not role:
                role = Role(name=role_name)
                db.session.add(role)
            new_user.roles.append(role)

    db.session.add(new_user)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify(new_user.to_dict(include_roles=True)), 201


@api_bp.route("/v1/users/<int:user_id>", methods=["PUT"])
def update_user(user_id):
    user, error = get_entity_or_404(User, user_id, "User")
    if error:
        return error

    data, error = validate_json_data()
    if error:
        return error

    user.username = data.get("username", user.username)
    user.email = data.get("email", user.email)
    if "password" in data:
        user.set_password(data["password"])
    user.is_active = data.get("is_active", user.is_active)

    if "roles" in data and isinstance(data["roles"], list):
        user.roles = []
        for role_name in data["roles"]:
            role = Role.query.filter_by(name=role_name).first()
            if not role:
                role = Role(name=role_name)
                db.session.add(role)
            user.roles.append(role)

    success, error = safe_commit()
    if not success:
        return error
    return jsonify(user.to_dict(include_roles=True))


@api_bp.route("/v1/users/<int:user_id>", methods=["DELETE"])
def delete_user(user_id):
    user, error = get_entity_or_404(User, user_id, "User")
    if error:
        return error

    db.session.delete(user)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"message": "User deleted"}), 200


@api_bp.route("/v1/roles", methods=["GET"])
def get_roles():
    roles = Role.query.all()
    return jsonify([role.to_dict() for role in roles])


@api_bp.route("/v1/roles", methods=["POST"])
@login_required
def add_role():
    data, error = validate_json_data(["name"])
    if error:
        return error

    if Role.query.filter_by(name=data["name"]).first():
        return jsonify({"error": "Role name already exists"}), 409

    new_role = Role(name=data["name"], description=data.get("description"))
    db.session.add(new_role)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify(new_role.to_dict()), 201


@api_bp.route("/v1/roles/<int:role_id>", methods=["PUT"])
@login_required
def update_role(role_id):
    """Rename a role or edit its description (the Role table is the source)."""
    role, error = get_entity_or_404(Role, role_id, "Role")
    if error:
        return error

    data, error = validate_json_data()
    if error:
        return error

    new_name = data.get("name")
    if new_name is not None:
        new_name = str(new_name).strip()
        if not new_name:
            return jsonify({"error": "Role name cannot be empty"}), 400
        clash = Role.query.filter(Role.name == new_name, Role.id != role_id).first()
        if clash:
            return jsonify({"error": "Role name already exists"}), 409
        role.name = new_name
    if "description" in data:
        role.description = data.get("description")

    success, error = safe_commit()
    if not success:
        return error
    return jsonify(role.to_dict())


@api_bp.route("/v1/roles/<int:role_id>", methods=["DELETE"])
@login_required
def delete_role(role_id):
    """Delete a role, unless users are still assigned to it."""
    role, error = get_entity_or_404(Role, role_id, "Role")
    if error:
        return error

    in_use = len(role.users)
    if in_use:
        return (
            jsonify(
                {
                    "error": (
                        "This role is assigned to {} user(s) and cannot be "
                        "deleted".format(in_use)
                    )
                }
            ),
            409,
        )

    db.session.delete(role)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"message": "Role deleted"}), 200


# --- Team Endpoints ---


@api_bp.route("/v1/teams", methods=["GET"])
def get_teams():
    """List all teams."""
    teams = Team.query.order_by(Team.name).all()
    return jsonify([team.to_dict() for team in teams])


@api_bp.route("/v1/teams", methods=["POST"])
@login_required
def add_team():
    """Create a team."""
    data, error = validate_json_data(["name"])
    if error:
        return error

    name = str(data["name"]).strip()
    if not name:
        return jsonify({"error": "Team name cannot be empty"}), 400
    if Team.query.filter_by(name=name).first():
        return jsonify({"error": "Team name already exists"}), 409

    new_team = Team(name=name)
    db.session.add(new_team)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify(new_team.to_dict()), 201


@api_bp.route("/v1/teams/<int:team_id>", methods=["PUT"])
@login_required
def update_team(team_id):
    """Rename a team."""
    team, error = get_entity_or_404(Team, team_id, "Team")
    if error:
        return error

    data, error = validate_json_data()
    if error:
        return error

    new_name = data.get("name")
    if new_name is not None:
        new_name = str(new_name).strip()
        if not new_name:
            return jsonify({"error": "Team name cannot be empty"}), 400
        clash = Team.query.filter(Team.name == new_name, Team.id != team_id).first()
        if clash:
            return jsonify({"error": "Team name already exists"}), 409
        team.name = new_name

    success, error = safe_commit()
    if not success:
        return error
    return jsonify(team.to_dict())


@api_bp.route("/v1/teams/<int:team_id>", methods=["DELETE"])
@login_required
def delete_team(team_id):
    """Delete a team, unless users are still assigned to it."""
    team, error = get_entity_or_404(Team, team_id, "Team")
    if error:
        return error

    in_use = len(team.users)
    if in_use:
        return (
            jsonify(
                {
                    "error": (
                        "This team has {} member(s) and cannot be "
                        "deleted".format(in_use)
                    )
                }
            ),
            409,
        )

    db.session.delete(team)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"message": "Team deleted"}), 200


# --- Satellite Point Endpoints ---


@api_bp.route("/v1/satellite-points", methods=["GET"])
def get_satellite_points():
    """List all satellite points."""
    points = SatellitePoint.query.order_by(SatellitePoint.name).all()
    return jsonify([point.to_dict() for point in points])


@api_bp.route("/v1/satellite-points", methods=["POST"])
@login_required
def add_satellite_point():
    """Create a satellite point."""
    data, error = validate_json_data(["name"])
    if error:
        return error

    name = str(data["name"]).strip()
    if not name:
        return jsonify({"error": "Satellite point name cannot be empty"}), 400
    if SatellitePoint.query.filter_by(name=name).first():
        return jsonify({"error": "Satellite point name already exists"}), 409

    new_point = SatellitePoint(name=name)
    db.session.add(new_point)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify(new_point.to_dict()), 201


@api_bp.route("/v1/satellite-points/<int:point_id>", methods=["PUT"])
@login_required
def update_satellite_point(point_id):
    """Rename a satellite point."""
    point, error = get_entity_or_404(SatellitePoint, point_id, "Satellite point")
    if error:
        return error

    data, error = validate_json_data()
    if error:
        return error

    new_name = data.get("name")
    if new_name is not None:
        new_name = str(new_name).strip()
        if not new_name:
            return jsonify({"error": "Satellite point name cannot be empty"}), 400
        clash = SatellitePoint.query.filter(
            SatellitePoint.name == new_name, SatellitePoint.id != point_id
        ).first()
        if clash:
            return jsonify({"error": "Satellite point name already exists"}), 409
        point.name = new_name

    success, error = safe_commit()
    if not success:
        return error
    return jsonify(point.to_dict())


@api_bp.route("/v1/satellite-points/<int:point_id>", methods=["DELETE"])
@login_required
def delete_satellite_point(point_id):
    """Delete a satellite point, unless users are still assigned to it."""
    point, error = get_entity_or_404(SatellitePoint, point_id, "Satellite point")
    if error:
        return error

    in_use = len(point.users)
    if in_use:
        return (
            jsonify(
                {
                    "error": (
                        "This satellite point has {} assigned user(s) and cannot "
                        "be deleted".format(in_use)
                    )
                }
            ),
            409,
        )

    db.session.delete(point)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"message": "Satellite point deleted"}), 200


# --- Authentication Endpoints ---
@api_bp.route("/v1/auth/login", methods=["POST"])
def login():
    data, error = validate_json_data(["username", "password"])
    if error:
        return jsonify({"message": "Username and password required"}), 400

    user = User.query.filter_by(username=data["username"]).first()
    if user and user.check_password(data["password"]):
        session["user_id"] = user.id
        return (
            jsonify(
                {
                    "message": "Login successful",
                    "user": user.to_dict(include_roles=True),
                }
            ),
            200,
        )
    return jsonify({"message": "Invalid credentials"}), 401


@api_bp.route("/v1/auth/logout", methods=["POST"])
@login_required
def logout():
    session.pop("user_id", None)
    return jsonify({"message": "Logged out successfully"}), 200


@api_bp.route("/v1/auth/status", methods=["GET"])
def auth_status():
    if "user_id" in session:
        user = db.session.get(User, session["user_id"])
        if user:
            return (
                jsonify({"logged_in": True, "user": user.to_dict(include_roles=True)}),
                200,
            )
    return jsonify({"logged_in": False}), 200


# --- Table Configuration API ---
@api_bp.route("/table-config/<page_name>", methods=["GET"])
@login_required
def get_table_configs(page_name):
    configs = TableConfiguration.query.filter_by(
        user_id=session["user_id"], page_name=page_name
    ).all()
    return jsonify([config.to_dict() for config in configs])


@api_bp.route("/table-config/<page_name>", methods=["POST"])
@login_required
def save_table_config(page_name):
    data, error = validate_json_data(["config_name"])
    if error:
        return error

    # If setting as default, remove default from other configs
    if data.get("is_default"):
        TableConfiguration.query.filter_by(
            user_id=session["user_id"], page_name=page_name, is_default=True
        ).update({"is_default": False})
        db.session.flush()

    config = TableConfiguration(
        user_id=session["user_id"],
        page_name=page_name,
        config_name=data["config_name"],
        column_order=data.get("column_order"),
        hidden_columns=data.get("hidden_columns"),
        filters=data.get("filters"),
        sort_config=data.get("sort_config"),
        is_default=data.get("is_default", False),
    )

    db.session.add(config)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"success": True, "id": config.id})


@api_bp.route("/table-config/<int:config_id>", methods=["DELETE"])
@login_required
def delete_table_config(config_id):
    config, error = get_entity_or_404(TableConfiguration, config_id, "Configuration")
    if error:
        return error

    if config.user_id != session["user_id"]:
        return jsonify({"error": "Configuration not owned by user"}), 403

    db.session.delete(config)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"success": True})


@api_bp.route("/table-config/<int:config_id>", methods=["PUT"])
@login_required
def update_table_config(config_id):
    config, error = get_entity_or_404(TableConfiguration, config_id, "Configuration")
    if error:
        return error

    if config.user_id != session["user_id"]:
        return jsonify({"error": "Configuration not owned by user"}), 403

    data, error = validate_json_data()
    if error:
        return error

    if "column_order" in data:
        config.column_order = data["column_order"]
    if "hidden_columns" in data:
        config.hidden_columns = data["hidden_columns"]
    if "filters" in data:
        config.filters = data["filters"]
    if "sort_config" in data:
        config.sort_config = data["sort_config"]

    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"success": True})


@api_bp.route("/table-config/<page_name>/<int:config_id>/set-default", methods=["POST"])
@login_required
def set_default_table_config(page_name, config_id):
    config, error = get_entity_or_404(TableConfiguration, config_id, "Configuration")
    if error:
        return error

    if config.user_id != session["user_id"]:
        return jsonify({"error": "Configuration not owned by user"}), 403

    # Remove default from all configs for this page
    TableConfiguration.query.filter_by(
        user_id=session["user_id"], page_name=page_name, is_default=True
    ).update({"is_default": False})
    db.session.flush()

    config.is_default = True
    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"success": True})


@api_bp.route(
    "/table-config/<page_name>/<int:config_id>/remove-default", methods=["POST"]
)
@login_required
def remove_default_table_config(page_name, config_id):
    config, error = get_entity_or_404(TableConfiguration, config_id, "Configuration")
    if error:
        return error

    if config.user_id != session["user_id"]:
        return jsonify({"error": "Configuration not owned by user"}), 403

    config.is_default = False
    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"success": True})


# --- Settings Endpoints ---


@api_bp.route("/v1/settings", methods=["GET"])
def get_settings():
    """List settings with optional module/category filters."""
    query = Setting.query

    module = request.args.get("module")
    if module:
        query = query.filter_by(module=module)

    category = request.args.get("category")
    if category:
        query = query.filter_by(category=category)

    active_only = request.args.get("active_only", "false").lower() in ("true", "1")
    if active_only:
        query = query.filter_by(is_active=True)

    settings = query.order_by(Setting.category, Setting.sort_order).all()
    return jsonify([s.to_dict() for s in settings])


@api_bp.route("/v1/settings/categories", methods=["GET"])
def get_setting_categories():
    """Return a module's dropdown categories (fixed plus custom select fields).

    Lets the settings page refresh its Dropdown Options pane after a custom select field
    is added or removed, so the auto-created category appears without a full page
    reload.
    """
    module = request.args.get("module")
    if not module:
        return jsonify({"error": "module query parameter is required"}), 400
    if module not in ALLOWED_SETTING_MODULES:
        return jsonify({"error": "Invalid module"}), 400
    return jsonify(get_dropdown_categories_for_module(module))


@api_bp.route("/v1/settings/<int:setting_id>", methods=["GET"])
def get_setting(setting_id):
    """Get a single setting by ID."""
    setting, error = get_entity_or_404(Setting, setting_id, "Setting")
    if error:
        return error
    return jsonify(setting.to_dict())


@api_bp.route("/v1/settings", methods=["POST"])
@login_required
def create_setting():
    """Create a new setting.

    The internal ``value`` key is auto-generated from the display name when not
    explicitly provided, so callers normally only supply a display name.
    """
    data, error = validate_json_data(["category", "display_name", "module"])
    if error:
        return error

    if data["module"] not in ALLOWED_SETTING_MODULES:
        return jsonify({"error": "Invalid module"}), 400

    if not is_allowed_setting_category(
        data["module"], data["category"]
    ) and not is_custom_dropdown_category(data["module"], data["category"]):
        return jsonify({"error": "Invalid category for this module"}), 400

    provided_value = str(data.get("value", "")).strip()
    if provided_value:
        existing = Setting.query.filter_by(
            category=data["category"], value=provided_value
        ).first()
        if existing:
            return (
                jsonify({"error": "Setting with this category/value already exists"}),
                409,
            )
        value = provided_value
    else:
        try:
            value = generate_setting_value(data["category"], data["display_name"])
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 409

    new_setting = Setting(
        category=data["category"],
        value=value,
        display_name=data["display_name"],
        module=data["module"],
        sort_order=data.get("sort_order", 0),
        is_active=data.get("is_active", True),
    )
    db.session.add(new_setting)
    duplicate_conflict = (
        jsonify({"error": "Setting with this category/value already exists"}),
        409,
    )
    success, error = safe_commit(integrity_conflict=duplicate_conflict)
    if not success:
        return error
    return jsonify(new_setting.to_dict()), 201


@api_bp.route("/v1/settings/<int:setting_id>", methods=["PUT"])
@login_required
def update_setting(setting_id):
    """Update an existing setting."""
    setting, error = get_entity_or_404(Setting, setting_id, "Setting")
    if error:
        return error

    data, error = validate_json_data()
    if error:
        return error

    if "sort_order" in data and (
        isinstance(data["sort_order"], bool) or not isinstance(data["sort_order"], int)
    ):
        return jsonify({"error": "sort_order must be an integer"}), 400
    if "is_active" in data and not isinstance(data["is_active"], bool):
        return jsonify({"error": "is_active must be a boolean"}), 400

    # Protected options back a fixed enum the backend branches on: their label and
    # ordering may be edited, but deactivating them would break those code paths.
    if getattr(setting, "is_protected", False) and data.get("is_active") is False:
        return (
            jsonify(
                {
                    "error": (
                        "This option is required by the system "
                        "and cannot be disabled"
                    )
                }
            ),
            403,
        )

    setting.display_name = data.get("display_name", setting.display_name)
    setting.sort_order = data.get("sort_order", setting.sort_order)
    setting.is_active = data.get("is_active", setting.is_active)

    success, error = safe_commit()
    if not success:
        return error
    return jsonify(setting.to_dict())


@api_bp.route("/v1/settings/<int:setting_id>", methods=["DELETE"])
@login_required
def delete_setting(setting_id):
    """Soft-delete a setting by default; hard-delete only when asked.

    Soft delete deactivates the option (``is_active=False``) so it disappears
    from new selections while existing records keep resolving their label, which
    avoids silently orphaning data. Pass ``?hard=true`` to permanently remove the
    row; that is refused when records still use the value.
    """
    setting, error = get_entity_or_404(Setting, setting_id, "Setting")
    if error:
        return error

    # Protected options back a fixed enum the backend branches on and must not be
    # removed or disabled; only their label and ordering are user-editable.
    if getattr(setting, "is_protected", False):
        return (
            jsonify(
                {"error": "This option is required by the system and cannot be deleted"}
            ),
            403,
        )

    hard_delete = request.args.get("hard", "false").lower() in ("true", "1")

    if hard_delete:
        usage = count_setting_value_usage(setting)
        if usage:
            return (
                jsonify(
                    {
                        "error": (
                            "This option is used by {} record(s); deactivate it "
                            "instead of deleting to avoid orphaning them".format(usage)
                        )
                    }
                ),
                409,
            )
        db.session.delete(setting)
        success, error = safe_commit()
        if not success:
            return error
        return jsonify({"message": "Setting deleted"}), 200

    # Default: soft delete (deactivate) so existing records keep their value.
    setting.is_active = False
    success, error = safe_commit()
    if not success:
        return error
    return (
        jsonify({"message": "Setting deactivated", "setting": setting.to_dict()}),
        200,
    )


# --- Field Definition Endpoints ---


@api_bp.route("/v1/field-definitions", methods=["GET"])
def get_field_definitions():
    """List field definitions with optional module filter."""
    module = request.args.get("module")
    if not module:
        return jsonify({"error": "module query parameter is required"}), 400
    if module not in ALLOWED_SETTING_MODULES:
        return jsonify({"error": "Invalid module"}), 400

    active_only = request.args.get("active_only", "false").lower() in ("true", "1")
    fields = get_field_definitions_for_module(module, active_only=active_only)
    return jsonify([field_def.to_dict() for field_def in fields])


@api_bp.route("/v1/field-definitions/<int:field_id>", methods=["GET"])
def get_field_definition(field_id):
    """Get a single field definition by ID."""
    field_def, error = get_entity_or_404(FieldDefinition, field_id, "Field definition")
    if error:
        return error
    return jsonify(field_def.to_dict())


@api_bp.route("/v1/field-definitions", methods=["POST"])
@login_required
def create_field_definition():
    """Create a new field definition for a module form."""
    data, error = validate_json_data(["label", "field_type", "module"])
    if error:
        return error

    field_type = data["field_type"]
    setting_category = data.get("setting_category") or None
    ok, message = validate_field_definition_payload(
        data["module"], field_type, setting_category
    )
    if not ok:
        return jsonify({"error": message}), 400

    provided_key = str(data.get("field_key", "")).strip()
    if provided_key:
        existing = FieldDefinition.query.filter_by(
            module=data["module"], field_key=provided_key
        ).first()
        if existing:
            return (
                jsonify({"error": "Field with this module/key already exists"}),
                409,
            )
        field_key = provided_key
    else:
        try:
            field_key = generate_field_key(data["module"], data["label"])
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 409

    if "is_required" in data and not isinstance(data["is_required"], bool):
        return jsonify({"error": "is_required must be a boolean"}), 400
    if "is_active" in data and not isinstance(data["is_active"], bool):
        return jsonify({"error": "is_active must be a boolean"}), 400
    if "sort_order" in data and (
        isinstance(data["sort_order"], bool) or not isinstance(data["sort_order"], int)
    ):
        return jsonify({"error": "sort_order must be an integer"}), 400

    # Custom select fields get a dedicated dropdown category, populated later
    # under Settings -> Dropdown Options.
    if field_type == "select" and not setting_category:
        setting_category = generate_select_category(data["module"], field_key)

    depends_on = (data.get("depends_on") or "").strip() or None
    depends_on_value = data.get("depends_on_value")
    if depends_on_value is not None:
        depends_on_value = str(depends_on_value)
    ok, message = validate_field_dependency(
        data["module"], depends_on, depends_on_value, field_key
    )
    if not ok:
        return jsonify({"error": message}), 400
    if not depends_on:
        depends_on, depends_on_value = None, None

    new_field = FieldDefinition(
        module=data["module"],
        field_key=field_key,
        label=data["label"],
        field_type=field_type,
        setting_category=setting_category,
        sort_order=data.get("sort_order", 0),
        is_required=data.get("is_required", False),
        is_active=data.get("is_active", True),
        is_system=False,
        depends_on=depends_on,
        depends_on_value=depends_on_value,
    )
    db.session.add(new_field)
    duplicate_conflict = (
        jsonify({"error": "Field with this module/key already exists"}),
        409,
    )
    success, error = safe_commit(integrity_conflict=duplicate_conflict)
    if not success:
        return error
    return jsonify(new_field.to_dict()), 201


@api_bp.route("/v1/field-definitions/<int:field_id>", methods=["PUT"])
@login_required
def update_field_definition(field_id):
    """Update an existing field definition."""
    field_def, error = get_entity_or_404(FieldDefinition, field_id, "Field definition")
    if error:
        return error

    data, error = validate_json_data()
    if error:
        return error

    new_type = data.get("field_type", field_def.field_type)
    if "setting_category" in data:
        new_category = data["setting_category"] or None
    elif new_type in ("select", "reference"):
        new_category = field_def.setting_category
    else:
        new_category = None

    ok, message = validate_field_definition_payload(
        field_def.module, new_type, new_category
    )
    if not ok:
        return jsonify({"error": message}), 400

    # Ensure a custom select field always has its dedicated dropdown category.
    if new_type == "select" and not new_category and not field_def.is_system:
        new_category = generate_select_category(field_def.module, field_def.field_key)

    if "sort_order" in data and (
        isinstance(data["sort_order"], bool) or not isinstance(data["sort_order"], int)
    ):
        return jsonify({"error": "sort_order must be an integer"}), 400
    if "is_required" in data and not isinstance(data["is_required"], bool):
        return jsonify({"error": "is_required must be a boolean"}), 400
    if "is_active" in data and not isinstance(data["is_active"], bool):
        return jsonify({"error": "is_active must be a boolean"}), 400

    if "depends_on" in data:
        new_depends_on = (data.get("depends_on") or "").strip() or None
    else:
        new_depends_on = field_def.depends_on
    if "depends_on_value" in data:
        new_depends_value = data.get("depends_on_value")
        if new_depends_value is not None:
            new_depends_value = str(new_depends_value)
    else:
        new_depends_value = field_def.depends_on_value
    ok, message = validate_field_dependency(
        field_def.module, new_depends_on, new_depends_value, field_def.field_key
    )
    if not ok:
        return jsonify({"error": message}), 400
    if not new_depends_on:
        new_depends_on, new_depends_value = None, None

    field_def.label = data.get("label", field_def.label)
    field_def.field_type = new_type
    field_def.setting_category = new_category
    field_def.sort_order = data.get("sort_order", field_def.sort_order)
    field_def.is_required = data.get("is_required", field_def.is_required)
    field_def.is_active = data.get("is_active", field_def.is_active)
    field_def.depends_on = new_depends_on
    field_def.depends_on_value = new_depends_value

    success, error = safe_commit()
    if not success:
        return error
    return jsonify(field_def.to_dict())


@api_bp.route("/v1/field-definitions/<int:field_id>", methods=["DELETE"])
@login_required
def delete_field_definition(field_id):
    """Delete a field definition (hard delete)."""
    field_def, error = get_entity_or_404(FieldDefinition, field_id, "Field definition")
    if error:
        return error

    # Capture the dropdown category before deletion so its now-orphaned options
    # can be cleaned up; otherwise they linger as a ghost card in Dropdown Options.
    module = field_def.module
    orphan_category = (
        field_def.setting_category if field_def.field_type == "select" else None
    )

    db.session.delete(field_def)
    if orphan_category:
        purge_custom_dropdown_options(module, orphan_category)
    success, error = safe_commit()
    if not success:
        return error
    return jsonify({"message": "Field definition deleted"}), 200


# --- Enhanced Data Endpoints ---
@api_bp.route("/<entity>/filtered", methods=["GET"])
def get_filtered_data(entity):
    models = {
        "assets": Asset,
        "maintenance_orders": MaintenanceOrder,
        "spare_parts": SparePart,
        "users": User,
    }

    if entity not in models:
        return jsonify({"error": "Invalid entity"}), 400

    model = models[entity]
    query = model.query

    # Apply filters
    filters = request.args.get("filters")
    if filters:
        try:
            filter_dict = json.loads(filters)
            for column, filter_config in filter_dict.items():
                if hasattr(model, column):
                    column_attr = getattr(model, column)
                    value = filter_config.get("value")
                    operator = filter_config.get("operator")

                    if operator == "contains":
                        sanitized_value = sanitize_like_value(value)
                        query = query.filter(column_attr.like(f"%{sanitized_value}%"))
                    elif operator == "equals":
                        query = query.filter(column_attr == value)
                    elif operator == "not_equals":
                        query = query.filter(column_attr != value)
        except (json.JSONDecodeError, KeyError, TypeError):
            return jsonify({"error": "Invalid filter format"}), 400

    # Apply sorting
    sort_column = request.args.get("sort_column")
    sort_direction = request.args.get("sort_direction", "asc")

    if sort_column and hasattr(model, sort_column):
        column_attr = getattr(model, sort_column)
        if sort_direction == "desc":
            query = query.order_by(column_attr.desc())
        else:
            query = query.order_by(column_attr.asc())

    # Apply pagination
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 100, type=int)
    results = query.paginate(page=page, per_page=per_page, error_out=False)
    return jsonify([item.to_dict() for item in results.items])
