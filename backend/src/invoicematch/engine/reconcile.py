from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from invoicematch.engine.checks import (
    SettledLine,
    check_filing,
    check_invoice_itself,
    check_order_link,
    check_prices,
    check_quantities,
    check_rates_against_order,
    check_receipts,
    check_repeat,
    invoice_rows,
    is_not_due,
    whole_invoice,
)
from invoicematch.engine.filings import FilingLink, match_filings, tax_of
from invoicematch.engine.models import (
    Documents,
    ExceptionType,
    Finding,
    Invoice,
    MatchLevel,
    OrderLine,
    Outcome,
    ReceiptLine,
    Result,
    Rules,
)
from invoicematch.engine.money import ZERO, never_negative, percent_of, to_paise
from invoicematch.engine.orders import Order, OrderBook, OrderLink, find_order
from invoicematch.engine.repeats import Repeat, repeats_by_content, repeats_by_number


@dataclass(frozen=True)
class Received:
    quantity: Decimal
    row_ids: tuple[str, ...]


NOTHING = Received(ZERO, ())


def reconcile(documents: Documents, rules: Rules) -> tuple[Result, ...]:
    invoices = sorted(documents.invoices, key=lambda invoice: (invoice.issued_on, invoice.entry_number))
    repeats = repeats_by_number(invoices)
    genuine = [invoice for invoice in invoices if invoice.entry_number not in repeats]
    book = OrderBook(documents.order_lines)
    received = total_received(documents.receipt_lines, book)
    filings = match_filings(genuine, documents.filings, rules)
    repeats |= repeats_by_content(genuine, filings)
    billed: Counter[str] = Counter()
    results = []
    for invoice in invoices:
        link = find_order(invoice, book, rules)
        if invoice.entry_number in repeats:
            results.append(repeat_result(invoice, link, repeats[invoice.entry_number]))
            continue
        lines, unmatched = settle(invoice, link, received, billed)
        if not invoice.rejected:
            billed.update(quantities_used(lines))
        filing = filings[invoice.entry_number]
        supported = supported_tax(invoice, lines)
        findings = [
            *check_order_link(invoice, link),
            *unmatched,
            *check_receipts(invoice, lines),
            *check_prices(lines, rules),
            *check_quantities(lines, rules),
            *check_rates_against_order(lines),
            *check_invoice_itself(invoice, rules),
            *check_filing(invoice, filing, documents.gstr2b_covers_until, supported, rules),
        ]
        waiting = filing.filing is None and is_not_due(invoice, documents.gstr2b_covers_until)
        results.append(build_result(invoice, link, filing, findings, waiting, supported, lines))
    return tuple(results)


def total_received(lines: Sequence[ReceiptLine], book: OrderBook) -> dict[tuple[str, str], Received]:
    grouped = defaultdict(list)
    for line in lines:
        _, orders = book.named(line.order_number)
        if len(orders) == 1:
            grouped[orders[0].number, line.item_code].append(line)
    return {
        key: Received(sum((line.quantity for line in found), ZERO), tuple(line.row_id for line in found))
        for key, found in grouped.items()
    }


def settle(
    invoice: Invoice, link: OrderLink, received: dict[tuple[str, str], Received], billed: Counter[str]
) -> tuple[list[SettledLine], list[Finding]]:
    if link.level not in (MatchLevel.EXACT, MatchLevel.NORMALISED):
        return [], []
    pairs = [(line, [a for a in link.order.lines if a.item_code == line.item_code]) for line in invoice.lines]
    problems = [(line.item_code, agreed) for line, agreed in pairs if len(agreed) != 1]
    if problems:
        return [], [unmatched_items(invoice, link.order, problems)]
    used = Counter(billed)
    lines = []
    for line, (agreed,) in pairs:
        arrived = received.get((link.order.number, line.item_code), NOTHING)
        before = Decimal(used[agreed.row_id])
        available = never_negative(min(agreed.quantity, arrived.quantity) - before)
        payable = never_negative(min(line.quantity, available))
        used[agreed.row_id] += payable
        lines.append(SettledLine(line, agreed, arrived.quantity, before, payable, arrived.row_ids))
    return lines, []


def quantities_used(lines: Sequence[SettledLine]) -> Counter[str]:
    used: Counter[str] = Counter()
    for line in lines:
        used[line.agreed.row_id] += line.payable
    return used


def unmatched_items(invoice: Invoice, order: Order, problems: list[tuple[str, list[OrderLine]]]) -> Finding:
    absent = tuple(code for code, agreed in problems if not agreed)
    repeated = tuple(code for code, agreed in problems if agreed)
    rows = tuple(line.row_id for line in order.lines)
    facts = {"order_number": order.number, "invoice_total": invoice.total}
    if absent:
        facts |= {"items_not_on_order": absent}
        return whole_invoice(ExceptionType.MISSING_ORDER, "ITEM_NOT_ON_ORDER", invoice, facts, rows)
    facts |= {"items_on_several_lines": repeated}
    return whole_invoice(ExceptionType.AMBIGUOUS, "ORDER_LINE_TIED", invoice, facts, rows)


def supported_tax(invoice: Invoice, lines: Sequence[SettledLine]) -> Decimal:
    if not lines:
        return tax_of(invoice).total
    return sum(
        (to_paise(percent_of(line.payable * line.agreed.unit_price, line.agreed.rate)) for line in lines),
        ZERO,
    )


def repeat_result(invoice: Invoice, link: OrderLink, repeat: Repeat) -> Result:
    findings = [check_repeat(invoice, repeat)]
    return build_result(invoice, link, FilingLink(), findings, waiting=False, supported=ZERO)


def build_result(
    invoice: Invoice,
    link: OrderLink,
    filing: FilingLink,
    findings: list[Finding],
    waiting: bool,
    supported: Decimal,
    lines: Sequence[SettledLine] = (),
) -> Result:
    overpayment, credit = amounts_at_risk(invoice, findings, supported)
    rows = (
        *invoice_rows(invoice),
        *(row for finding in findings for row in finding.row_ids),
        *(line.row_id for line in (link.order.lines if link.order else ())),
        *(row for line in lines for row in line.receipt_rows),
        *((filing.filing.row_id,) if filing.filing else ()),
    )
    return Result(
        entry_number=invoice.entry_number,
        outcome=decide(findings, waiting),
        order_level=link.level,
        order_number=link.order.number if link.order else None,
        filing_level=filing.level,
        filed_number=filing.filing.number if filing.filing else None,
        findings=tuple(findings),
        overpayment_at_risk=overpayment,
        credit_at_risk=credit,
        row_ids=tuple(dict.fromkeys(rows)),
    )


def decide(findings: Sequence[Finding], waiting: bool) -> Outcome:
    if findings:
        return Outcome.NEEDS_REVIEW
    return Outcome.WAITING if waiting else Outcome.CLEARED


def amounts_at_risk(
    invoice: Invoice, findings: Sequence[Finding], supported: Decimal
) -> tuple[Decimal, Decimal]:
    overpayment = sum((finding.overpayment for finding in findings), ZERO)
    if overpayment >= invoice.total:
        return invoice.total, ZERO
    credit = max((finding.credit for finding in findings), default=ZERO)
    return overpayment, min(credit, supported, tax_of(invoice).total)
