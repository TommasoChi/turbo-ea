import asyncio

from sqlalchemy import delete, null, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.app_settings import AppSettings
from app.services.general_settings import get_keys, set_keys


async def _seed(db, blob):
    db.add(AppSettings(id="default", general_settings=blob, email_settings={}))
    await db.flush()


async def _blob(db):
    db.expire_all()
    return await db.scalar(select(AppSettings.general_settings).where(AppSettings.id == "default"))


async def test_set_keys_leaves_other_keys_alone(db):
    await _seed(db, {"a": 1})
    await set_keys(db, {"b": 2})
    assert await _blob(db) == {"a": 1, "b": 2}


async def test_set_keys_creates_the_row_and_survives_a_null_blob(db):
    await set_keys(db, {"a": 1})
    assert await _blob(db) == {"a": 1}
    await db.execute(update(AppSettings).values(general_settings=null()))
    await set_keys(db, {"b": 2})
    assert await _blob(db) == {"b": 2}


async def test_set_keys_none_removes(db):
    await _seed(db, {"a": 1, "b": 2})
    await set_keys(db, {"a": None, "c": 3})
    assert await _blob(db) == {"b": 2, "c": 3}


async def test_set_keys_stores_nested_values_whole(db):
    await _seed(db, {"a": {"x": 1}})
    await set_keys(db, {"a": {"y": [1, 2]}})
    assert await _blob(db) == {"a": {"y": [1, 2]}}


async def test_get_keys_returns_only_named(db):
    await _seed(db, {"a": 1, "b": 2, "c": 3})
    assert await get_keys(db, ["a", "c", "missing"]) == {"a": 1, "c": 3}


async def test_get_keys_without_a_row_is_empty(db):
    assert await get_keys(db, ["a"]) == {}


async def test_concurrent_writers_do_not_lose_keys(test_engine):
    factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def write(key, value):
        async with factory() as session:
            await set_keys(session, {key: value})
            await session.commit()

    try:
        await asyncio.gather(*(write(f"k{i}", i) for i in range(6)))
        async with factory() as session:
            assert await get_keys(session, [f"k{i}" for i in range(6)]) == {
                f"k{i}": i for i in range(6)
            }
    finally:
        async with AsyncSession(test_engine) as cleanup:
            await cleanup.execute(delete(AppSettings))
            await cleanup.commit()
