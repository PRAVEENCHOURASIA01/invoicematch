import type { ReactNode } from 'react'
import type { ResultDetail, SourceRow } from '../api/types'
import type { ItemLines } from '../lib/compare'
import { compareItems, markedParts } from '../lib/compare'
import { day, money, number, plural } from '../lib/format'
import { KINDS } from '../lib/labels'
import { CELL, HEAD, Money, TableBox } from '../ui/parts'

const TIGHT = CELL.replace('px-3', 'px-2')
const TIGHT_HEAD = HEAD.replace('px-3', 'px-2')
const GROUP = 'border-l border-line'
const MARK = 'bg-warn-soft font-semibold'
const NOT_COMPARED = 'Not compared'

export function SourceRows({ result }: { result: ResultDetail }) {
  const items = compareItems(result)
  const filings = result.rows.filter((row) => row.kind === 'gstr2b' && row.fields.invoice_number)
  const own = items.flatMap((item) => item.invoiced)
  return (
    <div className="space-y-4">
      {items.length > 0 && <ItemTable result={result} items={items} />}
      {own.length > 0 && <TaxTable result={result} own={own} filings={filings} />}
      {result.outcome === 'needs_review' && (
        <p className="text-xs text-muted">
          Highlighted cells caused the exception. “Not compared” means an earlier problem stopped the check before that
          step.
        </p>
      )}
      <OriginalRows rows={result.rows} />
    </div>
  )
}

function ItemTable({ result, items }: { result: ResultDetail; items: ItemLines[] }) {
  const hasOthers = items.some((item) => item.others.length > 0)
  const hasOnlyPossible = !result.order_number && items.some((item) => item.ordered.length > 0)
  return (
    <TableBox>
      <table className="w-full border-collapse text-[13px]">
        <caption className="sr-only">Ordered, received and invoiced, side by side</caption>
        <thead>
          <tr>
            <th rowSpan={2} className={`${TIGHT_HEAD} align-bottom`}>
              Item
            </th>
            <Group span={4}>{hasOnlyPossible ? 'Possible orders' : 'Ordered'}</Group>
            <Group span={2}>Received</Group>
            <Group span={4}>This invoice</Group>
            {hasOthers && <Group span={2}>Other invoices</Group>}
          </tr>
          <tr>
            <Names names={['Order', 'Quantity', 'Price', 'GST']} />
            <Names names={['Receipt', 'Quantity']} />
            <Names names={['Quantity', 'Price', 'GST', 'Taxable value']} allAmounts />
            {hasOthers && <Names names={['Invoice', 'Quantity']} />}
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <ItemRow key={item.item} result={result} item={item} hasOthers={hasOthers} />
          ))}
        </tbody>
      </table>
    </TableBox>
  )
}

function Group({ span, children }: { span: number; children: string }) {
  return (
    <th colSpan={span} className={`${TIGHT_HEAD} ${GROUP} text-ink`}>
      {children}
    </th>
  )
}

function Names({ names, allAmounts = false }: { names: string[]; allAmounts?: boolean }) {
  return names.map((name, place) => (
    <th key={name} className={`${TIGHT_HEAD} ${place === 0 ? GROUP : ''} ${place > 0 || allAmounts ? 'amount' : ''}`}>
      {name}
    </th>
  ))
}

function ItemRow({ result, item, hasOthers }: { result: ResultDetail; item: ItemLines; hasOthers: boolean }) {
  const marked = markedParts(result.exceptions, item.item)
  const quantity = marked.has('quantity') ? MARK : ''
  const price = marked.has('price') ? MARK : ''
  const rate = marked.has('rate') ? MARK : ''
  return (
    <tr>
      <td className={`${TIGHT} font-medium whitespace-nowrap`}>{item.item}</td>
      {item.ordered.length === 0 ? (
        <Nothing span={4} isMarked={marked.has('order')}>
          {marked.has('order') ? 'No matching order' : NOT_COMPARED}
        </Nothing>
      ) : (
        <>
          <Stack
            rows={item.ordered}
            className={`${GROUP} ${marked.has('order') ? MARK : ''}`}
            show={(row) => row.fields.po_number}
          />
          <Stack rows={item.ordered} className={`amount ${quantity}`} show={asNumber('quantity')} />
          <Stack rows={item.ordered} className={`amount ${price}`} show={asMoney('unit_price')} />
          <Stack rows={item.ordered} className={`amount ${rate}`} show={asRate} />
        </>
      )}
      {item.received.length === 0 ? (
        <Nothing span={2} isMarked={marked.has('receipt')}>
          {marked.has('receipt') ? 'No receipt' : NOT_COMPARED}
        </Nothing>
      ) : (
        <>
          <Stack rows={item.received} className={GROUP} show={(row) => row.fields.grn_number} />
          <Stack rows={item.received} className={`amount ${quantity}`} show={asNumber('quantity')} />
        </>
      )}
      {item.invoiced.length === 0 ? (
        <Nothing span={4}>Not on this invoice</Nothing>
      ) : (
        <>
          <Stack rows={item.invoiced} className={`${GROUP} amount ${quantity}`} show={asNumber('quantity')} />
          <Stack rows={item.invoiced} className={`amount ${price}`} show={asMoney('unit_price')} />
          <Stack rows={item.invoiced} className={`amount ${rate}`} show={asRate} />
          <Stack rows={item.invoiced} className="amount" show={asMoney('taxable_value')} />
        </>
      )}
      {hasOthers &&
        (item.others.length === 0 ? (
          <Nothing span={2}>None</Nothing>
        ) : (
          <>
            <Stack
              rows={item.others}
              className={`${GROUP} ${marked.has('copy') ? MARK : ''}`}
              show={(row) => (
                <>
                  {row.fields.invoice_number} <span className="text-xs text-muted">{row.fields.entry_number}</span>
                </>
              )}
            />
            <Stack rows={item.others} className={`amount ${quantity}`} show={asNumber('quantity')} />
          </>
        ))}
    </tr>
  )
}

const asNumber = (name: string) => (row: SourceRow) => number(row.fields[name] ?? '0')
const asMoney = (name: string) => (row: SourceRow) => money(row.fields[name] ?? '0')
const asRate = (row: SourceRow) => `${number(row.fields.gst_rate ?? '0')}%`

interface StackProps {
  rows: SourceRow[]
  show: (row: SourceRow) => ReactNode
  className: string
}

function Stack({ rows, show, className }: StackProps) {
  return (
    <td className={`${TIGHT} whitespace-nowrap ${className}`}>
      {rows.map((row) => (
        <div key={row.id} title={`${row.file_name}, row ${row.row_number}`}>
          {show(row)}
        </div>
      ))}
    </td>
  )
}

function Nothing({ span, isMarked = false, children }: { span: number; isMarked?: boolean; children: ReactNode }) {
  return (
    <td colSpan={span} className={`${TIGHT} ${GROUP} ${isMarked ? MARK : 'text-muted'}`}>
      {children}
    </td>
  )
}

const FILING_RULES = ['TAX_DIFFERS_IN_GSTR2B', 'REVERSE_CHARGE', 'CREDIT_NOT_AVAILABLE']
const TAXES = ['taxable_value', 'igst', 'cgst', 'sgst', 'cess'] as const

function TaxTable({ result, own, filings }: { result: ResultDetail; own: SourceRow[]; filings: SourceRow[] }) {
  const isMissing = result.exceptions.some((found) => found.type === 'missing_from_gstr2b')
  const isMarked = isMissing || result.exceptions.some((found) => FILING_RULES.includes(found.rule_id))
  const absence = isMissing
    ? 'No row for this invoice'
    : result.outcome === 'waiting_for_gstr2b'
      ? 'This period is not loaded yet'
      : NOT_COMPARED
  return (
    <TableBox>
      <table className="w-full border-collapse text-[13px]">
        <caption className="sr-only">Tax on the invoice and in GSTR-2B</caption>
        <thead>
          <tr>
            {['Tax', 'Invoice number', 'Date'].map((name) => (
              <th key={name} className={TIGHT_HEAD}>
                {name}
              </th>
            ))}
            {['Taxable value', 'IGST', 'CGST', 'SGST', 'Cess'].map((name) => (
              <th key={name} className={`${TIGHT_HEAD} amount`}>
                {name}
              </th>
            ))}
            <th className={TIGHT_HEAD}>Credit</th>
          </tr>
        </thead>
        <tbody>
          {own.map((row) => (
            <TaxRow key={row.id} row={row} name={`Invoice, ${row.fields.item_code}`} />
          ))}
          {filings.map((row) => (
            <TaxRow key={row.id} row={row} name={result.filed_number ? 'GSTR-2B' : 'GSTR-2B, possible'} isMarked={isMarked} />
          ))}
          {filings.length === 0 && (
            <tr>
              <td className={`${TIGHT} font-medium`}>GSTR-2B</td>
              <td colSpan={8} className={`${TIGHT} ${isMarked ? MARK : 'text-muted'}`}>
                {absence}
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </TableBox>
  )
}

function TaxRow({ row, name, isMarked = false }: { row: SourceRow; name: string; isMarked?: boolean }) {
  const credit = { True: 'Available', False: 'Not available' }[row.fields.itc_available ?? '']
  return (
    <tr className={isMarked ? 'bg-warn-soft' : ''} title={`${row.file_name}, row ${row.row_number}`}>
      <td className={`${TIGHT} font-medium whitespace-nowrap`}>{name}</td>
      <td className={`${TIGHT} whitespace-nowrap`}>{row.fields.invoice_number}</td>
      <td className={`${TIGHT} whitespace-nowrap`}>{day(row.fields.invoice_date ?? '')}</td>
      {TAXES.map((tax) => (
        <td key={tax} className={`${TIGHT} amount`}>
          <Money amount={row.fields[tax] ?? '0'} />
        </td>
      ))}
      <td className={`${TIGHT} whitespace-nowrap`}>{credit}</td>
    </tr>
  )
}

function OriginalRows({ rows }: { rows: SourceRow[] }) {
  return (
    <details>
      <summary className="text-accent">Original rows ({plural(rows.length, 'row')}, unchanged)</summary>
      <div className="mt-2 space-y-3">
        {rows.map((row) => (
          <div key={row.id} className="rounded border border-line bg-surface px-3 py-2">
            <p className="mb-1 text-xs font-medium">
              {KINDS[row.kind].name}: {row.file_name}, row {row.row_number}
            </p>
            <dl className="flex flex-wrap gap-x-5 gap-y-1 text-xs">
              {Object.entries(row.values).map(([header, value]) => (
                <div key={header}>
                  <dt className="text-muted">{header}</dt>
                  <dd className="font-mono">{value || '(empty)'}</dd>
                </div>
              ))}
            </dl>
          </div>
        ))}
      </div>
    </details>
  )
}
