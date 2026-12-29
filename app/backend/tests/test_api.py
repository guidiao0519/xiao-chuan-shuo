from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app import app
from backend.auth import (
    CreatedSession,
    InvalidCredentialsError,
    SessionUser,
    normalize_login_name,
    normalize_nickname,
    validate_password,
)
from backend.repository import AdminForbiddenError


USER_ID = uuid4()
VISIT_ID = uuid4()
TEST_SECRET = "test-session-secret-that-is-longer-than-32-characters"


class FakeAuthenticationService:
    def __init__(self):
        self.sessions = {}
        self.user = None

    def _session(self, user, recovery_code=None):
        token = f"token-{len(self.sessions) + 1}"
        self.sessions[token] = user
        self.user = user
        return CreatedSession(user, token, recovery_code)

    def create_guest(self, nickname):
        return self._session(SessionUser(str(USER_ID), normalize_nickname(nickname)))

    def register(self, login_name, password, nickname):
        validate_password(password)
        user = SessionUser(str(USER_ID), normalize_nickname(nickname), "account", normalize_login_name(login_name))
        return self._session(user, "AAAA-BBBB-CCCC-DDDD-EEEE-FFFF")

    def upgrade(self, user, login_name, password):
        validate_password(password)
        upgraded = SessionUser(user.user_id, user.display_name, "account", normalize_login_name(login_name), user.is_admin)
        for token, existing in list(self.sessions.items()):
            if existing.user_id == user.user_id:
                self.sessions[token] = upgraded
        self.user = upgraded
        return CreatedSession(upgraded, "", "AAAA-BBBB-CCCC-DDDD-EEEE-FFFF")

    def login(self, login_name, password):
        if normalize_login_name(login_name) != "traveler" or password != "password-123":
            raise InvalidCredentialsError("账号或密码不正确")
        return self._session(SessionUser(str(USER_ID), "旅行者", "account", "traveler"))

    def recover(self, login_name, recovery_code, new_password):
        if login_name != "traveler" or recovery_code != "OLD-CODE":
            raise InvalidCredentialsError("账号或恢复码不正确")
        validate_password(new_password)
        return self._session(SessionUser(str(USER_ID), "旅行者", "account", "traveler"), "NEW-CODE")

    def resolve(self, token):
        return self.sessions.get(token)

    def logout(self, token):
        self.sessions.pop(token, None)

    def authorize_admin(self, user, _token, password):
        if password != "administrator-test-password":
            from fastapi import HTTPException
            raise HTTPException(status_code=403, detail="管理员口令不正确")
        admin = SessionUser(user.user_id, user.display_name, user.account_type, user.login_name, True)
        for token, existing in list(self.sessions.items()):
            if existing.user_id == user.user_id:
                self.sessions[token] = admin
        return admin

    def change_nickname(self, user, nickname):
        updated = SessionUser(user.user_id, normalize_nickname(nickname), user.account_type, user.login_name, user.is_admin)
        return updated

    def change_password(self, _user, current_password, new_password, _token):
        if current_password != "password-123":
            raise InvalidCredentialsError("当前密码不正确")
        validate_password(new_password)

    def regenerate_recovery_code(self, _user, password):
        if password != "password-123":
            raise InvalidCredentialsError("密码不正确")
        return "NEXT-CODE"


class FakeRepository:
    def __init__(self):
        self.created_state = None

    def profile(self, user):
        return {
            "user_id": USER_ID,
            "display_name": user.display_name,
            "is_admin": user.is_admin,
        }

    def record_visit(self, _user, client_visit_id, entry_path):
        assert client_visit_id == "visit-one"
        assert entry_path == "/ranking"
        return {"counted": True, "visited_at": datetime(2026, 8, 18, tzinfo=timezone.utc)}

    def create_game(self, _user, state):
        self.created_state = state
        return "difficulty-game"

    def ranking(self, _user, page, limit):
        assert (page, limit) == (1, 20)
        return ([{
            "rank": 1,
            "user_id": USER_ID,
            "display_name": "旅行者",
            "game_count": 4,
            "win_count": 3,
            "loss_count": 1,
            "draw_count": 0,
        }], 1, 1)

    def admin_summary(self, user):
        if not user.is_admin:
            raise AdminForbiddenError(user.user_id)
        return {
            "user_count": 2,
            "visit_count": 5,
            "today_visit_count": 1,
            "active_user_count": 2,
            "completed_game_count": 4,
        }

    def admin_users(self, user, query, page, limit):
        if not user.is_admin:
            raise AdminForbiddenError(user.user_id)
        assert (query, page, limit) == ("旅行", 1, 20)
        return ([{
            "id": USER_ID,
            "display_name": "旅行者",
            "first_visit_at": datetime(2026, 8, 17, tzinfo=timezone.utc),
            "last_visit_at": datetime(2026, 8, 18, tzinfo=timezone.utc),
            "visit_count": 5,
            "game_count": 4,
            "win_count": 3,
        }], 1)

    def admin_user_visits(self, user, user_id, page, limit):
        if not user.is_admin:
            raise AdminForbiddenError(user.user_id)
        assert (user_id, page, limit) == (str(USER_ID), 1, 20)
        return ([{
            "id": VISIT_ID,
            "entry_path": "/ranking",
            "visited_at": datetime(2026, 8, 18, tzinfo=timezone.utc),
        }], 1)


class ApiContractTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(
            os.environ,
            {"SESSION_SECRET": TEST_SECRET, "ADMIN_PASSWORD": "administrator-test-password"},
        )
        self.environment.start()
        self.client = TestClient(app)
        self.repository = FakeRepository()
        self.repository_patch = patch("backend.app.repository", self.repository)
        self.repository_patch.start()
        self.auth_service = FakeAuthenticationService()
        self.auth_patch = patch("backend.auth.auth_service", self.auth_service)
        self.auth_patch.start()
        self.app_auth_patch = patch("backend.app.auth_service", self.auth_service)
        self.app_auth_patch.start()

    def tearDown(self):
        self.app_auth_patch.stop()
        self.auth_patch.stop()
        self.repository_patch.stop()
        self.environment.stop()

    def sign_in(self, nickname: str = "旅行者"):
        response = self.client.post("/api/session/guest", json={"nickname": nickname})
        self.assertEqual(response.status_code, 201)
        return response

    def test_missing_session_is_rejected(self):
        response = self.client.get("/api/me")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "请登录账号或使用游客身份进入")

    def test_guest_session_profile_visit_and_ranking_contract(self):
        session = self.sign_in("  旅行者  ")
        profile = self.client.get("/api/me")
        visit = self.client.post(
            "/api/visits",
            json={"clientVisitId": "visit-one", "entryPath": "/ranking"},
        )
        ranking = self.client.get("/api/ranking")

        self.assertEqual(session.json(), {
            "userId": str(USER_ID), "displayName": "旅行者", "accountType": "guest",
            "loginName": None, "isAdmin": False,
        })
        self.assertEqual(profile.json(), session.json())
        self.assertTrue(visit.json()["counted"])
        self.assertEqual(ranking.json()["items"][0]["winRate"], 0.75)
        self.assertEqual(ranking.json()["myRank"], 1)

    def test_nickname_validation(self):
        blank = self.client.post("/api/session/guest", json={"nickname": "   "})
        long_name = self.client.post("/api/session/guest", json={"nickname": "旅" * 21})
        control = self.client.post("/api/session/guest", json={"nickname": "旅\u0000行"})
        self.assertEqual(blank.status_code, 422)
        self.assertEqual(long_name.status_code, 422)
        self.assertEqual(control.status_code, 422)

    def test_create_game_requires_session_and_persists_difficulty(self):
        anonymous = self.client.post("/api/game/new", json={"difficulty": "easy"})
        self.assertEqual(anonymous.status_code, 401)
        self.sign_in()

        response = self.client.post("/api/game/new", json={"difficulty": "easy"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["gameId"], "difficulty-game")
        self.assertEqual(response.json()["game"]["difficulty"], "easy")
        self.assertEqual(self.repository.created_state["difficulty"], "easy")

        missing = self.client.post("/api/game/new", json={})
        invalid = self.client.post("/api/game/new", json={"difficulty": "normal"})
        self.assertEqual(missing.status_code, 422)
        self.assertEqual(invalid.status_code, 422)

    def test_admin_requires_password_and_server_session(self):
        self.sign_in()
        forbidden = self.client.get("/api/admin/summary")
        invalid = self.client.post("/api/admin/session", json={"password": "wrong"})
        granted = self.client.post(
            "/api/admin/session", json={"password": "administrator-test-password"}
        )
        summary = self.client.get("/api/admin/summary")
        users = self.client.get("/api/admin/users?query=旅行")
        visits = self.client.get(f"/api/admin/users/{USER_ID}/visits")

        self.assertEqual(forbidden.status_code, 403)
        self.assertEqual(invalid.status_code, 403)
        self.assertTrue(granted.json()["isAdmin"])
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(users.json()["items"][0]["winRate"], 0.75)
        self.assertEqual(visits.json()["items"][0]["entryPath"], "/ranking")

    def test_sign_out_invalidates_browser_session(self):
        self.sign_in()
        response = self.client.delete("/api/session")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_register_upgrade_login_and_recover_contracts(self):
        registered = self.client.post("/api/accounts", json={
            "loginName": "traveler", "password": "password-123", "nickname": "旅行者",
        })
        self.assertEqual(registered.status_code, 201)
        self.assertEqual(registered.json()["profile"]["accountType"], "account")
        self.assertTrue(registered.json()["recoveryCode"])

        self.client.delete("/api/session")
        logged_in = self.client.post("/api/session/login", json={
            "loginName": "TRAVELER", "password": "password-123",
        })
        self.assertEqual(logged_in.status_code, 200)
        self.assertEqual(logged_in.json()["loginName"], "traveler")
        invalid_login = self.client.post("/api/session/login", json={
            "loginName": "traveler", "password": "bad",
        })
        self.assertEqual(invalid_login.status_code, 401)
        self.assertEqual(invalid_login.json()["detail"], "账号或密码不正确")

        self.client.delete("/api/session")
        recovered = self.client.post("/api/session/recover", json={
            "loginName": "traveler", "recoveryCode": "OLD-CODE", "newPassword": "new-password-123",
        })
        self.assertEqual(recovered.status_code, 200)
        self.assertEqual(recovered.json()["recoveryCode"], "NEW-CODE")

        self.client.delete("/api/session")
        guest = self.sign_in("旧游客")
        original_user_id = guest.json()["userId"]
        upgraded = self.client.post("/api/accounts/upgrade", json={
            "loginName": "saved_guest", "password": "password-123",
        })
        self.assertEqual(upgraded.json()["profile"]["userId"], original_user_id)
        self.assertEqual(upgraded.json()["profile"]["accountType"], "account")

    def test_legacy_cookie_is_not_accepted(self):
        self.client.cookies.set("xcs_session", "legacy-signed-cookie")
        self.assertEqual(self.client.get("/api/me").status_code, 401)


class AccountValidationTests(unittest.TestCase):
    def test_normalizes_internal_whitespace(self):
        self.assertEqual(normalize_nickname("  小传说   玩家 "), "小传说 玩家")

    def test_normalizes_login_name_and_rejects_invalid_values(self):
        self.assertEqual(normalize_login_name(" Traveler_01 "), "traveler_01")
        for value in ("abc", "中文账号", "____", "has-dash"):
            with self.assertRaises(ValueError):
                normalize_login_name(value)


if __name__ == "__main__":
    unittest.main()
