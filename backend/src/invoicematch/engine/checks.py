from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from invoicematch.engine.filings import FilingLink, heads_agree, tax_of, taxable_of
from invoicematch.engine.models import (
    ExceptionType,
    Filing,
    Finding,
    Invoice,
    InvoiceLine,
    MatchLevel,
    OrderLine,
    Rules,
    TaxHeads,
)
from invoicematch.engine.money import ZERO, never_negative, percent_of, to_paise, with_tax
from invoicematch.engine.orders import OrderLink
from invoicematch.engine.repeats import Repeat


@dataclass(frozen=True)
class SettledLine:
    invoiced: InvoiceLine
    agreed: OrderLine
    received: Decimal
    billed_before: Decimal
    payable: Decimal
    receipt_rows: tuple[str, ...]
    earlier_rows: tuple[str, ...]

    @property
    def extra(self) -> Decimal:
        return self.invoiced.quantity - self.payable

    @property
    def price_gap(self) -> Decimal:
        return self.invoiced.unit_price - self.agreed.unit_price

    @property
    def overcharge(self) -> Decimal:
        return with_tax(never_negative(self.price_gap) * self.payable, self.invoiced.rate)

    @property
    def row_ids(self) -> tuple[str, ...]:
        return self.invoiced.row_id, self.agreed.row_id, *self.receipt_rows


def invoice_rows(invoice: Invoice) -> tuple[str, ...]:
    return tuple(line.row_id for line in invoice.lines)


def whole_invoice(
    kind: ExceptionType, rule: str, invoice: Invoice, facts: dict, row_ids: tuple[str, ...] = ()
) -> Finding:
    return Finding(kind, rule, facts, invoice.total, ZERO, invoice_rows(invoice) + row_ids)


def check_repeat(invoice: Invoice, repeat: Repeat) -> Finding:
    first = repeat.first
    facts = {
        "invoice_number": invoice.number,
        "first_entry": first.entry_number,
        "first_invoice_number": first.number,
        "first_invoice_date": first.issued_on,
        "first_invoice_total": first.total,
        "invoice_total": invoice.total,
    }
    return whole_invoice(ExceptionType.DUPLICATE, repeat.rule, invoice, facts, invoice_rows(first))


def check_order_link(invoice: Invoice, link: OrderLink) -> list[Finding]:
    if link.level in (MatchLevel.EXACT, MatchLevel.NORMALISED):
        return []
    facts = {
        "quoted_order": invoice.quoted_order,
        "possible_orders": tuple(order.number for order in link.candidates),
        "invoice_total": invoice.total,
    }
    rows = tuple(line.row_id for order in link.candidates for line in order.lines)
    if link.candidates:
        rule = "ORDER_ONLY_SUGGESTED" if link.order else "ORDER_TIED"
        return [whole_invoice(ExceptionType.AMBIGUOUS, rule, invoice, facts, rows)]
    rule = "ORDER_OF_OTHER_SUPPLIER" if link.belongs_to_other_supplier else "ORDER_NOT_FOUND"
    return [whole_invoice(ExceptionType.MISSING_ORDER, rule, invoice, facts)]


def check_receipts(invoice: Invoice, lines: Sequence[SettledLine]) -> list[Finding]:
    missing = [line for line in lines if not line.receipt_rows]
    if not missing:
        return []
    facts = {
        "order_number": missing[0].agreed.order_number,
        "items_without_receipt": tuple(line.invoiced.item_code for line in missing),
        "invoice_total": invoice.total,
    }
    rows = tuple(row for line in missing for row in line.row_ids)
    unreceived = sum((line.invoiced.taxable + line.invoiced.tax.total for line in missing), ZERO)
    risk = invoice.total if len(missing) == len(lines) else unreceived
    return [Finding(ExceptionType.MISSING_RECEIPT, "RECEIPT_NOT_FOUND", facts, risk, ZERO, rows)]


def price_finding(line: SettledLine, rule: str) -> Finding:
    facts = {
        "item_code": line.invoiced.item_code,
        "invoiced_price": line.invoiced.unit_price,
        "agreed_price": line.agreed.unit_price,
        "quantity": line.payable,
        "order_number": line.agreed.order_number,
    }
    return Finding(ExceptionType.PRICE, rule, facts, line.overcharge, ZERO, line.row_ids)


def check_prices(lines: Sequence[SettledLine], rules: Rules) -> list[Finding]:
    changed = [line for line in lines if line.price_gap]
    wide = [
        line
        for line in changed
        if abs(line.price_gap) > percent_of(line.agreed.unit_price, rules.price_percent)
    ]
    total = sum((line.overcharge for line in changed), ZERO)
    if total > rules.price_total_per_invoice:
        return [
            price_finding(line, "PRICE_OVER_LIMIT" if line in wide else "PRICE_TOTAL_OVER_LIMIT")
            for line in changed
        ]
    return [price_finding(line, "PRICE_OVER_LIMIT") for line in wide]


def check_quantities(lines: Sequence[SettledLine], rules: Rules) -> list[Finding]:
    return [
        quantity_finding(line) for line in lines if line.receipt_rows and abs(line.extra) > rules.quantity
    ]


def quantity_finding(line: SettledLine) -> Finding:
    facts = {
        "item_code": line.invoiced.item_code,
        "invoiced_quantity": line.invoiced.quantity,
        "ordered_quantity": line.agreed.quantity,
        "received_quantity": line.received,
        "already_invoiced": line.billed_before,
        "extra_quantity": line.extra,
        "invoiced_price": line.invoiced.unit_price,
        "order_number": line.agreed.order_number,
    }
    risk = with_tax(never_negative(line.extra) * line.invoiced.unit_price, line.invoiced.rate)
    rows = line.row_ids + line.earlier_rows
    return Finding(ExceptionType.QUANTITY, "QUANTITY_OVER_BILLABLE", facts, risk, ZERO, rows)


def check_rates_against_order(lines: Sequence[SettledLine]) -> list[Finding]:
    return [rate_finding(line) for line in lines if line.invoiced.rate != line.agreed.rate]


def rate_finding(line: SettledLine) -> Finding:
    agreed_value = line.payable * line.agreed.unit_price
    risk = to_paise(percent_of(agreed_value, line.invoiced.rate - line.agreed.rate))
    facts = {
        "item_code": line.invoiced.item_code,
        "invoiced_rate": line.invoiced.rate,
        "agreed_rate": line.agreed.rate,
        "order_number": line.agreed.order_number,
    }
    return Finding(
        ExceptionType.TAX, "TAX_RATE_DIFFERS_FROM_ORDER", facts, never_negative(risk), ZERO, line.row_ids
    )


def expected_tax(line: InvoiceLine, same_state: bool) -> TaxHeads:
    if same_state:
        half = to_paise(percent_of(line.taxable, line.rate / 2))
        return TaxHeads(ZERO, half, half, line.tax.cess)
    return TaxHeads(to_paise(percent_of(line.taxable, line.rate)), ZERO, ZERO, line.tax.cess)


def wrong_heads(invoice: Invoice, same_state: bool) -> bool:
    tax = tax_of(invoice)
    return bool(tax.igst) if same_state else bool(tax.cgst or tax.sgst)


def check_invoice_itself(invoice: Invoice, rules: Rules) -> list[Finding]:
    same_state = invoice.supplier_gstin[:2] == invoice.place_of_supply
    return [
        *check_heads(invoice, same_state),
        *check_line_arithmetic(invoice, same_state, rules),
        *check_total(invoice, rules),
    ]


def check_heads(invoice: Invoice, same_state: bool) -> list[Finding]:
    if not wrong_heads(invoice, same_state):
        return []
    facts = {
        "supplier_state": invoice.supplier_gstin[:2],
        "place_of_supply": invoice.place_of_supply,
        "expected": "CGST and SGST" if same_state else "IGST",
        "charged": "IGST" if same_state else "CGST and SGST",
        "tax_charged": tax_of(invoice).total,
    }
    return [
        Finding(
            ExceptionType.TAX, "TAX_HEAD_WRONG", facts, ZERO, tax_of(invoice).total, invoice_rows(invoice)
        )
    ]


def check_line_arithmetic(invoice: Invoice, same_state: bool, rules: Rules) -> list[Finding]:
    findings = []
    for line in invoice.lines:
        value = to_paise(line.quantity * line.unit_price)
        if abs(line.taxable - value) > rules.invoice_total:
            facts = {"item_code": line.item_code, "stated_value": line.taxable, "calculated_value": value}
            risk = with_tax(never_negative(line.taxable - value), line.rate)
            findings.append(
                Finding(ExceptionType.PRICE, "LINE_VALUE_WRONG", facts, risk, ZERO, (line.row_id,))
            )
        findings += check_line_tax(line, same_state, rules)
    return findings


def check_line_tax(line: InvoiceLine, same_state: bool, rules: Rules) -> list[Finding]:
    if line.rate not in rules.allowed_rates:
        facts = {"item_code": line.item_code, "invoiced_rate": line.rate}
        return [
            Finding(ExceptionType.TAX, "TAX_RATE_NOT_ALLOWED", facts, ZERO, line.tax.total, (line.row_id,))
        ]
    expected = expected_tax(line, same_state).total
    if abs(line.tax.total - expected) <= rules.tax_per_head:
        return []
    facts = {
        "item_code": line.item_code,
        "stated_tax": line.tax.total,
        "calculated_tax": expected,
        "invoiced_rate": line.rate,
    }
    risk = never_negative(line.tax.total - expected)
    return [Finding(ExceptionType.TAX, "TAX_AMOUNT_WRONG", facts, risk, ZERO, (line.row_id,))]


def check_total(invoice: Invoice, rules: Rules) -> list[Finding]:
    calculated = taxable_of(invoice) + tax_of(invoice).total
    if abs(invoice.total - calculated) <= rules.invoice_total:
        return []
    facts = {"stated_total": invoice.total, "calculated_total": calculated}
    risk = never_negative(invoice.total - calculated)
    return [Finding(ExceptionType.PRICE, "INVOICE_TOTAL_WRONG", facts, risk, ZERO, invoice_rows(invoice))]


def check_filing(
    invoice: Invoice, link: FilingLink, covers_until: date | None, credit: Decimal, rules: Rules
) -> list[Finding]:
    if link.filing:
        return check_filed_values(invoice, link.filing, rules)
    if link.tied:
        facts = {"invoice_number": invoice.number, "filed_numbers": tuple(f.number for f in link.lookalikes)}
        rows = invoice_rows(invoice) + tuple(filing.row_id for filing in link.lookalikes)
        return [Finding(ExceptionType.AMBIGUOUS, "GSTR2B_TIED", facts, ZERO, credit, rows)]
    if is_not_due(invoice, covers_until):
        return []
    return [missing_filing(invoice, link, credit)]


def is_not_due(invoice: Invoice, covers_until: date | None) -> bool:
    return covers_until is None or invoice.issued_on > covers_until


def missing_filing(invoice: Invoice, link: FilingLink, credit: Decimal) -> Finding:
    facts = {
        "invoice_number": invoice.number,
        "invoice_date": invoice.issued_on,
        "tax_charged": tax_of(invoice).total,
        "possible_numbers": tuple(filing.number for filing in link.lookalikes),
    }
    rule = "GSTR2B_NUMBER_MAY_DIFFER" if link.lookalikes else "GSTR2B_NOT_FOUND"
    rows = invoice_rows(invoice) + tuple(filing.row_id for filing in link.lookalikes)
    return Finding(ExceptionType.MISSING_GSTR2B, rule, facts, ZERO, credit, rows)


def check_filed_values(invoice: Invoice, filing: Filing, rules: Rules) -> list[Finding]:
    charged = tax_of(invoice)
    rows = (*invoice_rows(invoice), filing.row_id)
    if filing.reverse_charge:
        facts = {"invoice_number": invoice.number, "tax_charged": charged.total}
        return [Finding(ExceptionType.TAX, "REVERSE_CHARGE", facts, ZERO, charged.total, rows)]
    if not filing.credit_available:
        facts = {"tax_charged": charged.total, "reason": filing.credit_reason}
        return [Finding(ExceptionType.TAX, "CREDIT_NOT_AVAILABLE", facts, ZERO, charged.total, rows)]
    same_value = abs(taxable_of(invoice) - filing.taxable) <= rules.invoice_total
    if same_value and heads_agree(charged, filing.tax, rules):
        return []
    facts = {
        "tax_charged": charged.total,
        "tax_filed": filing.tax.total,
        "taxable_invoiced": taxable_of(invoice),
        "taxable_filed": filing.taxable,
    }
    credit = never_negative(charged.total - filing.tax.total)
    return [Finding(ExceptionType.TAX, "TAX_DIFFERS_IN_GSTR2B", facts, ZERO, credit, rows)]
