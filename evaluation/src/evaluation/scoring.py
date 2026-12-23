from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from invoicematch.engine.models import ExceptionType, Outcome

from evaluation.decisions import Decision

CLEARED, REVIEW, WAITING = (outcome.value for outcome in Outcome)
MONEY_LIMIT = Decimal(1)


@dataclass(frozen=True)
class Scored:
    dataset: str
    entry_number: str
    story: str
    invoice_total: Decimal
    expected: Decision
    actual: Decision


def share(part: int, whole: int) -> str | None:
    if not whole:
        return None
    return str((Decimal(part) / Decimal(whole)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def precision_and_recall(correct: int, claimed: int, real: int) -> dict:
    return {
        "correct": correct,
        "claimed": claimed,
        "real": real,
        "precision": share(correct, claimed),
        "recall": share(correct, real),
    }


def score_link(rows: Sequence[Scored], number_of: Callable[[Decision], str | None]) -> dict:
    pairs = [(number_of(row.actual), number_of(row.expected)) for row in rows]
    return precision_and_recall(
        correct=sum(actual is not None and actual == expected for actual, expected in pairs),
        claimed=sum(actual is not None for actual, _ in pairs),
        real=sum(expected is not None for _, expected in pairs),
    )


def sure_order(decision: Decision) -> str | None:
    return decision.order_number if decision.order_is_sure else None


def score_exception(rows: Sequence[Scored], name: str) -> dict:
    claimed = [name in row.actual.exceptions for row in rows]
    real = [name in row.expected.exceptions for row in rows]
    correct = sum(a and b for a, b in zip(claimed, real, strict=True))
    return precision_and_recall(correct, sum(claimed), sum(real))


def total(amounts: Iterable[Decimal]) -> str:
    return str(sum(amounts, Decimal("0.00")))


def score_missed(rows: Sequence[Scored], outcome: str) -> dict:
    missed = [row for row in rows if row.expected.outcome == REVIEW and row.actual.outcome == outcome]
    return {
        "count": len(missed),
        "invoice_value": total(row.invoice_total for row in missed),
        "overpayment": total(row.expected.overpayment for row in missed),
        "credit_at_risk": total(row.expected.credit_at_risk for row in missed),
    }


def score(rows: Sequence[Scored]) -> dict:
    flagged = [row for row in rows if row.actual.outcome == REVIEW]
    cleared = [row for row in rows if row.actual.outcome == CLEARED]
    real_problems = sum(row.expected.outcome == REVIEW for row in rows)
    return {
        "invoices": len(rows),
        "invoices_with_a_real_problem": real_problems,
        "wrongly_cleared": score_missed(rows, CLEARED),
        "wrongly_left_waiting": score_missed(rows, WAITING),
        "cleared_too_early": sum(row.expected.outcome == WAITING for row in cleared),
        "cleared_automatically": {"count": len(cleared), "share": share(len(cleared), len(rows))},
        "sent_to_review": {"count": len(flagged), "share": share(len(flagged), len(rows))},
        "reviewed_without_need": sum(row.expected.outcome != REVIEW for row in flagged),
        "same_outcome": share(sum(row.actual.outcome == row.expected.outcome for row in rows), len(rows)),
        "order_match": score_link(rows, sure_order),
        "gstr2b_match": score_link(rows, lambda decision: decision.filed_number),
        "exceptions": {kind.value: score_exception(rows, kind.value) for kind in ExceptionType},
        "money_at_risk_within_one_rupee": share(sum(money_agrees(row) for row in rows), len(rows)),
    }


def money_agrees(row: Scored) -> bool:
    overpayment = abs(row.expected.overpayment - row.actual.overpayment)
    credit = abs(row.expected.credit_at_risk - row.actual.credit_at_risk)
    return max(overpayment, credit) <= MONEY_LIMIT
