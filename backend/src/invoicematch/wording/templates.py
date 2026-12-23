import re
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from invoicematch.wording.facts import shown_facts

PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
NOT_KNOWN = "This invoice needs a check by a person."


@dataclass(frozen=True)
class Wording:
    rules: dict[str, dict[str, str]]
    message: dict[str, str]
    states: dict[str, str]
    linking_words: frozenset[str]


@dataclass(frozen=True)
class Mismatch:
    rule: str
    facts: Mapping[str, object]


@dataclass(frozen=True)
class Heading:
    supplier_name: str
    invoice_number: str
    invoice_date: str
    invoice_total: str


@dataclass(frozen=True)
class Text:
    subject: str
    body: str


def load_wording(path: Path, states: dict[str, str]) -> Wording:
    settings = tomllib.loads(path.read_text(encoding="utf-8"))
    message, llm = settings.pop("message"), settings.pop("llm")
    return Wording(settings, message, states, frozenset(llm["linking_words"]))


def fill(template: str, values: Mapping[str, str]) -> str:
    return PLACEHOLDER.sub(lambda found: values[found[1]], template)


def explain(mismatch: Mismatch, wording: Wording) -> str:
    template = wording.rules.get(mismatch.rule, {}).get("explanation", NOT_KNOWN)
    return fill(template, shown_facts(mismatch.facts, wording.states))


def explanation(mismatches: Sequence[Mismatch], wording: Wording) -> Text:
    return Text("", "\n".join(explain(mismatch, wording) for mismatch in mismatches))


def mismatches_for_supplier(mismatches: Sequence[Mismatch], wording: Wording) -> list[Mismatch]:
    return [mismatch for mismatch in mismatches if "request" in wording.rules.get(mismatch.rule, {})]


def requests(mismatches: Sequence[Mismatch], wording: Wording) -> str:
    asked = [
        fill(wording.rules[mismatch.rule]["request"], shown_facts(mismatch.facts, wording.states))
        for mismatch in mismatches_for_supplier(mismatches, wording)
    ]
    return asked[0] if len(asked) == 1 else "\n".join(f"- {request}" for request in asked)


def supplier_message(heading: Heading, middle: str, wording: Wording) -> Text:
    values = shown_facts(vars(heading), wording.states)
    parts = (fill(wording.message["opening"], values), middle, wording.message["closing"])
    return Text(fill(wording.message["subject"], values), "\n\n".join(parts))
