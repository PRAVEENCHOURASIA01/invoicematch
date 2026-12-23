export type Kind = 'purchase_order' | 'goods_receipt' | 'invoice' | 'gstr2b'
export type Outcome = 'cleared' | 'needs_review' | 'waiting_for_gstr2b'
export type ReviewStatus = 'not_needed' | 'open' | 'approved' | 'rejected'
export type ExceptionType =
  | 'price_mismatch'
  | 'quantity_mismatch'
  | 'tax_mismatch'
  | 'duplicate_invoice'
  | 'missing_purchase_order'
  | 'missing_goods_receipt'
  | 'missing_from_gstr2b'
  | 'ambiguous_match'
export type DraftKind = 'explanation' | 'supplier_message'
export type Fact = string | string[]

export interface Workspace {
  expires_at: string
  data_version: number
}

export interface Mapping {
  fields: Record<string, string | null>
  date_format: string
  number_format: string
}

export interface Upload {
  id: number
  kind: Kind
  source_name: string
  file_name: string
  headers: string[]
  row_count: number
  rows_set_aside: number
  status: 'needs_mapping' | 'ready' | 'removed'
  created_at: string
}

export interface UploadDetail extends Upload {
  sample_rows: string[][]
  saved_mapping: (Mapping & { approved_at: string }) | null
}

export interface SuggestedField {
  field: string
  label: string
  required: boolean
  column: string | null
  source: 'saved' | 'rules' | 'llm' | 'none'
  reason: string
}

export interface SuggestedFormat {
  name: string | null
  reason: string
}

export interface Suggestion {
  fields: SuggestedField[]
  date_format: SuggestedFormat
  number_format: SuggestedFormat
  model: string | null
  note: string
}

export interface Schema {
  llm: string | null
  kinds: Record<Kind, { name: string; label: string; kind: string; required: boolean }[]>
  date_formats: string[]
  number_formats: string[]
  max_file_bytes: number
}

export interface SourceRow {
  id: number
  kind: Kind
  file_name: string
  row_number: number
  values: Record<string, string>
  fields: Record<string, string>
  issues: { code: string; message: string; field: string | null; blocks: boolean }[]
  set_aside: boolean
}

export interface Finding {
  type: ExceptionType
  rule_id: string
  facts: Record<string, Fact>
  overpayment: string
  credit: string
  explanation: string
}

export interface Result {
  id: number
  entry_number: string
  supplier_gstin: string
  supplier_name: string
  invoice_number: string
  invoice_date: string
  invoice_total: string
  outcome: Outcome
  order_level: string
  order_number: string | null
  filing_level: string
  filed_number: string | null
  overpayment_at_risk: string
  credit_at_risk: string
  amount_at_risk: string
  review_status: ReviewStatus
  exceptions: Finding[]
}

export interface MessageText {
  subject: string
  body: string
}

export interface Draft extends MessageText {
  id: number
  kind: DraftKind
  written_by: 'template' | 'llm' | 'person'
  model: string | null
  status: 'draft' | 'approved'
  created_at: string
}

export interface ResultDetail extends Result {
  rows: SourceRow[]
  drafts: Draft[]
  standard_message: MessageText | null
}

export interface Dashboard {
  run_id: number
  checked_at: string
  is_stale: boolean
  invoices: number
  outcomes: Record<Outcome, number>
  review_status: Partial<Record<ReviewStatus, number>>
  open_exceptions: Record<ExceptionType, { invoices: number; overpayment: string; credit: string }>
  open_overpayment_at_risk: string
  open_credit_at_risk: string
  rows_set_aside: Partial<Record<Kind, number>>
}

export interface AuditEntry {
  id: number
  occurred_at: string
  actor_type: 'person' | 'engine' | 'system'
  actor_name: string
  action: string
  subject: string
  reason: string
  details: Record<string, unknown>
}
