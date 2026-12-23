import type { ReactNode } from 'react'
import { download } from '../api/client'
import type { Dashboard, ExceptionType, Kind } from '../api/types'
import { useAction } from '../lib/action'
import { count, money, paise, plural, share, time } from '../lib/format'
import { EXCEPTIONS, KINDS } from '../lib/labels'
import { Link, withQuery } from '../lib/location'
import { Checked } from '../ui/Checked'
import { Button, CELL, HEAD, Money, PageTitle, Problem, TableBox } from '../ui/parts'

export function Overview() {
  return <Checked>{(board) => <Board board={board} />}</Checked>
}

function Board({ board }: { board: Dashboard }) {
  const action = useAction()
  const save = (name: 'approved' | 'exceptions') =>
    action.run(() => download(`/exports/${name}`, `invoicematch-${name}.csv`))
  return (
    <>
      <PageTitle title="Overview">
        <span className="mr-2 text-muted">Checked {time(board.checked_at)}</span>
        <Button disabled={action.busy || board.is_stale} onClick={() => save('approved')}>
          Export approved
        </Button>
        <Button disabled={action.busy || board.is_stale} onClick={() => save('exceptions')}>
          Export exceptions
        </Button>
      </PageTitle>
      {action.error && <Problem message={action.error} />}
      <div className="grid grid-cols-1 gap-x-10 gap-y-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <div>
          <MoneyAtRisk board={board} />
          <Outcomes board={board} />
          <SetAside rows={board.rows_set_aside} />
        </div>
        <ByType board={board} />
      </div>
    </>
  )
}

function MoneyAtRisk({ board }: { board: Dashboard }) {
  return (
    <section aria-labelledby="risk">
      <h2 id="risk" className="mb-2 font-semibold">
        Money at risk in open exceptions
      </h2>
      <dl className="space-y-3">
        <Headline name="Overpayment" amount={board.open_overpayment_at_risk}>
          Would be paid too much if approved
        </Headline>
        <Headline name="Tax credit" amount={board.open_credit_at_risk}>
          Delayed or refused until the supplier or you correct it
        </Headline>
      </dl>
    </section>
  )
}

function Headline({ name, amount, children }: { name: string; amount: string; children: string }) {
  return (
    <div>
      <dt className="text-muted">{name}</dt>
      <dd>
        <Link to="/exceptions" className="text-2xl font-semibold tracking-tight tabular-nums hover:underline">
          {money(amount)}
        </Link>
        <p className="text-xs text-muted">{children}</p>
      </dd>
    </div>
  )
}

function Outcomes({ board }: { board: Dashboard }) {
  const { outcomes, review_status: reviews, invoices } = board
  const lines: [string, string, number][] = [
    ['Invoices checked', '/invoices', invoices],
    ['Cleared automatically', '/invoices?outcome=cleared', outcomes.cleared],
    ['Needed review', '/invoices?outcome=needs_review', outcomes.needs_review],
    ['Still open', '/exceptions', reviews.open ?? 0],
    ['Approved by you', '/exceptions?status=approved', reviews.approved ?? 0],
    ['Rejected by you', '/exceptions?status=rejected', reviews.rejected ?? 0],
    ['Waiting for GSTR-2B', '/invoices?outcome=waiting_for_gstr2b', outcomes.waiting_for_gstr2b],
  ]
  const isPart = (name: string) => ['Still open', 'Approved by you', 'Rejected by you'].includes(name)
  return (
    <section aria-labelledby="invoices" className="mt-6">
      <h2 id="invoices" className="mb-1 font-semibold">
        Invoices
      </h2>
      <table className="w-full">
        <tbody>
          {lines.map(([name, to, amount]) => (
            <tr key={name} className="border-b border-line">
              <th scope="row" className={`py-1.5 text-left font-normal ${isPart(name) ? 'pl-4 text-muted' : ''}`}>
                {name}
              </th>
              <td className="amount py-1.5">
                <Link to={to} className="font-medium text-accent hover:underline">
                  {count(amount)}
                </Link>
              </td>
              <td className="amount w-16 py-1.5 text-muted">{share(amount, invoices)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

function SetAside({ rows }: { rows: Dashboard['rows_set_aside'] }) {
  const found = (Object.keys(KINDS) as Kind[]).filter((kind) => rows[kind])
  if (found.length === 0) return <p className="mt-4 text-muted">Every loaded row could be read.</p>
  const text = found.map((kind) => `${plural(rows[kind] ?? 0, 'row')} in ${KINDS[kind].name}`).join(', ')
  return (
    <p className="mt-4">
      Not checked because of bad data:{' '}
      <Link to="/files" className="font-medium text-accent hover:underline">
        {text}
      </Link>
    </p>
  )
}

function ByType({ board }: { board: Dashboard }) {
  const types = Object.keys(EXCEPTIONS) as ExceptionType[]
  const total = (type: ExceptionType) => {
    const { overpayment, credit } = board.open_exceptions[type]
    return paise(overpayment) + paise(credit)
  }
  const sorted = types.toSorted((one, other) => (total(one) > total(other) ? -1 : 1))
  const largest = sorted[0] ? total(sorted[0]) : 0n
  const width = (type: ExceptionType) => (largest === 0n ? 0 : Number((total(type) * 1000n) / largest) / 10)
  return (
    <section aria-labelledby="types">
      <h2 id="types" className="mb-2 font-semibold">
        Open exceptions by type
      </h2>
      <TableBox>
        <table className="w-full border-collapse">
          <thead>
            <tr>
              <th className={HEAD}>Type</th>
              <th className={`${HEAD} amount`}>Invoices</th>
              <th className={`${HEAD} amount`}>Overpayment</th>
              <th className={`${HEAD} amount`}>Tax credit</th>
              <th className={`${HEAD} w-1/4`}>Compared</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((type) => {
              const found = board.open_exceptions[type]
              return (
                <tr key={type} className="hover:bg-sunken">
                  <td className={CELL}>
                    <TypeLink type={type}>{EXCEPTIONS[type]}</TypeLink>
                  </td>
                  <td className={`${CELL} amount`}>
                    <TypeLink type={type}>{count(found.invoices)}</TypeLink>
                  </td>
                  <td className={`${CELL} amount`}>
                    <Money amount={found.overpayment} />
                  </td>
                  <td className={`${CELL} amount`}>
                    <Money amount={found.credit} />
                  </td>
                  <td className={CELL}>
                    <span className="sr-only">{Math.round(width(type))}% of the largest</span>
                    <div className="mt-1.5 h-2 rounded-r bg-accent" style={{ width: `${width(type)}%` }} />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </TableBox>
      <p className="mt-2 text-xs text-muted">
        An invoice with two problems is counted under both types. Its money is shared out, so no rupee is counted twice.
      </p>
    </section>
  )
}

function TypeLink({ type, children }: { type: ExceptionType; children: ReactNode }) {
  return (
    <Link to={withQuery('/exceptions', { type })} className="font-medium text-accent hover:underline">
      {children}
    </Link>
  )
}
