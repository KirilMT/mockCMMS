"""Simulation Service Module.

This module provides the DataSimulationService class for generating randomized mock data
for testing and demonstration purposes.
"""

import logging
import random
import uuid
from datetime import datetime, timedelta, timezone

from src.services.db_utils import (
    Asset,
    MaintenanceOrder,
    Role,
    SparePart,
    Team,
    User,
    db,
)
from src.services.settings_service import get_settings_for_category

logger = logging.getLogger(__name__)

# Team names are a simulation-only grouping with no managed Setting category, so
# they live here as the source list.
_TEAM_NAMES = ["Team A", "Team B", "Team C", "Team D"]

# Role names are managed as their own entity (the Role table is the source of
# truth). The simulator reuses existing roles and falls back to this list only
# when none are seeded yet.
_ROLE_NAMES = [
    "Admin",
    "Manager",
    "Supervisor",
    "Technician",
    "Planner",
    "Viewer",
    "Operator",
]

# Fallback option values per managed Setting category, mirroring the seed data
# in ``db_seeding._DEFAULT_SETTINGS``. Used only when a category has no active
# settings (for example on an unseeded database) so the simulator still produces
# realistic, valid records.
_FALLBACK_OPTIONS = {
    "asset_type": ["department", "location", "line", "station", "tooling", "robot"],
    "asset_status": ["Operational", "Under Maintenance", "Down", "Retired"],
    "cost_center": ["paint", "assembly", "biw"],
    "order_type": ["PM", "Reactive", "Corrective"],
    "mo_status": ["Open", "In Progress", "Scheduled", "Completed", "Cancelled"],
    "priority": ["Low", "Medium", "High", "Critical"],
    "frequency": ["daily", "weekly", "monthly", "quarterly", "yearly", "one-time"],
    "justification": [
        "Routine Schedule",
        "Operator Report",
        "Safety Inspection",
        "Efficiency Upgrade",
        "Breakdown Response",
        "Condition Monitoring",
    ],
    "manufacturer": [
        "Industrial Parts Co.",
        "Global Spares",
        "Tech Components Ltd.",
        "Precision Engineering",
        "Reliable Motors Inc.",
    ],
    "part_location": [
        "Warehouse A",
        "Warehouse B",
        "Shelf 1",
        "Shelf 2",
        "Bin 101",
        "Bin 202",
    ],
    "availability_status": [
        "Available",
        "Busy",
        "Sick",
        "Vacation",
        "Training",
        "On Call",
    ],
}


class DataSimulationService:
    """Service to generate random data for stress testing and demos."""

    @staticmethod
    def _random_option(category):
        """Return a random active option value for a managed Setting category.

        Reads from the ``Setting`` model (the single source of truth for managed
        dropdowns). Falls back to seed-equivalent defaults when the category has
        no active settings so simulation never produces empty values.
        """
        settings = get_settings_for_category(category)
        if settings:
            return random.choice([setting.value for setting in settings])
        fallback = _FALLBACK_OPTIONS.get(category)
        if fallback:
            return random.choice(fallback)
        return f"Default {category}"

    @staticmethod
    def generate_random_assets(count=10):
        """Generate random assets."""
        generated = []
        # Ensure prefixes available
        prefixes = ["PUMP", "MOTOR", "CONV", "ROBOT", "PRESS", "DRILL"]

        for _ in range(count):
            prefix = random.choice(prefixes)
            # Use short UUID for cleaner codes
            unique_id = uuid.uuid4().hex[:6].upper()
            asset_code = f"{prefix}-{unique_id}"

            asset_type = DataSimulationService._random_option("asset_type")
            status = DataSimulationService._random_option("asset_status")
            cost_center = DataSimulationService._random_option("cost_center")

            asset = Asset(
                name=f"Asset {asset_code}",
                asset_code=asset_code,
                description=f"Simulated {asset_type} {asset_code}",
                asset_type=asset_type,
                cost_center=cost_center,
                status=status,
            )
            db.session.add(asset)
            generated.append(asset)

        db.session.commit()
        return generated

    @staticmethod
    def generate_random_users(count=10):
        """Generate random users with various roles, teams, and availability."""
        # Ensure Teams exist
        team_names = _TEAM_NAMES

        teams = []
        for t_name in team_names:
            team = Team.query.filter_by(name=t_name).first()
            if not team:
                team = Team(name=t_name)
                db.session.add(team)
            teams.append(team)
        db.session.commit()

        generated = []
        for _ in range(count):
            uid = uuid.uuid4().hex[:8]
            username = f"user_{uid}"
            email = f"{username}@example.com"

            # Randomize Role, reusing existing roles (the Role table is the
            # source of truth) and seeding from the fallback names if empty.
            existing_roles = [role.name for role in Role.query.all()]
            role_name = random.choice(existing_roles or _ROLE_NAMES)
            role = Role.query.filter_by(name=role_name).first()
            if not role:
                role = Role(name=role_name, description=f"{role_name} Role")
                db.session.add(role)
                db.session.commit()  # Commit role creation immediately

            user = User(username=username, email=email)
            user.set_password("password123")
            user.roles.append(role)
            user.team = random.choice(teams)
            user.availability_status = DataSimulationService._random_option(
                "availability_status"
            )

            db.session.add(user)
            generated.append(user)

        db.session.commit()
        return generated

    @staticmethod
    def generate_random_orders(count=10):
        """Generate random maintenance orders for existing assets."""
        assets = Asset.query.all()
        technicians = (
            User.query.join(User.roles).filter(Role.name == "Technician").all()
        )
        teams = Team.query.all()

        if not assets:
            return []

        generated = []
        now = datetime.now(timezone.utc)

        for i in range(count):
            asset = random.choice(assets)
            mo_type = DataSimulationService._random_option("order_type")
            status = DataSimulationService._random_option("mo_status")
            priority = DataSimulationService._random_option("priority")
            frequency = DataSimulationService._random_option("frequency")
            justification = DataSimulationService._random_option("justification")

            # Create simulated dates
            created_delta = random.randint(1, 365)
            created_at = now - timedelta(days=created_delta)
            due_at = created_at + timedelta(days=random.randint(1, 30))

            schedule_name = f"{frequency} {mo_type} Plan"

            # Assignees Logic
            assignees = []

            # Every 100th order -> Assign Full Team (All users in that team)
            if (i + 1) % 100 == 0 and teams:
                team = random.choice(teams)
                assignees = team.users  # Assign ALL users in the team
            else:
                # Assign 1 to 3 random technicians if available
                # Note: We prefer technicians for work orders, but could be any user?
                # Keeping 'technicians' list for individual assignment to be realistic.
                if technicians:
                    k = random.randint(1, min(3, len(technicians)))
                    assignees = random.sample(technicians, k)

            labour_count = len(assignees)

            description = (
                f"Simulated {mo_type} for {asset.name} - Issue {uuid.uuid4().hex[:4]}"
            )

            mo = MaintenanceOrder(
                description=description,
                asset_id=asset.id,
                order_type=mo_type,
                status=status,
                priority=priority,
                due_date=due_at,
                created_at=created_at,
                estimated_completion_time=random.randint(30, 480),
                schedule_name=schedule_name,
                frequency=frequency,
                labour_count=labour_count,
                justification=justification,
                assignees=assignees,
            )
            db.session.add(mo)
            generated.append(mo)

        db.session.commit()
        return generated

    @staticmethod
    def generate_random_spare_parts(count=10):
        """Generate random spare parts."""
        generated = []
        for _ in range(count):
            uid = uuid.uuid4().hex[:6].upper()
            part_name = f"Part-{uid}"

            location = DataSimulationService._random_option("part_location")
            manufacturer = DataSimulationService._random_option("manufacturer")

            part = SparePart(
                description=f"Simulated Spare Part {part_name}",
                manufacturer=manufacturer,
                manufacturer_part_id=f"MFG-{uid}",
                stock_quantity=random.randint(0, 1000),
                min_quantity=random.randint(5, 50),
                location=location,
            )
            db.session.add(part)
            generated.append(part)

        db.session.commit()
        return generated
