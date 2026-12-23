from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal

from simulator import records
from simulator.numbers import drop_zeros, financial_year, split_parts

PRICE_PERCENT = Decimal("0.5")
PRICE_TOTAL = Decimal(100)
TAX_GAP = Decimal(1)


def same_number_key(number):
    return tuple(drop_zeros(part).lower() for part in split_parts(number))


def tax_heads(document):
    return document.igst, document.cgst, document.sgst


class Auditor:
    def __init__(self, dataset):
        self.dataset = dataset
        self.orders = {same_number_key(order.number): order for order in dataset.orders}
        self.received = defaultdict(Counter)
        for receipt in dataset.receipts:
            for line in receipt.lines:
                self.received[receipt.order.number][line.item.code] += line.quantity
        self.billed = defaultdict(Counter)
        self.seen = set()
        self.overpayment = Counter()
        next_month = (dataset.period_start + timedelta(days=32)).replace(day=1)
        self.period_end = next_month - timedelta(days=1)

    def findings(self):
        entries = sorted(
            self.dataset.invoices, key=lambda entry: (entry.invoice.issued_on, entry.invoice.entry_number)
        )
        return {entry.invoice.entry_number: self.check(entry.invoice) for entry in entries}

    def check(self, invoice):
        identity = (
            invoice.supplier.gstin,
            same_number_key(invoice.number),
            financial_year(invoice.issued_on),
        )
        if identity in self.seen:
            return {records.DUPLICATE}
        self.seen.add(identity)
        order = self.orders.get(same_number_key(invoice.quoted_order))
        if order is None or order.supplier != invoice.supplier:
            return {records.AMBIGUOUS if self.fitting_orders(invoice) else records.MISSING_ORDER}
        if not self.received[order.number]:
            return {records.MISSING_RECEIPT}
        return (
            self.price_findings(invoice, order)
            | self.quantity_findings(invoice, order)
            | self.tax_findings(invoice, order)
            | self.gstr2b_findings(invoice)
        )

    def fitting_orders(self, invoice):
        wanted = {(line.item.code, line.unit_price) for line in invoice.lines}
        return [
            order
            for order in self.dataset.orders
            if order.supplier == invoice.supplier
            and wanted <= {(line.item.code, line.unit_price) for line in order.lines}
        ]

    def price_findings(self, invoice, order):
        agreed = {line.item.code: line.unit_price for line in order.lines}
        gaps = [(line, line.unit_price - agreed[line.item.code]) for line in invoice.lines]
        wide = any(abs(gap) * 100 > PRICE_PERCENT * agreed[line.item.code] for line, gap in gaps)
        total = sum(abs(gap) * line.quantity * (1 + line.rate / 100) for line, gap in gaps)
        return {records.PRICE} if wide or total > PRICE_TOTAL else set()

    def quantity_findings(self, invoice, order):
        agreed = {line.item.code: line for line in order.lines}
        found = set()
        for line in invoice.lines:
            code = line.item.code
            limit = min(agreed[code].quantity, self.received[order.number][code])
            payable = min(line.quantity, limit - self.billed[order.number][code])
            extra = line.quantity - payable
            if extra > 0:
                found.add(records.QUANTITY)
            overcharge = (line.unit_price - agreed[code].unit_price) * payable + line.unit_price * extra
            self.overpayment[invoice.entry_number] += overcharge * (1 + line.rate / 100)
            self.billed[order.number][code] += payable
        return found

    def tax_findings(self, invoice, order):
        rates = {line.item.code: line.item.rate for line in order.lines}
        same_state = invoice.supplier.state == invoice.place_of_supply
        wrong_rate = any(line.rate != rates[line.item.code] for line in invoice.lines)
        wrong_head = any(line.igst if same_state else line.cgst + line.sgst for line in invoice.lines)
        filing = self.filing_for(invoice)
        blocked = filing is not None and not filing.credit_available
        differs = filing is not None and self.filed_tax_differs(invoice, filing)
        return {records.TAX} if wrong_rate or wrong_head or blocked or differs else set()

    def filed_tax_differs(self, invoice, filing):
        charged = [sum(amounts) for amounts in zip(*map(tax_heads, invoice.lines), strict=True)]
        return any(abs(a - b) > TAX_GAP for a, b in zip(charged, tax_heads(filing), strict=True))

    def filing_for(self, invoice):
        taxable = sum(line.taxable for line in invoice.lines)
        matches = [
            filing
            for filing in self.dataset.filings
            if filing.supplier == invoice.supplier
            and filing.issued_on == invoice.issued_on
            and (
                same_number_key(filing.number) == same_number_key(invoice.number) or filing.taxable == taxable
            )
        ]
        assert len(matches) <= 1
        return matches[0] if matches else None

    def gstr2b_findings(self, invoice):
        due = invoice.issued_on <= self.period_end
        return {records.MISSING_GSTR2B} if due and self.filing_for(invoice) is None else set()
