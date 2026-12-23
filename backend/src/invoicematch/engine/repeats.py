from collections.abc import Sequence
from dataclasses import dataclass

from invoicematch.engine.filings import FilingLink, identity
from invoicematch.engine.models import Invoice
from invoicematch.engine.numbers import normalise


@dataclass(frozen=True)
class Repeat:
    rule: str
    first: Invoice


def repeats_by_number(invoices: Sequence[Invoice]) -> dict[str, Repeat]:
    first_seen: dict[tuple, Invoice] = {}
    repeats = {}
    for invoice in invoices:
        if not normalise(invoice.number):
            continue
        first = first_seen.setdefault(identity(invoice), invoice)
        if first is not invoice:
            repeats[invoice.entry_number] = Repeat("DUPLICATE_NUMBER", first)
    return repeats


def content(invoice: Invoice) -> tuple:
    items = sorted((line.item_code, line.quantity, line.unit_price) for line in invoice.lines)
    order = normalise(invoice.quoted_order)
    return invoice.supplier_gstin, invoice.issued_on, order, invoice.total, tuple(items)


def repeats_by_content(invoices: Sequence[Invoice], links: dict[str, FilingLink]) -> dict[str, Repeat]:
    filed: dict[tuple, Invoice] = {}
    for invoice in invoices:
        if links[invoice.entry_number].filing:
            filed.setdefault(content(invoice), invoice)
    return {
        invoice.entry_number: Repeat("DUPLICATE_CONTENT", filed[content(invoice)])
        for invoice in invoices
        if has_no_filing(links[invoice.entry_number]) and content(invoice) in filed
    }


def has_no_filing(link: FilingLink) -> bool:
    return link.filing is None and not link.lookalikes
