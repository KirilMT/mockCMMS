# tests/backend/functional/test_organization_api.py
"""Functional tests for the Organization reference-data API.

Covers the entity-backed endpoints surfaced in the Settings "Organization" tab: roles,
teams and satellite points. The underlying tables are the source of truth, so these
endpoints provide full CRUD with in-use deletion guards.
"""

import json
from unittest.mock import patch

from sqlalchemy.exc import SQLAlchemyError

from src.services.db_utils import Role, SatellitePoint, Team, User, db


def _post(client, url, payload):
    return client.post(url, data=json.dumps(payload), content_type="application/json")


def _put(client, url, payload):
    return client.put(url, data=json.dumps(payload), content_type="application/json")


def _make_user(username, **kwargs):
    user = User(username=username, email=f"{username}@example.com", **kwargs)
    user.set_password("pw12345")
    db.session.add(user)
    db.session.commit()
    return user


class TestRoleEndpoints:
    """Tests for /api/v1/roles write operations and guards."""

    def test_get_roles_lists_roles(self, client, app, sample_role):
        """GET returns the roles in the table."""
        with app.app_context():
            response = client.get("/api/v1/roles")
            assert response.status_code == 200
            names = [r["name"] for r in response.get_json()]
            assert "Technician" in names

    def test_create_role(self, client, app, logged_in_user):
        """POST creates a new role."""
        with app.app_context():
            response = _post(
                client, "/api/v1/roles", {"name": "Planner", "description": "Plans"}
            )
            assert response.status_code == 201
            data = response.get_json()
            assert data["name"] == "Planner"
            assert data["description"] == "Plans"

    def test_create_duplicate_role_returns_409(self, client, app, logged_in_user):
        """A duplicate role name is rejected."""
        with app.app_context():
            _post(client, "/api/v1/roles", {"name": "Planner"})
            response = _post(client, "/api/v1/roles", {"name": "Planner"})
            assert response.status_code == 409

    def test_create_role_missing_name_400(self, client, app, logged_in_user):
        """A missing name is rejected."""
        with app.app_context():
            response = _post(client, "/api/v1/roles", {"description": "x"})
            assert response.status_code == 400

    def test_create_role_requires_auth(self, client, app):
        """Creating a role requires authentication."""
        with app.app_context():
            response = _post(client, "/api/v1/roles", {"name": "NoAuth"})
            assert response.status_code == 401

    def test_update_role_renames(self, client, app, logged_in_user, sample_role):
        """PUT renames a role and edits its description."""
        with app.app_context():
            role_id = Role.query.filter_by(name="Technician").first().id
            response = _put(
                client,
                f"/api/v1/roles/{role_id}",
                {"name": "Senior Technician", "description": "Lead"},
            )
            assert response.status_code == 200
            data = response.get_json()
            assert data["name"] == "Senior Technician"
            assert data["description"] == "Lead"

    def test_update_role_description_only(
        self, client, app, logged_in_user, sample_role
    ):
        """PUT may update only the description (name omitted)."""
        with app.app_context():
            role = Role.query.filter_by(name="Technician").first()
            response = _put(
                client, f"/api/v1/roles/{role.id}", {"description": "Updated"}
            )
            assert response.status_code == 200
            assert response.get_json()["name"] == "Technician"
            assert response.get_json()["description"] == "Updated"

    def test_update_role_empty_name_400(self, client, app, logged_in_user, sample_role):
        """A blank name is rejected."""
        with app.app_context():
            role = Role.query.filter_by(name="Technician").first()
            response = _put(client, f"/api/v1/roles/{role.id}", {"name": "   "})
            assert response.status_code == 400

    def test_update_role_duplicate_name_409(self, client, app, logged_in_user):
        """Renaming onto another role's name is rejected."""
        with app.app_context():
            _post(client, "/api/v1/roles", {"name": "Alpha"})
            _post(client, "/api/v1/roles", {"name": "Beta"})
            beta_id = Role.query.filter_by(name="Beta").first().id
            response = _put(client, f"/api/v1/roles/{beta_id}", {"name": "Alpha"})
            assert response.status_code == 409

    def test_update_role_invalid_body_400(
        self, client, app, logged_in_user, sample_role
    ):
        """An empty JSON body is rejected."""
        with app.app_context():
            role = Role.query.filter_by(name="Technician").first()
            response = client.put(f"/api/v1/roles/{role.id}", json={})
            assert response.status_code == 400

    def test_update_nonexistent_role_404(self, client, app, logged_in_user):
        """Updating a missing role returns 404."""
        with app.app_context():
            response = _put(client, "/api/v1/roles/99999", {"name": "Ghost"})
            assert response.status_code == 404

    def test_update_role_requires_auth(self, client, app, sample_role):
        """Updating a role requires authentication."""
        with app.app_context():
            role = Role.query.filter_by(name="Technician").first()
            response = _put(client, f"/api/v1/roles/{role.id}", {"name": "NoAuth"})
            assert response.status_code == 401

    def test_delete_unused_role(self, client, app, logged_in_user):
        """An unassigned role can be deleted."""
        with app.app_context():
            _post(client, "/api/v1/roles", {"name": "Temp"})
            role_id = Role.query.filter_by(name="Temp").first().id
            response = client.delete(f"/api/v1/roles/{role_id}")
            assert response.status_code == 200
            assert db.session.get(Role, role_id) is None

    def test_delete_role_in_use_409(self, client, app, logged_in_user, sample_role):
        """A role still assigned to a user cannot be deleted."""
        with app.app_context():
            role = Role.query.filter_by(name="Technician").first()
            response = client.delete(f"/api/v1/roles/{role.id}")
            assert response.status_code == 409
            assert "cannot be deleted" in response.get_json()["error"]
            assert db.session.get(Role, role.id) is not None

    def test_delete_nonexistent_role_404(self, client, app, logged_in_user):
        """Deleting a missing role returns 404."""
        with app.app_context():
            response = client.delete("/api/v1/roles/99999")
            assert response.status_code == 404

    def test_delete_role_requires_auth(self, client, app, sample_role):
        """Deleting a role requires authentication."""
        with app.app_context():
            role = Role.query.filter_by(name="Technician").first()
            response = client.delete(f"/api/v1/roles/{role.id}")
            assert response.status_code == 401

    def test_update_role_commit_failure_500(
        self, client, app, logged_in_user, sample_role
    ):
        """A commit failure on update surfaces a 500."""
        with app.app_context():
            role = Role.query.filter_by(name="Technician").first()
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=SQLAlchemyError("fail"),
            ):
                response = _put(client, f"/api/v1/roles/{role.id}", {"name": "Boom"})
                assert response.status_code == 500

    def test_delete_role_commit_failure_500(self, client, app, logged_in_user):
        """A commit failure on delete surfaces a 500."""
        with app.app_context():
            _post(client, "/api/v1/roles", {"name": "Doomed"})
            role_id = Role.query.filter_by(name="Doomed").first().id
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=SQLAlchemyError("fail"),
            ):
                response = client.delete(f"/api/v1/roles/{role_id}")
                assert response.status_code == 500


class TestTeamEndpoints:
    """Tests for /api/v1/teams CRUD and guards."""

    def test_get_teams(self, client, app):
        """GET returns a list."""
        with app.app_context():
            db.session.add(Team(name="Team A"))
            db.session.commit()
            response = client.get("/api/v1/teams")
            assert response.status_code == 200
            assert "Team A" in [t["name"] for t in response.get_json()]

    def test_create_team(self, client, app, logged_in_user):
        """POST creates a team."""
        with app.app_context():
            response = _post(client, "/api/v1/teams", {"name": "Red"})
            assert response.status_code == 201
            assert response.get_json()["name"] == "Red"

    def test_create_team_duplicate_409(self, client, app, logged_in_user):
        """Duplicate team names are rejected."""
        with app.app_context():
            _post(client, "/api/v1/teams", {"name": "Red"})
            response = _post(client, "/api/v1/teams", {"name": "Red"})
            assert response.status_code == 409

    def test_create_team_blank_name_400(self, client, app, logged_in_user):
        """A whitespace-only name is rejected."""
        with app.app_context():
            response = _post(client, "/api/v1/teams", {"name": "   "})
            assert response.status_code == 400

    def test_create_team_missing_name_400(self, client, app, logged_in_user):
        """A missing name is rejected."""
        with app.app_context():
            response = _post(client, "/api/v1/teams", {})
            assert response.status_code == 400

    def test_create_team_requires_auth(self, client, app):
        """Creating a team requires authentication."""
        with app.app_context():
            response = _post(client, "/api/v1/teams", {"name": "NoAuth"})
            assert response.status_code == 401

    def test_update_team_renames(self, client, app, logged_in_user):
        """PUT renames a team."""
        with app.app_context():
            _post(client, "/api/v1/teams", {"name": "Red"})
            team_id = Team.query.filter_by(name="Red").first().id
            response = _put(client, f"/api/v1/teams/{team_id}", {"name": "Blue"})
            assert response.status_code == 200
            assert response.get_json()["name"] == "Blue"

    def test_update_team_blank_name_400(self, client, app, logged_in_user):
        """A blank rename is rejected."""
        with app.app_context():
            _post(client, "/api/v1/teams", {"name": "Red"})
            team_id = Team.query.filter_by(name="Red").first().id
            response = _put(client, f"/api/v1/teams/{team_id}", {"name": " "})
            assert response.status_code == 400

    def test_update_team_duplicate_409(self, client, app, logged_in_user):
        """Renaming onto another team's name is rejected."""
        with app.app_context():
            _post(client, "/api/v1/teams", {"name": "Red"})
            _post(client, "/api/v1/teams", {"name": "Blue"})
            blue_id = Team.query.filter_by(name="Blue").first().id
            response = _put(client, f"/api/v1/teams/{blue_id}", {"name": "Red"})
            assert response.status_code == 409

    def test_update_team_invalid_body_400(self, client, app, logged_in_user):
        """An empty JSON body on update is rejected."""
        with app.app_context():
            _post(client, "/api/v1/teams", {"name": "Red"})
            team_id = Team.query.filter_by(name="Red").first().id
            response = client.put(f"/api/v1/teams/{team_id}", json={})
            assert response.status_code == 400

    def test_update_team_nonexistent_404(self, client, app, logged_in_user):
        """Updating a missing team returns 404."""
        with app.app_context():
            response = _put(client, "/api/v1/teams/99999", {"name": "Ghost"})
            assert response.status_code == 404

    def test_update_team_commit_failure_500(self, client, app, logged_in_user):
        """A commit failure on update surfaces a 500."""
        with app.app_context():
            _post(client, "/api/v1/teams", {"name": "Red"})
            team_id = Team.query.filter_by(name="Red").first().id
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=SQLAlchemyError("fail"),
            ):
                response = _put(client, f"/api/v1/teams/{team_id}", {"name": "Boom"})
                assert response.status_code == 500

    def test_delete_team_commit_failure_500(self, client, app, logged_in_user):
        """A commit failure on delete surfaces a 500."""
        with app.app_context():
            db.session.add(Team(name="Red"))
            db.session.commit()
            team_id = Team.query.filter_by(name="Red").first().id
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=SQLAlchemyError("fail"),
            ):
                response = client.delete(f"/api/v1/teams/{team_id}")
                assert response.status_code == 500

    def test_update_team_requires_auth(self, client, app):
        """Updating a team requires authentication."""
        with app.app_context():
            db.session.add(Team(name="Red"))
            db.session.commit()
            team_id = Team.query.filter_by(name="Red").first().id
            response = _put(client, f"/api/v1/teams/{team_id}", {"name": "X"})
            assert response.status_code == 401

    def test_delete_unused_team(self, client, app, logged_in_user):
        """An empty team can be deleted."""
        with app.app_context():
            _post(client, "/api/v1/teams", {"name": "Red"})
            team_id = Team.query.filter_by(name="Red").first().id
            response = client.delete(f"/api/v1/teams/{team_id}")
            assert response.status_code == 200
            assert db.session.get(Team, team_id) is None

    def test_delete_team_in_use_409(self, client, app, logged_in_user):
        """A team with members cannot be deleted."""
        with app.app_context():
            db.session.add(Team(name="Red"))
            db.session.commit()
            team = Team.query.filter_by(name="Red").first()
            _make_user("member1", team_id=team.id)
            response = client.delete(f"/api/v1/teams/{team.id}")
            assert response.status_code == 409
            assert "cannot be deleted" in response.get_json()["error"]

    def test_delete_team_nonexistent_404(self, client, app, logged_in_user):
        """Deleting a missing team returns 404."""
        with app.app_context():
            response = client.delete("/api/v1/teams/99999")
            assert response.status_code == 404

    def test_delete_team_requires_auth(self, client, app):
        """Deleting a team requires authentication."""
        with app.app_context():
            db.session.add(Team(name="Red"))
            db.session.commit()
            team_id = Team.query.filter_by(name="Red").first().id
            response = client.delete(f"/api/v1/teams/{team_id}")
            assert response.status_code == 401

    def test_create_team_commit_failure_500(self, client, app, logged_in_user):
        """A commit failure on create surfaces a 500."""
        with app.app_context():
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=SQLAlchemyError("fail"),
            ):
                response = _post(client, "/api/v1/teams", {"name": "Boom"})
                assert response.status_code == 500


class TestSatellitePointEndpoints:
    """Tests for /api/v1/satellite-points CRUD and guards."""

    def test_get_satellite_points(self, client, app):
        """GET returns a list."""
        with app.app_context():
            db.session.add(SatellitePoint(name="North"))
            db.session.commit()
            response = client.get("/api/v1/satellite-points")
            assert response.status_code == 200
            assert "North" in [p["name"] for p in response.get_json()]

    def test_create_satellite_point(self, client, app, logged_in_user):
        """POST creates a satellite point."""
        with app.app_context():
            response = _post(client, "/api/v1/satellite-points", {"name": "North"})
            assert response.status_code == 201
            assert response.get_json()["name"] == "North"

    def test_create_satellite_point_duplicate_409(self, client, app, logged_in_user):
        """Duplicate names are rejected."""
        with app.app_context():
            _post(client, "/api/v1/satellite-points", {"name": "North"})
            response = _post(client, "/api/v1/satellite-points", {"name": "North"})
            assert response.status_code == 409

    def test_create_satellite_point_blank_name_400(self, client, app, logged_in_user):
        """A whitespace-only name is rejected."""
        with app.app_context():
            response = _post(client, "/api/v1/satellite-points", {"name": "  "})
            assert response.status_code == 400

    def test_create_satellite_point_missing_name_400(self, client, app, logged_in_user):
        """A missing name is rejected."""
        with app.app_context():
            response = _post(client, "/api/v1/satellite-points", {})
            assert response.status_code == 400

    def test_create_satellite_point_commit_failure_500(
        self, client, app, logged_in_user
    ):
        """A commit failure on create surfaces a 500."""
        with app.app_context():
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=SQLAlchemyError("fail"),
            ):
                response = _post(client, "/api/v1/satellite-points", {"name": "Boom"})
                assert response.status_code == 500

    def test_create_satellite_point_requires_auth(self, client, app):
        """Creating a satellite point requires authentication."""
        with app.app_context():
            response = _post(client, "/api/v1/satellite-points", {"name": "NoAuth"})
            assert response.status_code == 401

    def test_update_satellite_point_renames(self, client, app, logged_in_user):
        """PUT renames a satellite point."""
        with app.app_context():
            _post(client, "/api/v1/satellite-points", {"name": "North"})
            point_id = SatellitePoint.query.filter_by(name="North").first().id
            response = _put(
                client, f"/api/v1/satellite-points/{point_id}", {"name": "South"}
            )
            assert response.status_code == 200
            assert response.get_json()["name"] == "South"

    def test_update_satellite_point_blank_name_400(self, client, app, logged_in_user):
        """A blank rename is rejected."""
        with app.app_context():
            _post(client, "/api/v1/satellite-points", {"name": "North"})
            point_id = SatellitePoint.query.filter_by(name="North").first().id
            response = _put(
                client, f"/api/v1/satellite-points/{point_id}", {"name": " "}
            )
            assert response.status_code == 400

    def test_update_satellite_point_duplicate_409(self, client, app, logged_in_user):
        """Renaming onto another point's name is rejected."""
        with app.app_context():
            _post(client, "/api/v1/satellite-points", {"name": "North"})
            _post(client, "/api/v1/satellite-points", {"name": "South"})
            south_id = SatellitePoint.query.filter_by(name="South").first().id
            response = _put(
                client, f"/api/v1/satellite-points/{south_id}", {"name": "North"}
            )
            assert response.status_code == 409

    def test_update_satellite_point_invalid_body_400(self, client, app, logged_in_user):
        """An empty JSON body on update is rejected."""
        with app.app_context():
            _post(client, "/api/v1/satellite-points", {"name": "North"})
            point_id = SatellitePoint.query.filter_by(name="North").first().id
            response = client.put(f"/api/v1/satellite-points/{point_id}", json={})
            assert response.status_code == 400

    def test_update_satellite_point_nonexistent_404(self, client, app, logged_in_user):
        """Updating a missing point returns 404."""
        with app.app_context():
            response = _put(client, "/api/v1/satellite-points/99999", {"name": "Ghost"})
            assert response.status_code == 404

    def test_delete_unused_satellite_point(self, client, app, logged_in_user):
        """An unassigned point can be deleted."""
        with app.app_context():
            _post(client, "/api/v1/satellite-points", {"name": "North"})
            point_id = SatellitePoint.query.filter_by(name="North").first().id
            response = client.delete(f"/api/v1/satellite-points/{point_id}")
            assert response.status_code == 200
            assert db.session.get(SatellitePoint, point_id) is None

    def test_delete_satellite_point_in_use_409(self, client, app, logged_in_user):
        """A point assigned to a user cannot be deleted."""
        with app.app_context():
            db.session.add(SatellitePoint(name="North"))
            db.session.commit()
            point = SatellitePoint.query.filter_by(name="North").first()
            _make_user("member2", satellite_point_id=point.id)
            response = client.delete(f"/api/v1/satellite-points/{point.id}")
            assert response.status_code == 409
            assert "cannot be deleted" in response.get_json()["error"]

    def test_delete_satellite_point_nonexistent_404(self, client, app, logged_in_user):
        """Deleting a missing point returns 404."""
        with app.app_context():
            response = client.delete("/api/v1/satellite-points/99999")
            assert response.status_code == 404

    def test_delete_satellite_point_commit_failure_500(
        self, client, app, logged_in_user
    ):
        """A commit failure on delete surfaces a 500."""
        with app.app_context():
            db.session.add(SatellitePoint(name="North"))
            db.session.commit()
            point_id = SatellitePoint.query.filter_by(name="North").first().id
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=SQLAlchemyError("fail"),
            ):
                response = client.delete(f"/api/v1/satellite-points/{point_id}")
                assert response.status_code == 500

    def test_delete_satellite_point_requires_auth(self, client, app):
        """Deleting a point requires authentication."""
        with app.app_context():
            db.session.add(SatellitePoint(name="North"))
            db.session.commit()
            point_id = SatellitePoint.query.filter_by(name="North").first().id
            response = client.delete(f"/api/v1/satellite-points/{point_id}")
            assert response.status_code == 401

    def test_update_satellite_point_commit_failure_500(
        self, client, app, logged_in_user
    ):
        """A commit failure on update surfaces a 500."""
        with app.app_context():
            _post(client, "/api/v1/satellite-points", {"name": "North"})
            point_id = SatellitePoint.query.filter_by(name="North").first().id
            with patch(
                "src.routes.api.db.session.commit",
                side_effect=SQLAlchemyError("fail"),
            ):
                response = _put(
                    client, f"/api/v1/satellite-points/{point_id}", {"name": "Boom"}
                )
                assert response.status_code == 500
