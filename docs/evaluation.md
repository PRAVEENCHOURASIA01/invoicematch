# Evaluation

This compares the engine's decisions with the simulator's answer key. All data is simulated.

There are two sets of results:

- **Final results** come from 21 seeds and two layouts that were never used while building the app. Only these belong in the
  README.
- **Development results** come from the ten seeds the engine was tuned on.

## Final results

From `evaluation/results/test/`: 21 unseen seeds, 7 layouts and 5,027 simulated invoices. 1,365 of them have a real problem. The
code was committed first (`31afb6f`) and the final run was done once. Nothing was tuned afterwards.

| | Engine | Baseline |
|---|---:|---:|
| Wrongly cleared | 0 | 945 |
| Value of wrongly cleared invoices | ₹0 | ₹8,79,92,728.86 |
| Cleared automatically | 68.25% | 73.72% |
| Sent to a person | 28.41% | 26.28% |
| Sent to a person without need | 63 | 901 |
| Order match precision | 100.00% | does not match orders |
| Order match recall | 98.70% | does not match orders |
| GSTR-2B match precision | 100.00% | 98.30% |
| GSTR-2B match recall | 98.58% | 82.07% |

| Exception type | Real cases | Precision | Recall |
|---|---:|---:|---:|
| Price mismatch | 231 | 100.00% | 100.00% |
| Quantity mismatch | 273 | 100.00% | 100.00% |
| Tax mismatch | 210 | 100.00% | 100.00% |
| Duplicate invoice | 189 | 100.00% | 100.00% |
| Missing purchase order | 126 | 100.00% | 100.00% |
| Missing goods receipt | 105 | 100.00% | 100.00% |
| Missing from GSTR-2B | 231 | 78.57% | 100.00% |
| Ambiguous match | 126 | 100.00% | 100.00% |

**Why these are almost the same as in development.** Every seed has the same mix of stories, with different suppliers, items,
prices and numbers. So the final run shows that the engine did not depend on particular values. It does not show that it
can handle a kind of mistake that the simulator never makes.

**Column mapping** is where unseen data really made a difference. These are the 117 columns of the two layouts that nobody
looked at while writing the rules:

| Method | Correct | Left open | Wrong |
|---|---:|---:|---:|
| Rules | 44.44% | 64 | 1 |
| Rules and LLM (`qwen2.5-coder:7b`) | 93.16% | 6 | 2 |

Over all seven layouts (411 columns) it is 84.18% with rules and 98.05% with the LLM. That is flattering, because the rules were
written for five of them. The two mistakes on unseen layouts:

- NetSuite style: the rules took `Item` in an order file as the line number. It is the item code. The LLM only fills open
  columns, so it did not correct this.
- Busy style: the LLM took `Vch Date` as the invoice date. It is the day of booking.

Both were left as they are. Fixing them now would mean tuning on the test data. A person approves every mapping, so neither
would go through unseen.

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
| `mapping.json`, `mapping.csv` | Column mapping, with and without the LLM |
| `writing.json` | Every text the LLM wrote, and why some were refused |

The matching results use no LLM, so `model` is empty there. Files are read and validated by the same code as in the app.
The columns are mapped correctly in advance, so column mapping is measured separately.

The two LLM measurements need a model. With Ollama running they take about seven minutes:

```bash
LLM_PROVIDER=ollama LLM_MODEL=qwen2.5-coder:7b make evaluate-llm
```

This one command repeats the final run, with the LLM part. It takes about six minutes with Ollama running:

```bash
LLM_PROVIDER=ollama LLM_MODEL=qwen2.5-coder:7b make final
```

And this one repeats everything except the LLM part, and fails if one row or total differs from the saved files. GitHub runs
it on every push:

```bash
make verify-results
```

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

## Column mapping, with and without the LLM

From `mapping.json`: the 294 columns of the five development layouts, model `qwen2.5-coder:7b`.

| Header names known to the rules | Method | Correct | Left open | Wrong |
|---|---|---:|---:|---:|
| All | Rules | 100.00% | 0 | 0 |
| All | Rules and LLM | 100.00% | 0 | 0 |
| Names used only by the tested layout are hidden | Rules | 58.50% | 122 | 0 |
| Names used only by the tested layout are hidden | Rules and LLM | 97.96% | 4 | 2 |

**The 100% means little.** The list of names was written while looking at these five layouts. Hiding a layout's own names
is a fairer test of a system the rules have not seen. The real test is the two unseen layouts above.

The rules leave a column open when unsure. The LLM fills most gaps, but it made two mistakes, and both look
reasonable:

- SAP style: `Invoice Document No.` was taken as the supplier's invoice number. It is the buyer's own entry number.
- Tally style: `Voucher Date` was taken as the invoice date. It is the day of booking.

This is why a person must approve every mapping.

## What the LLM writes

From `writing.json`. The 680 development invoices with a finding have 20 different combinations of rules. The LLM never
sees values, so one text per combination covers them all.

| | Combinations | Accepted | Refused |
|---|---:|---:|---:|
| Explanations | 20 | 14 | 6 |
| Supplier messages | 19 | 19 | 0 |

Five were refused for adding their own words, such as "a check is needed to ensure the payment is accurate". One left out
three values. In each case the app uses the standard text.

**The LLM adds very little here.** Of the 33 accepted texts, 30 are the same as the standard text, apart from line breaks.
The other three only join sentences or change a few words. With this small model and this strict check, the standard
texts are just as good. The LLM is worth using for column mapping, not for writing. A larger model may do better, but that has
not been measured.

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
