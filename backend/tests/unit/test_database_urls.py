"""Unit tests for Supabase/cloud PostgreSQL URL SSL normalization helpers."""

from app.core.database import build_async_database_config, build_sync_database_url


def test_async_url_converts_supabase_and_sslmode_cleanly():
    url, kwargs = build_async_database_config(
        "postgresql://postgres.proj:secret@aws-0-ap-northeast-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    assert url.startswith("postgresql+asyncpg://")
    assert "sslmode" not in url
    assert kwargs["ssl"] == "require"
    assert kwargs["timeout"] == 10
    assert kwargs["command_timeout"] == 15
    assert "statement_cache_size" not in kwargs


def test_async_url_disables_statement_cache_on_pgbouncer_6543():
    url, kwargs = build_async_database_config(
        "postgresql+asyncpg://postgres.proj:secret@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres"
    )
    assert url.startswith("postgresql+asyncpg://")
    assert kwargs["ssl"] == "require"
    assert kwargs["statement_cache_size"] == 0
    assert kwargs["timeout"] == 10
    assert kwargs["command_timeout"] == 15


def test_sync_url_converts_ssl_to_sslmode_for_psycopg2():
    sync_url = build_sync_database_url(
        "postgresql+asyncpg://postgres.proj:secret@aws-0-ap-northeast-1.pooler.supabase.com:5432/postgres?ssl=require"
    )
    assert sync_url.startswith("postgresql://")
    assert "sslmode=require" in sync_url
    assert "ssl=" not in sync_url
