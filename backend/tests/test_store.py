from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError, StatementError

import invoicematch
from invoicematch.problems import NotFound, NoWorkspace, TooManyRequests
from invoicematch.store.audit import PERSON, entry, record
from invoicematch.store.database import transaction
from invoicematch.store.scope import Scope
from invoicematch.store.tables import AuditEntry, Base, Invoice, RequestCounter, SourceRow, Workspace
from invoicematch.store.workspaces import count_request, create_workspace, open_scope, purge, purge_expired


@pytest.fixture
def session(engine):
    with transaction(engine) as session:
        yield session


@pytest.fixture
def scope(session, context):
    return Scope(session, create_workspace(session, context.visitor_limits)[1])


def add_invoice(scope, total="29500.00", entry_number="V-1") -> Invoice:
    return scope.add(
        Invoice,
        entry_number=entry_number,
        supplier_gstin="27ZZZAA0000A1Z5",
        supplier_name="",
        invoice_number="INV/001",
        invoice_date=date(2026, 6, 10),
        po_number="",
        place_of_supply="27",
        invoice_total=Decimal(total),
    )


@pytest.mark.parametrize("total", ["0.10", "0.01", "-5.25", "9999999999.99", "123456789.12"])
def test_money_comes_back_exactly(scope, total):
    add_invoice(scope, total)
    scope.session.expire_all()
    found = scope.session.scalar(
        select(Invoice.invoice_total).where(Invoice.workspace_id == scope.workspace.id)
    )
    assert (type(found), str(found)) == (Decimal, total)


def test_many_small_amounts_add_up_exactly_in_the_database(scope):
    for place in range(30):
        add_invoice(scope, "0.10", f"V-{place}")
    wanted = select(func.sum(Invoice.invoice_total)).where(Invoice.workspace_id == scope.workspace.id)
    assert scope.session.scalar(wanted) == Decimal("3.00")


@pytest.mark.parametrize("value", [0.1, Decimal("0.001"), Decimal(10) ** 13])
def test_money_that_would_change_is_refused(engine, context, value):
    with pytest.raises(StatementError), transaction(engine) as session:
        workspace = create_workspace(session, context.visitor_limits)[1]
        add_invoice(Scope(session, workspace)).invoice_total = value
        session.flush()


def test_sqlite_never_stores_money_as_a_real_number(scope):
    if scope.session.get_bind().dialect.name != "sqlite":
        pytest.skip("SQLite only")
    add_invoice(scope, "0.10")
    assert scope.session.execute(text("SELECT typeof(invoice_total), invoice_total FROM invoices")).one() == (
        "integer",
        10,
    )


@pytest.mark.parametrize("change", ["update", "delete"])
def test_audit_log_cannot_be_changed(engine, context, change):
    with transaction(engine) as session:
        create_workspace(session, context.visitor_limits)
    statement = update(AuditEntry).values(reason="edited") if change == "update" else delete(AuditEntry)
    with pytest.raises(DBAPIError, match="append-only"), transaction(engine) as session:
        session.execute(statement)


def test_scope_hides_other_workspaces(session, context):
    mine, theirs = (Scope(session, create_workspace(session, context.visitor_limits)[1]) for _ in range(2))
    invoice = add_invoice(theirs)
    assert mine.all(Invoice) == []
    assert mine.count(Invoice) == 0
    with pytest.raises(NotFound):
        mine.one(Invoice, invoice.id)
    mine.remove(Invoice)
    assert theirs.count(Invoice) == 1


def test_scope_cannot_be_told_to_write_elsewhere(session, context):
    mine, theirs = (Scope(session, create_workspace(session, context.visitor_limits)[1]) for _ in range(2))
    row = entry(PERSON, "test", "test") | {"workspace_id": theirs.workspace.id}
    mine.add_many(AuditEntry, [row])
    assert theirs.count(AuditEntry, AuditEntry.action == "test") == 0


def test_only_the_scope_and_workspace_modules_build_queries():
    package = Path(invoicematch.__file__).parent
    for folder in ("workflow", "api"):
        for path in (package / folder).glob("*.py"):
            imports = [line for line in path.read_text().splitlines() if line.startswith("from sqlalchemy")]
            assert not [
                line for line in imports if any(w in line for w in ("select", "insert", "update", "delete"))
            ]


def rows_left(session, workspace_id) -> int:
    tables = [table for table in Base.metadata.sorted_tables if "workspace_id" in table.c]
    counts = [select(func.count()).select_from(t).where(t.c.workspace_id == workspace_id) for t in tables]
    return sum(session.scalar(count) for count in counts)


def test_purge_leaves_only_the_workspace_and_its_dates(session, context):
    mine, other = (Scope(session, create_workspace(session, context.visitor_limits)[1]) for _ in range(2))
    add_invoice(mine)
    add_invoice(other)
    purge(session, mine.workspace)
    assert rows_left(session, mine.workspace.id) == 0
    assert rows_left(session, other.workspace.id) == 2
    assert (mine.workspace.state, mine.workspace.token_hash) == ("purged", None)


def test_erased_workspace_cannot_be_written_to(session, context):
    scope = Scope(session, create_workspace(session, context.visitor_limits)[1])
    purge(session, scope.workspace)
    with pytest.raises(NoWorkspace):
        scope.lock()


def test_expired_workspace_is_refused_and_then_purged(session, context):
    token, workspace = create_workspace(session, context.visitor_limits)
    assert open_scope(session, token).workspace.id == workspace.id
    workspace.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    session.flush()
    with pytest.raises(NoWorkspace):
        open_scope(session, token)
    purge_expired(session, context.visitor_limits)
    assert rows_left(session, workspace.id) == 0


def test_token_itself_is_never_stored(session, context):
    token, workspace = create_workspace(session, context.visitor_limits)
    assert token not in str(session.execute(select(Workspace.__table__)).all())
    assert len(token) >= 43


def test_request_limit(session):
    for _ in range(3):
        count_request(session, "test request limit", 3, 86400)
    with pytest.raises(TooManyRequests):
        count_request(session, "test request limit", 3, 86400)


def test_foreign_keys_are_enforced(engine, context):
    with pytest.raises(IntegrityError), transaction(engine) as session:
        workspace = create_workspace(session, context.visitor_limits)[1]
        Scope(session, workspace).add(SourceRow, upload_id=10**12, row_number=1, raw=[], issues=[])


def test_failed_work_leaves_nothing_behind(engine, context):
    with pytest.raises(RuntimeError), transaction(engine) as session:
        workspace = create_workspace(session, context.visitor_limits)[1]
        add_invoice(Scope(session, workspace))
        raise RuntimeError
    with transaction(engine) as session:
        assert session.get(Workspace, workspace.id) is None


def test_migrations_match_the_tables(engine):
    with engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []


def test_bulk_insert_returns_ids_in_order(scope):
    record(scope, [entry(PERSON, "bulk", str(place)) for place in range(1200)])
    found = scope.all(AuditEntry, AuditEntry.action == "bulk")
    assert [row.subject for row in found] == [str(place) for place in range(1200)]
    assert all(a.id < b.id for a, b in pairwise(found))


def test_counters_are_kept_for_a_day_and_then_removed(session, context):
    now = datetime.now(UTC)
    for key, hours in (("test counter of today", 23), ("test counter of yesterday", 25)):
        session.add(RequestCounter(key=key, window_start=now - timedelta(hours=hours), count=1))
    session.flush()
    purge_expired(session, context.visitor_limits)
    kept = session.scalars(select(RequestCounter.key).where(RequestCounter.key.like("test counter of %")))
    assert kept.all() == ["test counter of today"]
