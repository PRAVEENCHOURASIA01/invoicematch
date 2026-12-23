from dataclasses import replace
from datetime import date

from simulator.clean_stories import CLEAN_STORIES
from simulator.error_stories import ERROR_STORIES
from simulator.records import DUPLICATE, AnsweredInvoice, Booking, Case, Dataset
from simulator.world import World, ordered_quantities

APRIL = 4


def story_counts(world: World) -> dict[str, int]:
    counts = dict(world.scenarios["clean"]) | dict(world.scenarios["errors"])
    if world.period_start.month != APRIL:
        counts.pop("number_reused_next_year")
    return counts


def tell_stories(world: World) -> list[tuple[str, Case]]:
    stories = CLEAN_STORIES | ERROR_STORIES
    return [(name, stories[name](world)) for name, count in story_counts(world).items() for _ in range(count)]


def unbooked_filing(world: World) -> Case:
    order = world.order(world.supplier())
    invoice = world.invoice(order, ordered_quantities(order), world.day(1, 28))
    return Case(filings=(world.filing(invoice),))


def open_order(world: World) -> Case:
    order = world.order(world.supplier())
    if world.rng.randint(0, 1):
        return Case((order,), (world.receipt(order, ordered_quantities(order), world.day(1, 28)),))
    return Case((order,))


def background(world: World) -> list[Case]:
    unbooked = [unbooked_filing(world) for _ in range(world.scenarios["unbooked_filings"])]
    return unbooked + [open_order(world) for _ in range(world.scenarios["open_orders"])]


def filed_number(booking: Booking, filed: set[tuple[str, str, date]]) -> str | None:
    invoice = booking.invoice
    identity = (invoice.supplier.gstin, invoice.official_number, invoice.issued_on)
    is_copy = DUPLICATE in booking.answer.exceptions
    return invoice.official_number if identity in filed and not is_copy else None


def number_entries(world: World, told: list[tuple[str, Case]]) -> tuple[AnsweredInvoice, ...]:
    filed = {
        (filing.supplier.gstin, filing.number, filing.issued_on)
        for _, case in told
        for filing in case.filings
    }
    booked = [
        AnsweredInvoice(story, booking.invoice, booking.answer, filed_number(booking, filed))
        for story, case in told
        for booking in case.bookings
    ]
    world.rng.shuffle(booked)
    booked.sort(key=lambda entry: entry.invoice.booked_on)
    first = world.rng.randint(100, 900)
    return tuple(
        replace(entry, invoice=replace(entry.invoice, entry_number=f"VCH-{first + position:06d}"))
        for position, entry in enumerate(booked)
    )


def build_dataset(seed: int) -> Dataset:
    world = World(seed)
    told = tell_stories(world)
    cases = [case for _, case in told] + background(world)
    return Dataset(
        seed=seed,
        period_start=world.period_start,
        orders=tuple(sorted((o for case in cases for o in case.orders), key=lambda order: order.number)),
        receipts=tuple(
            sorted((r for case in cases for r in case.receipts), key=lambda receipt: receipt.number)
        ),
        invoices=number_entries(world, told),
        filings=tuple(
            sorted(
                (f for case in cases for f in case.filings),
                key=lambda filing: (filing.supplier.gstin, filing.issued_on, filing.number),
            )
        ),
    )
