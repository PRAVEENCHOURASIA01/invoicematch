from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from invoicematch.engine.models import Filing, Invoice, MatchLevel, Rules, TaxHeads
from invoicematch.engine.money import ZERO
from invoicematch.engine.numbers import financial_year, is_shortened, normalise


@dataclass(frozen=True)
class FilingLink:
    level: MatchLevel = MatchLevel.NONE
    filing: Filing | None = None
    lookalikes: tuple[Filing, ...] = ()
    tied: bool = False


def identity(document: Invoice | Filing) -> tuple[str, str, int]:
    return document.supplier_gstin, normalise(document.number), financial_year(document.issued_on)


def taxable_of(invoice: Invoice) -> Decimal:
    return sum((line.taxable for line in invoice.lines), ZERO)


def tax_of(invoice: Invoice) -> TaxHeads:
    return TaxHeads(
        igst=sum((line.tax.igst for line in invoice.lines), ZERO),
        cgst=sum((line.tax.cgst for line in invoice.lines), ZERO),
        sgst=sum((line.tax.sgst for line in invoice.lines), ZERO),
        cess=sum((line.tax.cess for line in invoice.lines), ZERO),
    )


def heads_agree(first: TaxHeads, second: TaxHeads, rules: Rules) -> bool:
    pairs = (
        (first.igst, second.igst),
        (first.cgst, second.cgst),
        (first.sgst, second.sgst),
        (first.cess, second.cess),
    )
    return all(abs(a - b) <= rules.tax_per_head for a, b in pairs)


def looks_alike(invoice: Invoice, filing: Filing, rules: Rules) -> bool:
    return (
        filing.supplier_gstin == invoice.supplier_gstin
        and filing.issued_on == invoice.issued_on
        and abs(filing.taxable - taxable_of(invoice)) <= rules.invoice_total
        and heads_agree(filing.tax, tax_of(invoice), rules)
    )


def match_filings(
    invoices: Sequence[Invoice], filings: Iterable[Filing], rules: Rules
) -> dict[str, FilingLink]:
    by_identity = defaultdict(list)
    for filing in filings:
        by_identity[identity(filing)].append(filing)
    named = {invoice.entry_number: named_filings(invoice, by_identity) for invoice in invoices}
    claimed = {filing.row_id for found in named.values() for filing in found}
    unclaimed = [filing for found in by_identity.values() for filing in found if filing.row_id not in claimed]
    links = {
        invoice.entry_number: link_filing(invoice, named[invoice.entry_number], unclaimed, rules)
        for invoice in invoices
    }
    return refuse_shared(links)


def named_filings(invoice: Invoice, by_identity: dict[tuple, list[Filing]]) -> tuple[Filing, ...]:
    return tuple(by_identity.get(identity(invoice), ())) if normalise(invoice.number) else ()


def link_filing(
    invoice: Invoice, named: tuple[Filing, ...], unclaimed: Sequence[Filing], rules: Rules
) -> FilingLink:
    if len(named) == 1:
        exact = named[0].number == invoice.number
        return FilingLink(MatchLevel.EXACT if exact else MatchLevel.NORMALISED, named[0])
    if named:
        return FilingLink(lookalikes=named, tied=True)
    lookalikes = tuple(filing for filing in unclaimed if looks_alike(invoice, filing, rules))
    shortened = [filing for filing in lookalikes if is_shortened(invoice.number, filing.number)]
    if rules.accept_shortened_number and len(shortened) == 1:
        return FilingLink(MatchLevel.SHORTENED, shortened[0])
    if rules.accept_match_without_number and len(lookalikes) == 1:
        return FilingLink(MatchLevel.INFERRED, lookalikes[0])
    return FilingLink(lookalikes=lookalikes)


def refuse_shared(links: dict[str, FilingLink]) -> dict[str, FilingLink]:
    claims = Counter(link.filing.row_id for link in links.values() if link.filing)
    return {
        entry_number: FilingLink(lookalikes=(link.filing,), tied=True)
        if link.filing and claims[link.filing.row_id] > 1
        else link
        for entry_number, link in links.items()
    }
