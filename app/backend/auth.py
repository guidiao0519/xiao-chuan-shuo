from __future__ import annotations

import base64
import hashlib
import os
import re
import secrets
import unicodedata
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Cookie, HTTPException, Response
from psycopg.errors import UniqueViolation

from .db import connect


SESSION_COOKIE_NAME = "xcs_auth_session"
LEGACY_SESSION_COOKIE_NAME = "xcs_session"
DEFAULT_SESSION_IDLE_MAX_AGE = 60 * 60 * 24 * 90
DEFAULT_ADMIN_MAX_AGE = 60 * 60 * 2
LOGIN_NAME_PATTERN = re.compile(r"^[a-z0-9_]{4,20}$")
PASSWORD_HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


class AccountConflictError(ValueError):
    pass


class InvalidCredentialsError(ValueError):
    pass


class AccountRequiredError(ValueError):
    pass


@dataclass(frozen=True)
class SessionUser:
    user_id: str
    display_name: str
    account_type: str = "guest"
    login_name: str | None = None
    is_admin: bool = False


@dataclass(frozen=True)
class CreatedSession:
    user: SessionUser
    token: str
    recovery_code: str | None = None


def normalize_nickname(raw: str) -> str:
    nickname = " ".join(raw.strip().split())
    if not 1 <= len(nickname) <= 20:
        raise ValueError("昵称长度需要在 1 到 20 个字符之间")
    if any(unicodedata.category(char).startswith("C") for char in nickname):
        raise ValueError("昵称不能包含控制字符")
    return nickname


def normalize_login_name(raw: str) -> str:
    login_name = raw.strip().lower()
    if not LOGIN_NAME_PATTERN.fullmatch(login_name) or not any(
        char.isalnum() for char in login_name
    ):
        raise ValueError("账号需要为 4 到 20 位小写字母、数字或下划线")
    return login_name


def validate_password(raw: str) -> str:
    if not 8 <= len(raw) <= 128:
        raise ValueError("密码长度需要在 8 到 128 个字符之间")
    if any(unicodedata.category(char).startswith("C") for char in raw):
        raise ValueError("密码不能包含控制字符")
    return raw


def _session_idle_max_age() -> int:
    return int(
        os.environ.get("SESSION_IDLE_MAX_AGE", DEFAULT_SESSION_IDLE_MAX_AGE)
    )


def _admin_max_age() -> int:
    return int(os.environ.get("ADMIN_SESSION_MAX_AGE", DEFAULT_ADMIN_MAX_AGE))


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _normalize_recovery_code(code: str) -> str:
    return "".join(char for char in code.upper() if char.isalnum())


def _recovery_hash(code: str) -> str:
    return hashlib.sha256(_normalize_recovery_code(code).encode("ascii")).hexdigest()


def _new_recovery_code() -> str:
    raw = base64.b32encode(secrets.token_bytes(15)).decode("ascii").rstrip("=")
    return "-".join(raw[index : index + 4] for index in range(0, len(raw), 4))


def _new_session_token() -> str:
    return secrets.token_urlsafe(32)


class AuthenticationService:
    def create_guest(self, nickname: str) -> CreatedSession:
        user = SessionUser(str(uuid.uuid4()), normalize_nickname(nickname))
        with connect() as connection:
            connection.execute(
                """INSERT INTO app_users (id,display_name,account_type)
                   VALUES (%s,%s,'guest')""",
                (uuid.UUID(user.user_id), user.display_name),
            )
            token = self._create_session(connection, user.user_id)
        return CreatedSession(user, token)

    def register(self, login_name: str, password: str, nickname: str) -> CreatedSession:
        normalized_login = normalize_login_name(login_name)
        normalized_nickname = normalize_nickname(nickname)
        password_hash = PASSWORD_HASHER.hash(validate_password(password))
        recovery_code = _new_recovery_code()
        user = SessionUser(
            str(uuid.uuid4()), normalized_nickname, "account", normalized_login
        )
        try:
            with connect() as connection:
                connection.execute(
                    """INSERT INTO app_users (id,display_name,account_type)
                       VALUES (%s,%s,'account')""",
                    (uuid.UUID(user.user_id), user.display_name),
                )
                connection.execute(
                    """INSERT INTO account_credentials
                         (user_id,login_name,password_hash,recovery_code_hash)
                       VALUES (%s,%s,%s,%s)""",
                    (
                        uuid.UUID(user.user_id),
                        normalized_login,
                        password_hash,
                        _recovery_hash(recovery_code),
                    ),
                )
                token = self._create_session(connection, user.user_id)
        except UniqueViolation as error:
            raise AccountConflictError("该账号已被使用") from error
        return CreatedSession(user, token, recovery_code)

    def upgrade(
        self, user: SessionUser, login_name: str, password: str
    ) -> CreatedSession:
        if user.account_type != "guest":
            raise AccountRequiredError("当前身份已经是正式账号")
        normalized_login = normalize_login_name(login_name)
        password_hash = PASSWORD_HASHER.hash(validate_password(password))
        recovery_code = _new_recovery_code()
        try:
            with connect() as connection:
                result = connection.execute(
                    """UPDATE app_users SET account_type='account',updated_at=NOW()
                       WHERE id=%s AND account_type='guest'
                       RETURNING id""",
                    (uuid.UUID(user.user_id),),
                ).fetchone()
                if result is None:
                    raise AccountRequiredError("当前游客身份不存在或已经升级")
                connection.execute(
                    """INSERT INTO account_credentials
                         (user_id,login_name,password_hash,recovery_code_hash)
                       VALUES (%s,%s,%s,%s)""",
                    (
                        uuid.UUID(user.user_id),
                        normalized_login,
                        password_hash,
                        _recovery_hash(recovery_code),
                    ),
                )
        except UniqueViolation as error:
            raise AccountConflictError("该账号已被使用") from error
        return CreatedSession(
            replace(user, account_type="account", login_name=normalized_login),
            "",
            recovery_code,
        )

    def login(self, login_name: str, password: str) -> CreatedSession:
        try:
            normalized_login = normalize_login_name(login_name)
        except ValueError as error:
            raise InvalidCredentialsError("账号或密码不正确") from error
        with connect() as connection:
            row = connection.execute(
                """SELECT u.id,u.display_name,c.login_name,c.password_hash
                   FROM account_credentials c
                   JOIN app_users u ON u.id=c.user_id
                   WHERE c.login_name=%s""",
                (normalized_login,),
            ).fetchone()
            if row is None or not self._verify_password(row["password_hash"], password):
                raise InvalidCredentialsError("账号或密码不正确")
            token = self._create_session(connection, str(row["id"]))
        return CreatedSession(
            SessionUser(str(row["id"]), row["display_name"], "account", row["login_name"]),
            token,
        )

    def resolve(self, token: str) -> SessionUser | None:
        try:
            token_hash = _token_hash(token)
        except (UnicodeEncodeError, AttributeError):
            return None
        with connect() as connection:
            row = connection.execute(
                """SELECT u.id,u.display_name,u.account_type,c.login_name,
                          s.is_admin,s.admin_expires_at
                   FROM auth_sessions s
                   JOIN app_users u ON u.id=s.user_id
                   LEFT JOIN account_credentials c ON c.user_id=u.id
                   WHERE s.token_hash=%s AND s.revoked_at IS NULL
                     AND s.expires_at>NOW()""",
                (token_hash,),
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                """UPDATE auth_sessions
                   SET last_seen_at=NOW(),expires_at=NOW()+(%s * INTERVAL '1 second')
                   WHERE token_hash=%s""",
                (_session_idle_max_age(), token_hash),
            )
        admin_expires_at = row["admin_expires_at"]
        is_admin = bool(
            row["is_admin"]
            and admin_expires_at
            and admin_expires_at > datetime.now(timezone.utc)
        )
        return SessionUser(
            str(row["id"]),
            row["display_name"],
            row["account_type"],
            row["login_name"],
            is_admin,
        )

    def logout(self, token: str | None) -> None:
        if not token:
            return
        with connect() as connection:
            connection.execute(
                "UPDATE auth_sessions SET revoked_at=NOW() WHERE token_hash=%s",
                (_token_hash(token),),
            )

    def authorize_admin(self, user: SessionUser, token: str, password: str) -> SessionUser:
        expected = os.environ.get("ADMIN_PASSWORD", "")
        if len(expected) < 12:
            raise HTTPException(status_code=503, detail="管理后台尚未启用")
        if not secrets.compare_digest(password, expected):
            raise HTTPException(status_code=403, detail="管理员口令不正确")
        with connect() as connection:
            connection.execute(
                """UPDATE auth_sessions
                   SET is_admin=TRUE,
                       admin_expires_at=NOW()+(%s * INTERVAL '1 second')
                   WHERE token_hash=%s AND user_id=%s AND revoked_at IS NULL""",
                (_admin_max_age(), _token_hash(token), uuid.UUID(user.user_id)),
            )
        return replace(user, is_admin=True)

    def change_nickname(self, user: SessionUser, nickname: str) -> SessionUser:
        display_name = normalize_nickname(nickname)
        with connect() as connection:
            connection.execute(
                "UPDATE app_users SET display_name=%s,updated_at=NOW() WHERE id=%s",
                (display_name, uuid.UUID(user.user_id)),
            )
        return replace(user, display_name=display_name)

    def change_password(
        self, user: SessionUser, current_password: str, new_password: str, token: str
    ) -> None:
        if user.account_type != "account":
            raise AccountRequiredError("游客需要先保存为账号")
        validate_password(new_password)
        with connect() as connection:
            row = connection.execute(
                "SELECT password_hash FROM account_credentials WHERE user_id=%s",
                (uuid.UUID(user.user_id),),
            ).fetchone()
            if row is None or not self._verify_password(
                row["password_hash"], current_password
            ):
                raise InvalidCredentialsError("当前密码不正确")
            connection.execute(
                """UPDATE account_credentials
                   SET password_hash=%s,password_updated_at=NOW()
                   WHERE user_id=%s""",
                (PASSWORD_HASHER.hash(new_password), uuid.UUID(user.user_id)),
            )
            connection.execute(
                """UPDATE auth_sessions SET revoked_at=NOW()
                   WHERE user_id=%s AND token_hash<>%s AND revoked_at IS NULL""",
                (uuid.UUID(user.user_id), _token_hash(token)),
            )

    def regenerate_recovery_code(
        self, user: SessionUser, password: str
    ) -> str:
        if user.account_type != "account":
            raise AccountRequiredError("游客需要先保存为账号")
        recovery_code = _new_recovery_code()
        with connect() as connection:
            row = connection.execute(
                "SELECT password_hash FROM account_credentials WHERE user_id=%s",
                (uuid.UUID(user.user_id),),
            ).fetchone()
            if row is None or not self._verify_password(row["password_hash"], password):
                raise InvalidCredentialsError("密码不正确")
            connection.execute(
                """UPDATE account_credentials SET recovery_code_hash=%s
                   WHERE user_id=%s""",
                (_recovery_hash(recovery_code), uuid.UUID(user.user_id)),
            )
        return recovery_code

    def recover(
        self, login_name: str, recovery_code: str, new_password: str
    ) -> CreatedSession:
        try:
            normalized_login = normalize_login_name(login_name)
            normalized_code = _normalize_recovery_code(recovery_code)
            validate_password(new_password)
        except ValueError as error:
            raise InvalidCredentialsError("账号或恢复码不正确") from error
        next_recovery_code = _new_recovery_code()
        with connect() as connection:
            row = connection.execute(
                """SELECT u.id,u.display_name,c.login_name,c.recovery_code_hash
                   FROM account_credentials c
                   JOIN app_users u ON u.id=c.user_id
                   WHERE c.login_name=%s""",
                (normalized_login,),
            ).fetchone()
            if row is None or not secrets.compare_digest(
                row["recovery_code_hash"], _recovery_hash(normalized_code)
            ):
                raise InvalidCredentialsError("账号或恢复码不正确")
            connection.execute(
                """UPDATE account_credentials
                   SET password_hash=%s,recovery_code_hash=%s,password_updated_at=NOW()
                   WHERE user_id=%s""",
                (
                    PASSWORD_HASHER.hash(new_password),
                    _recovery_hash(next_recovery_code),
                    row["id"],
                ),
            )
            connection.execute(
                """UPDATE auth_sessions SET revoked_at=NOW()
                   WHERE user_id=%s AND revoked_at IS NULL""",
                (row["id"],),
            )
            token = self._create_session(connection, str(row["id"]))
        return CreatedSession(
            SessionUser(str(row["id"]), row["display_name"], "account", row["login_name"]),
            token,
            next_recovery_code,
        )

    @staticmethod
    def _verify_password(password_hash: str, password: str) -> bool:
        try:
            return PASSWORD_HASHER.verify(password_hash, password)
        except (VerificationError, TypeError):
            return False

    @staticmethod
    def _create_session(connection, user_id: str) -> str:
        token = _new_session_token()
        connection.execute(
            """INSERT INTO auth_sessions (token_hash,user_id,expires_at)
               VALUES (%s,%s,NOW()+(%s * INTERVAL '1 second'))""",
            (_token_hash(token), uuid.UUID(user_id), _session_idle_max_age()),
        )
        return token


auth_service = AuthenticationService()


def current_session_user(
    response: Response,
    session_token: str | None = Cookie(None, alias=SESSION_COOKIE_NAME),
) -> SessionUser:
    user = auth_service.resolve(session_token) if session_token else None
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="请登录账号或使用游客身份进入",
            headers={"Cache-Control": "no-store"},
        )
    set_session_cookie(response, session_token)
    return user


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=_session_idle_max_age(),
        httponly=True,
        secure=os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true",
        samesite="lax",
        path="/",
    )
    response.delete_cookie(LEGACY_SESSION_COOKIE_NAME, path="/", samesite="lax")


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE_NAME, path="/", samesite="lax")
    response.delete_cookie(LEGACY_SESSION_COOKIE_NAME, path="/", samesite="lax")
