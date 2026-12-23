# Simulator

The simulator creates invented finance data together with the correct answers. No real company, invoice or GSTIN is used.

## How to run it

```bash
cd simulator
uv run python -m simulator --seed 1 --layout sap_style
```

This creates `data/seed-1-sap_style/` with two folders:

| Folder | Contents | Who may read it |
|---|---|---|
| `files/` | Purchase orders, goods receipts, invoices and GSTR-2B | The app and the engine |
| `answers/` | The right result for each invoice and the right column mapping | Only the evaluation script |

`data/` is not in Git. The same seed always recreates the same content, and `content_hash` in `answers/summary.json`
proves it.

## How it works

1. **Seed.** One number starts the random generator. Everything follows from it.
2. **World.** 14 suppliers in 7 states, 40 items, and one month of GSTR-2B.
3. **Stories.** Each story builds a small, complete case: an order, its receipts, its invoices and its GSTR-2B rows.
4. **Errors.** An error story starts from a correct case and breaks one known thing. The difference between the broken
   and the correct invoice is the exact overpayment, so the answer does not depend on any engine formula.
5. **Background.** Open orders and GSTR-2B rows with no invoice are added as noise.
6. **Files.** The same data is written in one of seven layouts.

## Stories

Counts are per seed and are set in `settings/scenarios.toml`.

### Correct invoices

| Story | What makes it interesting |
|---|---|
| `exact_match` | Everything agrees |
| `number_format_differs` | `KP/26-27/0133` was typed as `kp 26 27 133` |
| `number_shortened_by_clerk` | Only the last part of the number was typed |
| `number_mistyped_by_clerk` | One digit is wrong |
| `partial_deliveries` | Two deliveries, two invoices |
| `two_invoices_one_delivery` | One delivery, two invoices |
| `billed_less_than_received` | The rest will be billed later |
| `price_within_limit` | A price difference small enough to accept |
| `rounding_difference` | Paise differ and the total is rounded |
| `similar_invoice_numbers` | `A-11` and `A1-1` are different invoices |
| `filed_late` | Last month's invoice, reported this month |
| `number_reused_next_year` | Allowed by Rule 46. Only in datasets for April |
| `not_due_in_gstr2b` | Dated after the period. The right outcome is "waiting" |

### Invoices with errors

| Expected exception | Stories |
|---|---|
| Price mismatch | `price_overcharge`, `price_creep`, `price_undercharge` |
| Quantity mismatch | `billed_more_than_received`, `billed_more_than_ordered`, `second_invoice_overbills`, `billed_again_with_new_number` |
| Tax mismatch | `wrong_tax_rate`, `wrong_tax_head`, `gstr2b_tax_differs`, `credit_not_available` |
| Duplicate invoice | `repeated_invoice`, `repeated_invoice_reformatted`, `repeated_invoice_mistyped` |
| Missing purchase order | `order_unknown`, `order_not_quoted`, `order_of_other_supplier` |
| Missing goods receipt | `not_received` |
| Missing from GSTR-2B | `not_in_gstr2b`, `twin_invoice_filed_instead` |
| Ambiguous match | `two_orders_fit`, `one_order_fits` |
| Price, quantity and GSTR-2B together | `price_quantity_and_gstr2b` |

`price_creep` is the sneaky one: 0.4% extra is below the percentage limit, but on a large order it passes ₹100.

Two traps were added in Phase 2, before the engine was tuned:

- `twin_invoice_filed_instead`: the supplier filed a different invoice with the same date and amounts. An engine that
  ignores the number would clear the wrong one.
- `repeated_invoice_mistyped`: the same invoice is booked again with one digit wrong, while the order is still open, so
  the quantity check cannot see it.

Some stories contain a correct invoice as well as a wrong one. For example, `repeated_invoice` has an original that
should be cleared and a copy that should not.

## Layouts

| Layout | File | Dates | Numbers | Use |
|---|---|---|---|---|
| `sap_style` | CSV with `;` | 17.04.2026 | 29.423,75 | Development |
| `tally_style` | XLSX with title rows | 22-May-26 | 54,952.56 and 1,23,456.00 | Development |
| `zoho_style` | CSV with a byte order mark | 11/06/2026 | 34858.16 | Development |
| `oracle_style` | CSV with `\|` | 04-AUG-2026 | 34858.16 | Development |
| `dynamics_style` | XLSX with real dates and numbers | Date cells | Number cells | Development |
| `netsuite_style` | CSV | 04/17/2026 | 34,858.16 | Held out |
| `busy_style` | XLSX with a title row | 17-04-2026 | 1,23,456.00 | Held out |

These are our own imitations. They are not real exports, and the products named have no link to this project.

Traps left in on purpose:

- In `sap_style`, a quantity of `125,000` means 125, not one lakh twenty-five thousand.
- `netsuite_style` writes the month first, so `04/05/2026` is 5 April there and 4 May in `zoho_style`.
- "Document Date" and "Posting Date" both look like the invoice date. Only the first one is.
- Columns such as plant, currency and warehouse have no place in our schema and must stay unmapped.

## How the answers are checked

`tests/audit.py` works out every exception again from the documents alone and compares it with the answer key in both
directions. A labelled error must be visible in the documents, and an invoice labelled correct must have none.
It can use hidden knowledge the engine will not have, so it is a check on the answers and not a matching engine.

## Limits

- The share of invoices with errors, about 27%, is our choice. The percentage cleared automatically depends on it.
- Every seed has the same number of each story. Seeds change the suppliers, items, amounts and dates, not the mix.
- Price differences are either clearly fine or clearly wrong. None fall between 0.4% and 0.6%.
- Each invoice has one GSTR-2B row. Damaged rows, such as bad dates, are not generated. Phase 3 tests those separately.
- Credit notes, reverse charge and imports are left out, as listed in [finance.md](finance.md).
