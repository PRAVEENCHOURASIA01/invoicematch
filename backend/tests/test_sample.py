from decimal import Decimal

from invoicematch.workflow.reports import shared_out


def test_one_click_loads_checks_and_explains_everything(client):
    assert client.post("/api/sample").status_code == 201
    uploads = client.get("/api/uploads").json()
    assert [(found["status"], found["rows_set_aside"]) for found in uploads] == [("ready", 0)] * 4
    board = client.get("/api/dashboard").json()
    assert board["invoices"] > 200
    assert min(found["invoices"] for found in board["open_exceptions"].values()) > 0


def test_money_by_type_adds_up_to_the_total_and_opens_the_same_invoices(client):
    client.post("/api/sample")
    board = client.get("/api/dashboard").json()
    parts = board["open_exceptions"]
    for part, whole in (
        ("overpayment", "open_overpayment_at_risk"),
        ("credit", "open_credit_at_risk"),
    ):
        assert sum(Decimal(found[part]) for found in parts.values()) == Decimal(board[whole]) > 0
    for name, found in parts.items():
        opened = client.get(f"/api/results?exception_type={name}&review_status=open&limit=200").json()
        assert len(opened) == found["invoices"]


def test_sample_is_logged_as_loaded_by_a_person_and_mapped_in_advance(client):
    client.post("/api/sample")
    newest = client.get("/api/audit?limit=200").json()
    log = newest + client.get(f"/api/audit?limit=200&before={newest[-1]['id']}").json()
    who = {entry["action"]: entry["actor_type"] for entry in log}
    assert (who["sample_loaded"], who["mapping_approved"]) == ("person", "system")


def test_sample_never_mixes_with_other_files(client):
    client.post("/api/sample")
    assert client.post("/api/sample").status_code == 409
    assert len(client.get("/api/uploads").json()) == 4


def test_evidence_has_clean_values_beside_the_original_row(client):
    client.post("/api/sample")
    worst = client.get("/api/results?review_status=open&limit=1").json()[0]
    rows = client.get(f"/api/results/{worst['id']}").json()["rows"]
    invoice = next(found for found in rows if found["fields"].get("entry_number") == worst["entry_number"])
    assert invoice["fields"]["invoice_total"] == worst["invoice_total"]
    assert invoice["fields"]["invoice_date"] == worst["invoice_date"]
    assert all(found["fields"] and found["values"] for found in rows)
    assert not [name for found in rows for name in found["fields"] if name.endswith("id")]


def test_parts_never_add_up_to_more_than_the_whole():
    parts = [("tax", Decimal(60)), ("price", Decimal(50)), ("tax", Decimal(5))]
    assert shared_out(Decimal(100), parts) == {"tax": 60, "price": 40}
    assert shared_out(Decimal(115), parts) == {"tax": 65, "price": 50}
