"""Account maintenance must not exceed asyncpg's 32,767 bind limit."""

import uuid

import pytest
from sqlalchemy import event
from sqlalchemy.exc import DBAPIError

from app.models.stakeholder import Stakeholder
from app.services.data_quality import lock_stakeholder_user_cards
from app.services.stakeholder_service import lock_stakeholder_cards, lock_stakeholder_users
from tests.conftest import create_card, create_user


@pytest.mark.parametrize("kind", ["assignment_users", "account_users", "cards"])
async def test_large_lock_sets_use_bounded_sorted_queries(db, kind):
    ids = [uuid.UUID(int=i) for i in range(1, 32769)]
    statements = []
    connection = await db.connection()

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append((statement, tuple(parameters)))

    event.listen(connection.sync_connection, "before_cursor_execute", capture)
    try:
        # Missing IDs still exercise the real SQL expansion and driver boundary.
        supplied = [*reversed(ids), ids[0]]
        try:
            if kind == "cards":
                await lock_stakeholder_cards(db, supplied)
            else:
                await lock_stakeholder_users(
                    db, supplied, for_account_change=kind == "account_users"
                )
        except DBAPIError as exc:
            pytest.fail(f"Unbounded stakeholder lock query exceeded driver bind limit: {exc.orig}")
    finally:
        event.remove(connection.sync_connection, "before_cursor_execute", capture)

    assert statements
    assert max(len(parameters) for _, parameters in statements) <= 32767
    assert [uuid.UUID(str(value)) for _, values in statements for value in values] == ids
    expected_lock = "FOR SHARE" if kind == "assignment_users" else "FOR NO KEY UPDATE"
    assert all(expected_lock in statement for statement, _ in statements)


async def test_large_account_discovery_locks_all_users_before_cards(db):
    holder = await create_user(db)
    card = await create_card(db)
    db.add(Stakeholder(card_id=card.id, user_id=holder.id, role="responsible"))
    await db.flush()
    user_ids = [uuid.UUID(int=i) for i in range(1, 32768)] + [holder.id]
    statements = []
    connection = await db.connection()

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append((statement, tuple(parameters)))

    event.listen(connection.sync_connection, "before_cursor_execute", capture)
    try:
        try:
            affected = await lock_stakeholder_user_cards(db, reversed(user_ids))
        except DBAPIError as exc:
            pytest.fail(f"Unbounded account discovery exceeded driver bind limit: {exc.orig}")
    finally:
        event.remove(connection.sync_connection, "before_cursor_execute", capture)

    assert affected == [card.id]
    assert max(len(parameters) for _, parameters in statements) <= 32767
    user_locks = [(sql, args) for sql, args in statements if "FROM users" in sql]
    discoveries = [(sql, args) for sql, args in statements if "FROM stakeholders" in sql]
    assert [uuid.UUID(str(value)) for _, args in user_locks for value in args] == sorted(user_ids)
    assert [uuid.UUID(str(value)) for _, args in discoveries for value in args] == sorted(user_ids)
    assert all("FOR NO KEY UPDATE" in sql for sql, _ in user_locks)
    first_card_lock = next(i for i, (sql, _) in enumerate(statements) if "FROM cards" in sql)
    assert all("FROM users" not in sql for sql, _ in statements[first_card_lock:])
    assert "FOR NO KEY UPDATE" in statements[first_card_lock][0]
