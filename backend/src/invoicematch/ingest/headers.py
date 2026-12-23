import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from invoicematch.ingest.schema import KINDS

WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+|%")
Words = frozenset[str]


@dataclass(frozen=True)
class HeaderBook:
    ignored_words: Words
    same_words: dict[str, str]
    phrases: dict[str, dict[str, frozenset[Words]]]

    def words(self, header: str) -> Words:
        found = (word.lower() for word in WORD.findall(header))
        replaced = " ".join(self.same_words.get(word, word) for word in found)
        return frozenset(replaced.split()) - self.ignored_words

    def fields_for(self, kind: str, header: str) -> list[str]:
        words = self.words(header)
        return [name for name, phrases in self.phrases[kind].items() if words in phrases]


def load_header_book(path: Path) -> HeaderBook:
    settings = tomllib.loads(path.read_text(encoding="utf-8"))
    book = HeaderBook(frozenset(settings["ignored_words"]), settings["words"], {})
    phrases = {
        kind: {name: frozenset(map(book.words, found)) for name, found in settings[kind].items()}
        for kind in KINDS
    }
    return HeaderBook(book.ignored_words, book.same_words, phrases)
