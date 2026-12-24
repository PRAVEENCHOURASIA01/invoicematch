# Reading files, storing them and the API

All data is simulated. This is not tax advice.

## Run it

```bash
make serve
```

This creates a local SQLite database in `data/` and starts the API on port 8000. FastAPI's own test page is at
`/docs`. To use PostgreSQL, set `DATABASE_URL`, and `DATABASE_URL_UNPOOLED` for migrations if the main address goes
through a connection pooler. `.env.example` lists every setting.

## What happens to a file

1. **Read.** CSV or XLSX. The delimiter, text encoding and header row are found automatically, also when title rows
   come first. Every original row is saved unchanged.
2. **Map.** The app suggests the columns, with a reason for each. A person approves which column is which, the date format and the number format. The mapping is remembered
   for that source name, kind of file and exact set of headers. It is offered next time but never applied without approval.
3. **Validate.** Each value is parsed strictly. A row with a problem is set aside, with the reason.
4. **Store.** Good rows become purchase orders, receipts, invoices or GSTR-2B entries.

### Why the formats are chosen and not guessed

`04/05/2026` is 4 May or 5 April. `125,000` is 125 in one country and 125 thousand in another. Both readings are valid,
so guessing would sometimes be silently wrong. Real numbers and dates in an Excel file have no such doubt and are
used as they are.

### What sets a row aside, and what only warns

| Problem | Result | Why |
|---|---|---|
| Missing or unreadable value, invalid GSTIN format, unknown State | Set aside | The engine cannot use it |
| A number with too many decimals | Set aside | Rounding would change money without telling anyone |
| One bad line on an invoice, or lines that disagree | The whole invoice is set aside | Half an invoice must not be judged |
| One bad receipt row | All receipts in that file for the same order and item are set aside | The bad row could be a return, so the received quantity is uncertain |
| A document already loaded from another file | Set aside | Loading a receipt twice would make goods look received twice |
| A credit or debit note in GSTR-2B | Set aside | It must not count as a filed invoice |
| Line value, tax or total does not add up | Warning | The row is readable. The engine decides and shows it as an exception |

The dashboard always shows how many rows were set aside, because an invoice that was set aside was not checked at all.

## Routes

| Route | Purpose |
|---|---|
| `POST`, `GET`, `DELETE /api/workspace` | Start, show or erase a workspace |
| `POST /api/sample` | Load the simulated files into an empty workspace, map them by rules and check them |
| `GET /api/schema` | Our fields, the date and number formats, the file size limit, and the LLM if there is one |
| `POST`, `GET /api/uploads` | Add a file, list files |
| `GET`, `DELETE /api/uploads/{id}` | One file with sample rows and any saved mapping, or remove it |
| `POST /api/uploads/{id}/suggestion` | Suggest the columns and formats, with a reason for each |
| `PUT /api/uploads/{id}/mapping` | Approve the columns. Can be repeated to correct them |
| `GET /api/uploads/{id}/rows` | Original rows with their problems |
| `POST /api/runs` | Check all invoices |
| `GET /api/dashboard` | Totals of the latest check, and open exceptions by type |
| `GET /api/results`, `GET /api/results/{id}` | The queue, sorted by money at risk, and one invoice with its source rows and standard message |
| `POST /api/results/{id}/review` | Approve or reject, with a reason |
| `POST /api/results/{id}/drafts` | Write an explanation or a supplier message, with or without the LLM |
| `PUT /api/results/{id}/drafts/{kind}` | Save a person's own version |
| `POST /api/results/{id}/drafts/{draft_id}/approval` | Approve a supplier message. Nothing is sent |
| `GET /api/audit` | The audit log, newest first. `actor_type` shows only people, the engine or the system |
| `GET /api/exports/approved`, `GET /api/exports/exceptions` | CSV files |
| `POST /api/cleanup` | Delete expired workspaces. Only the host's daily job may call it, with a secret |

Money is sent as text, such as `"4130.00"`, because JavaScript numbers are floating point.

| Answer | Meaning |
|---|---|
| 401 | No workspace, or it has expired |
| 404 | It does not exist, or it belongs to someone else. The answer is the same, so nothing leaks |
| 409 | Not possible now, such as approving after the data changed |
| 413 | The request is too large |
| 422 | The file, mapping or decision is not valid |
| 429 | Too many requests |

## Decisions over time

- **A check becomes stale when the data changes.** Loading, removing or remapping a file changes the workspace's
  `data_version`. Approving and exporting are then refused until the invoices are checked again.
- **A decision survives a new check only if nothing changed.** Each result has a fingerprint of the invoice and its
  findings. The same fingerprint keeps the decision. A different one reopens the invoice, and the log says so.
- **A rejected invoice does not use up the order.** A corrected invoice for the same goods can then clear.
- **A draft lasts as long as the findings.** After a new check it is shown only if the fingerprint is the same.
- **Changing rejected to approved makes the check stale**, because the quantity is used again.

## Separate workspaces

A visitor gets a random token in a cookie that scripts cannot read. The database keeps only its hash. Every query goes
through `Scope`, which adds the workspace to each query and each insert. A test fails if the routes or workflows
build their own queries, and another tries to open one visitor's data as a different visitor.

All writes in one workspace wait for each other, so two people cannot decide the same invoice at the same moment. The
first gets 200 and the second 409.

## The audit log

Database triggers block changes to the log, even from our own code. Deletes are allowed only while the whole workspace
is being erased. **Limit:** the owner of the database could remove the triggers. Stopping that needs a separate database
account or a copy of the log elsewhere, which is beyond version 1. There is also no login, so the log says
"visitor", not a person's name.

## Limits

`config/limits.toml` has them all. The LLM limits are explained in [llm.md](llm.md). The others are 2 MB and 5,000 rows per file, 20 files per workspace, 120 requests a minute and
24 hours before a workspace expires.

- The file is checked again after unpacking, because a tiny XLSX can unpack to a huge one.
- A fixed one-minute window counts the requests. Someone could send two minutes' worth around the change of minute,
  which is acceptable here.
- On Vercel, the visitor's address comes from a header that Vercel sets and visitors cannot change. Elsewhere that header is
  ignored, because anyone could send it.
- All visitors together can start 400 workspaces a day. One sample workspace takes about 0.75 MB, so this fits the free 1 GB.

## What was tested, and what was not

- Every development layout gives the same decision through the API as in the evaluation.
- Breaking 15 safety rules one at a time made a test fail every time.
- With 5,000 rows in each of the four files, checking took 0.7 seconds on a laptop with SQLite.
- **PostgreSQL has not been run yet.** The migration SQL was generated for it and read, but not executed. The
  database tests run on it too when `TEST_POSTGRES_URL` is set, and are skipped otherwise.
