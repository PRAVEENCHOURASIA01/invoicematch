import { useState } from 'react'
import type { SuggestedField, Suggestion, UploadDetail } from '../api/types'
import { useAction } from '../lib/action'
import type { Tone } from '../lib/labels'
import { NUMBER_FORMATS } from '../lib/labels'
import { approveColumns, problemsIn, toMapping } from '../lib/mapping'
import { useSession } from '../lib/session'
import { Button, CELL, HEAD, Note, Problem, TableBox, Tag } from '../ui/parts'

const SOURCES: Record<SuggestedField['source'] | 'person', { name: string; tone: Tone }> = {
  saved: { name: 'Approved before', tone: 'good' },
  rules: { name: 'Rules', tone: 'calm' },
  llm: { name: 'LLM', tone: 'warn' },
  none: { name: 'Not found', tone: 'plain' },
  person: { name: 'Your choice', tone: 'good' },
}

const ROW_CELL = CELL.replace('align-top', 'align-middle')
const NUMBER_KINDS = ['money', 'price', 'quantity', 'rate']

interface ColumnEditorProps {
  file: UploadDetail
  suggestion: Suggestion
  approved: (file: UploadDetail) => void
}

export function ColumnEditor({ file, suggestion, approved }: ColumnEditorProps) {
  const { schema } = useSession()
  const [columns, setColumns] = useState<Record<string, string>>(() =>
    Object.fromEntries(suggestion.fields.map((field) => [field.field, field.column ?? ''])),
  )
  const [dateFormat, setDateFormat] = useState(suggestion.date_format.name ?? '')
  const [numberFormat, setNumberFormat] = useState(suggestion.number_format.name ?? '')
  const [reopened, setReopened] = useState({ date: false, number: false })
  const action = useAction()

  function choose(field: string, column: string) {
    setColumns({ ...columns, [field]: column })
    const kind = schema.kinds[file.kind].find((known) => known.name === field)?.kind ?? ''
    if (!column) return
    if (kind === 'date') {
      setDateFormat('')
      setReopened({ ...reopened, date: true })
    }
    if (NUMBER_KINDS.includes(kind)) {
      setNumberFormat('')
      setReopened({ ...reopened, number: true })
    }
  }

  const problems = [
    ...problemsIn(suggestion, columns),
    ...(dateFormat ? [] : ['Choose the date format.']),
    ...(numberFormat ? [] : ['Choose the number format.']),
  ]
  const unused = file.headers.filter((header) => !Object.values(columns).includes(header))
  const approve = () =>
    action.run(async () => {
      approved(await approveColumns(file.id, toMapping(file.headers, columns, dateFormat, numberFormat)))
    })
  return (
    <>
      <p className="mb-3 max-w-3xl">
        Check that each field uses the right column. Nothing is used until you approve it. The choice is remembered for{' '}
        {file.source_name}.
      </p>
      {suggestion.model && (
        <div className="mb-3">
          <Note tone="warn">
            Some columns were suggested by an LLM ({suggestion.model}). Check those rows with extra care.
          </Note>
        </div>
      )}
      <div className="mb-3 flex flex-wrap gap-6">
        <Format
          name="Date format"
          value={dateFormat}
          options={schema.date_formats.map((name) => [name, name])}
          reason={reopened.date ? 'You changed a date column, so check the format.' : suggestion.date_format.reason}
          change={setDateFormat}
        />
        <Format
          name="Number format"
          value={numberFormat}
          options={schema.number_formats.map((name) => [name, NUMBER_FORMATS[name] ?? name])}
          reason={
            reopened.number ? 'You changed a number column, so check the format.' : suggestion.number_format.reason
          }
          change={setNumberFormat}
        />
      </div>
      <TableBox>
        <table className="w-full border-collapse">
          <thead>
            <tr>
              {['Field', 'Column in the file', 'First values', 'Suggested by', 'Reason'].map((name) => (
                <th key={name} className={HEAD}>
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {suggestion.fields.map((field) => (
              <FieldRow
                key={field.field}
                field={field}
                file={file}
                column={columns[field.field] ?? ''}
                change={(column) => choose(field.field, column)}
              />
            ))}
          </tbody>
        </table>
      </TableBox>
      {unused.length > 0 && <p className="mt-2 text-muted">Columns not used: {unused.join(', ')}</p>}
      <div className="sticky bottom-0 mt-3 flex flex-wrap items-center gap-3 border-t border-line bg-paper py-3">
        <Button look="main" disabled={problems.length > 0 || action.busy} onClick={approve}>
          {action.busy ? 'Reading rows…' : 'Approve columns'}
        </Button>
        {problems.length > 0 && <p className="text-warn">{problems.join(' ')}</p>}
        {action.error && <Problem message={action.error} />}
      </div>
    </>
  )
}

interface FormatProps {
  name: string
  value: string
  options: (readonly [string, string])[]
  reason: string
  change: (value: string) => void
}

function Format({ name, value, options, reason, change }: FormatProps) {
  return (
    <label className="block max-w-sm">
      <span className="mb-1 block font-medium">{name}</span>
      <select className="field w-56" value={value} onChange={(event) => change(event.target.value)}>
        <option value="">Choose…</option>
        {options.map(([option, text]) => (
          <option key={option} value={option}>
            {text}
          </option>
        ))}
      </select>
      <span className="mt-1 block text-xs text-muted">{reason}</span>
    </label>
  )
}

interface FieldRowProps {
  field: SuggestedField
  file: UploadDetail
  column: string
  change: (column: string) => void
}

function FieldRow({ field, file, column, change }: FieldRowProps) {
  const isChanged = column !== (field.column ?? '')
  const source = SOURCES[isChanged ? 'person' : field.source]
  const place = file.headers.indexOf(column)
  const values = place < 0 ? [] : file.sample_rows.map((row) => row[place]).filter(Boolean)
  const isMissing = field.required && !column
  return (
    <tr className={isMissing ? 'bg-warn-soft' : ''}>
      <td className={`${ROW_CELL} whitespace-nowrap`}>
        {field.label}
        {!field.required && <span className="ml-1 text-xs text-muted">optional</span>}
      </td>
      <td className={ROW_CELL}>
        <select
          aria-label={field.label}
          className="field w-64 max-w-full py-0.5"
          value={column}
          onChange={(event) => change(event.target.value)}
        >
          <option value="">Not in this file</option>
          {file.headers.map((header) => (
            <option key={header} value={header}>
              {header}
            </option>
          ))}
        </select>
      </td>
      <td className={`${ROW_CELL} max-w-72 truncate font-mono text-xs text-muted`}>
        {[...new Set(values)].slice(0, 3).join(' · ')}
      </td>
      <td className={ROW_CELL}>
        <Tag tone={source.tone}>{source.name}</Tag>
      </td>
      <td className={`${ROW_CELL} text-muted`}>{isChanged ? '' : field.reason}</td>
    </tr>
  )
}
