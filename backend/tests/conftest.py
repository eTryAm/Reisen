"""
Pytest configuration and fixtures.

Supports:
- Fast in-memory SQLite (`sqlite+aiosqlite:///:memory:`) with GeoAlchemy2/SpatiaLite
  DDL hooks and Shapely-backed spatial UDFs (`ST_GeomFromEWKT`, `ST_Contains`,
  `ST_Within`, `ST_IsValid`, `ST_AsGeoJSON`, `ST_SetSRID`, `ST_MakePoint`, etc.).
- Real PostgreSQL + PostGIS integration testing when `TEST_POSTGRES_URL` is set.
"""

import json
import os
from typing import Any, Optional

# Isolate tests from external mapping keys stored in local backend/.env
os.environ["GEOAPIFY_API_KEY"] = ""
os.environ["OPENROUTESERVICE_API_KEY"] = ""

from httpx import ASGITransport, AsyncClient
import pytest_asyncio
from shapely import wkb as shapely_wkb
from shapely import wkt as shapely_wkt
from shapely.geometry import Point, mapping
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401 — ensure all tables are registered on Base.metadata
from app.core.database import Base, get_db
from app.core.redis import get_redis
from app.main import app as fastapi_app

TEST_POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL")
TEST_DATABASE_URL = TEST_POSTGRES_URL or "sqlite+aiosqlite:///:memory:"


def _parse_geom(val: Any):
    """Parse WKB bytes, hex string, or EWKT/WKT string into a Shapely geometry."""
    if val is None:
        return None
    if isinstance(val, memoryview):
        val = bytes(val)
    if isinstance(val, (bytes, bytearray)):
        return shapely_wkb.loads(bytes(val))
    if isinstance(val, str):
        raw = val.strip()
        if raw.upper().startswith("SRID="):
            raw = raw.split(";", 1)[1]
        if raw.upper().startswith(("POINT", "POLYGON", "MULTIPOLYGON", "LINESTRING")):
            return shapely_wkt.loads(raw)
        return shapely_wkb.loads(bytes.fromhex(raw))
    return None


def _register_sqlite_spatial_hooks(dbapi_conn, _connection_record) -> None:
    """Register GeoAlchemy2 DDL stubs and Shapely-backed spatial UDFs on SQLite."""

    def _recover_geometry_column(_table_name, _col_name, _srid, _geom_type, _dim):
        return 1

    def _discard_geometry_column(_table_name, _col_name):
        return 1

    def _noop_spatial(*_args):
        return 1

    def _geom_from_ewkt(ewkt_str: Optional[str]) -> Optional[bytes]:
        geom = _parse_geom(ewkt_str)
        return shapely_wkb.dumps(geom) if geom is not None else None

    def _geom_from_ewkb(wkb_val: Any) -> Optional[bytes]:
        geom = _parse_geom(wkb_val)
        return shapely_wkb.dumps(geom) if geom is not None else None

    def _as_ewkb(val: Any) -> Optional[bytes]:
        if val is None:
            return None
        if isinstance(val, memoryview):
            return bytes(val)
        if isinstance(val, (bytes, bytearray)):
            return bytes(val)
        geom = _parse_geom(val)
        return shapely_wkb.dumps(geom) if geom is not None else None

    def _as_geojson(val: Any) -> Optional[str]:
        geom = _parse_geom(val)
        return json.dumps(mapping(geom)) if geom is not None else None

    def _make_point(lng: float, lat: float) -> bytes:
        return shapely_wkb.dumps(Point(float(lng), float(lat)))

    def _set_srid(geom_val: Any, _srid: int) -> Optional[bytes]:
        return _as_ewkb(geom_val)

    def _st_contains(g1: Any, g2: Any) -> int:
        a = _parse_geom(g1)
        b = _parse_geom(g2)
        if a is None or b is None:
            return 0
        return 1 if a.contains(b) else 0

    def _st_within(g1: Any, g2: Any) -> int:
        a = _parse_geom(g1)
        b = _parse_geom(g2)
        if a is None or b is None:
            return 0
        return 1 if a.within(b) else 0

    def _st_is_valid(g: Any) -> int:
        geom = _parse_geom(g)
        return 1 if (geom is not None and geom.is_valid) else 0

    # GeoAlchemy2 management DDL hooks
    dbapi_conn.create_function("RecoverGeometryColumn", 5, _recover_geometry_column)
    dbapi_conn.create_function("DiscardGeometryColumn", 2, _discard_geometry_column)
    dbapi_conn.create_function("CreateSpatialIndex", 2, _noop_spatial)
    dbapi_conn.create_function("DisableSpatialIndex", 2, _noop_spatial)
    dbapi_conn.create_function("CheckSpatialIndex", 2, _noop_spatial)

    # Spatial functions (both ST_* and SpatiaLite non-ST aliases)
    for name in ("ST_GeomFromEWKT", "GeomFromEWKT"):
        dbapi_conn.create_function(name, 1, _geom_from_ewkt)
    for name in ("ST_GeomFromEWKB", "GeomFromEWKB"):
        dbapi_conn.create_function(name, 1, _geom_from_ewkb)
    for name in ("ST_AsEWKB", "AsEWKB", "ST_AsBinary", "AsBinary"):
        dbapi_conn.create_function(name, 1, _as_ewkb)
    for name in ("ST_AsGeoJSON", "AsGeoJSON"):
        dbapi_conn.create_function(name, 1, _as_geojson)

    dbapi_conn.create_function("ST_MakePoint", 2, _make_point)
    dbapi_conn.create_function("ST_SetSRID", 2, _set_srid)
    dbapi_conn.create_function("ST_Contains", 2, _st_contains)
    dbapi_conn.create_function("ST_Within", 2, _st_within)
    dbapi_conn.create_function("ST_IsValid", 1, _st_is_valid)


@pytest_asyncio.fixture(scope="function")
async def test_db():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    if TEST_DATABASE_URL.startswith("sqlite"):
        event.listen(engine.sync_engine, "connect", _register_sqlite_spatial_hooks)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if TEST_DATABASE_URL.startswith("sqlite"):
            cols = (await conn.execute(text('PRAGMA table_info("service_zones")'))).fetchall()
            if not any(c[1] == "boundary" for c in cols):
                await conn.execute(text('ALTER TABLE "service_zones" ADD COLUMN "boundary" BLOB'))

    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with session_factory() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


class _FakePipeline:
    def __init__(self, redis: "FakeRedis"):
        self._redis = redis
        self._ops: list[tuple] = []

    def incr(self, key: str):
        self._ops.append(("incr", key))
        return self

    def expire(self, key: str, ttl: int):
        self._ops.append(("expire", key, ttl))
        return self

    async def execute(self):
        results = []
        for op in self._ops:
            if op[0] == "incr":
                results.append(await self._redis.incr(op[1]))
            elif op[0] == "expire":
                results.append(await self._redis.expire(op[1], op[2]))
        self._ops.clear()
        return results


class FakeRedis:
    """In-memory async Redis stub for OTP and token revocation unit/integration tests."""

    def __init__(self):
        self._store: dict[str, str] = {}

    async def get(self, key: str) -> Optional[str]:
        return self._store.get(key)

    async def set(
        self, key: str, value: Any, ex: Optional[int] = None, nx: bool = False
    ) -> bool:
        if nx and key in self._store:
            return False
        self._store[key] = str(value)
        return True

    async def incr(self, key: str) -> int:
        val = int(self._store.get(key, "0")) + 1
        self._store[key] = str(val)
        return val

    async def expire(self, _key: str, _ttl: int) -> bool:
        return True

    async def delete(self, *keys: str) -> int:
        deleted = 0
        for k in keys:
            if k in self._store:
                del self._store[k]
                deleted += 1
        return deleted

    def pipeline(self) -> _FakePipeline:
        return _FakePipeline(self)

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        return None


@pytest_asyncio.fixture(scope="function")
async def fake_redis():
    return FakeRedis()


@pytest_asyncio.fixture(scope="function")
async def client(test_db: AsyncSession, fake_redis: FakeRedis):
    async def override_get_db():
        try:
            yield test_db
            await test_db.commit()
        except Exception:
            await test_db.rollback()
            raise

    async def override_get_redis():
        yield fake_redis

    fastapi_app.dependency_overrides[get_db] = override_get_db
    fastapi_app.dependency_overrides[get_redis] = override_get_redis

    async with AsyncClient(
        transport=ASGITransport(app=fastapi_app),
        base_url="http://test",
    ) as ac:
        yield ac

    fastapi_app.dependency_overrides.clear()
