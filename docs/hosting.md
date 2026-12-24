# Hosting and checks

Live demo: <https://invoicematch-beige.vercel.app>

All data is simulated. This is not tax advice.

## What runs where

| Part | Where | Cost |
|---|---|---|
| Web page | Vercel, as files | Free |
| API | Vercel, as one Python function in Singapore | Free |
| Database | Neon PostgreSQL in Singapore | Free |
| Checks on every push | GitHub Actions | Free for public projects |

The page and the API share one address, so the visitor's cookie works without special rules for other websites.
`vercel.json` describes all of it. `/api/...` goes to the API and everything else to the page.

## What happens when a version goes live

1. Vercel builds the page.
2. `backend/prepare_hosting.py` copies `config/` and `sample/` next to the API, because Vercel packs only that folder.
3. It updates the database tables with Alembic. Without a database address the build stops, so a broken version never replaces a
   working one.
4. `backend/server.py` starts the API.

A new version goes live by hand, after the checks on GitHub have passed:

```bash
vercel deploy --prod
```

Then five browser tests visit the live site as a new visitor. They cover the sample, own files, the queue by keyboard, two
separate visitors, and deleting everything:

```bash
make test-live
```

## Settings on Vercel

| Name | Set by |
|---|---|
| `DATABASE_URL`, `DATABASE_URL_UNPOOLED` | The Neon integration |
| `CRON_SECRET` | A random value, created once |
| `LLM_PROVIDER`, `LLM_MODEL`, `GROQ_API_KEY` | Optional. Without them the app uses its rules and standard texts |

They are never in Git and never reach the browser.

## Decisions worth explaining

- **Two database addresses.** The API uses the pooled one, because many functions may connect at once. Table changes use the
  direct one. Prepared statements are off, because a pooled connection can change between two transactions.
- **Three ways to delete old data.** An expired workspace is refused at once. Its data is removed when the next visitor arrives. A
  daily job removes the rest, so nothing stays for more than about two days even if nobody visits.
- **The cleanup address needs a secret.** Vercel sends it with the daily call. Anyone else gets 404.
- **Security headers.** The page may load only its own files and cannot be shown inside another site. The browser tests read the
  same `vercel.json`, so a header that breaks the page also breaks a test.
- **PostgreSQL without Docker.** The GitHub machine already has PostgreSQL installed, so the check only starts it.

## The checks

`.github/workflows/checks.yml` runs five jobs side by side: the simulator, the backend on SQLite and PostgreSQL, the
evaluation tests, the saved results, and the page in a real browser.

On GitHub the browser tests run two at a time with longer waits, because that machine is slower. They are not repeated after a
failure, so an unstable test is seen and not hidden.

## Limits

- The first visit after a quiet time is slower, because the database sleeps after 5 minutes. Opening the page and loading the
  sample took 10 seconds then, and 3.7 seconds right afterwards. Each was measured once.
- The free database holds 1 GB. Many visitors uploading the largest files on one day could fill it. The demo would then stop
  accepting data, but it would not cost anything.
- The daily limit is for the whole demo, so one person with many addresses could use it up for a day.
