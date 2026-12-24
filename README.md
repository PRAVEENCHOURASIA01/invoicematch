# InvoiceMatch

[![Checks](https://github.com/PRAVEENCHOURASIA01/invoicematch/actions/workflows/checks.yml/badge.svg)](https://github.com/PRAVEENCHOURASIA01/invoicematch/actions/workflows/checks.yml)

Finds the supplier invoices a company should not pay yet, and says why.

**Live demo: <https://invoicematch-beige.vercel.app>** Press "Load sample data". No sign-up.

All data is simulated. This is a student project, not tax advice.

![One invoice with three problems: the price is higher than agreed, five units did not arrive, and it is missing from GSTR-2B](docs/images/exceptions.png)

## The problem

Before paying a supplier, a finance team in India checks each invoice against three other records:

| Record | Question |
|---|---|
| Purchase order | What did we agree to buy, and at what price? |
| Goods receipt | What arrived? |
| GSTR-2B, the GST statement built from supplier filings | Did the supplier report the invoice, so we can claim the tax back? |

Each system exports different column names, dates and number formats. A missed mismatch means paying too much, paying twice
or getting tax credit late.

InvoiceMatch reads these exports, matches them, clears the clean invoices and explains the rest. It also drafts a message to the
supplier. A person decides, and nothing is ever sent.

## How it works

**Code decides. The LLM writes. A person approves.**

```text
CSV / XLSX -> map columns -> validate -> match -> explain -> review -> export
                  ^                        ^         ^          ^
              LLM may help            code only   LLM may help  a person
```

- **Matching** is plain Python functions with `Decimal` amounts. It tries exact numbers, then normalised ones (`INV/001` is
  `INV-1`), then tolerances. If two candidates are equally good, a person chooses.
- **The LLM** suggests columns the rules do not know, and can reword standard texts. It never sees an amount or a real cell
  value, and its output is checked. Without it, everything still works. It is off on the live demo.
- **Every decision** is in an append-only log, and every number opens the rows behind it.

Built with FastAPI, SQLAlchemy, PostgreSQL, React, TypeScript and Tailwind. It runs on Vercel and Neon.

## Results

Measured once on 21 seeds that were never used while building it: 5,027 simulated invoices in 7 export layouts. 1,365 of them have
a real problem. The baseline clears an invoice if its exact number and amount are in GSTR-2B.

| | InvoiceMatch | Baseline |
|---|---:|---:|
| **Bad invoices wrongly cleared** | **0** | 945 |
| Value of those invoices | ₹0.00 | ₹8,79,92,728.86 |
| Cleared automatically | 68.25% | 73.72% |
| Sent to a person | 28.41% | 26.28% |
| Order match precision | 100.00% | none made |
| Order match recall | 98.70% | none made |
| GSTR-2B match precision | 100.00% | 98.30% |
| GSTR-2B match recall | 98.58% | 82.07% |

The other 3.34% wait for the next GSTR-2B.

| Exception | Real cases | Precision | Recall |
|---|---:|---:|---:|
| Price mismatch | 231 | 100.00% | 100.00% |
| Quantity mismatch | 273 | 100.00% | 100.00% |
| Tax mismatch | 210 | 100.00% | 100.00% |
| Duplicate invoice | 189 | 100.00% | 100.00% |
| Missing purchase order | 126 | 100.00% | 100.00% |
| Missing goods receipt | 105 | 100.00% | 100.00% |
| Missing from GSTR-2B | 231 | 78.57% | 100.00% |
| Ambiguous match | 126 | 100.00% | 100.00% |

**The weak number is 78.57%.** In 63 good invoices a digit was mistyped. The engine asks a person, because accepting such
invoices would also have cleared 42 bad ones.

| Columns mapped correctly | Rules | Rules and LLM |
|---|---:|---:|
| Two layouts never seen while building (117 columns) | 44.44% | 93.16% |
| All seven layouts (411 columns) | 84.18% | 98.05% |

The LLM here is `qwen2.5-coder:7b`, running locally. It made one of the two mistakes on the unseen layouts, and the rules made the
other. A person approves every mapping.

**What these numbers do not show.** The same project wrote the errors and the engine that finds them. High scores show that
the engine does what was designed, not how it would do on a real company's data.

### Reproduce every number

With [Ollama](https://ollama.com) running and the model installed, this takes about six minutes:

```bash
LLM_PROVIDER=ollama LLM_MODEL=qwen2.5-coder:7b make final
```

`make verify-results` repeats everything except the LLM part and compares it with the saved files. GitHub runs it on every push.
A test also compares this page with those files, which are in [evaluation/results/test](evaluation/results/test).

## Run it on your computer

You need [uv](https://docs.astral.sh/uv/) and Node.js 22.12 or newer. The database is a local SQLite file.

```bash
npm --prefix frontend ci
make serve
```

Then, in a second terminal, run this and open <http://localhost:5173>:

```bash
make web
```

`make check` runs the tests. `make test-browser` runs the browser tests, after `npm --prefix e2e ci`.

## Limitations

- Only simulated data. The layouts imitate ERP exports, but none is a real export.
- No credit notes, reverse charge, imports or scanned invoices. Reverse charge rows always go to a person.
- An invoice that quotes a wrong order from the same supplier, for the same items and price, would clear.
- No login. The log says "You", not a name. The database owner could still remove the log's protection.
- The hosted LLM provider (Groq) has not been tried with a real key.
- Browser tests use Chromium only, and nobody has tested the page with a screen reader.
- After a quiet time the demo needs about ten seconds to start, because the free database sleeps.

## More

| Document | About |
|---|---|
| [Design](docs/design.md) | Matching rules, amounts at risk, tables |
| [Finance rules](docs/finance.md) | GST rules with their official sources |
| [Evaluation](docs/evaluation.md) | All results, decisions and mistakes |
| [LLM](docs/llm.md) | What it does and what stops it |
| [Interface](docs/interface.md), [API](docs/api.md), [Hosting](docs/hosting.md), [Simulator](docs/simulator.md) | How each part works |
| [Interview notes](docs/interview.md) | Main decisions, trade-offs, failures and a demo script |
