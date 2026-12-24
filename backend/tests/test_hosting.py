import tomllib
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from build import ROOT
from office import load_all
from sqlalchemy import func, select, update

from invoicematch import settings
from invoicematch.store.database import transaction, with_our_driver
from invoicematch.store.tables import Invoice, Workspace


def open_workspaces(client, addresses: list[str]) -> list[int]:
    headers = [{"x-vercel-forwarded-for": address, "x-forwarded-for": "1.1.1.1"} for address in addresses]
    return [client.post("/api/workspace", headers=sent).status_code for sent in headers]


def limited(context, **limits):
    return replace(context.visitor_limits, window_seconds=86400, **limits)


def only_sqlite(context) -> None:
    if context.engine.dialect.name != "sqlite":
        pytest.skip("Counts are shared between test runs on PostgreSQL")


def test_visitors_are_counted_by_the_address_the_host_reports(new_client, context):
    only_sqlite(context)
    limits = limited(context, new_workspaces_per_address=1)
    hosted = new_client(visitor_limits=limits, address_header="x-vercel-forwarded-for")
    assert open_workspaces(hosted, ["10.0.0.1", "10.0.0.1", "10.0.0.2"]) == [201, 429, 201]


def test_a_visitor_cannot_choose_an_address_without_the_host(new_client, context):
    only_sqlite(context)
    local = new_client(visitor_limits=limited(context, new_workspaces_per_address=1))
    assert open_workspaces(local, ["10.0.0.1", "10.0.0.2"]) == [201, 429]


def test_the_whole_demo_has_a_daily_limit(new_client, context):
    only_sqlite(context)
    hosted = new_client(
        visitor_limits=limited(context, new_workspaces_per_day=2), address_header="x-vercel-forwarded-for"
    )
    assert open_workspaces(hosted, ["10.0.0.1", "10.0.0.2", "10.0.0.3"]) == [201, 201, 429]
    assert "tomorrow" in hosted.post("/api/workspace").json()["detail"]


@pytest.mark.parametrize("sent", [{}, {"authorization": "Bearer wrong"}, {"authorization": "Bearer "}])
@pytest.mark.parametrize("secret", ["", "right"])
def test_cleanup_needs_the_secret(new_client, sent, secret):
    assert new_client(cleanup_secret=secret).post("/api/cleanup", headers=sent).status_code == 404


def test_cleanup_deletes_every_expired_workspace_and_no_other(new_client, context):
    hosted = new_client(cleanup_secret="right")
    for _ in range(23):
        assert hosted.post("/api/workspace").status_code == 201
    load_all(hosted)
    yesterday = datetime.now(UTC) - timedelta(hours=1)
    with transaction(context.engine) as session:
        session.execute(update(Workspace).values(expires_at=yesterday).where(Workspace.state == "active"))
        assert session.scalar(select(func.count()).select_from(Invoice)) > 0
    assert hosted.post("/api/workspace").status_code == 201
    hosted.post("/api/cleanup", headers={"authorization": "Bearer right"})
    with transaction(context.engine) as session:
        assert session.scalar(select(func.count()).select_from(Invoice)) == 0
        states = session.execute(select(Workspace.state, func.count()).group_by(Workspace.state)).all()
    assert dict(map(tuple, states))["active"] == 1
    assert hosted.get("/api/workspace").status_code == 200


@pytest.mark.parametrize("start", ["postgres://", "postgresql://", "postgresql+psycopg://"])
def test_any_postgresql_address_uses_our_driver(start):
    url = with_our_driver(f"{start}me:p%40ss@db.example/app?sslmode=require")
    assert url.render_as_string(hide_password=False) == (
        "postgresql+psycopg://me:p%40ss@db.example/app?sslmode=require"
    )


def test_the_address_header_is_trusted_only_on_the_host(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    assert settings.address_header() is None
    monkeypatch.setenv("VERCEL", "1")
    assert settings.address_header() == "x-vercel-forwarded-for"


def test_the_published_limits_are_set():
    limits = tomllib.loads((ROOT / "config" / "limits.toml").read_text())
    assert limits["workspace"]["hours"] == 24
    assert limits["file"]["max_bytes"] < 4_500_000
