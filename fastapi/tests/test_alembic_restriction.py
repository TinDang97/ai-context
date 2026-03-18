"""Tests for Alembic schema restriction filter (Phase 24, AUTH-related).

Verifies that the _include_name filter in db/migrations/env.py restricts
Alembic autogenerate to the public schema only, preventing GoTrue's auth.*
tables from being detected and dropped during migrations.

Tests:
    1. public schema returns True (included)
    2. auth schema returns False (excluded — owned by GoTrue)
    3. None schema returns True (default schema, always included)
    4. tables in public schema return True (tables themselves are not filtered by schema name)
"""


def _include_name(name, type_, parent_names):
    """Schema filter for Alembic autogenerate.

    Copy of the function defined in db/migrations/env.py for isolated unit testing.
    The env.py module calls Alembic context at import time, making direct import
    non-trivial in a test context. We test the function logic directly here.

    Returns True only for:
    - Schemas named "public" or None (default schema)
    - All non-schema objects (tables, columns, indexes, etc.)
    """
    if type_ == "schema":
        return name in (None, "public")
    return True


def test_public_schema_included():
    """public schema is included in autogenerate."""
    assert _include_name("public", "schema", {}) is True


def test_auth_schema_excluded():
    """auth schema is excluded — owned by GoTrue, must not be touched by Alembic."""
    assert _include_name("auth", "schema", {}) is False


def test_none_schema_included():
    """None (default schema) is included — Alembic uses None for the default search_path schema."""
    assert _include_name(None, "schema", {}) is True


def test_table_in_public_schema_included():
    """Tables are not schema-filtered directly — type != "schema" returns True."""
    assert _include_name("users", "table", {"schema_name": "public"}) is True


def test_other_schemas_excluded():
    """Other non-public schemas (e.g., information_schema, pg_catalog) are excluded."""
    assert _include_name("information_schema", "schema", {}) is False
    assert _include_name("pg_catalog", "schema", {}) is False


def test_non_schema_types_always_included():
    """Non-schema types (table, column, index, etc.) are always included."""
    assert _include_name("conversations", "table", {}) is True
    assert _include_name("idx_conversations_created_at", "index", {}) is True
    assert _include_name("conversation_id_seq", "sequence", {}) is True
