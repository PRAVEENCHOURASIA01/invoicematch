import { useEffect, useRef, useState } from 'react'
import type { ExceptionType, Result, ResultDetail } from '../api/types'
import { count, money, plural } from '../lib/format'
import { EXCEPTIONS, REVIEWS, isException, isReview, statusOf } from '../lib/labels'
import { useLoad } from '../lib/load'
import { Link, go, useAddress, withQuery } from '../lib/location'
import type { Pages } from '../lib/pages'
import { useResults } from '../lib/pages'
import { useSession } from '../lib/session'
import { useShortcuts } from '../lib/shortcuts'
import type { Choice } from '../review/Decision'
import { InvoiceDetail } from '../review/InvoiceDetail'
import { Checked } from '../ui/Checked'
import { Dialog } from '../ui/Dialog'
import { Button, Empty, Key, Note, PageTitle, Problem, Tag, Waiting } from '../ui/parts'

const REST = 150

export function Queue() {
  return <Checked>{(board) => <Worklist key={board.run_id} />}</Checked>
}

interface Done {
  id: number
  number: string
  choice: Choice
}

function Worklist() {
  const { board } = useSession()
  const { query } = useAddress()
  const type = query.get('type')
  const status = query.get('status') ?? 'open'
  const [done, setDone] = useState<Done[]>([])
  const [helping, setHelping] = useState(false)
  const results = useResults({
    outcome: 'needs_review',
    exception_type: isException(type) ? type : null,
    review_status: isReview(status) ? status : null,
  })
  const isDone = (id: number) => status === 'open' && done.some((found) => found.id === id)
  const rows = results.rows.filter((row) => !isDone(row.id))
  const asked = query.get('id')
  const chosen = asked && !isDone(Number(asked)) ? Number(asked) : (rows[0]?.id ?? null)
  const place = rows.findIndex((row) => row.id === chosen)
  const addressOf = (id: number | null) => withQuery('/exceptions', { type, status: query.get('status'), id: id ? String(id) : null })

  function move(step: number) {
    const next = rows[Math.max(0, place + step)]
    if (next) go(addressOf(next.id), { replace: true })
    else if (results.hasMore && !results.more.busy) void results.loadMore()
  }
  useShortcuts({ j: () => move(1), k: () => move(-1), '?': () => setHelping(true) })

  function decided(result: ResultDetail, choice: Choice) {
    const next = rows[place + 1] ?? rows[place - 1]
    setDone([{ id: result.id, number: result.invoice_number, choice }, ...done])
    board.reload()
    if (status === 'open') go(addressOf(next && next.id !== result.id ? next.id : null), { replace: true })
    else results.first.reload()
  }

  const last = done[0]
  return (
    <>
      <PageTitle title="Exceptions">
        <Filters type={type} status={status} />
        <Button look="quiet" onClick={() => setHelping(true)}>
          Shortcuts <Key>?</Key>
        </Button>
      </PageTitle>
      {last && (
        <div className="mb-3">
          <Note
            tone="calm"
            action={
              <Link to={`/invoices/${last.id}`} className="font-medium underline">
                Open it again
              </Link>
            }
          >
            Invoice {last.number} {last.choice}.
          </Note>
        </div>
      )}
      {results.first.error && <Problem message={results.first.error} retry={results.first.reload} />}
      {results.first.busy && <Waiting lines={10} />}
      {results.first.data && rows.length === 0 && !results.hasMore && <NothingLeft status={status} type={type} />}
      {results.first.data && (rows.length > 0 || results.hasMore) && (
        <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[20rem_minmax(0,1fr)]">
          <div className={asked ? 'hidden lg:block' : ''}>
            <List rows={rows} pages={results} chosen={chosen} addressOf={addressOf} type={type} />
          </div>
          <div className={asked ? '' : 'hidden lg:block'}>
            <Link to={addressOf(null)} className="mb-3 inline-block text-accent lg:hidden">
              ← All exceptions
            </Link>
            {chosen && <Selected key={chosen} id={chosen} decided={decided} />}
          </div>
        </div>
      )}
      {helping && <Help close={() => setHelping(false)} />}
    </>
  )
}

function Filters({ type, status }: { type: string | null; status: string }) {
  const change = (values: { type?: string; status?: string }) =>
    go(withQuery('/exceptions', { type, status: status === 'open' ? null : status, ...values }))
  return (
    <>
      <label className="flex items-center gap-1.5">
        <span className="text-muted">Type</span>
        <select className="field" value={type ?? ''} onChange={(event) => change({ type: event.target.value })}>
          <option value="">All types</option>
          {Object.entries(EXCEPTIONS).map(([name, text]) => (
            <option key={name} value={name}>
              {text}
            </option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-1.5">
        <span className="text-muted">Status</span>
        <select className="field" value={status} onChange={(event) => change({ status: event.target.value })}>
          {Object.entries(REVIEWS).map(([name, text]) => (
            <option key={name} value={name}>
              {text}
            </option>
          ))}
          <option value="all">All</option>
        </select>
      </label>
    </>
  )
}

interface ListProps {
  rows: Result[]
  pages: Pages
  chosen: number | null
  addressOf: (id: number) => string
  type: string | null
}

function List({ rows, pages, chosen, addressOf, type }: ListProps) {
  const here = useRef<HTMLAnchorElement>(null)
  useEffect(() => {
    here.current?.scrollIntoView({ block: 'nearest' })
  }, [chosen])
  return (
    <div className="rounded border border-line bg-surface lg:sticky lg:top-3 lg:max-h-[calc(100vh-1.5rem)] lg:overflow-y-auto">
      <p className="border-b border-line bg-sunken px-3 py-1.5 text-xs text-muted">
        {plural(rows.length, 'invoice')}
        {pages.hasMore && ' loaded'}, most money at risk first
      </p>
      <nav aria-label="Exceptions">
        {rows.map((row) => (
          <Link
            key={row.id}
            ref={row.id === chosen ? here : null}
            to={addressOf(row.id)}
            aria-current={row.id === chosen ? 'true' : undefined}
            className={`block border-b border-l-4 border-b-line px-3 py-2 ${
              row.id === chosen ? 'border-l-accent bg-accent-soft' : 'border-l-transparent hover:bg-sunken'
            }`}
          >
            <Line row={row} type={type} />
          </Link>
        ))}
      </nav>
      {pages.hasMore && (
        <div className="p-2 text-center">
          <Button look="quiet" disabled={pages.more.busy} onClick={pages.loadMore}>
            Show more
          </Button>
        </div>
      )}
      {pages.more.error && <Problem message={pages.more.error} />}
    </div>
  )
}

function Line({ row, type }: { row: Result; type: string | null }) {
  const types = [...new Set(row.exceptions.map((found) => found.type))]
  const shown: ExceptionType[] = isException(type) ? [type, ...types.filter((name) => name !== type)] : types
  const [first, ...others] = shown
  return (
    <>
      <span className="flex justify-between gap-3">
        <span className="truncate font-medium">{row.supplier_name || row.supplier_gstin}</span>
        <span className="amount font-medium">{money(row.amount_at_risk)}</span>
      </span>
      <span className="mt-0.5 flex justify-between gap-3 text-xs text-muted">
        <span className="truncate">{row.invoice_number}</span>
        <span className="whitespace-nowrap">
          {row.review_status !== 'open' && (
            <Tag tone={statusOf(row).tone}>{statusOf(row).text}</Tag>
          )}{' '}
          {first && EXCEPTIONS[first]}
          {others.length > 0 && ` +${count(others.length)}`}
        </span>
      </span>
    </>
  )
}

interface SelectedProps {
  id: number
  decided: (result: ResultDetail, choice: Choice) => void
}

function Selected({ id, decided }: SelectedProps) {
  const [isResting, setIsResting] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setIsResting(true), REST)
    return () => clearTimeout(timer)
  }, [])
  const result = useLoad<ResultDetail>(isResting ? `/results/${id}` : null)
  if (result.error) return <Problem message={result.error} retry={result.reload} />
  if (!result.data) return <Waiting lines={10} />
  return <InvoiceDetail result={result.data} refresh={result.reload} decided={decided} />
}

function NothingLeft({ status, type }: { status: string; type: string | null }) {
  if (status === 'open' && !type) {
    return (
      <Empty title="No open exceptions">Every invoice that needed a person has a decision. You can export now.</Empty>
    )
  }
  return (
    <Empty title="No invoices with these filters" action={<Button onClick={() => go('/exceptions')}>Show all open</Button>}>
      Choose another type or status.
    </Empty>
  )
}

const KEYS = [
  ['J', 'Next invoice'],
  ['K', 'Previous invoice'],
  ['A', 'Approve the invoice'],
  ['R', 'Reject the invoice'],
  ['E', 'Edit the message to the supplier'],
  ['Enter', 'Confirm a decision, after giving a reason'],
  ['Esc', 'Cancel'],
  ['?', 'Show this list'],
] as const

function Help({ close }: { close: () => void }) {
  return (
    <Dialog title="Keyboard shortcuts" close={close}>
      <dl className="space-y-2">
        {KEYS.map(([key, meaning]) => (
          <div key={key} className="flex gap-3">
            <dt className="w-14">
              <Key>{key}</Key>
            </dt>
            <dd>{meaning}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-5 text-right">
        <Button onClick={close}>Close</Button>
      </div>
    </Dialog>
  )
}
