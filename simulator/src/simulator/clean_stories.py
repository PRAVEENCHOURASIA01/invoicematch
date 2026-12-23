from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

from simulator.money import ZERO, down_to_paise, percent_of
from simulator.numbers import last_part, mistyped, rewritten
from simulator.records import CLEARED, WAITING, Answer, Booking, Case, Filing, Invoice, Order, Supplier
from simulator.world import World, ordered_quantities, split_quantities, with_line


def clean_answer(order: Order) -> Answer:
    return Answer(CLEARED, (), order.number, ZERO, ZERO)


def plain_case(
    world: World,
    line_count: int | None = None,
    taxed: bool = False,
    accepts: Callable[[Supplier], bool] = lambda supplier: True,
) -> Case:
    return delivered_and_billed(world, world.order(world.supplier(accepts), line_count, taxed))


def delivered_and_billed(world: World, order: Order) -> Case:
    issued_on = world.day(4, 28)
    quantities = ordered_quantities(order)
    receipt = world.receipt(order, quantities, issued_on - timedelta(days=world.rng.randint(0, 3)))
    invoice = world.invoice(order, quantities, issued_on)
    return Case((order,), (receipt,), (Booking(invoice, clean_answer(order)),), (world.filing(invoice),))


def with_invoice(case: Case, invoice: Invoice) -> Case:
    return replace(case, bookings=(replace(case.bookings[0], invoice=invoice),))


def exact_match(world: World) -> Case:
    return plain_case(world)


def number_format_differs(world: World) -> Case:
    case = plain_case(world)
    invoice = case.bookings[0].invoice
    number = rewritten(invoice.number, world.rng)
    quoted = rewritten(invoice.quoted_order, world.rng) if world.rng.randint(0, 1) else invoice.quoted_order
    return with_invoice(case, replace(invoice, number=number, quoted_order=quoted))


def number_shortened_by_clerk(world: World) -> Case:
    case = plain_case(world, accepts=lambda supplier: bool(supplier.series))
    invoice = case.bookings[0].invoice
    return with_invoice(case, replace(invoice, number=last_part(invoice.number)))


def number_mistyped_by_clerk(world: World) -> Case:
    case = plain_case(world)
    invoice = case.bookings[0].invoice
    return with_invoice(case, replace(invoice, number=mistyped(invoice.number, world.rng)))


def partial_deliveries(world: World) -> Case:
    order = world.order(world.supplier())
    first, second = split_quantities(order, world.rng)
    first_day, second_day = world.day(4, 14), world.day(17, 28)
    receipts = (world.receipt(order, first, first_day), world.receipt(order, second, second_day))
    invoices = (world.invoice(order, first, first_day), world.invoice(order, second, second_day))
    return billed_in_parts(world, order, receipts, invoices)


def two_invoices_one_delivery(world: World) -> Case:
    order = world.order(world.supplier())
    first, second = split_quantities(order, world.rng)
    receipts = (world.receipt(order, ordered_quantities(order), world.day(1, 4)),)
    invoices = (
        world.invoice(order, first, world.day(5, 14)),
        world.invoice(order, second, world.day(17, 28)),
    )
    return billed_in_parts(world, order, receipts, invoices)


def billed_in_parts(world: World, order: Order, receipts: tuple, invoices: tuple[Invoice, ...]) -> Case:
    return Case(
        (order,),
        receipts,
        tuple(Booking(invoice, clean_answer(order)) for invoice in invoices),
        tuple(world.filing(invoice) for invoice in invoices),
    )


def billed_less_than_received(world: World) -> Case:
    order = world.order(world.supplier())
    first, _ = split_quantities(order, world.rng)
    issued_on = world.day(5, 28)
    receipts = (world.receipt(order, ordered_quantities(order), issued_on),)
    return billed_in_parts(world, order, receipts, (world.invoice(order, first, issued_on),))


def price_within_limit(world: World) -> Case:
    case = plain_case(world, line_count=1)
    invoice = case.bookings[0].invoice
    line = invoice.lines[0]
    by_percent = percent_of(line.unit_price, world.limits["harmless_price_percent"])
    by_total = world.limits["harmless_price_total"] / (line.quantity * (1 + line.rate / 100))
    increase = down_to_paise(min(by_percent, by_total))
    raised = with_line(invoice, 0, unit_price=line.unit_price + increase)
    return replace(with_invoice(case, raised), filings=(world.filing(raised),))


def rounding_difference(world: World) -> Case:
    case = plain_case(world, taxed=True)
    invoice, filing = case.bookings[0].invoice, case.filings[0]
    gap = world.small_amount(world.limits["harmless_rounding"])
    whole_rupees = invoice.total.quantize(Decimal(1)).quantize(Decimal("0.01"))
    return replace(
        with_invoice(case, replace(invoice, total=whole_rupees)),
        filings=(shift_tax(filing, gap),),
    )


def shift_tax(filing: Filing, gap: Decimal) -> Filing:
    if filing.igst:
        return replace(filing, igst=filing.igst - gap, total=filing.total - gap)
    return replace(filing, cgst=filing.cgst - gap, sgst=filing.sgst - gap, total=filing.total - 2 * gap)


def similar_invoice_numbers(world: World) -> Case:
    supplier = world.supplier()
    letter, digit = world.next_letter(), world.rng.randint(1, 9)
    numbers = (f"{letter}-1{digit}", f"{letter}1-{digit}")
    parts = [renumbered(world, supplier, number) for number in numbers]
    return joined(parts)


def renumbered(world: World, supplier: Supplier, number: str) -> Case:
    order = world.order(supplier)
    issued_on = world.day(4, 28)
    receipts = (world.receipt(order, ordered_quantities(order), issued_on),)
    invoice = world.invoice(order, ordered_quantities(order), issued_on, number=number)
    return billed_in_parts(world, order, receipts, (invoice,))


def joined(cases: list[Case]) -> Case:
    return Case(
        tuple(order for case in cases for order in case.orders),
        tuple(receipt for case in cases for receipt in case.receipts),
        tuple(booking for case in cases for booking in case.bookings),
        tuple(filing for case in cases for filing in case.filings),
    )


def filed_late(world: World) -> Case:
    order = world.order(world.supplier())
    issued_on = world.day_before_period()
    receipts = (world.receipt(order, ordered_quantities(order), issued_on),)
    return billed_in_parts(
        world, order, receipts, (world.invoice(order, ordered_quantities(order), issued_on),)
    )


def number_reused_next_year(world: World) -> Case:
    supplier = world.supplier(lambda candidate: "{year}" not in candidate.pattern)
    last_year, this_year = world.day_before_period(), world.day(4, 28)
    number = world.invoice_number(supplier, last_year)
    parts = []
    for issued_on in (last_year, this_year):
        order = world.order(supplier)
        receipts = (world.receipt(order, ordered_quantities(order), issued_on),)
        invoice = world.invoice(order, ordered_quantities(order), issued_on, number=number)
        parts.append(billed_in_parts(world, order, receipts, (invoice,)))
    return joined(parts)


def not_due_in_gstr2b(world: World) -> Case:
    order = world.order(world.supplier())
    issued_on = world.day_after_period()
    receipt = world.receipt(order, ordered_quantities(order), issued_on)
    invoice = world.invoice(order, ordered_quantities(order), issued_on)
    answer = replace(clean_answer(order), outcome=WAITING)
    return Case((order,), (receipt,), (Booking(invoice, answer),), ())


CLEAN_STORIES = {
    story.__name__: story
    for story in (
        exact_match,
        number_format_differs,
        partial_deliveries,
        two_invoices_one_delivery,
        billed_less_than_received,
        price_within_limit,
        rounding_difference,
        similar_invoice_numbers,
        filed_late,
        number_shortened_by_clerk,
        number_mistyped_by_clerk,
        number_reused_next_year,
        not_due_in_gstr2b,
    )
}
