from dataclasses import dataclass
from decimal import Decimal

from invoicematch.engine.models import ExceptionType, MatchLevel, Outcome, Result

from evaluation.files import Rows

ZERO = Decimal(0)
SURE = (MatchLevel.EXACT, MatchLevel.NORMALISED)


@dataclass(frozen=True)
class Decision:
    outcome: str
    exceptions: frozenset[str]
    order_number: str | None = None
    order_is_sure: bool = False
    filed_number: str | None = None
    overpayment: Decimal = ZERO
    credit_at_risk: Decimal = ZERO


def from_engine(results: tuple[Result, ...]) -> dict[str, Decision]:
    return {
        result.entry_number: Decision(
            outcome=result.outcome.value,
            exceptions=frozenset(finding.type.value for finding in result.findings),
            order_number=result.order_number,
            order_is_sure=result.order_level in SURE,
            filed_number=result.filed_number,
            overpayment=result.overpayment_at_risk,
            credit_at_risk=result.credit_at_risk,
        )
        for result in results
    }


def baseline(files: dict[str, Rows]) -> dict[str, Decision]:
    filed = {(row["invoice_number"], row["invoice_total"]) for _, row in files["gstr2b"]}
    invoices = {
        row["entry_number"]: (row["invoice_number"], row["invoice_total"]) for _, row in files["invoice"]
    }
    return {
        entry: baseline_decision(number, matched=(number, total) in filed)
        for entry, (number, total) in invoices.items()
    }


def baseline_decision(number: str, matched: bool) -> Decision:
    if matched:
        return Decision(Outcome.CLEARED.value, frozenset(), filed_number=number)
    return Decision(Outcome.NEEDS_REVIEW.value, frozenset({ExceptionType.MISSING_GSTR2B.value}))
