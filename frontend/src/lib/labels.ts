import type { ExceptionType, Kind, Outcome, Result, ReviewStatus } from '../api/types'

export type Tone = 'good' | 'warn' | 'bad' | 'calm' | 'plain'

export const KINDS: Record<Kind, { name: string; what: string }> = {
  purchase_order: { name: 'Purchase orders', what: 'What was ordered, and at what price' },
  goods_receipt: { name: 'Goods receipts', what: 'What arrived' },
  invoice: { name: 'Invoices', what: 'What suppliers are asking you to pay' },
  gstr2b: { name: 'GSTR-2B', what: 'What suppliers reported to the GST system' },
}

export const EXCEPTIONS: Record<ExceptionType, string> = {
  price_mismatch: 'Price mismatch',
  quantity_mismatch: 'Quantity mismatch',
  tax_mismatch: 'Tax mismatch',
  duplicate_invoice: 'Duplicate invoice',
  missing_purchase_order: 'Missing purchase order',
  missing_goods_receipt: 'Missing goods receipt',
  missing_from_gstr2b: 'Missing from GSTR-2B',
  ambiguous_match: 'Ambiguous match',
}

export const OUTCOMES: Record<Outcome, string> = {
  cleared: 'Cleared automatically',
  needs_review: 'Needs review',
  waiting_for_gstr2b: 'Waiting for GSTR-2B',
}

export const REVIEWS: Record<Exclude<ReviewStatus, 'not_needed'>, string> = {
  open: 'Open',
  approved: 'Approved',
  rejected: 'Rejected',
}

export const NUMBER_FORMATS: Record<string, string> = {
  plain: '125000.50 (plain)',
  western: '125,000.50 (western)',
  indian: '1,25,000.50 (Indian)',
  european: '125.000,50 (European)',
}

export function statusOf(result: Pick<Result, 'outcome' | 'review_status'>): { text: string; tone: Tone } {
  if (result.outcome === 'cleared') return { text: 'Cleared', tone: 'good' }
  if (result.outcome === 'waiting_for_gstr2b') return { text: 'Waiting for GSTR-2B', tone: 'calm' }
  if (result.review_status === 'approved') return { text: 'Approved', tone: 'good' }
  if (result.review_status === 'rejected') return { text: 'Rejected', tone: 'bad' }
  return { text: 'Needs review', tone: 'warn' }
}

export const isException = (name: string | null): name is ExceptionType => name !== null && name in EXCEPTIONS
export const isOutcome = (name: string | null): name is Outcome => name !== null && name in OUTCOMES
export const isReview = (name: string | null): name is 'open' | 'approved' | 'rejected' =>
  name !== null && name in REVIEWS
