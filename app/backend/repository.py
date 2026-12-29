from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any, TypeVar

from psycopg.types.json import Jsonb

from .auth import SessionUser
from .db import connect


class GameNotFoundError(LookupError):
    pass


class GameVersionConflictError(RuntimeError):
    pass


class AdminForbiddenError(PermissionError):
    pass


ResultT = TypeVar("ResultT")


def _uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (TypeError, ValueError) as error:
        raise GameNotFoundError(value) from error


class AppRepository:
    def profile(self, user: SessionUser) -> dict[str, Any]:
        with connect() as connection:
            app_user = self._upsert_user(connection, user)
            return {
                "user_id": app_user["id"],
                "display_name": app_user["display_name"],
                "is_admin": self._is_admin(connection, user),
            }

    def create_game(self, user: SessionUser, state: dict) -> str:
        game_id = uuid.uuid4()
        with connect() as connection:
            app_user = self._upsert_user(connection, user)
            connection.execute(
                """INSERT INTO game_sessions
                     (id,user_id,state,version,status,winner)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (
                    game_id,
                    app_user["id"],
                    Jsonb(state),
                    state["version"],
                    state["status"],
                    state["winner"],
                ),
            )
        return str(game_id)

    def update_game(
        self,
        user: SessionUser,
        game_id: str,
        expected_version: int,
        updater: Callable[[dict], tuple[dict, ResultT]],
    ) -> tuple[dict, ResultT]:
        parsed_game_id = _uuid(game_id)
        with connect() as connection:
            app_user = self._upsert_user(connection, user)
            row = connection.execute(
                """SELECT state,version
                   FROM game_sessions
                   WHERE id=%s AND user_id=%s AND status='playing'
                   FOR UPDATE""",
                (parsed_game_id, app_user["id"]),
            ).fetchone()
            if row is None:
                raise GameNotFoundError(game_id)
            if row["version"] != expected_version:
                raise GameVersionConflictError(game_id)

            next_state, result = updater(dict(row["state"]))
            is_finished = next_state["status"] == "finished"
            connection.execute(
                """UPDATE game_sessions
                   SET state=%s,version=%s,status=%s,winner=%s,updated_at=NOW(),
                       completed_at=CASE WHEN %s THEN COALESCE(completed_at,NOW()) ELSE completed_at END
                   WHERE id=%s""",
                (
                    Jsonb(next_state),
                    next_state["version"],
                    next_state["status"],
                    next_state["winner"],
                    is_finished,
                    parsed_game_id,
                ),
            )
            return next_state, result

    def abandon_game(self, user: SessionUser, game_id: str) -> None:
        parsed_game_id = _uuid(game_id)
        with connect() as connection:
            app_user = self._upsert_user(connection, user)
            connection.execute(
                """UPDATE game_sessions
                   SET status='abandoned',abandoned_at=NOW(),updated_at=NOW()
                   WHERE id=%s AND user_id=%s AND status='playing'""",
                (parsed_game_id, app_user["id"]),
            )

    def record_visit(
        self, user: SessionUser, client_visit_id: str, entry_path: str
    ) -> dict[str, Any]:
        with connect() as connection:
            app_user = self._upsert_user(connection, user)
            inserted = connection.execute(
                """INSERT INTO user_visit_events
                     (id,user_id,client_visit_id,entry_path)
                   VALUES (%s,%s,%s,%s)
                   ON CONFLICT (user_id,client_visit_id) DO NOTHING
                   RETURNING visited_at""",
                (uuid.uuid4(), app_user["id"], client_visit_id, entry_path),
            ).fetchone()
            visited_at = (
                inserted["visited_at"]
                if inserted is not None
                else connection.execute(
                    """SELECT visited_at FROM user_visit_events
                       WHERE user_id=%s AND client_visit_id=%s""",
                    (app_user["id"], client_visit_id),
                ).fetchone()["visited_at"]
            )
            return {"counted": inserted is not None, "visited_at": visited_at}

    def ranking(
        self, user: SessionUser, page: int, limit: int
    ) -> tuple[list[dict[str, Any]], int, int | None]:
        offset = (page - 1) * limit
        ranking_cte = """
          WITH stats AS (
            SELECT u.id AS user_id,u.display_name,
                   COUNT(g.id)::INTEGER AS game_count,
                   COUNT(g.id) FILTER (WHERE g.winner='player')::INTEGER AS win_count,
                   COUNT(g.id) FILTER (WHERE g.winner='ai')::INTEGER AS loss_count,
                   COUNT(g.id) FILTER (WHERE g.winner IS NULL)::INTEGER AS draw_count,
                   MAX(g.completed_at) AS last_completed_at
            FROM app_users u
            JOIN game_sessions g ON g.user_id=u.id
                                AND g.status='finished'
                                AND COALESCE(g.state->>'difficulty','hard')='hard'
            GROUP BY u.id,u.display_name
          ), ranked AS (
            SELECT *,
                   ROW_NUMBER() OVER (
                     ORDER BY win_count DESC,
                              win_count::NUMERIC / NULLIF(game_count,0) DESC,
                              game_count DESC,last_completed_at ASC,user_id ASC
                   )::INTEGER AS rank
            FROM stats
          )
        """
        with connect() as connection:
            app_user = self._upsert_user(connection, user)
            rows = connection.execute(
                ranking_cte
                + """SELECT *,COUNT(*) OVER()::INTEGER AS total_count
                     FROM ranked ORDER BY rank LIMIT %s OFFSET %s""",
                (limit, offset),
            ).fetchall()
            own = connection.execute(
                ranking_cte + "SELECT rank FROM ranked WHERE user_id=%s",
                (app_user["id"],),
            ).fetchone()
        total = int(rows[0]["total_count"]) if rows else 0
        items = [dict(row) for row in rows]
        for item in items:
            item.pop("total_count", None)
        return items, total, int(own["rank"]) if own else None

    def admin_summary(self, user: SessionUser) -> dict[str, int]:
        with connect() as connection:
            self._require_admin(connection, user)
            row = connection.execute(
                """SELECT
                     (SELECT COUNT(*)::INTEGER FROM app_users) AS user_count,
                     (SELECT COUNT(*)::INTEGER FROM user_visit_events) AS visit_count,
                     (SELECT COUNT(*)::INTEGER FROM user_visit_events
                       WHERE visited_at >= CURRENT_DATE) AS today_visit_count,
                     (SELECT COUNT(DISTINCT user_id)::INTEGER FROM user_visit_events
                       WHERE visited_at >= NOW() - INTERVAL '7 days') AS active_user_count,
                     (SELECT COUNT(*)::INTEGER FROM game_sessions
                       WHERE status='finished') AS completed_game_count"""
            ).fetchone()
        return dict(row)

    def admin_users(
        self, user: SessionUser, query: str, page: int, limit: int
    ) -> tuple[list[dict[str, Any]], int]:
        offset = (page - 1) * limit
        with connect() as connection:
            self._require_admin(connection, user)
            rows = connection.execute(
                """WITH visit_stats AS (
                     SELECT user_id,MIN(visited_at) AS first_visit_at,
                            MAX(visited_at) AS last_visit_at,
                            COUNT(*)::INTEGER AS visit_count
                     FROM user_visit_events GROUP BY user_id
                   ), game_stats AS (
                     SELECT user_id,
                            COUNT(*) FILTER (WHERE status='finished')::INTEGER AS game_count,
                            COUNT(*) FILTER (WHERE status='finished' AND winner='player')::INTEGER AS win_count
                     FROM game_sessions GROUP BY user_id
                   )
                   SELECT u.id,u.display_name,
                          v.first_visit_at,v.last_visit_at,COALESCE(v.visit_count,0) AS visit_count,
                          COALESCE(g.game_count,0) AS game_count,COALESCE(g.win_count,0) AS win_count,
                          COUNT(*) OVER()::INTEGER AS total_count
                   FROM app_users u
                   LEFT JOIN visit_stats v ON v.user_id=u.id
                   LEFT JOIN game_stats g ON g.user_id=u.id
                   WHERE %s='' OR POSITION(LOWER(%s) IN LOWER(u.display_name)) > 0
                   ORDER BY v.last_visit_at DESC NULLS LAST,u.updated_at DESC,u.id DESC
                   LIMIT %s OFFSET %s""",
                (query, query, limit, offset),
            ).fetchall()
        total = int(rows[0]["total_count"]) if rows else 0
        items = [dict(row) for row in rows]
        for item in items:
            item.pop("total_count", None)
        return items, total

    def admin_user_visits(
        self, user: SessionUser, user_id: str, page: int, limit: int
    ) -> tuple[list[dict[str, Any]], int]:
        try:
            parsed_user_id = uuid.UUID(user_id)
        except (TypeError, ValueError) as error:
            raise LookupError(user_id) from error
        offset = (page - 1) * limit
        with connect() as connection:
            self._require_admin(connection, user)
            rows = connection.execute(
                """SELECT id,entry_path,visited_at,
                          COUNT(*) OVER()::INTEGER AS total_count
                   FROM user_visit_events
                   WHERE user_id=%s
                   ORDER BY visited_at DESC,id DESC
                   LIMIT %s OFFSET %s""",
                (parsed_user_id, limit, offset),
            ).fetchall()
        total = int(rows[0]["total_count"]) if rows else 0
        items = [dict(row) for row in rows]
        for item in items:
            item.pop("total_count", None)
        return items, total

    @staticmethod
    def _upsert_user(connection, user: SessionUser) -> dict[str, Any]:
        row = connection.execute(
            "SELECT id,display_name FROM app_users WHERE id=%s",
            (uuid.UUID(user.user_id),),
        ).fetchone()
        if row is None:
            raise GameNotFoundError(user.user_id)
        return row

    @staticmethod
    def _is_admin(_connection, user: SessionUser) -> bool:
        return user.is_admin

    def _require_admin(self, connection, user: SessionUser) -> None:
        if not self._is_admin(connection, user):
            raise AdminForbiddenError(user.user_id)
