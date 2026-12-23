import json
import re
from collections.abc import Sequence
from string import ascii_lowercase

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from invoicematch.llm.providers import LlmFailed, Provider
from invoicematch.wording.facts import shown_facts
from invoicematch.wording.templates import PLACEHOLDER, Mismatch, Wording, fill

MOST_MISMATCHES = 4
LONGEST_TEXT = 1500
RULES = """Use only the words of the statements and simple linking words such as and, but, also and because.
Do not add facts, opinions, causes or advice. Do not leave a statement out.
Start with the first statement and stop after the last one, without an introduction or a conclusion.
Every value is a placeholder such as {a_item_code}. Copy every placeholder exactly, with its braces, and keep
the words directly before and after it. A program replaces placeholders with the real values later.
Never write a number, an amount or a date yourself.
Write plain text without headings, lists, links or bold text."""
INSTRUCTIONS = {
    "explanation": f"""You explain to an accounts clerk, in plain English, why an invoice needs a check.
Join the statements into one short, clear paragraph.
{RULES}""",
    "supplier_message": f"""You write the middle part of a polite message to a supplier about one invoice.
Write to the supplier as "you", and make each request clear. Keep it short.
Leave out the greeting, the subject and the sign-off, because the program adds them.
{RULES}""",
}
TEMPLATE_OF = {"explanation": "explanation", "supplier_message": "request"}
SCHEMA = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
    "additionalProperties": False,
}
MARKUP = re.compile(r"https?:|www\.|[@<>{}*#\[\]₹$€%]")
TOKEN = re.compile(r"\{[a-z_]+\}|[^\W_]+(?:[-'’][^\W_]+)*|[.!?:;\n]")
NEGATIONS = ("no", "not", "never", "nothing", "without", "none")


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str = Field(min_length=20, max_length=LONGEST_TEXT)


def write(kind: str, mismatches: Sequence[Mismatch], wording: Wording, provider: Provider) -> str:
    if not 1 <= len(mismatches) <= MOST_MISMATCHES:
        raise LlmFailed("There are too many mismatches for one short text")
    values: dict[str, str] = {}
    statements = []
    for letter, mismatch in zip(ascii_lowercase, mismatches, strict=False):
        template = wording.rules[mismatch.rule][TEMPLATE_OF[kind]]
        facts = shown_facts(mismatch.facts, wording.states)
        values |= {f"{letter}_{name}": facts[name] for name in PLACEHOLDER.findall(template)}
        statements.append(PLACEHOLDER.sub(rf"{{{letter}_\1}}", template))
    text = read_answer(provider.ask(INSTRUCTIONS[kind], json.dumps({"statements": statements}), SCHEMA))
    if faults := faults_in(text, statements, wording.linking_words):
        raise LlmFailed(faults[0])
    return fill(text, values)


def read_answer(answer: object) -> str:
    try:
        return Answer.model_validate(answer).text.strip()
    except ValidationError:
        raise LlmFailed("The answer did not follow the schema") from None


def faults_in(text: str, statements: Sequence[str], linking_words: frozenset[str]) -> list[str]:
    source = "\n".join(statements)
    used, expected = set(PLACEHOLDER.findall(text)), set(PLACEHOLDER.findall(source))
    faults = []
    if unknown := sorted(used - expected):
        faults.append(f"It used unknown placeholders: {', '.join(unknown)}")
    if missing := sorted(expected - used):
        faults.append(f"It left out: {', '.join(missing)}")
    if MARKUP.search(PLACEHOLDER.sub("", text)):
        faults.append("It contained markup, a link or a currency sign")
    if new := sorted(set(words_of(text)) - set(words_of(source)) - linking_words):
        faults.append(f"It added words of its own: {', '.join(new)}")
    if negations(text) != negations(source):
        faults.append("It added or dropped a word such as not")
    before, after = neighbours(source, linking_words), neighbours(text, linking_words)
    if moved := sorted(
        name for name in used & expected if before[name] and before[name].isdisjoint(after[name])
    ):
        faults.append(f"It moved a value away from its own words: {', '.join(moved)}")
    return faults


def words_of(text: str) -> list[str]:
    return [token.lower() for token in TOKEN.findall(text) if token[0].isalnum()]


def negations(text: str) -> int:
    return sum(word in NEGATIONS for word in words_of(text))


def neighbours(text: str, linking_words: frozenset[str]) -> dict[str, set[tuple[str, str]]]:
    tokens = [token.lower() for token in TOKEN.findall(text) if token.lower() not in linking_words]
    found: dict[str, set[tuple[str, str]]] = {name: set() for name in PLACEHOLDER.findall(text)}
    for place, token in enumerate(tokens):
        if token.startswith("{"):
            sides = [("before", tokens[place - 1] if place else ".")]
            sides += [("after", tokens[place + 1] if place + 1 < len(tokens) else ".")]
            found[token[1:-1]] |= {side for side in sides if side[1][0].isalnum()}
    return found
