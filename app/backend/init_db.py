from __future__ import annotations

from db import connect


APP_USERS_DDL = """
CREATE TABLE IF NOT EXISTS app_users (
  id UUID PRIMARY KEY,
  display_name TEXT NOT NULL,
  account_type TEXT NOT NULL DEFAULT 'guest'
    CHECK (account_type IN ('guest', 'account')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""

DDL = """
CREATE TABLE IF NOT EXISTS game_sessions (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
  state JSONB NOT NULL,
  version INTEGER NOT NULL DEFAULT 0 CHECK (version >= 0),
  status TEXT NOT NULL CHECK (status IN ('playing', 'finished', 'abandoned')),
  winner TEXT CHECK (winner IN ('player', 'ai')),
  started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  completed_at TIMESTAMPTZ,
  abandoned_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_game_sessions_user_started
  ON game_sessions(user_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_game_sessions_finished_rank
  ON game_sessions(status, winner, completed_at DESC);

CREATE TABLE IF NOT EXISTS user_visit_events (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
  client_visit_id TEXT NOT NULL CHECK (char_length(client_visit_id) BETWEEN 1 AND 100),
  entry_path TEXT NOT NULL DEFAULT '/' CHECK (char_length(entry_path) BETWEEN 1 AND 200),
  visited_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(user_id, client_visit_id)
);

CREATE INDEX IF NOT EXISTS idx_user_visit_events_user_visited
  ON user_visit_events(user_id, visited_at DESC);
CREATE INDEX IF NOT EXISTS idx_user_visit_events_visited
  ON user_visit_events(visited_at DESC);

CREATE TABLE IF NOT EXISTS account_credentials (
  user_id UUID PRIMARY KEY REFERENCES app_users(id) ON DELETE CASCADE,
  login_name TEXT NOT NULL UNIQUE
    CHECK (login_name ~ '^[a-z0-9_]{4,20}$'),
  password_hash TEXT NOT NULL,
  recovery_code_hash TEXT NOT NULL,
  registered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  password_updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS auth_sessions (
  token_hash CHAR(64) PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  expires_at TIMESTAMPTZ NOT NULL,
  revoked_at TIMESTAMPTZ,
  is_admin BOOLEAN NOT NULL DEFAULT FALSE,
  admin_expires_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_auth_sessions_user
  ON auth_sessions(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_auth_sessions_expiry
  ON auth_sessions(expires_at) WHERE revoked_at IS NULL;

"""

ACCOUNT_MIGRATION_ID = "2026-08-31-account-v1-reset-test-data"


def migrate_account_schema(connection) -> None:
    connection.execute(
        """CREATE TABLE IF NOT EXISTS schema_migrations (
             migration_id TEXT PRIMARY KEY,
             applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
           )"""
    )
    applied = connection.execute(
        "SELECT 1 FROM schema_migrations WHERE migration_id=%s",
        (ACCOUNT_MIGRATION_ID,),
    ).fetchone()
    if applied is not None:
        return

    connection.execute(
        """ALTER TABLE app_users
             ADD COLUMN IF NOT EXISTS account_type TEXT NOT NULL DEFAULT 'guest'"""
    )
    connection.execute(
        """DO $$
           BEGIN
             IF NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conname='app_users_account_type_check'
                 AND conrelid='app_users'::regclass
             ) THEN
               ALTER TABLE app_users ADD CONSTRAINT app_users_account_type_check
                 CHECK (account_type IN ('guest','account'));
             END IF;
           END $$"""
    )
    connection.execute(DDL)
    # 账号体系尚未正式开放，首个账号版本明确重置全部测试身份与战绩。
    connection.execute(
        """TRUNCATE TABLE auth_sessions,account_credentials,
                 user_visit_events,game_sessions,app_users"""
    )
    connection.execute(
        "INSERT INTO schema_migrations (migration_id) VALUES (%s)",
        (ACCOUNT_MIGRATION_ID,),
    )


def main() -> None:
    with connect() as connection:
        connection.execute(APP_USERS_DDL)
        migrate_account_schema(connection)
        connection.execute(DDL)


if __name__ == "__main__":
    main()
