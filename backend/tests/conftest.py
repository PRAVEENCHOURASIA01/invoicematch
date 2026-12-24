import os
import shutil
from dataclasses import replace

import pytest
from alembic import command
from alembic.config import Config
from build import ROOT, RULES
from fastapi.testclient import TestClient

from invoicematch.api.app import create_app, load_assistant
from invoicematch.api.context import Context
from invoicematch.ingest.files import load_file_limits
from invoicematch.ingest.values import load_states
from invoicematch.store.database import connect
from invoicematch.store.workspaces import load_visitor_limits

POSTGRES = os.environ.get("TEST_POSTGRES_URL")


def migrate(url: str) -> None:
    config = Config(ROOT / "backend" / "alembic.ini")
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(config, "head")


@pytest.fixture(scope="session")
def empty_database(tmp_path_factory):
    path = tmp_path_factory.mktemp("database") / "empty.db"
    migrate(f"sqlite:///{path}")
    return path


@pytest.fixture(params=["sqlite", "postgresql"])
def engine(request, empty_database, tmp_path):
    if request.param == "postgresql":
        if not POSTGRES:
            pytest.skip("TEST_POSTGRES_URL is not set")
        migrate(POSTGRES)
        url = POSTGRES
    else:
        url = f"sqlite:///{shutil.copy(empty_database, tmp_path / 'test.db')}"
    engine = connect(url)
    yield engine
    engine.dispose()


@pytest.fixture
def context(engine):
    limits = ROOT / "config" / "limits.toml"
    raised = {"per_workspace": 1000, "new_workspaces_per_address": 1000, "new_workspaces_per_day": 100000}
    visitor = replace(load_visitor_limits(limits), **raised)
    states = load_states(ROOT / "config" / "states.toml")
    assistant = replace(load_assistant(ROOT / "config", states), provider=None)
    return Context(engine, RULES, states, load_file_limits(limits), visitor, True, assistant, ROOT / "sample")


@pytest.fixture
def new_client(context):
    def open_client(**changes) -> TestClient:
        return TestClient(create_app(replace(context, **changes)), base_url="https://testserver")

    return open_client


@pytest.fixture
def client(new_client):
    client = new_client()
    assert client.post("/api/workspace").status_code == 201
    return client
