from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from invoicematch.engine.models import Invoice, MatchLevel, OrderLine, Rules
from invoicematch.engine.money import percent_of
from invoicematch.engine.numbers import normalise


@dataclass(frozen=True)
class Order:
    number: str
    supplier_gstin: str
    lines: tuple[OrderLine, ...]


@dataclass(frozen=True)
class OrderLink:
    level: MatchLevel
    order: Order | None = None
    candidates: tuple[Order, ...] = ()
    belongs_to_other_supplier: bool = False


class OrderBook:
    def __init__(self, lines: Iterable[OrderLine]):
        grouped = defaultdict(list)
        for line in lines:
            grouped[line.order_number, line.supplier_gstin].append(line)
        self.orders = tuple(
            Order(number, supplier, tuple(grouped[number, supplier])) for number, supplier in sorted(grouped)
        )
        self._by_number = defaultdict(list)
        self._by_normalised = defaultdict(list)
        self._by_supplier = defaultdict(list)
        for order in self.orders:
            self._by_number[order.number].append(order)
            self._by_normalised[normalise(order.number)].append(order)
            self._by_supplier[order.supplier_gstin].append(order)

    def named(self, number: str) -> tuple[MatchLevel, list[Order]]:
        if not normalise(number):
            return MatchLevel.NONE, []
        if number in self._by_number:
            return MatchLevel.EXACT, self._by_number[number]
        return MatchLevel.NORMALISED, self._by_normalised.get(normalise(number), [])

    def of_supplier(self, gstin: str) -> list[Order]:
        return self._by_supplier.get(gstin, [])


def price_is_close(invoiced: OrderLine, agreed: OrderLine, rules: Rules) -> bool:
    gap = abs(invoiced.unit_price - agreed.unit_price)
    return gap <= percent_of(agreed.unit_price, rules.price_percent)


def order_fits(invoice: Invoice, order: Order, rules: Rules) -> bool:
    return bool(invoice.lines) and all(
        any(
            line.item_code == agreed.item_code and price_is_close(line, agreed, rules)
            for agreed in order.lines
        )
        for line in invoice.lines
    )


def find_order(invoice: Invoice, book: OrderBook, rules: Rules) -> OrderLink:
    level, named = book.named(invoice.quoted_order)
    own = tuple(order for order in named if order.supplier_gstin == invoice.supplier_gstin)
    if len(own) == 1:
        return OrderLink(level, own[0], own)
    if own:
        return OrderLink(MatchLevel.NONE, None, own)
    return suggest_order(invoice, book, rules, belongs_to_other_supplier=bool(named))


def suggest_order(
    invoice: Invoice, book: OrderBook, rules: Rules, belongs_to_other_supplier: bool
) -> OrderLink:
    fits = tuple(
        order for order in book.of_supplier(invoice.supplier_gstin) if order_fits(invoice, order, rules)
    )
    if len(fits) == 1:
        return OrderLink(MatchLevel.INFERRED, fits[0], fits, belongs_to_other_supplier)
    return OrderLink(MatchLevel.NONE, None, fits, belongs_to_other_supplier)
