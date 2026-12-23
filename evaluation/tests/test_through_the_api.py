import csv
import io
import tomllib
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from invoicematch.api.app import create_app
from invoicematch.engine.reconcile import reconcile
from invoicematch.ingest.documents import to_documents
from invoicematch.rules_file import load_rules
from simulator.layouts import load_layout
from simulator.rows import SCHEMA
from simulator.writers import write_dataset

from evaluation.decisions import from_engine
from evaluation.files import mapping_for, read_files
from evaluation.paths import ROOT, RULES, SEEDS

LAYOUTS = tomllib.loads(SEEDS.read_text())["development"]["layouts"]
RULE_VALUES = load_rules(RULES)


@pytest.fixture
def client(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(ROOT / "backend" / "alembic.ini")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    client = TestClient(create_app(), base_url="https://testserver")
    assert client.post("/api/workspace").status_code == 201
    return client


def upload_everything(client, folder, layout_name) -> None:
    layout = load_layout(layout_name)
    for kind in SCHEMA:
        name = f"{layout[kind]['file']}.{layout['file_type']}"
        files = {"file": (name, (folder / name).read_bytes())}
        sent = client.post("/api/uploads", files=files, data={"kind": kind, "source_name": layout_name})
        mapping = mapping_for(layout, kind)
        body = {
            "fields": mapping.fields,
            "date_format": mapping.date_format,
            "number_format": mapping.number_format,
        }
        mapped = client.put(f"/api/uploads/{sent.json()['id']}/mapping", json=body)
        assert (mapped.status_code, mapped.json()["rows_set_aside"]) == (200, 0)


def all_results(client) -> list[dict]:
    found, after = [], ""
    while page := client.get(f"/api/results?limit=200{after}").json():
        found += page
        after = f"&after={page[-1]['id']}"
    return found


@pytest.mark.parametrize("layout_name", LAYOUTS)
def test_api_and_evaluation_make_the_same_decisions(client, tmp_path, layout_name):
    write_dataset(2, layout_name, tmp_path)
    folder = tmp_path / f"seed-2-{layout_name}" / "files"
    documents = to_documents(read_files(folder, layout_name, RULE_VALUES))
    expected = from_engine(reconcile(documents, RULE_VALUES))
    upload_everything(client, folder, layout_name)
    assert client.post("/api/runs").status_code == 201
    results = {found["entry_number"]: found for found in all_results(client)}
    assert set(results) == set(expected)
    for entry, decision in expected.items():
        found = results[entry]
        assert found["outcome"] == decision.outcome
        assert {part["type"] for part in found["exceptions"]} == decision.exceptions
        assert (found["order_number"], found["filed_number"]) == (
            decision.order_number,
            decision.filed_number,
        )
        assert Decimal(found["overpayment_at_risk"]) == decision.overpayment
        assert Decimal(found["credit_at_risk"]) == decision.credit_at_risk
    text = client.get("/api/exports/approved").content.decode("utf-8-sig")
    cleared = {entry for entry, decision in expected.items() if decision.outcome == "cleared"}
    assert {row["entry_number"] for row in csv.DictReader(io.StringIO(text))} == cleared
