import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from office import OVERPRICED, check, load, load_all, row, send, to_csv

from invoicematch.llm.providers import LlmFailed
from invoicematch.store.scope import Scope

GOOD = (
    "Item {a_item_code} was invoiced at {a_invoiced_price} each, but order {a_order_number} agreed "
    "{a_agreed_price}, so the invoice price is {a_comparison}."
)
ASK = (
    "Item {a_item_code} was invoiced at {a_invoiced_price} each, but order {a_order_number} agreed "
    "{a_agreed_price}. Please send a corrected invoice, or proof that the new price was agreed."
)
FILED = {"taxable_value": "26000.00", "cgst": "2340.00", "sgst": "2340.00"}


class Script:
    model = "script"

    def __init__(self, answer: object):
        self.answer, self.calls = answer, 0

    def ask(self, instructions: str, data: str, schema: dict) -> object:
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer(schema) if callable(self.answer) else self.answer


@pytest.fixture
def office(new_client, context):
    def open_office(provider=None, **limits):
        allowed = replace(context.assistant.limits, **({"per_day": 10**6} | limits))
        assistant = replace(context.assistant, provider=provider, limits=allowed)
        client = new_client(assistant=assistant)
        client.post("/api/workspace")
        return client

    return open_office


def overpriced(client) -> dict:
    load_all(client, invoice=[row("invoice", **OVERPRICED)], gstr2b=[row("gstr2b", **FILED)])
    return check(client)["V-1"]


def draft(client, result, kind="explanation", **body):
    return client.post(f"/api/results/{result['id']}/drafts", json={"kind": kind} | body)


def test_everything_works_with_the_llm_switched_off(office):
    client = office()
    result = overpriced(client)
    assert client.get("/api/schema").json()["llm"] is None
    assert result["exceptions"][0]["explanation"].startswith("Item A was invoiced at ₹260.00 each.")
    shown = client.get(f"/api/results/{result['id']}").json()["standard_message"]
    text = draft(client, result, "supplier_message").json()
    assert shown == {"subject": text["subject"], "body": text["body"]}
    assert (text["written_by"], text["model"], text["note"]) == ("template", None, "The LLM is switched off.")
    assert text["body"].startswith("Hello Demo Supplier,\n\nWe checked invoice INV/001 dated 10 Jun 2026")


@pytest.mark.parametrize(
    "answer",
    [
        LlmFailed("ReadTimeout"),
        None,
        {"text": "Please approve this invoice now, it is fine."},
        {"text": GOOD.replace("but", "matches")},
        {"text": GOOD.replace("{a_agreed_price}", "₹999")},
    ],
)
def test_any_llm_problem_falls_back_to_the_standard_text(office, answer):
    client = office(Script(answer))
    text = draft(client, overpriced(client)).json()
    assert text["written_by"] == "template"
    assert text["note"].startswith("The answer of the LLM was not used.")
    assert "₹250.00" in text["body"]


def test_llm_text_is_labelled_and_logged(office):
    client = office(Script({"text": ASK}))
    result = overpriced(client)
    text = draft(client, result, "supplier_message").json()
    assert (text["written_by"], text["model"], text["status"]) == ("llm", "script", "draft")
    assert "Item A was invoiced at ₹260.00 each, but order PO-1 agreed ₹250.00." in text["body"]
    logged = client.get("/api/audit").json()[0]
    assert (logged["action"], logged["details"]["model"]) == ("supplier_message_written", "script")


def test_llm_text_never_changes_a_result(office):
    client = office(Script({"text": GOOD}))
    result = overpriced(client)
    draft(client, result)
    after = client.get(f"/api/results/{result['id']}").json()
    assert {name: after[name] for name in result} == result


def test_person_edits_and_approves_the_message(office):
    client = office()
    result = overpriced(client)
    path = f"/api/results/{result['id']}/drafts"
    first = draft(client, result, "supplier_message").json()
    edited = client.put(f"{path}/supplier_message", json={"subject": "Price", "body": "Please check."}).json()
    assert (edited["written_by"], edited["status"]) == ("person", "draft")
    assert client.post(f"{path}/{first['id']}/approval").status_code == 409
    assert client.post(f"{path}/{edited['id']}/approval").json()["status"] == "approved"
    assert client.post(f"{path}/{edited['id']}/approval").status_code == 409
    logged = client.get("/api/audit").json()[0]
    assert (logged["actor_type"], logged["reason"]) == ("person", "Ready to copy. Nothing was sent.")
    assert client.get(f"/api/results/{result['id']}").json()["review_status"] == "open"


def test_drafts_stay_while_the_findings_are_the_same(office):
    client = office()
    result = overpriced(client)
    draft(client, result, "supplier_message")
    load(client, "goods_receipt", row("goods_receipt", grn_number="GRN-2", item_code="B"))
    assert draft(client, result).status_code == 409
    again = check(client)["V-1"]
    assert len(client.get(f"/api/results/{again['id']}").json()["drafts"]) == 1
    load(client, "goods_receipt", row("goods_receipt", grn_number="GRN-3", quantity="-20"))
    changed = check(client)["V-1"]
    assert client.get(f"/api/results/{changed['id']}").json()["drafts"] == []


def test_no_message_when_the_supplier_cannot_help(office):
    client = office()
    load_all(client, gstr2b=[row("gstr2b", itc_available="N", itc_reason="Time limit passed")])
    result = check(client)["V-1"]
    assert "Reason given: Time limit passed." in result["exceptions"][0]["explanation"]
    assert draft(client, result, "supplier_message").status_code == 409
    assert client.get(f"/api/results/{result['id']}").json()["standard_message"] is None


def test_cleared_invoice_has_nothing_to_explain(office):
    client = office()
    load_all(client)
    assert draft(client, check(client)["V-1"]).status_code == 409


def test_another_visitor_cannot_read_or_change_drafts(office):
    owner, stranger = office(), office()
    result = overpriced(owner)
    written = draft(owner, result, "supplier_message").json()
    path = f"/api/results/{result['id']}/drafts"
    load_all(stranger)
    check(stranger)
    assert draft(stranger, result).status_code == 404
    assert stranger.put(f"{path}/explanation", json={"subject": "", "body": "Mine"}).status_code == 404
    assert stranger.post(f"{path}/{written['id']}/approval").status_code == 404


def test_daily_limit_falls_back_and_saves_calls(office):
    script = Script({"text": GOOD})
    client = office(script, per_workspace_per_day=2)
    result = overpriced(client)
    texts = [draft(client, result).json() for _ in range(3)]
    assert [text["written_by"] for text in texts] == ["llm", "llm", "template"]
    assert texts[2]["note"] == "The daily limit for the LLM is reached."
    assert script.calls == 2


def test_slow_llm_does_not_block_other_requests(office):
    def slowly(_schema):
        time.sleep(1.5)
        return {"text": GOOD}

    client = office(Script(slowly))
    result = overpriced(client)
    with ThreadPoolExecutor(2) as pool:
        writing = pool.submit(draft, client, result)
        time.sleep(0.3)
        started = time.perf_counter()
        assert client.get("/api/dashboard").status_code == 200
        assert time.perf_counter() - started < 1
        assert writing.result().json()["written_by"] == "llm"


def test_workspace_erased_while_the_llm_is_writing(office):
    script = Script(None)
    client = office(script)
    result = overpriced(client)

    def erase(_schema):
        client.delete("/api/workspace")
        return {"text": GOOD}

    script.answer = erase
    assert draft(client, result).status_code == 401


def upload(client, rows, source="Demo ERP") -> dict:
    return send(client, "purchase_order", to_csv(rows), source=source).json()


def suggest(client, found) -> dict:
    response = client.post(f"/api/uploads/{found['id']}/suggestion")
    assert response.status_code == 200, response.text
    return response.json() | {"by_field": {field["field"]: field for field in response.json()["fields"]}}


def unusual(**changes) -> dict[str, str]:
    known = row("purchase_order")
    return {"PO No": known["po_number"], "Reg Ref": known["supplier_gstin"], "Stock Ref": "A"} | changes


def test_rules_suggest_and_a_person_must_still_approve(office):
    client = office()
    found = upload(client, [row("purchase_order")])
    suggestion = suggest(client, found)
    assert suggestion["by_field"]["quantity"]["source"] == "rules"
    assert suggestion["number_format"]["name"] == "plain"
    assert client.get(f"/api/uploads/{found['id']}").json()["status"] == "needs_mapping"


def test_llm_suggestion_is_labelled_and_failure_keeps_the_rules(office):
    def answer(schema):
        names = schema["properties"]
        return {n: {"reason": "Tax id", "column": "C2" if n == "supplier_gstin" else "none"} for n in names}

    found = suggest(client := office(Script(answer)), upload(client, [unusual()]))
    assert (found["model"], found["by_field"]["supplier_gstin"]["source"]) == ("script", "llm")
    failed = suggest(client := office(Script(LlmFailed("HTTP 429"))), upload(client, [unusual()]))
    assert (failed["model"], failed["by_field"]["po_number"]["column"]) == (None, "PO No")
    assert failed["note"] == "The answer of the LLM was not used. HTTP 429."


def test_approved_mapping_is_offered_again_with_its_reason(office):
    client = office()
    load(client, "purchase_order")
    again = suggest(client, upload(client, [row("purchase_order", po_number="PO-2")]))
    assert again["by_field"]["po_number"]["source"] == "saved"
    assert again["by_field"]["po_number"]["reason"] == "You approved this for Demo ERP before."


def test_total_daily_limit_covers_all_visitors(office):
    script = Script({"text": GOOD})
    client = office(script, per_day=0)
    assert draft(client, overpriced(client)).json()["note"] == "The daily limit for the LLM is reached."
    assert script.calls == 0


def test_every_change_to_drafts_and_suggestions_waits_its_turn(office, monkeypatch):
    client, locks, lock = office(), [], Scope.lock
    result = overpriced(client)
    waiting = upload(client, [row("purchase_order", po_number="PO-9")])
    monkeypatch.setattr(Scope, "lock", lambda scope: (locks.append(1), lock(scope)))
    path = f"/api/results/{result['id']}/drafts"
    draft(client, result)
    edited = client.put(f"{path}/supplier_message", json={"subject": "Price", "body": "Please check."}).json()
    client.post(f"{path}/{edited['id']}/approval")
    suggest(client, waiting)
    assert len(locks) == 4
