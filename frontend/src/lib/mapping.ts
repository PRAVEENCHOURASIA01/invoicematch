import { send } from '../api/client'
import type { Mapping, Suggestion, UploadDetail } from '../api/types'

const asked = new Map<number, Promise<Suggestion>>()

export function suggestionFor(uploadId: number): Promise<Suggestion> {
  const known = asked.get(uploadId)
  if (known) return known
  const answer = send<Suggestion>('POST', `/uploads/${uploadId}/suggestion`)
  asked.set(uploadId, answer)
  answer.catch(() => asked.delete(uploadId))
  return answer
}

export async function approveColumns(uploadId: number, mapping: Mapping): Promise<UploadDetail> {
  const approved = await send<UploadDetail>('PUT', `/uploads/${uploadId}/mapping`, mapping)
  asked.delete(uploadId)
  return approved
}

export function toMapping(
  headers: string[],
  columns: Record<string, string>,
  dateFormat: string,
  numberFormat: string,
): Mapping {
  const fieldOf = new Map(Object.entries(columns).map(([field, header]) => [header, field]))
  return {
    fields: Object.fromEntries(headers.map((header) => [header, fieldOf.get(header) ?? null])),
    date_format: dateFormat,
    number_format: numberFormat,
  }
}

export function problemsIn(suggestion: Suggestion, columns: Record<string, string>): string[] {
  const missing = suggestion.fields.filter((field) => field.required && !columns[field.field])
  const used = Object.values(columns).filter(Boolean)
  const twice = [...new Set(used.filter((header, place) => used.indexOf(header) !== place))]
  return [
    ...(missing.length ? [`Choose a column for: ${missing.map((field) => field.label).join(', ')}.`] : []),
    ...twice.map((header) => `The column "${header}" is used for two fields.`),
  ]
}
