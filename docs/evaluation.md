# Evaluation

This compares the engine's decisions with the simulator's answer key. All data is simulated.

**These are development results.** The engine was tuned on these seeds. The final results will come from unseen seeds in
Phase 6, and only those belong in the README.

## How to run it

```bash
make evaluate
```

This creates the ten development datasets, runs the engine and the baseline, and saves the results in
`evaluation/results/development/`. It refuses to save if the code has uncommitted changes, so the commit in the report is
always the code that ran. Running it again gives the same
scores and rows. Only the commit changes, if the project has moved on.

| File | Contents |
|---|---|
| `report.json` | The command, seeds, commit, rules and every score |
| `engine.csv` | One row per invoice: expected and actual result |
| `baseline.csv` | The same for the baseline |

No LLM is used yet, so `model` is empty. Files are read and validated by the same code as in the app. The columns are
mapped correctly in advance, so this measures reading and matching, but not column mapping.

## What is compared

- **Engine:** all the rules in [design.md](design.md).
- **Baseline:** clears an invoice if GSTR-2B has a row with exactly the same number and total. It never looks at orders
  or receipts.

## Development results

From `report.json`: 2,394 invoices, of which 650 have a real problem.

| | Engine | Baseline |
|---|---:|---:|
| Wrongly cleared | 0 | 450 |
| Value of wrongly cleared invoices | ₹0 | ₹3,93,60,786.46 |
| Cleared automatically | 68.25% | 73.73% |
| Sent to a person | 28.40% | 26.27% |
| Sent to a person without need | 30 | 429 |
| Order match precision | 100.00% | does not match orders |
| Order match recall | 98.70% | does not match orders |
| GSTR-2B match precision | 100.00% | 98.30% |
| GSTR-2B match recall | 98.58% | 82.07% |

Every exception type has 100% precision and recall, except missing from GSTR-2B, which has 78.57% precision.

**The weak spots, and why**

- **78.57% precision for missing from GSTR-2B.** In 30 good invoices the clerk typed one digit wrongly. The engine
  reports them as missing and shows the likely row. This is on purpose, as the next section explains.
- **98.70% order match recall.** 30 invoices have no order number and fit one order. The engine suggests it and asks
  a person.

## The main tuning decision

When may the engine accept a GSTR-2B row whose number is different?

| Setting | Wrongly cleared | Value | Good invoices sent to a person |
|---|---:|---:|---:|
| Never | 0 | ₹0 | 70 |
| **Only if the number was shortened** (chosen) | **0** | **₹0** | **30** |
| Whenever date and amounts agree | 20 | ₹12,21,885.20 | 0 |

The last setting looks best on convenience, but it clears 20 invoices whose supplier had filed a different invoice.
Consecutive invoice numbers often differ by one digit, just like a typing mistake, so code cannot tell them apart.
A wrong clearance costs more than a review, so the middle setting is used.

## A mistake the first version made

The first run gave perfect scores for duplicates. That looked too good, so a harder case was added: a duplicate with a
typing mistake in its number, on an order that was still open.

| | Duplicate recall |
|---|---:|
| Before the likely-copy rule, commit `4ea12b8` | 66.67% |
| After it, commit `bdedb18` | 100.00% |

None of these copies had been cleared, because they were missing from GSTR-2B. But the reason shown was wrong and the
amount at risk was too low.

## Is the scoring itself right?

- A test switches off each check in turn. Bad invoices are then cleared or left waiting every time. Without either
  duplicate rule, duplicate recall falls.
- Small hand-made cases test every formula in the scoring.
- All five development layouts give the engine exactly the same facts and decisions.
- Uploading the same files through the API gives the same decision and amounts for every invoice.

## Limits

- The same project wrote the errors and the engine. High scores show that the engine does what was designed. They do not
  show how it would do on a real company's data.
- An error that nobody thought of is not measured. The mistyped duplicate was one until it was added.
- The clear rate comes from the chosen mix of stories. Every seed has the same mix, so more seeds do not make it more
  certain.
- An invoice that quotes a wrong order from the same supplier, for the same items and price, cannot be recognised from
  these documents. It would clear against the wrong order.
- The tolerances cannot be judged with this data, because no price difference falls between 0.4% and 0.6%.
