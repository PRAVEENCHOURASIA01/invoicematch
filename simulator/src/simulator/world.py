from calendar import monthrange
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from random import Random

from simulator.masters import load_items, make_suppliers
from simulator.money import ZERO, invoice_line, to_paise, total_of
from simulator.numbers import financial_year
from simulator.records import Filing, Invoice, Item, Order, OrderLine, Receipt, ReceiptLine, Supplier
from simulator.settings import read_settings

REGULAR_ITEMS = 12
RARE_ITEMS = 8


def shuffled_numbers(prefix: str, first: int, count: int, rng: Random) -> Iterator[str]:
    numbers = list(range(first, first + count))
    rng.shuffle(numbers)
    return iter(f"{prefix}-{number}" for number in numbers)


class World:
    def __init__(self, seed: int):
        self.rng = Random(seed)
        self.scenarios = read_settings("scenarios")
        self.limits = {name: Decimal(value) for name, value in self.scenarios["limits"].items()}
        self.buyer_state = self.scenarios["buyer_state"]
        months = self.scenarios["months"]
        self.period_start = date.fromisoformat(f"{months[seed % len(months)]}-01")
        self.suppliers = make_suppliers(self.rng)
        self.regular_items: dict[str, list[Item]] = {}
        self.rare_items: dict[str, list[Item]] = {}
        self._share_items()
        self._next_invoice = {supplier.gstin: self.rng.randint(110, 140) for supplier in self.suppliers}
        self._order_numbers = shuffled_numbers("PO", 1001, 400, self.rng)
        self._receipt_numbers = shuffled_numbers("GRN", 5001, 600, self.rng)
        self._letters = iter("ABCDEFGHJKLMNPQRSTUVWXYZ")

    def _share_items(self) -> None:
        for supplier in self.suppliers:
            chosen = self.rng.sample(load_items(), REGULAR_ITEMS + RARE_ITEMS)
            self.regular_items[supplier.gstin] = chosen[:REGULAR_ITEMS]
            self.rare_items[supplier.gstin] = chosen[REGULAR_ITEMS:]

    def day(self, first: int, last: int) -> date:
        last_day = monthrange(self.period_start.year, self.period_start.month)[1]
        return self.period_start.replace(day=self.rng.randint(first, min(last, last_day)))

    def day_after_period(self) -> date:
        last_day = monthrange(self.period_start.year, self.period_start.month)[1]
        return self.period_start + timedelta(days=last_day + self.rng.randint(0, 9))

    def day_before_period(self) -> date:
        return self.period_start - timedelta(days=self.rng.randint(2, 20))

    def supplier(self, accepts: Callable[[Supplier], bool] = lambda supplier: True) -> Supplier:
        return self.rng.choice([supplier for supplier in self.suppliers if accepts(supplier)])

    def next_letter(self) -> str:
        return next(self._letters)

    def invoice_number(self, supplier: Supplier, issued_on: date) -> str:
        sequence = self._next_invoice[supplier.gstin]
        self._next_invoice[supplier.gstin] = sequence + 1
        return supplier.pattern.format(series=supplier.series, year=financial_year(issued_on), n=sequence)

    def take_rare_item(self) -> tuple[Supplier, Item]:
        supplier = self.supplier(lambda candidate: bool(self.rare_items[candidate.gstin]))
        return supplier, self.rare_items[supplier.gstin].pop()

    def pick_items(self, supplier: Supplier, count: int, taxed: bool) -> list[Item]:
        items = [item for item in self.regular_items[supplier.gstin] if item.rate > 0 or not taxed]
        return self.rng.sample(items, count)

    def unit_price(self, item: Item) -> Decimal:
        return Decimal(self.rng.randint(int(item.low * 100), int(item.high * 100))) / 100

    def quantity(self, item: Item) -> Decimal:
        amount = self.rng.randint(max(6, item.quantity // 2), item.quantity * 2)
        half = Decimal("0.5") if item.unit == "KG" and self.rng.randint(0, 1) else Decimal(0)
        return Decimal(amount) + half

    def order_of(self, supplier: Supplier, lines: Sequence[OrderLine]) -> Order:
        placed_on = self.period_start - timedelta(days=self.rng.randint(25, 60))
        return Order(next(self._order_numbers), placed_on, supplier, tuple(lines))

    def order(self, supplier: Supplier, line_count: int | None = None, taxed: bool = False) -> Order:
        count = line_count or self.rng.choice([1, 1, 2, 2, 3, 4])
        items = self.pick_items(supplier, count, taxed)
        lines = [OrderLine(item, self.quantity(item), self.unit_price(item)) for item in items]
        return self.order_of(supplier, lines)

    def receipt(self, order: Order, quantities: Sequence[Decimal], received_on: date) -> Receipt:
        lines = tuple(
            ReceiptLine(line.item, quantity) for line, quantity in zip(order.lines, quantities, strict=True)
        )
        return Receipt(next(self._receipt_numbers), received_on, order, lines)

    def invoice(
        self,
        order: Order,
        quantities: Sequence[Decimal],
        issued_on: date,
        number: str | None = None,
        place_of_supply: str | None = None,
    ) -> Invoice:
        place = place_of_supply or self.buyer_state
        same_state = order.supplier.state == place
        lines = tuple(
            invoice_line(line.item, quantity, line.unit_price, line.item.rate, same_state)
            for line, quantity in zip(order.lines, quantities, strict=True)
        )
        official_number = number or self.invoice_number(order.supplier, issued_on)
        return Invoice(
            supplier=order.supplier,
            number=official_number,
            issued_on=issued_on,
            booked_on=issued_on + timedelta(days=self.rng.randint(0, 4)),
            quoted_order=order.number,
            place_of_supply=place,
            lines=lines,
            total=total_of(lines),
            official_number=official_number,
        )

    def filing(self, invoice: Invoice) -> Filing:
        next_month = (self.period_start + timedelta(days=32)).replace(day=1)
        return Filing(
            supplier=invoice.supplier,
            number=invoice.number,
            issued_on=invoice.issued_on,
            filed_on=next_month + timedelta(days=self.rng.randint(0, 10)),
            place_of_supply=invoice.place_of_supply,
            taxable=sum((line.taxable for line in invoice.lines), ZERO),
            igst=sum((line.igst for line in invoice.lines), ZERO),
            cgst=sum((line.cgst for line in invoice.lines), ZERO),
            sgst=sum((line.sgst for line in invoice.lines), ZERO),
            cess=ZERO,
            total=invoice.total,
        )

    def small_amount(self, highest: Decimal) -> Decimal:
        return Decimal(self.rng.randint(1, int(highest * 100))) / 100

    def percent_between(self, lowest: Decimal, highest: Decimal) -> Decimal:
        return Decimal(self.rng.randint(int(lowest * 100), int(highest * 100))) / 100


def ordered_quantities(order: Order) -> list[Decimal]:
    return [line.quantity for line in order.lines]


def split_quantities(order: Order, rng: Random) -> tuple[list[Decimal], list[Decimal]]:
    first = [
        Decimal(rng.randint(int(line.quantity) // 3, int(line.quantity) * 2 // 3)) for line in order.lines
    ]
    second = [line.quantity - part for line, part in zip(order.lines, first, strict=True)]
    return first, second


def with_line(invoice: Invoice, index: int, **changes: Decimal) -> Invoice:
    old = invoice.lines[index]
    new = invoice_line(
        old.item,
        changes.get("quantity", old.quantity),
        to_paise(changes.get("unit_price", old.unit_price)),
        changes.get("rate", old.rate),
        invoice.supplier.state == invoice.place_of_supply,
    )
    lines = invoice.lines[:index] + (new,) + invoice.lines[index + 1 :]
    return replace(invoice, lines=lines, total=total_of(lines))
