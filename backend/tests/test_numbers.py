from datetime import date

import pytest

from invoicematch.engine.numbers import financial_year, is_shortened, normalise


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        ("INV/001", "INV-1"),
        ("INV-1", "INV-1"),
        ("inv 0001", "INV-1"),
        ("INV001", "INV-1"),
        ("A-11", "A-11"),
        ("A1-1", "A-1-1"),
        ("KP/26-27/0133", "KP-26-27-133"),
        ("000", "0"),
        ("", ""),
        (" / - ", ""),
    ],
)
def test_normalise(number, expected):
    assert normalise(number) == expected


def test_different_invoices_stay_different():
    assert len({normalise(number) for number in ("A-11", "A1-1", "A-1-11", "A-111", "B-11")}) == 5


@pytest.mark.parametrize(
    ("typed", "official", "expected"),
    [
        ("0125", "KE-0125", True),
        ("125", "KP/26-27/0125", True),
        ("0125", "KE-0126", False),
        ("25", "KE-0125", False),
        ("KE-0125", "KE-0125", False),
        ("KE", "KE-0125", False),
        ("", "KE-0125", False),
    ],
)
def test_is_shortened(typed, official, expected):
    assert is_shortened(typed, official) is expected


def test_financial_year_starts_in_april():
    assert financial_year(date(2026, 3, 31)) == 2025
    assert financial_year(date(2026, 4, 1)) == 2026
