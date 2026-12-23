import type { Finding, ResultDetail, SourceRow } from '../api/types'

export interface ItemLines {
  item: string
  ordered: SourceRow[]
  received: SourceRow[]
  invoiced: SourceRow[]
  others: SourceRow[]
}

export type Part = 'price' | 'quantity' | 'rate' | 'order' | 'receipt' | 'copy'

export function compareItems(result: ResultDetail): ItemLines[] {
  const readable = result.rows.filter((row) => row.fields.item_code)
  const isOwn = (row: SourceRow) => row.fields.entry_number === result.entry_number
  const items = [...new Set([...readable.filter(isOwn), ...readable].map((row) => row.fields.item_code ?? ''))]
  return items.map((item) => {
    const lines = readable.filter((row) => row.fields.item_code === item)
    const invoices = lines.filter((row) => row.kind === 'invoice')
    return {
      item,
      ordered: lines.filter((row) => row.kind === 'purchase_order'),
      received: lines.filter((row) => row.kind === 'goods_receipt'),
      invoiced: invoices.filter(isOwn),
      others: invoices.filter((row) => !isOwn(row)),
    }
  })
}

const PARTS: Partial<Record<Finding['type'], Part>> = {
  price_mismatch: 'price',
  quantity_mismatch: 'quantity',
  tax_mismatch: 'rate',
}

export function markedParts(findings: Finding[], item: string): Set<Part> {
  const marked = new Set<Part>()
  for (const { type, facts } of findings) {
    const part = PARTS[type]
    if (part && facts.item_code === item) marked.add(part)
    if (type === 'missing_purchase_order' || facts.possible_orders?.length) marked.add('order')
    if (type === 'duplicate_invoice') marked.add('copy')
    if (type === 'missing_goods_receipt' && facts.items_without_receipt?.includes(item)) marked.add('receipt')
  }
  return marked
}
