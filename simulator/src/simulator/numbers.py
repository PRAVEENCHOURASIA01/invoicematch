import re
from datetime import date
from random import Random


def financial_year(day: date) -> str:
    first = day.year if day.month >= 4 else day.year - 1
    return f"{first % 100:02d}-{(first + 1) % 100:02d}"


def split_parts(number: str) -> list[str]:
    return re.findall(r"[A-Za-z]+|\d+", number)


def drop_zeros(part: str) -> str:
    return part.lstrip("0") or "0" if part.isdigit() else part


def rewritten(number: str, rng: Random) -> str:
    parts = split_parts(number)
    short = [drop_zeros(part) for part in parts]
    options = {separator.join(chosen) for separator in "-/ " for chosen in (parts, short)}
    options |= {option.lower() for option in options}
    return rng.choice(sorted(options - {number}))


def last_part(number: str) -> str:
    return split_parts(number)[-1]


def mistyped(number: str, rng: Random) -> str:
    position = [index for index, letter in enumerate(number) if letter.isdigit()][-3]
    digit = rng.choice([other for other in "23456789" if other != number[position]])
    return number[:position] + digit + number[position + 1 :]
