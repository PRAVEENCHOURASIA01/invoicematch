import string
from decimal import Decimal
from random import Random

from simulator.records import Item, Supplier
from simulator.settings import read_settings


def load_items() -> tuple[Item, ...]:
    return tuple(
        Item(
            code=entry["code"],
            description=entry["description"],
            hsn=entry["hsn"],
            unit=entry["unit"],
            rate=Decimal(entry["rate"]),
            low=Decimal(entry["low"]),
            high=Decimal(entry["high"]),
            quantity=entry["quantity"],
        )
        for entry in read_settings("catalogue")["items"]
    )


def made_up_gstin(state: str, rng: Random) -> str:
    letters = "".join(rng.choices(string.ascii_uppercase, k=2))
    digits = "".join(rng.choices(string.digits, k=4))
    last_letter = rng.choice(string.ascii_uppercase)
    check = rng.choice(string.ascii_uppercase + string.digits)
    return f"{state}ZZZ{letters}{digits}{last_letter}1Z{check}"


def make_suppliers(rng: Random) -> tuple[Supplier, ...]:
    return tuple(
        Supplier(
            gstin=made_up_gstin(entry["state"], rng),
            name=entry["name"],
            state=entry["state"],
            series=entry["series"],
            pattern=entry["pattern"],
        )
        for entry in read_settings("catalogue")["suppliers"]
    )
