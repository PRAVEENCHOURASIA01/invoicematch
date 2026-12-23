from invoicematch.problems import Conflict, Problem
from invoicematch.store.audit import PERSON, entry, record
from invoicematch.store.scope import Scope
from invoicematch.store.tables import MatchResult
from invoicematch.workflow.runs import DECIDED, fresh_run


def review(scope: Scope, result_id: int, decision: str, reason: str) -> MatchResult:
    reason = reason.strip()
    if decision not in DECIDED:
        raise Problem("The decision must be approved or rejected.")
    if not 3 <= len(reason) <= 500:
        raise Problem("Give a reason of 3 to 500 characters.")
    scope.lock()
    run = fresh_run(scope)
    result = scope.one(MatchResult, result_id)
    if result.run_id != run.id:
        raise Conflict("This result is from an earlier check.")
    if result.outcome != "needs_review":
        raise Conflict("This invoice does not need a decision.")
    earlier = result.review_status
    if earlier == decision:
        raise Conflict(f"This invoice is already {decision}.")
    result.review_status = decision
    if earlier == "rejected":
        scope.workspace.data_version += 1
    details = {"run": run.id, "earlier_status": earlier, "amount_at_risk": str(result.amount_at_risk)}
    record(scope, [entry(PERSON, f"invoice_{decision}", f"invoice {result.entry_number}", reason, details)])
    return result
