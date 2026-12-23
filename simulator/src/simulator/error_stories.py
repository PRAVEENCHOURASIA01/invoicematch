from dataclasses import replace
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from simulator.clean_stories import clean_answer, joined, plain_case
from simulator.money import ZERO, down_to_paise, invoice_line, percent_of, tax_of, to_paise, total_of
from simulator.numbers import mistyped, rewritten
from simulator.records import (
    AMBIGUOUS,
    DUPLICATE,
    MISSING_GSTR2B,
    MISSING_ORDER,
    MISSING_RECEIPT,
    NEEDS_REVIEW,
    PRICE,
    QUANTITY,
    TAX,
    Answer,
    Booking,
    Case,
    Filing,
    Invoice,
    Order,
    OrderLine,
    Receipt,
)
from simulator.world import World, ordered_quantities, split_quantities, with_line

BLOCKED_CREDIT = "Supplier and place of supply are in the same State while recipient is in another State"


def problem(
    exceptions: tuple[str, ...], order_number: str | None, overpayment: Decimal, credit: Decimal = ZERO
) -> Answer:
    return Answer(NEEDS_REVIEW, exceptions, order_number, max(ZERO, overpayment), credit)


def overbilled(world: World, case: Case, wrong: Invoice, exceptions: tuple[str, ...]) -> Case:
    correct = case.bookings[0]
    answer = problem(exceptions, correct.answer.order_number, wrong.total - correct.invoice.total)
    return replace(case, bookings=(Booking(wrong, answer),), filings=(world.filing(wrong),))


def reanswered(case: Case, answer: Answer, **changes: tuple) -> Case:
    return replace(case, bookings=(replace(case.bookings[0], answer=answer),), **changes)


def any_line(world: World, invoice: Invoice) -> int:
    return world.rng.randrange(len(invoice.lines))


def price_changed(invoice: Invoice, index: int, percent: Decimal) -> Invoice:
    price = invoice.lines[index].unit_price
    return with_line(invoice, index, unit_price=price + to_paise(percent_of(price, percent)))


def overcharge_percent(world: World) -> Decimal:
    smallest, largest = world.limits["small_overcharge_percent"], world.limits["large_overcharge_percent"]
    bands = ((smallest, Decimal(2)), (Decimal(2), Decimal(8)), (Decimal(8), largest))
    return world.percent_between(*world.rng.choice(bands))


def price_overcharge(world: World) -> Case:
    case = plain_case(world)
    invoice = case.bookings[0].invoice
    wrong = price_changed(invoice, any_line(world, invoice), overcharge_percent(world))
    return overbilled(world, case, wrong, (PRICE,))


def price_undercharge(world: World) -> Case:
    case = plain_case(world)
    invoice = case.bookings[0].invoice
    percent = -world.percent_between(Decimal(1), Decimal(10))
    return overbilled(world, case, price_changed(invoice, any_line(world, invoice), percent), (PRICE,))


def price_creep(world: World) -> Case:
    supplier = world.supplier()
    item = world.pick_items(supplier, 1, taxed=False)[0]
    price = world.unit_price(item)
    quantity = (world.limits["creep_minimum_value"] / price).quantize(Decimal(1), rounding=ROUND_CEILING)
    order = world.order_of(supplier, [OrderLine(item, quantity, price)])
    issued_on = world.day(4, 28)
    correct = world.invoice(order, [quantity], issued_on)
    increase = down_to_paise(percent_of(price, world.limits["creep_percent"]))
    case = Case(
        (order,), (world.receipt(order, [quantity], issued_on),), (Booking(correct, clean_answer(order)),)
    )
    return overbilled(world, case, with_line(correct, 0, unit_price=price + increase), (PRICE,))


def quantity_error(world: World, billed_changes_order: bool) -> tuple[Case, int, Decimal]:
    order = world.order(world.supplier())
    index = world.rng.randrange(len(order.lines))
    ordered = ordered_quantities(order)
    gap = Decimal(max(1, int(percent_of(ordered[index], world.percent_between(Decimal(5), Decimal(40))))))
    received = list(ordered)
    received[index] += gap if billed_changes_order else -gap
    correct = ordered if billed_changes_order else received
    issued_on = world.day(4, 28)
    invoice = world.invoice(order, correct, issued_on)
    case = Case(
        (order,), (world.receipt(order, received, issued_on),), (Booking(invoice, clean_answer(order)),)
    )
    return case, index, correct[index] + gap


def billed_more_than_received(world: World) -> Case:
    case, index, quantity = quantity_error(world, billed_changes_order=False)
    return overbilled(world, case, with_line(case.bookings[0].invoice, index, quantity=quantity), (QUANTITY,))


def billed_more_than_ordered(world: World) -> Case:
    case, index, quantity = quantity_error(world, billed_changes_order=True)
    return overbilled(world, case, with_line(case.bookings[0].invoice, index, quantity=quantity), (QUANTITY,))


def second_invoice_overbills(world: World) -> Case:
    order = world.order(world.supplier())
    first, second = split_quantities(order, world.rng)
    first_day, second_day = world.day(4, 14), world.day(17, 28)
    receipts = (world.receipt(order, first, first_day), world.receipt(order, second, second_day))
    good, correct = world.invoice(order, first, first_day), world.invoice(order, second, second_day)
    index = any_line(world, correct)
    extra = Decimal(max(1, int(second[index]) // world.rng.randint(3, 10)))
    wrong = with_line(correct, index, quantity=second[index] + extra)
    bookings = (
        Booking(good, clean_answer(order)),
        Booking(wrong, problem((QUANTITY,), order.number, wrong.total - correct.total)),
    )
    return Case((order,), receipts, bookings, (world.filing(good), world.filing(wrong)))


def billed_again_with_new_number(world: World) -> Case:
    order = world.order(world.supplier())
    quantities = ordered_quantities(order)
    receipts = (world.receipt(order, quantities, world.day(1, 3)),)
    good = world.invoice(order, quantities, world.day(4, 14))
    again = world.invoice(order, quantities, world.day(17, 28))
    bookings = (
        Booking(good, clean_answer(order)),
        Booking(again, problem((QUANTITY,), order.number, again.total)),
    )
    return Case((order,), receipts, bookings, (world.filing(good), world.filing(again)))


def wrong_tax_rate(world: World) -> Case:
    case = plain_case(world, taxed=True)
    invoice = case.bookings[0].invoice
    index = any_line(world, invoice)
    rates = [rate for rate in (Decimal(5), Decimal(18), Decimal(40)) if rate != invoice.lines[index].rate]
    return overbilled(world, case, with_line(invoice, index, rate=world.rng.choice(rates)), (TAX,))


def wrong_tax_head(world: World) -> Case:
    case = plain_case(world, taxed=True)
    invoice = case.bookings[0].invoice
    wrongly_same_state = invoice.supplier.state != invoice.place_of_supply
    lines = tuple(
        invoice_line(line.item, line.quantity, line.unit_price, line.rate, wrongly_same_state)
        for line in invoice.lines
    )
    wrong = replace(invoice, lines=lines, total=total_of(lines))
    answer = problem((TAX,), case.orders[0].number, ZERO, tax_of(lines))
    return replace(case, bookings=(Booking(wrong, answer),), filings=(world.filing(wrong),))


def reduced(amount: Decimal, percent: Decimal, smallest: Decimal) -> Decimal:
    return amount - max(smallest, to_paise(percent_of(amount, percent))) if amount else amount


def gstr2b_tax_differs(world: World) -> Case:
    case = plain_case(world, taxed=True)
    filing = case.filings[0]
    percent = world.percent_between(Decimal(2), Decimal(30))
    smallest = world.limits["smallest_tax_gap"]
    heads = {name: reduced(getattr(filing, name), percent, smallest) for name in ("igst", "cgst", "sgst")}
    taxable = reduced(filing.taxable, percent, smallest) if world.rng.randint(0, 1) else filing.taxable
    changed = replace(filing, taxable=taxable, **heads, total=taxable + sum(heads.values(), ZERO))
    credit = filed_tax(filing) - filed_tax(changed)
    return reanswered(case, problem((TAX,), case.orders[0].number, ZERO, credit), filings=(changed,))


def filed_tax(filing: Filing) -> Decimal:
    return filing.igst + filing.cgst + filing.sgst


def credit_not_available(world: World) -> Case:
    order = world.order(world.supplier(lambda candidate: candidate.state != world.buyer_state), taxed=True)
    quantities, issued_on = ordered_quantities(order), world.day(4, 28)
    invoice = world.invoice(order, quantities, issued_on, place_of_supply=order.supplier.state)
    filing = replace(world.filing(invoice), credit_available=False, credit_reason=BLOCKED_CREDIT)
    answer = problem((TAX,), order.number, ZERO, tax_of(invoice.lines))
    receipts = (world.receipt(order, quantities, issued_on),)
    return Case((order,), receipts, (Booking(invoice, answer),), (filing,))


def booked_twice(world: World, reformat: bool) -> Case:
    case = plain_case(world)
    first = case.bookings[0]
    number = rewritten(first.invoice.number, world.rng) if reformat else first.invoice.number
    later = first.invoice.booked_on + timedelta(days=world.rng.randint(5, 15))
    copy = replace(first.invoice, number=number, booked_on=later)
    answer = problem((DUPLICATE,), first.answer.order_number, copy.total)
    return replace(case, bookings=(first, Booking(copy, answer)))


def repeated_invoice(world: World) -> Case:
    return booked_twice(world, reformat=False)


def repeated_invoice_reformatted(world: World) -> Case:
    return booked_twice(world, reformat=True)


def rare_order(world: World) -> Order:
    supplier, item = world.take_rare_item()
    return world.order_of(supplier, [OrderLine(item, world.quantity(item), world.unit_price(item))])


def billed_without_order(world: World, quoted_order: str | None = None) -> Case:
    unseen = rare_order(world)
    invoice = world.invoice(unseen, ordered_quantities(unseen), world.day(4, 28))
    if quoted_order is not None:
        invoice = replace(invoice, quoted_order=quoted_order)
    answer = problem((MISSING_ORDER,), None, invoice.total)
    return Case(bookings=(Booking(invoice, answer),), filings=(world.filing(invoice),))


def order_unknown(world: World) -> Case:
    return billed_without_order(world)


def order_not_quoted(world: World) -> Case:
    return billed_without_order(world, quoted_order="")


def order_of_other_supplier(world: World) -> Case:
    unseen = billed_without_order(world)
    impostor = unseen.bookings[0].invoice.supplier
    genuine = plain_case(world, accepts=lambda supplier: supplier != impostor)
    invoice = replace(unseen.bookings[0].invoice, quoted_order=genuine.orders[0].number)
    return joined([genuine, replace(unseen, bookings=(replace(unseen.bookings[0], invoice=invoice),))])


def not_received(world: World) -> Case:
    case = plain_case(world)
    answer = problem((MISSING_RECEIPT,), case.orders[0].number, case.bookings[0].invoice.total)
    return reanswered(case, answer, receipts=())


def not_in_gstr2b(world: World) -> Case:
    case = plain_case(world, taxed=True)
    credit = tax_of(case.bookings[0].invoice.lines)
    return reanswered(case, problem((MISSING_GSTR2B,), case.orders[0].number, ZERO, credit), filings=())


def order_for_two_equal_invoices(world: World) -> tuple[Order, list[Decimal], date, tuple[Receipt, ...]]:
    supplier = world.supplier()
    item = world.pick_items(supplier, 1, taxed=True)[0]
    half = [world.quantity(item)]
    order = world.order_of(supplier, [OrderLine(item, half[0] * 2, world.unit_price(item))])
    issued_on = world.day(4, 28)
    return (
        order,
        half,
        issued_on,
        (
            world.receipt(order, half, issued_on),
            world.receipt(order, half, issued_on),
        ),
    )


def twin_invoice_filed_instead(world: World) -> Case:
    order, half, issued_on, receipts = order_for_two_equal_invoices(world)
    booked, never_booked = world.invoice(order, half, issued_on), world.invoice(order, half, issued_on)
    answer = problem((MISSING_GSTR2B,), order.number, ZERO, tax_of(booked.lines))
    return Case((order,), receipts, (Booking(booked, answer),), (world.filing(never_booked),))


def repeated_invoice_mistyped(world: World) -> Case:
    order, half, issued_on, receipts = order_for_two_equal_invoices(world)
    first = world.invoice(order, half, issued_on)
    later = first.booked_on + timedelta(days=world.rng.randint(5, 15))
    copy = replace(first, number=mistyped(first.number, world.rng), booked_on=later)
    answer = problem((DUPLICATE,), order.number, copy.total)
    bookings = (Booking(first, clean_answer(order)), Booking(copy, answer))
    return Case((order,), receipts, bookings, (world.filing(first),))


def order_left_out(world: World, order: Order, order_number: str | None) -> Case:
    quantities, issued_on = ordered_quantities(order), world.day(4, 28)
    invoice = replace(world.invoice(order, quantities, issued_on), quoted_order="")
    answer = problem((AMBIGUOUS,), order_number, invoice.total)
    receipts = (world.receipt(order, quantities, issued_on),)
    return Case((order,), receipts, (Booking(invoice, answer),), (world.filing(invoice),))


def one_order_fits(world: World) -> Case:
    order = rare_order(world)
    return order_left_out(world, order, order.number)


def two_orders_fit(world: World) -> Case:
    order = rare_order(world)
    twin = world.order_of(order.supplier, order.lines)
    received = world.receipt(twin, ordered_quantities(twin), world.day(1, 4))
    return joined([order_left_out(world, order, None), Case((twin,), (received,))])


def price_quantity_and_gstr2b(world: World) -> Case:
    order = world.order(world.supplier(), taxed=True)
    index = world.rng.randrange(len(order.lines))
    ordered = ordered_quantities(order)
    received = list(ordered)
    received[index] -= max(1, int(ordered[index]) // world.rng.randint(4, 12))
    issued_on = world.day(4, 28)
    correct = world.invoice(order, received, issued_on)
    more = with_line(correct, index, quantity=ordered[index])
    wrong = price_changed(more, index, overcharge_percent(world))
    answer = problem(
        (PRICE, QUANTITY, MISSING_GSTR2B), order.number, wrong.total - correct.total, tax_of(correct.lines)
    )
    return Case((order,), (world.receipt(order, received, issued_on),), (Booking(wrong, answer),))


ERROR_STORIES = {
    story.__name__: story
    for story in (
        price_overcharge,
        price_creep,
        price_undercharge,
        billed_more_than_received,
        billed_more_than_ordered,
        second_invoice_overbills,
        billed_again_with_new_number,
        wrong_tax_rate,
        wrong_tax_head,
        gstr2b_tax_differs,
        credit_not_available,
        repeated_invoice,
        repeated_invoice_reformatted,
        repeated_invoice_mistyped,
        order_unknown,
        order_not_quoted,
        order_of_other_supplier,
        not_received,
        not_in_gstr2b,
        twin_invoice_filed_instead,
        two_orders_fit,
        one_order_fits,
        price_quantity_and_gstr2b,
    )
}
