"""Regression tests for PostgreSQL-specific migration SQL.

The RBAC migration (0009) originally compared the native
``user_role`` enum column to a VARCHAR bind parameter, which
PostgreSQL rejects (``operator does not exist: user_role =
character varying``) even though SQLite accepts it. These tests
compile the migration's admin-role condition against the
PostgreSQL dialect and assert the enum is cast to TEXT.
"""

import importlib.util
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "0009_admin_rbac.py"
)


def _load_migration():
    spec = importlib.util.spec_from_file_location(
        "migration_0009_admin_rbac", MIGRATION_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_admin_role_condition_casts_enum_to_text_for_postgresql():
    migration = _load_migration()
    users = sa.table(
        "users",
        sa.column("id", sa.Integer),
        sa.column("role", sa.String),
    )
    statement = sa.select(users.c.id).where(
        migration._admin_role_condition(users)
    )
    compiled = str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "CAST(users.role AS TEXT) = 'ADMIN'" in compiled
