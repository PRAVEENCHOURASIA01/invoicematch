import type { Result } from '../api/types'
import { count, day, money } from '../lib/format'
import { OUTCOMES, isOutcome, statusOf } from '../lib/labels'
import { Link, go, useAddress, withQuery } from '../lib/location'
import { useResults } from '../lib/pages'
import { Checked } from '../ui/Checked'
import { Button, CELL, Empty, HEAD, Money, PageTitle, Problem, TableBox, Tag, Waiting } from '../ui/parts'

export function Invoices() {
  return <Checked>{(board) => <InvoiceTable key={board.run_id} total={board.invoices} outcomes={board.outcomes} />}</Checked>
}

interface InvoiceTableProps {
  total: number
  outcomes: Record<string, number>
}

function InvoiceTable({ total, outcomes }: InvoiceTableProps) {
  const { query } = useAddress()
  const outcome = query.get('outcome')
  const chosen = isOutcome(outcome) ? outcome : null
  const results = useResults({ outcome: chosen })
  const expected = chosen ? (outcomes[chosen] ?? 0) : total
  return (
    <>
      <PageTitle title="Invoices">
        <label className="flex items-center gap-1.5">
          <span className="text-muted">Result</span>
          <select
            className="field"
            value={chosen ?? ''}
            onChange={(event) => go(withQuery('/invoices', { outcome: event.target.value }))}
          >
            <option value="">All ({count(total)})</option>
            {Object.entries(OUTCOMES).map(([name, text]) => (
              <option key={name} value={name}>
                {text} ({count(outcomes[name] ?? 0)})
              </option>
            ))}
          </select>
        </label>
      </PageTitle>
      {results.first.error && <Problem message={results.first.error} retry={results.first.reload} />}
      {results.first.busy && <Waiting lines={12} />}
      {results.first.data?.length === 0 && <Empty title="No invoices here">Choose another result.</Empty>}
      {results.rows.length > 0 && (
        <>
          <TableBox>
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  {['Invoice', 'Supplier', 'Entry', 'Date', 'Order', 'In GSTR-2B as'].map((name) => (
                    <th key={name} className={HEAD}>
                      {name}
                    </th>
                  ))}
                  <th className={`${HEAD} amount`}>Total</th>
                  <th className={`${HEAD} amount`}>At risk</th>
                  <th className={HEAD}>Status</th>
                </tr>
              </thead>
              <tbody>
                {results.rows.map((row) => (
                  <InvoiceRow key={row.id} row={row} />
                ))}
              </tbody>
            </table>
          </TableBox>
          <div className="mt-2 flex items-center gap-3 text-muted">
            Showing {count(results.rows.length)} of {count(expected)}
            {results.rows.length < expected && (
              <Button disabled={results.more.busy} onClick={results.loadMore}>
                Show more
              </Button>
            )}
          </div>
          {results.more.error && <Problem message={results.more.error} />}
        </>
      )}
    </>
  )
}

function InvoiceRow({ row }: { row: Result }) {
  const status = statusOf(row)
  return (
    <tr className="hover:bg-sunken">
      <td className={`${CELL} whitespace-nowrap`}>
        <Link to={`/invoices/${row.id}`} className="font-medium text-accent hover:underline">
          {row.invoice_number}
        </Link>
      </td>
      <td className={CELL}>{row.supplier_name || row.supplier_gstin}</td>
      <td className={`${CELL} whitespace-nowrap text-muted`}>{row.entry_number}</td>
      <td className={`${CELL} whitespace-nowrap`}>{day(row.invoice_date)}</td>
      <td className={`${CELL} whitespace-nowrap`}>{row.order_number ?? <span className="text-muted">Not matched</span>}</td>
      <td className={`${CELL} whitespace-nowrap`}>{row.filed_number ?? <span className="text-muted">Not matched</span>}</td>
      <td className={`${CELL} amount`}>{money(row.invoice_total)}</td>
      <td className={`${CELL} amount`}>
        <Money amount={row.amount_at_risk} />
      </td>
      <td className={CELL}>
        <Tag tone={status.tone}>{status.text}</Tag>
      </td>
    </tr>
  )
}
