from __future__ import annotations

import unittest
from unittest.mock import patch
from uuid import uuid4

from backend.auth import SessionUser
from backend.repository import AppRepository


class _Result:
    def __init__(self, *, rows=None, row=None):
        self.rows = rows or []
        self.row = row

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.row


class _Connection:
    def __init__(self, user_id):
        self.user_id = user_id
        self.queries = []

    def execute(self, query, params):
        self.queries.append((query, params))
        if "COUNT(*) OVER()" in query:
            return _Result(rows=[{
                "rank": 1,
                "user_id": self.user_id,
                "display_name": "测试玩家",
                "game_count": 1,
                "win_count": 1,
                "loss_count": 0,
                "draw_count": 0,
                "last_completed_at": None,
                "total_count": 1,
            }])
        return _Result(row={"rank": 1})


class _ConnectionContext:
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        return self.connection

    def __exit__(self, *_args):
        return False


class RepositoryRankingTests(unittest.TestCase):
    def test_ranking_counts_only_hard_games_and_treats_legacy_games_as_hard(self):
        user_id = uuid4()
        connection = _Connection(user_id)
        repository = AppRepository()
        user = SessionUser(str(uuid4()), "测试玩家")

        with patch("backend.repository.connect", return_value=_ConnectionContext(connection)), patch.object(
            repository, "_upsert_user", return_value={"id": user_id}
        ):
            rows, total, my_rank = repository.ranking(user, 1, 20)

        self.assertEqual((total, my_rank, rows[0]["win_count"]), (1, 1, 1))
        self.assertEqual(len(connection.queries), 2)
        for query, _params in connection.queries:
            self.assertIn("COALESCE(g.state->>'difficulty','hard')='hard'", query)


if __name__ == "__main__":
    unittest.main()
