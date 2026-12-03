"""0001 + 0002 against the schema the Next.js app created (Postgres only)."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from .conftest import _fresh_postgres, migrate

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_POSTGRES_URL"), reason="set TEST_POSTGRES_URL to run"
)

LEGACY = Path(__file__).parent / "fixtures" / "drizzle_legacy.sql"


def _run(url: str, *sql: str) -> list:
    async def go() -> list:
        engine = create_async_engine(url)
        out = []
        async with engine.begin() as conn:
            for stmt in sql:
                res = await conn.execute(text(stmt))
                out.append(res.fetchall() if res.returns_rows else None)
        await engine.dispose()
        return out

    return asyncio.run(go())


def test_upgrade_keeps_existing_data():
    url = _fresh_postgres(os.environ["TEST_POSTGRES_URL"], "bugout_legacy_test")
    body = "\n".join(ln for ln in LEGACY.read_text().splitlines() if not ln.startswith("--"))
    statements = [stmt.strip() for stmt in body.split(";") if stmt.strip()]
    _run(url, *statements)

    migrate(url)

    landmarks, users, types, invite_tz = _run(
        url,
        "SELECT id, tenant_id, persona_id, kind, created_at FROM landmarks ORDER BY id",
        "SELECT email, role FROM users ORDER BY email",
        "SELECT typname FROM pg_type WHERE typname IN ('role', 'landmark_kind')",
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_name = 'invites' AND column_name = 'created_at'",
    )
    assert len(landmarks) == 3
    assert {(r.tenant_id, r.persona_id) for r in landmarks} == {("local", "default")}
    assert landmarks[0].created_at.tzinfo is not None
    assert landmarks[0].created_at.hour == 8  # naive values were read as UTC
    assert [(u.email, u.role) for u in users] == [
        ("lee@example.com", "member"),
        ("pat@example.com", "admin"),
    ]
    assert types == []
    assert invite_tz[0][0] == "timestamp with time zone"
