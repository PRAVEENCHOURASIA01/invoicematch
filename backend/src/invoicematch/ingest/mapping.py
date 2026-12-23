import json
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256

from invoicematch.ingest.schema import SCHEMA
from invoicematch.ingest.values import DATE_FORMATS, NUMBER_FORMATS
from invoicematch.problems import Problem


@dataclass(frozen=True)
class Mapping:
    fields: dict[str, str | None]
    date_format: str
    number_format: str


def fingerprint(kind: str, headers: tuple[str, ...]) -> str:
    return sha256(json.dumps([kind, *headers]).encode()).hexdigest()


def check_mapping(kind: str, headers: tuple[str, ...], mapping: Mapping) -> None:
    schema = SCHEMA[kind]
    chosen = Counter(field for field in mapping.fields.values() if field)
    if unknown := sorted(set(mapping.fields) - set(headers)):
        raise Problem(f"The file has no column named {', '.join(unknown)}.")
    if unknown := sorted(set(chosen) - set(schema)):
        raise Problem(f"Unknown field: {', '.join(unknown)}.")
    if twice := sorted(field for field, times in chosen.items() if times > 1):
        raise Problem(f"Two columns are mapped to {labels(schema, twice)}.")
    if missing := [name for name, field in schema.items() if field.required and name not in chosen]:
        raise Problem(f"Choose a column for: {labels(schema, missing)}.")
    if mapping.date_format not in DATE_FORMATS:
        raise Problem("Unknown date format.")
    if mapping.number_format not in NUMBER_FORMATS:
        raise Problem("Unknown number format.")


def labels(schema: dict, names: list[str]) -> str:
    return ", ".join(schema[name].label for name in names)
