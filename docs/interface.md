# The interface and its tests

All data is simulated. This is not tax advice.

## Run it

Start the API and the web page in two terminals, then open <http://localhost:5173>.

```bash
make serve
```

```bash
make web
```

The first time, run `npm install` in `frontend/` and in `e2e/`.

## The pages

| Page | What it is for |
|---|---|
| Start | Load the sample data in one click, or use your own files. No sign-up |
| Overview | Money at risk, invoices by result, open exceptions by type. Every number opens its rows |
| Files | Add a file, approve its columns, see rows that were set aside and why |
| Exceptions | The work queue: the list on the left, one invoice on the right |
| Invoices | Every checked invoice, also the cleared ones, with the rows behind the decision |
| Log | Who or what did each step, when and why |

Shortcuts in the queue: `J` and `K` move, `A` approves, `R` rejects, `E` edits the message, `?` shows the list. A decision
needs a reason, then `Enter` confirms it and opens the next invoice. `Esc` cancels. Shortcuts are off while you type or
while a dialog is open.

## Decisions worth explaining

- **The browser does no matching and no tax maths.** It shows what the API sends. Amounts arrive as text and are formatted
  as text, so no amount becomes a floating-point number. The only sum in the browser is for the length of the bars,
  and it uses whole paise.
- **Overpayment and tax credit are two totals, not one.** An overpayment is money lost. A tax credit is usually money
  delayed. The queue is sorted by the two together, so the largest case comes first.
- **An invoice with two problems is counted under both types, but its money is shared out.** So the invoice counts by type
  can add up to more than the number of invoices, while the amounts always add up to the totals above.
- **"Not compared" is not "missing".** After a duplicate, or without a certain order, the engine stops. The page then says
  "Not compared". It says "No receipt" only when that rule really fired.
- **A changed date or number column clears its format.** `05/08/2026` can be 5 August or 8 May. The person who picks
  the column must confirm how to read it.
- **The message appears without a click, but can be copied only after approval.** An edit needs a new approval. The app never
  sends anything.
- **LLM text is always labelled** with the model. With no LLM set, the buttons are not shown.
- **Filters and the open invoice are in the address**, so the back button works.
- **No router and no data library.** There are six pages and one kind of request, so two small hooks,
  `lib/location.tsx` and `lib/load.ts`, are easier to explain. With more pages or shared caching, a library would be right.
- **Moving fast does not flood the API.** The detail loads after resting on an invoice for 0.15 seconds.

## Folders

```text
frontend/src/
  api/       requests and the shape of each answer
  lib/       formats, labels, address, shortcuts, comparing rows
  ui/        buttons, tables, dialog, loading, empty and error states
  review/    one invoice: reasons, rows side by side, message, decision; and the column editor
  pages/     one file per page
e2e/
  servers/   starts the API with an empty database, and a pretend LLM
  tests/     what a visitor does, in a real browser
```

## Browser tests

```bash
make test-browser
```

This builds the page and starts everything itself: two APIs with their own empty SQLite databases, a pretend LLM, and
two copies of the page. It does not touch your local data. A new computer needs `npx playwright install chromium` once.

They cover the sample in one click, every number on the overview opening the right rows, the queue by keyboard, messages,
own files, bad rows, old results, exports, two visitors kept apart, an ended workspace, errors, loading and empty pages,
the LLM on and off, and phone width. Every page is also checked with axe for accessibility in light and dark mode.

The pretend LLM gives one good message, one invented explanation and one column. It proves that the page labels good
text and that invented text is refused. It says nothing about how good a real model is. That is in [llm.md](llm.md).

Ten parts of the page were then broken on purpose, such as offering "Copy" before approval or hiding the "data changed"
warning. Each break made at least one test fail.

## Limits

- Tested in Chromium only, not in Safari or Firefox.
- axe finds many accessibility problems, but not all. Nobody has tried the page with a screen reader yet.
- On a phone the wide tables scroll sideways inside their box. The page is made for a desk.
- The person in the log is "You". There is no login in version 1, so it cannot be a name.
- The request limit is raised for the browser tests. The limit itself is tested in the backend.
