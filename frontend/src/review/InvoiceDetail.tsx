import type { ReactNode } from 'react'
import { useRef } from 'react'
import type { ResultDetail } from '../api/types'
import { day, isZero, money } from '../lib/format'
import { statusOf } from '../lib/labels'
import { Tag } from '../ui/parts'
import type { Choice } from './Decision'
import { Decision } from './Decision'
import { Reasons } from './Reasons'
import { SourceRows } from './SourceRows'
import { SupplierMessage } from './SupplierMessage'

interface DetailProps {
  result: ResultDetail
  refresh: () => void
  decided: (result: ResultDetail, choice: Choice) => void
}

export function InvoiceDetail({ result, refresh, decided }: DetailProps) {
  const message = useRef<HTMLDivElement>(null)
  const needsPerson = result.outcome === 'needs_review'
  return (
    <article aria-label={`Invoice ${result.invoice_number}`}>
      <Heading result={result} />
      {needsPerson && (
        <Part title="Why it needs review">
          <Reasons result={result} refresh={refresh} />
        </Part>
      )}
      {result.outcome === 'waiting_for_gstr2b' && (
        <Part title="Why it is waiting">
          <p className="max-w-3xl">
            The order and receipt agree. GSTR-2B for this period is not loaded yet, so the tax credit cannot be checked.
          </p>
        </Part>
      )}
      <Part title="Rows side by side">
        <SourceRows result={result} />
      </Part>
      {needsPerson && (
        <>
          <Part title="Message to the supplier">
            <div ref={message}>
              <SupplierMessage result={result} refresh={refresh} panel={message} />
            </div>
          </Part>
          <Decision result={result} decided={decided} />
        </>
      )}
    </article>
  )
}

function Heading({ result }: { result: ResultDetail }) {
  const status = statusOf(result)
  return (
    <header className="flex flex-wrap items-start justify-between gap-4">
      <div>
        <h2 className="text-lg font-semibold">
          {result.invoice_number} <Tag tone={status.tone}>{status.text}</Tag>
        </h2>
        <p>{result.supplier_name || 'Supplier name not given'}</p>
        <p className="text-xs text-muted">
          GSTIN {result.supplier_gstin} · {day(result.invoice_date)} · Entry {result.entry_number}
          {result.order_number && ` · Order ${result.order_number}`}
        </p>
      </div>
      <dl className="flex gap-6 text-right">
        <Amount name="Invoice total" amount={result.invoice_total} />
        {!isZero(result.overpayment_at_risk) && (
          <Amount name="Overpayment at risk" amount={result.overpayment_at_risk} isRisk />
        )}
        {!isZero(result.credit_at_risk) && <Amount name="Credit at risk" amount={result.credit_at_risk} isRisk />}
      </dl>
    </header>
  )
}

function Amount({ name, amount, isRisk = false }: { name: string; amount: string; isRisk?: boolean }) {
  return (
    <div>
      <dt className="text-xs text-muted">{name}</dt>
      <dd className={`amount text-base font-semibold ${isRisk ? 'text-bad' : ''}`}>{money(amount)}</dd>
    </div>
  )
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-5">
      <h3 className="mb-2 font-semibold">{title}</h3>
      {children}
    </section>
  )
}
