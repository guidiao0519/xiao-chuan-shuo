from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Cookie, Depends, FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .auth import (
    SESSION_COOKIE_NAME,
    AccountConflictError,
    AccountRequiredError,
    InvalidCredentialsError,
    SessionUser,
    auth_service,
    clear_session_cookie,
    current_session_user,
    normalize_login_name,
    normalize_nickname,
    set_session_cookie,
    validate_password,
)
from .db import connect
from .game import GameError, apply_action, card_catalog, new_game, public_state, take_action_events
from .repository import (
    AdminForbiddenError,
    AppRepository,
    GameNotFoundError,
    GameVersionConflictError,
)

ROOT = Path(__file__).resolve().parent
FRONTEND_DIST = ROOT.parent / "frontend" / "dist"
INDEX_HTML = FRONTEND_DIST / "index.html"


def _response(game_id: str, state: dict, events: list[dict] | None = None) -> dict:
    return {
        "gameId": game_id,
        "game": public_state(state),
        "events": events or [],
    }


app = FastAPI(title="小传说·对决", version="1.0.0")
repository = AppRepository()


class ActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gameId: str = Field(min_length=1, max_length=100)
    version: int = Field(ge=0)
    action: dict[str, Any]


class CreateGameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    difficulty: Literal["easy", "hard"]


class VisitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    clientVisitId: str = Field(min_length=1, max_length=100)
    entryPath: str = Field(min_length=1, max_length=200)


class GuestSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nickname: str = Field(min_length=1, max_length=40)

    @field_validator("nickname")
    @classmethod
    def validate_nickname(cls, value: str) -> str:
        try:
            return normalize_nickname(value)
        except ValueError as error:
            raise ValueError(str(error)) from error


class AdminSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=200)


class AccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    loginName: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=200)

    @field_validator("loginName")
    @classmethod
    def validate_login_name(cls, value: str) -> str:
        try:
            return normalize_login_name(value)
        except ValueError as error:
            raise ValueError(str(error)) from error

    @field_validator("password")
    @classmethod
    def validate_account_password(cls, value: str) -> str:
        try:
            return validate_password(value)
        except ValueError as error:
            raise ValueError(str(error)) from error


class RegisterAccountRequest(AccountRequest):
    nickname: str = Field(min_length=1, max_length=40)

    @field_validator("nickname")
    @classmethod
    def validate_nickname(cls, value: str) -> str:
        try:
            return normalize_nickname(value)
        except ValueError as error:
            raise ValueError(str(error)) from error


class LoginAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    loginName: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=200)


class RecoverAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    loginName: str = Field(min_length=1, max_length=40)
    recoveryCode: str = Field(min_length=1, max_length=100)
    newPassword: str = Field(min_length=1, max_length=200)


class NicknameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nickname: str = Field(min_length=1, max_length=40)


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    currentPassword: str = Field(min_length=1, max_length=200)
    newPassword: str = Field(min_length=1, max_length=200)


class RecoveryCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=200)


def _profile(user: SessionUser) -> dict:
    return {
        "userId": user.user_id,
        "displayName": user.display_name,
        "accountType": user.account_type,
        "loginName": user.login_name,
        "isAdmin": user.is_admin,
    }


def _account_error(error: ValueError) -> HTTPException:
    if isinstance(error, AccountConflictError):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, AccountRequiredError):
        return HTTPException(status_code=409, detail=str(error))
    return HTTPException(status_code=401, detail=str(error))


@app.exception_handler(GameError)
def handle_game_error(_request, error: GameError) -> JSONResponse:
    return JSONResponse(
        {"error": error.code, "message": str(error), "details": error.details},
        status_code=409 if error.code == "confirmation_required" else 400,
    )


@app.exception_handler(AdminForbiddenError)
def handle_admin_forbidden(_request, _error: AdminForbiddenError) -> JSONResponse:
    return JSONResponse(
        {"error": "ADMIN_FORBIDDEN", "message": "当前账号没有管理后台权限"},
        status_code=403,
    )


@app.get("/health")
def health() -> dict:
    return {"ok": True, "service": "xiao-chuan-shuo"}


@app.get("/health/ready")
def readiness() -> dict:
    with connect() as connection:
        connection.execute("SELECT 1")
    return {"ok": True, "database": "ready"}


@app.post("/api/session/guest", status_code=201)
def create_guest_session(request: GuestSessionRequest, response: Response) -> dict:
    created = auth_service.create_guest(request.nickname)
    set_session_cookie(response, created.token)
    return _profile(created.user)


@app.post("/api/accounts", status_code=201)
def register_account(request: RegisterAccountRequest, response: Response) -> dict:
    try:
        created = auth_service.register(
            request.loginName, request.password, request.nickname
        )
    except (AccountConflictError, ValueError) as error:
        raise _account_error(error) from None
    set_session_cookie(response, created.token)
    return {"profile": _profile(created.user), "recoveryCode": created.recovery_code}


@app.post("/api/accounts/upgrade")
def upgrade_account(
    request: AccountRequest,
    user: SessionUser = Depends(current_session_user),
) -> dict:
    try:
        created = auth_service.upgrade(user, request.loginName, request.password)
    except (AccountConflictError, AccountRequiredError, ValueError) as error:
        raise _account_error(error) from None
    return {"profile": _profile(created.user), "recoveryCode": created.recovery_code}


@app.post("/api/session/login")
def login_account(request: LoginAccountRequest, response: Response) -> dict:
    try:
        created = auth_service.login(request.loginName, request.password)
    except InvalidCredentialsError as error:
        raise _account_error(error) from None
    set_session_cookie(response, created.token)
    return _profile(created.user)


@app.post("/api/session/recover")
def recover_account(request: RecoverAccountRequest, response: Response) -> dict:
    try:
        created = auth_service.recover(
            request.loginName, request.recoveryCode, request.newPassword
        )
    except (InvalidCredentialsError, ValueError) as error:
        raise _account_error(error) from None
    set_session_cookie(response, created.token)
    return {"profile": _profile(created.user), "recoveryCode": created.recovery_code}


@app.delete("/api/session", status_code=204, response_class=Response)
def delete_session(
    response: Response,
    session_token: str | None = Cookie(None, alias=SESSION_COOKIE_NAME),
) -> Response:
    auth_service.logout(session_token)
    clear_session_cookie(response)
    response.status_code = 204
    return response


@app.post("/api/admin/session")
def create_admin_session(
    request: AdminSessionRequest,
    response: Response,
    user: SessionUser = Depends(current_session_user),
    session_token: str = Cookie(..., alias=SESSION_COOKIE_NAME),
) -> dict:
    admin = auth_service.authorize_admin(user, session_token, request.password)
    set_session_cookie(response, session_token)
    return _profile(admin)


@app.patch("/api/account/profile")
def change_profile(
    request: NicknameRequest,
    user: SessionUser = Depends(current_session_user),
) -> dict:
    try:
        updated = auth_service.change_nickname(user, request.nickname)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return _profile(updated)


@app.post("/api/account/password", status_code=204, response_class=Response)
def change_password(
    request: ChangePasswordRequest,
    user: SessionUser = Depends(current_session_user),
    session_token: str = Cookie(..., alias=SESSION_COOKIE_NAME),
) -> Response:
    try:
        auth_service.change_password(
            user, request.currentPassword, request.newPassword, session_token
        )
    except (InvalidCredentialsError, AccountRequiredError, ValueError) as error:
        raise _account_error(error) from None
    return Response(status_code=204)


@app.post("/api/account/recovery-code")
def regenerate_recovery_code(
    request: RecoveryCodeRequest,
    user: SessionUser = Depends(current_session_user),
) -> dict:
    try:
        recovery_code = auth_service.regenerate_recovery_code(user, request.password)
    except (InvalidCredentialsError, AccountRequiredError) as error:
        raise _account_error(error) from None
    return {"recoveryCode": recovery_code}


@app.get("/api/cards")
def cards(_user: SessionUser = Depends(current_session_user)) -> dict:
    return {"cards": card_catalog()}


@app.get("/api/me")
def me(user: SessionUser = Depends(current_session_user)) -> dict:
    return _profile(user)


@app.post("/api/visits")
def record_visit(
    request: VisitRequest,
    user: SessionUser = Depends(current_session_user),
) -> dict:
    result = repository.record_visit(
        user, request.clientVisitId, request.entryPath
    )
    return {"counted": result["counted"], "visitedAt": result["visited_at"]}


@app.post("/api/game/new", status_code=201)
def create_game(
    request: CreateGameRequest,
    user: SessionUser = Depends(current_session_user),
) -> JSONResponse:
    state = new_game(difficulty=request.difficulty)
    events = take_action_events(state)
    game_id = repository.create_game(user, state)
    return JSONResponse(_response(game_id, state, events), status_code=201)


@app.post("/api/game/action")
def game_action(
    request: ActionRequest,
    user: SessionUser = Depends(current_session_user),
) -> JSONResponse:
    try:
        state, events = repository.update_game(
            user,
            request.gameId,
            request.version,
            lambda current: _apply_action(current, request.action),
        )
    except GameNotFoundError:
        raise HTTPException(status_code=404, detail="对局不存在或无权访问") from None
    except GameVersionConflictError:
        raise HTTPException(status_code=409, detail="对局状态已更新，请重试") from None
    return JSONResponse(_response(request.gameId, state, events))


def _apply_action(state: dict, action: dict) -> tuple[dict, list[dict]]:
    next_state = apply_action(state, action)
    return next_state, take_action_events(next_state)


@app.delete("/api/game/{game_id}", status_code=204, response_class=Response)
def clear_game(
    game_id: str,
    user: SessionUser = Depends(current_session_user),
) -> Response:
    try:
        repository.abandon_game(user, game_id)
    except GameNotFoundError:
        pass
    return Response(status_code=204)


@app.get("/api/ranking")
def ranking(
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    user: SessionUser = Depends(current_session_user),
) -> dict:
    rows, total, my_rank = repository.ranking(user, page, limit)
    return {
        "items": [
            {
                "rank": int(row["rank"]),
                "userId": str(row["user_id"]),
                "displayName": row["display_name"],
                "gameCount": int(row["game_count"]),
                "winCount": int(row["win_count"]),
                "lossCount": int(row["loss_count"]),
                "drawCount": int(row["draw_count"]),
                "winRate": round(int(row["win_count"]) / int(row["game_count"]), 4),
            }
            for row in rows
        ],
        "page": page,
        "limit": limit,
        "total": total,
        "myRank": my_rank,
    }


@app.get("/api/admin/me")
def admin_me(user: SessionUser = Depends(current_session_user)) -> dict:
    summary = repository.admin_summary(user)
    return {"displayName": user.display_name, "summary": summary}


@app.get("/api/admin/summary")
def admin_summary(user: SessionUser = Depends(current_session_user)) -> dict:
    summary = repository.admin_summary(user)
    return {
        "userCount": summary["user_count"],
        "visitCount": summary["visit_count"],
        "todayVisitCount": summary["today_visit_count"],
        "activeUserCount": summary["active_user_count"],
        "completedGameCount": summary["completed_game_count"],
    }


@app.get("/api/admin/users")
def admin_users(
    query: Annotated[str, Query(max_length=100)] = "",
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    user: SessionUser = Depends(current_session_user),
) -> dict:
    rows, total = repository.admin_users(user, query.strip(), page, limit)
    return {
        "items": [
            {
                "userId": str(row["id"]),
                "displayName": row["display_name"],
                "firstVisitAt": row["first_visit_at"],
                "lastVisitAt": row["last_visit_at"],
                "visitCount": int(row["visit_count"]),
                "gameCount": int(row["game_count"]),
                "winCount": int(row["win_count"]),
                "winRate": (
                    round(int(row["win_count"]) / int(row["game_count"]), 4)
                    if row["game_count"]
                    else 0
                ),
            }
            for row in rows
        ],
        "page": page,
        "limit": limit,
        "total": total,
    }


@app.get("/api/admin/users/{user_id}/visits")
def admin_user_visits(
    user_id: str,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    user: SessionUser = Depends(current_session_user),
) -> dict:
    try:
        rows, total = repository.admin_user_visits(user, user_id, page, limit)
    except LookupError:
        raise HTTPException(status_code=404, detail="用户不存在") from None
    return {
        "items": [
            {
                "visitId": str(row["id"]),
                "entryPath": row["entry_path"],
                "visitedAt": row["visited_at"],
            }
            for row in rows
        ],
        "page": page,
        "limit": limit,
        "total": total,
    }


if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets"), html=True), name="assets")


@app.get("/")
def index():
    if not INDEX_HTML.exists():
        return HTMLResponse("<h1>frontend/dist 不存在</h1><p>请先运行 prepack.sh 构建前端。</p>", status_code=503)
    return FileResponse(INDEX_HTML)


@app.get("/{full_path:path}")
def spa_fallback(full_path: str):
    if full_path.startswith("api/"):
        return JSONResponse({"error": "not found"}, status_code=404)
    real = FRONTEND_DIST / full_path
    if real.is_file():
        return FileResponse(real)
    if INDEX_HTML.exists():
        return FileResponse(INDEX_HTML)
    return JSONResponse({"error": "frontend/dist 未 build"}, status_code=503)
