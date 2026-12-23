import tomllib
from decimal import Decimal
from pathlib import Path

from invoicematch.engine.models import Rules


def load_rules(path: Path) -> Rules:
    settings = tomllib.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    tolerance = settings["tolerance"]
    return Rules(
        allowed_rates=frozenset(Decimal(rate) for rate in settings["gst"]["allowed_rates"]),
        tax_per_head=Decimal(tolerance["tax_per_head"]),
        price_percent=Decimal(tolerance["price_percent"]),
        price_total_per_invoice=Decimal(tolerance["price_total_per_invoice"]),
        quantity=Decimal(tolerance["quantity"]),
        invoice_total=Decimal(tolerance["invoice_total"]),
        accept_shortened_number=settings["gstr2b"]["accept_shortened_number"],
        accept_match_without_number=settings["gstr2b"]["accept_match_without_number"],
    )
