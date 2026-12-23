from dataclasses import replace
from decimal import Decimal

from evaluation.decisions import Decision, baseline
from evaluation.scoring import Scored, score

CLEAN = Decision("cleared", frozenset(), "PO-1", True, "INV-1")
OVERPRICED = Decision("needs_review", frozenset({"price_mismatch"}), "PO-1", True, "INV-1", Decimal(50))
LATE = Decision("waiting_for_gstr2b", frozenset(), "PO-1", True)


def row(expected: Decision, actual: Decision, total: int = 1000) -> Scored:
    return Scored("seed-1", "V-1", "story", Decimal(total), expected, actual)


def test_wrongly_cleared_counts_invoices_and_rupees():
    result = score([row(CLEAN, CLEAN), row(OVERPRICED, CLEAN, 700), row(OVERPRICED, OVERPRICED)])
    assert result["wrongly_cleared"] == {
        "count": 1,
        "invoice_value": "700.00",
        "overpayment": "50.00",
        "credit_at_risk": "0.00",
    }
    assert result["cleared_automatically"] == {"count": 2, "share": "0.6667"}


def test_problem_left_waiting_is_counted_separately():
    result = score([row(OVERPRICED, LATE)])
    assert result["wrongly_left_waiting"]["count"] == 1
    assert result["wrongly_cleared"]["count"] == 0


def test_clearing_before_the_statement_is_due_is_counted():
    assert score([row(LATE, CLEAN)])["cleared_too_early"] == 1


def test_good_invoice_sent_to_a_person():
    result = score([row(CLEAN, OVERPRICED), row(CLEAN, CLEAN)])
    assert result["reviewed_without_need"] == 1
    assert result["sent_to_review"]["share"] == "0.5000"


def test_exception_precision_and_recall():
    result = score([row(OVERPRICED, OVERPRICED), row(OVERPRICED, CLEAN), row(CLEAN, OVERPRICED)])
    price = result["exceptions"]["price_mismatch"]
    assert (price["precision"], price["recall"]) == ("0.5000", "0.5000")
    assert result["exceptions"]["tax_mismatch"]["precision"] is None


def test_order_match_counts_wrong_and_missing_links():
    wrong, absent = replace(CLEAN, order_number="PO-2"), replace(CLEAN, order_number=None)
    result = score([row(CLEAN, CLEAN), row(CLEAN, wrong), row(CLEAN, absent), row(absent, CLEAN)])
    assert result["order_match"] == {
        "correct": 1,
        "claimed": 3,
        "real": 3,
        "precision": "0.3333",
        "recall": "0.3333",
    }


def test_suggested_order_is_not_counted_as_a_match():
    assert score([row(CLEAN, replace(CLEAN, order_is_sure=False))])["order_match"]["claimed"] == 0


def test_wrong_money_at_risk_is_noticed():
    close, far = replace(OVERPRICED, overpayment=Decimal(51)), replace(OVERPRICED, overpayment=Decimal(52))
    result = score([row(OVERPRICED, close), row(OVERPRICED, far)])
    assert result["money_at_risk_within_one_rupee"] == "0.5000"


def test_baseline_uses_only_the_number_and_the_amount():
    def entry(name: str, number: str, total: int) -> tuple[str, dict]:
        return name, {"entry_number": name, "invoice_number": number, "invoice_total": Decimal(total)}

    files = {
        "invoice": [entry("V-1", "INV-1", 100), entry("V-2", "INV/1", 100), entry("V-3", "INV-1", 101)],
        "gstr2b": [("G-1", {"invoice_number": "INV-1", "invoice_total": Decimal(100)})],
    }
    outcomes = {name: decision.outcome for name, decision in baseline(files).items()}
    assert outcomes == {"V-1": "cleared", "V-2": "needs_review", "V-3": "needs_review"}
