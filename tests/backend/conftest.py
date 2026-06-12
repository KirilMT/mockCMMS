"""Test configuration and fixtures for mockCMMS core application.

This module provides comprehensive pytest fixtures for testing the main mockCMMS
application, including Flask app setup, test client, database session management, and
sample data fixtures.
"""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

# Project root calculation needed for cleanup fixtures
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

from src.app import create_app  # noqa: E402
from src.services.db_utils import (  # noqa: E402
    Asset,
    FieldDefinition,
    MaintenanceOrder,
    Role,
    Setting,
    Skill,
    SparePart,
    Team,
    User,
    db,
)


def _cleanup_test_databases():
    """Clean up E2E test databases only.

    This function removes ONLY E2E databases (*_e2e.db) that may be left over from
    Playwright tests. It does NOT touch production-named databases (planning.db,
    reporting.db, mockcmms.db) since we cannot safely determine if they were created by
    tests or are legitimate production databases.

    The test isolation tests (test_db_isolation_proof.py) will catch if tests are
    incorrectly creating production databases.
    """
    root = Path(project_root)
    apps_dir = root / "apps"

    # E2E databases to clean up - these are ALWAYS test artifacts
    e2e_dbs = [
        root / "instance" / "mockcmms_e2e.db",
        apps_dir / "planning" / "instance" / "planning_e2e.db",
        apps_dir / "reporting" / "instance" / "reporting_e2e.db",
    ]

    for db_path in e2e_dbs:
        if db_path.exists():
            try:
                db_path.unlink()
            except PermissionError:
                pass  # File is locked, skip

    # Clean up empty instance directories (but only if truly empty)
    instance_dirs = [
        apps_dir / "planning" / "instance",
        apps_dir / "reporting" / "instance",
    ]
    for instance_dir in instance_dirs:
        try:
            if instance_dir.exists() and not any(instance_dir.iterdir()):
                instance_dir.rmdir()
        except (OSError, PermissionError):
            pass


@pytest.fixture(scope="session", autouse=True)
def cleanup_databases_after_tests():
    """Session-scoped fixture that cleans up test databases after all tests."""
    yield  # Run all tests first
    _cleanup_test_databases()


@pytest.fixture(scope="function")
def app():
    """Create and configure a Flask app instance for testing.

    Uses an in-memory SQLite database that is created fresh for each test
    and destroyed after the test completes.

    Properly manages database connections to prevent ResourceWarning about
    unclosed database connections during garbage collection.

    Yields:
        Flask: Configured Flask application in testing mode.
    """
    config_overrides = {
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SQLALCHEMY_BINDS": {
            "planning": "sqlite:///:memory:",  # In-memory for planning models
            "reporting": "sqlite:///:memory:",  # In-memory for reporting models
        },
        "PLANNING_ENABLED": True,  # Explicitly enable planning for tests
        "AUTO_SEED_DATABASE": False,  # Prevent seeding in tests
        "SERVER_NAME": "localhost.localdomain",  # Required for url_for to work
        # Ensure connections are properly recycled
        "SQLALCHEMY_ENGINE_OPTIONS": {
            "pool_pre_ping": True,
            "pool_recycle": 300,
        },
        "DB_INITIALIZED": True,  # Ensure db.create_all() is called in create_app
    }

    # Patch OS environment variables to ensure modules are enabled during
    # blueprint registration. This overrides the os.getenv checks in
    # app.py's _register_blueprints and ensures consistent testing
    # environment regardless of local .env files.
    env_vars = {"PLANNING_ENABLED": "True", "REPORTING_ENABLED": "True"}
    with patch.dict(os.environ, env_vars):
        test_app = create_app(config_overrides)

    with test_app.app_context():
        # db.create_all() is now called within create_app
        yield test_app

        # Proper cleanup sequence to prevent ResourceWarnings:
        # 1. Remove all scoped sessions (returns connections to pool)
        db.session.remove()

        # 2. Drop all tables (cleanup)
        db.drop_all()

        # 3. Dispose of all engines (including binds)
        # to ensure SQLite connections are closed
        for engine in db.engines.values():
            if hasattr(engine, "pool"):
                engine.pool.dispose()
            engine.dispose()

        # 4. Dispose of the main engine
        if hasattr(db.engine, "pool"):
            db.engine.pool.dispose()
        db.engine.dispose()


@pytest.fixture(scope="function")
def client(app):
    """Provide a test client for making HTTP requests.

    Args:
        app: Flask application fixture

    Returns:
        FlaskClient: Test client for the application
    """
    return app.test_client()


@pytest.fixture(scope="function")
def runner(app):
    """Provide a test CLI runner for Click commands.

    Args:
        app: Flask application fixture

    Returns:
        FlaskCliRunner: CLI test runner
    """
    return app.test_cli_runner()


@pytest.fixture(scope="function")
def db_session(app):
    """Provide a database session with automatic rollback.

    This fixture ensures that any database changes made during a test
    are rolled back after the test completes, maintaining test isolation.

    Args:
        app: Flask application fixture

    Yields:
        Session: SQLAlchemy database session
    """
    with app.app_context():
        yield db.session


@pytest.fixture(scope="function")
def sample_role(app):
    """Create a sample role for testing.

    Args:
        app: Flask application fixture

    Returns:
        Role: A test role with name 'Technician'
    """
    with app.app_context():
        role = Role(name="Technician", description="Maintenance technician role")
        db.session.add(role)
        db.session.commit()
        return role


@pytest.fixture(scope="function")
def sample_user(app, sample_role):
    """Create a sample user for testing.

    Args:
        app: Flask application fixture
        sample_role: Role fixture

    Returns:
        User: A test user with credentials (username: testuser, password: testpass123)
    """
    with app.app_context():
        user = User(
            username="testuser",
            email="testuser@example.com",
            is_active=True,
            availability_status="Available",
        )
        user.set_password("testpass123")
        user.roles.append(sample_role)
        db.session.add(user)
        db.session.commit()

        # Refresh to get the ID
        db.session.refresh(user)
        return user


@pytest.fixture(scope="function")
def sample_admin_user(app):
    """Create a sample admin user for testing.

    Args:
        app: Flask application fixture

    Returns:
        User: A test admin user (username: admin, password: admin123)
    """
    with app.app_context():
        admin_role = Role(name="Admin", description="Administrator role")
        db.session.add(admin_role)

        admin = User(username="admin", email="admin@example.com", is_active=True)
        admin.set_password("admin123")
        admin.roles.append(admin_role)
        db.session.add(admin)
        db.session.commit()

        db.session.refresh(admin)
        return admin


@pytest.fixture(scope="function")
def sample_team(app):
    """Create a sample team for testing.

    Args:
        app: Flask application fixture

    Returns:
        Team: A test team with shift information
    """
    with app.app_context():
        team = Team(name="Alpha Team", shift_type="Early", rotation_pattern="Pattern 1")
        db.session.add(team)
        db.session.commit()

        db.session.refresh(team)
        return team


@pytest.fixture(scope="function")
def sample_skill(app):
    """Create a sample skill for testing.

    Args:
        app: Flask application fixture

    Returns:
        Skill: A test skill (e.g., 'Welding')
    """
    with app.app_context():
        skill = Skill(name="Welding")
        db.session.add(skill)
        db.session.commit()

        db.session.refresh(skill)
        return skill


@pytest.fixture(scope="function")
def sample_asset(app):
    """Create a sample asset for testing.

    Args:
        app: Flask application fixture

    Returns:
        Asset: A test asset with typical attributes
    """
    with app.app_context():
        asset = Asset(
            asset_code="TEST-001",
            name="Test Robot Arm",
            description="Robotic welding arm for testing",
            asset_type="robot",
            cost_center="assembly",
            status="Operational",
        )
        db.session.add(asset)
        db.session.commit()

        db.session.refresh(asset)
        return asset


@pytest.fixture(scope="function")
def sample_setting(app):
    """Create a sample setting for testing.

    Args:
        app: Flask application fixture

    Returns:
        Setting: A test setting record
    """
    with app.app_context():
        setting = Setting(
            category="asset_type",
            value="robot",
            display_name="Robot",
            sort_order=0,
            is_active=True,
            module="assets",
        )
        db.session.add(setting)
        db.session.commit()

        db.session.refresh(setting)
        return setting


@pytest.fixture(scope="function")
def sample_field_definition(app):
    """Create a sample field definition for testing."""
    with app.app_context():
        field_def = FieldDefinition(
            module="assets",
            field_key="asset_code",
            label="Asset Code",
            field_type="text",
            setting_category=None,
            sort_order=0,
            is_required=True,
            is_active=True,
        )
        db.session.add(field_def)
        db.session.commit()
        db.session.refresh(field_def)
        return field_def


@pytest.fixture(scope="function")
def sample_settings(app):
    """Create multiple settings across modules for testing.

    Args:
        app: Flask application fixture

    Returns:
        list: List of Setting objects
    """
    with app.app_context():
        settings = [
            Setting(
                category="asset_type",
                value="robot",
                display_name="Robot",
                sort_order=0,
                is_active=True,
                module="assets",
            ),
            Setting(
                category="asset_type",
                value="line",
                display_name="Line",
                sort_order=1,
                is_active=True,
                module="assets",
            ),
            Setting(
                category="cost_center",
                value="paint",
                display_name="Paint",
                sort_order=0,
                is_active=True,
                module="assets",
            ),
            Setting(
                category="priority",
                value="High",
                display_name="High",
                sort_order=0,
                is_active=True,
                module="maintenance_orders",
            ),
            Setting(
                category="priority",
                value="Low",
                display_name="Low",
                sort_order=1,
                is_active=False,
                module="maintenance_orders",
            ),
        ]
        for s in settings:
            db.session.add(s)
        db.session.commit()

        for s in settings:
            db.session.refresh(s)
        return settings


@pytest.fixture(scope="function")
def sample_spare_part(app):
    """Create a sample spare part for testing.

    Args:
        app: Flask application fixture

    Returns:
        SparePart: A test spare part with inventory details
    """
    with app.app_context():
        spare_part = SparePart(
            description="Hydraulic Pump Model X500",
            manufacturer="ACME Corp",
            manufacturer_part_id="PUMP-X500",
            stock_quantity=10,
            location="Warehouse A, Shelf 3",
            min_quantity=2,
        )
        db.session.add(spare_part)
        db.session.commit()

        db.session.refresh(spare_part)
        return spare_part


@pytest.fixture(scope="function")
def sample_mo(app, sample_asset, sample_user):
    """Create a sample maintenance order for testing.

    Args:
        app: Flask application fixture
        sample_asset: Asset fixture
        sample_user: User fixture

    Returns:
        MaintenanceOrder: A test maintenance order
    """
    with app.app_context():
        mo = MaintenanceOrder(
            asset_id=sample_asset.id,
            description="Routine maintenance check",
            order_type="PM",
            status="Open",
            priority="Medium",
            due_date=datetime.now(timezone.utc) + timedelta(days=7),
            estimated_completion_time=120,  # 2 hours
            labour_count=1,
            created_by=sample_user.id,
        )
        db.session.add(mo)
        db.session.commit()

        db.session.refresh(mo)
        return mo


@pytest.fixture(scope="function")
def auth_client(client, logged_in_user):
    """Provide an authenticated test client.

    This fixture creates a test client that is already logged in with
    the sample_user credentials, allowing tests to bypass authentication.

    Args:
        client: Test client fixture
        logged_in_user: User fixture (already logged in)

    Returns:
        FlaskClient: Authenticated test client
    """
    return client


@pytest.fixture(scope="function")
def multiple_assets(app):
    """Create multiple assets for testing list operations.

    Args:
        app: Flask application fixture

    Returns:
        list: List of 3 Asset objects
    """
    with app.app_context():
        assets = [
            Asset(
                asset_code="ROBOT-001",
                name="Welding Robot 1",
                asset_type="robot",
                cost_center="assembly",
                status="Operational",
            ),
            Asset(
                asset_code="ROBOT-002",
                name="Welding Robot 2",
                asset_type="robot",
                cost_center="assembly",
                status="Down",
            ),
            Asset(
                asset_code="PRESS-001",
                name="Hydraulic Press",
                asset_type="tooling",
                cost_center="biw",
                status="Operational",
            ),
        ]
        for asset in assets:
            db.session.add(asset)
        db.session.commit()

        for asset in assets:
            db.session.refresh(asset)
        return assets


@pytest.fixture(scope="function")
def multiple_mos(app, multiple_assets, sample_user):
    """Create multiple maintenance orders for testing list operations.

    Args:
        app: Flask application fixture
        multiple_assets: Multiple assets fixture
        sample_user: User fixture

    Returns:
        list: List of MaintenanceOrder objects
    """
    with app.app_context():
        mos = [
            MaintenanceOrder(
                asset_id=multiple_assets[0].id,
                description="Daily inspection",
                order_type="PM",
                status="Open",
                priority="Low",
                created_by=sample_user.id,
            ),
            MaintenanceOrder(
                asset_id=multiple_assets[1].id,
                description="Emergency repair",
                order_type="reactive",
                status="In Progress",
                priority="Critical",
                created_by=sample_user.id,
            ),
            MaintenanceOrder(
                asset_id=multiple_assets[2].id,
                description="Scheduled replacement",
                order_type="corrective",
                status="Completed",
                priority="Medium",
                created_by=sample_user.id,
            ),
        ]
        for mo in mos:
            db.session.add(mo)
        db.session.commit()

        for mo in mos:
            db.session.refresh(mo)
        return mos


@pytest.fixture(scope="function")
def logged_in_user(client, sample_user):
    """Create a logged-in user session for testing authenticated endpoints.

    Args:
        client: Flask test client
        sample_user: User fixture

    Returns:
        User: The logged-in user
    """
    with client.session_transaction() as sess:
        sess["user_id"] = sample_user.id
        sess["username"] = sample_user.username
        # Set last_active timestamp to prevent immediate session expiration
        sess["last_active"] = datetime.now(timezone.utc).timestamp()
    return sample_user


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_artifacts():
    """Clean up test database files after entire test session completes.

    IMPORTANT: Only clean up TEST database files, never production data.
    The mockcmms.db and planning.db are production databases and must
    NEVER be deleted by tests.

    Also runs explicit garbage collection to ensure all SQLite connections
    are properly closed before pytest checks for resource leaks.
    """
    yield

    # Force garbage collection to clean up any remaining SQLite connections
    import gc

    gc.collect()

    # Define test database files to clean up (E2E and test DBs only)
    instance_dir = os.path.join(project_root, "instance")
    planning_instance_dir = os.path.join(project_root, "apps", "planning", "instance")
    reporting_instance_dir = os.path.join(project_root, "apps", "reporting", "instance")

    # Test DB files to clean (E2E and test DBs only)
    test_db_files = [
        os.path.join(instance_dir, "mockcmms_test.db"),
        os.path.join(instance_dir, "mockcmms_test.db-journal"),
        os.path.join(instance_dir, "mockcmms_e2e.db"),
        os.path.join(instance_dir, "mockcmms_e2e.db-journal"),
        # Explicitly target apps/planning/instance/planning_test.db
        os.path.join(planning_instance_dir, "planning_test.db"),
        os.path.join(planning_instance_dir, "planning_test.db-journal"),
        os.path.join(planning_instance_dir, "planning_e2e.db"),
        os.path.join(planning_instance_dir, "planning_e2e.db-journal"),
        os.path.join(planning_instance_dir, "testsDB.db"),
        os.path.join(planning_instance_dir, "testsDB.db-journal"),
    ]

    import time

    def force_delete_file(filepath):
        if not os.path.exists(filepath):
            return

        # Try up to 5 times
        for i in range(5):
            try:
                os.remove(filepath)
                return
            except (PermissionError, OSError):
                # Force GC and wait
                gc.collect()
                time.sleep(0.2 * (i + 1))

        # Final attempt warning
        if os.path.exists(filepath):
            print(f"WARNING: Failed to delete test artifact: {filepath}")

    # Clean up Files
    for db_file in test_db_files:
        force_delete_file(db_file)

    # Remove instance directories ONLY if they're empty
    # This ensures we never delete directories with production DBs
    # We do a recursive check to handle nested subdirectories.
    for dir_path in [instance_dir, planning_instance_dir, reporting_instance_dir]:
        if os.path.exists(dir_path):
            try:
                # Walk bottom-up to remove empty leaf directories
                for root, dirs, files in os.walk(dir_path, topdown=False):
                    for name in dirs:
                        full_path = os.path.join(root, name)
                        try:
                            if not os.listdir(full_path):
                                os.rmdir(full_path)
                        except (OSError, PermissionError):
                            pass

                # Finally try to remove the root dir itself if empty
                if not os.listdir(dir_path):
                    os.rmdir(dir_path)
            except (OSError, PermissionError):
                pass


@pytest.fixture(autouse=True)
def ensure_clean_models():
    """Ensure database models are not Mocks before each test.

    This fixture detects if key SQLAlchemy models have been replaced by Mocks (test
    pollution) and reloads the modules to restore the real classes.
    """
    import sys
    import unittest.mock

    # We use a try-import because if the module isn't loaded yet, it can't be polluted
    if "src.services.db_utils" not in sys.modules:
        return

    import src.services.db_utils as db_utils_module

    # Check key models for pollution from unittest.mock
    affected_models = ["SparePart", "MaintenanceOrder", "Asset", "User"]
    reload_needed = False

    for model_name in affected_models:
        current_attr = getattr(db_utils_module, model_name, None)
        if current_attr and (
            isinstance(current_attr, unittest.mock.Mock)
            or isinstance(current_attr, unittest.mock.MagicMock)
            or hasattr(current_attr, "assert_called")
        ):
            reload_needed = True
            break

    if reload_needed:
        try:
            db_instance = db_utils_module.db
            real_models = {}

            if hasattr(db_instance.Model, "registry"):
                for mapper in db_instance.Model.registry.mappers:
                    model = mapper.class_
                    real_models[model.__name__] = model
            elif hasattr(db_instance.Model, "_decl_class_registry"):
                real_models = db_instance.Model._decl_class_registry

            for model_name in affected_models:
                current_attr = getattr(db_utils_module, model_name, None)
                if current_attr and (
                    isinstance(current_attr, unittest.mock.Mock)
                    or isinstance(current_attr, unittest.mock.MagicMock)
                    or hasattr(current_attr, "assert_called")
                ):
                    if model_name in real_models:
                        setattr(db_utils_module, model_name, real_models[model_name])
        except Exception:
            pass
    yield
