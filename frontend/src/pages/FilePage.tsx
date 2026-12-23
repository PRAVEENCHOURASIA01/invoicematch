import { useEffect, useState } from 'react'
import { get, messageOf } from '../api/client'
import type { SourceRow, Suggestion, UploadDetail } from '../api/types'
import { useAction } from '../lib/action'
import { count, plural } from '../lib/format'
import { KINDS } from '../lib/labels'
import { useLoad } from '../lib/load'
import { Link, go, useAddress, withQuery } from '../lib/location'
import { suggestionFor } from '../lib/mapping'
import { useSession } from '../lib/session'
import { ColumnEditor } from '../review/ColumnEditor'
import { Button, CELL, Empty, HEAD, Note, PageTitle, Problem, TableBox, Tag, Waiting } from '../ui/parts'

export function FilePage({ id }: { id: string }) {
  const { board } = useSession()
  const upload = useLoad<UploadDetail>(`/uploads/${id}`)
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null)
  const [failure, setFailure] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const file = upload.data
  const isReady = file?.status === 'ready'
  const wanted = file !== null && file.status !== 'removed' && (!isReady || editing)

  useEffect(() => {
    if (!wanted) return
    let current = true
    suggestionFor(Number(id)).then(
      (found) => current && setSuggestion(found),
      (error: unknown) => current && setFailure(messageOf(error)),
    )
    return () => {
      current = false
    }
  }, [wanted, id])

  if (upload.error) return <Problem message={upload.error} retry={upload.reload} />
  if (!file) return <Waiting />
  if (file.status === 'removed') {
    return (
      <Empty title="This file was removed" action={<Button onClick={() => go('/files')}>Back to files</Button>}>
        Its rows are no longer used.
      </Empty>
    )
  }

  function approved(found: UploadDetail) {
    setEditing(false)
    setSuggestion(null)
    upload.replace(found)
    board.reload()
  }

  return (
    <>
      <Link to="/files" className="text-accent hover:underline">
        ← Files
      </Link>
      <div className="mt-2">
        <PageTitle title={file.file_name}>
          {isReady && !editing && <Button onClick={() => setEditing(true)}>Change columns</Button>}
          {isReady && !editing && (
            <Button look="main" onClick={() => go('/files')}>
              Continue
            </Button>
          )}
        </PageTitle>
      </div>
      <p className="-mt-3 mb-4 text-muted">
        {KINDS[file.kind].name} from {file.source_name} · {plural(file.row_count, 'row')}
      </p>
      {isReady && !editing && (
        <>
          <Loaded file={file} />
          <Rows file={file} />
        </>
      )}
      {wanted && failure && (
        <Problem
          message={failure}
          retry={() => {
            setFailure(null)
            upload.reload()
          }}
        />
      )}
      {wanted && !failure && !suggestion && (
        <>
          <p className="text-muted">Reading the columns…</p>
          <Waiting lines={9} />
        </>
      )}
      {wanted && suggestion && <ColumnEditor file={file} suggestion={suggestion} approved={approved} />}
    </>
  )
}

function Loaded({ file }: { file: UploadDetail }) {
  const inUse = file.row_count - file.rows_set_aside
  return file.rows_set_aside === 0 ? (
    <Note tone="good">Columns approved. All {plural(file.row_count, 'row')} can be used.</Note>
  ) : (
    <Note tone="warn">
      Columns approved. {plural(inUse, 'row')} can be used and {plural(file.rows_set_aside, 'row')} set aside. Rows set
      aside are not checked, so correct them in the file and load it again.
    </Note>
  )
}

const PAGE = 50

function Rows({ file }: { file: UploadDetail }) {
  const { path, query } = useAddress()
  const onlyProblems = query.get('rows') === 'problems'
  const first = useLoad<SourceRow[]>(
    withQuery(`/uploads/${file.id}/rows`, { only_set_aside: onlyProblems ? 'true' : null, limit: String(PAGE) }),
  )
  return (
    <section className="mt-6">
      <div className="mb-2 flex items-center gap-2">
        <h2 className="mr-2 font-semibold">Rows as they were in the file</h2>
        <RowChoice to={path} isOn={!onlyProblems} name={`All (${count(file.row_count)})`} />
        <RowChoice
          to={withQuery(path, { rows: 'problems' })}
          isOn={onlyProblems}
          name={`Set aside (${count(file.rows_set_aside)})`}
        />
      </div>
      {first.error && <Problem message={first.error} retry={first.reload} />}
      {first.busy && <Waiting />}
      {first.data?.length === 0 && <Empty title="No rows were set aside">Every row in this file can be used.</Empty>}
      {first.data && first.data.length > 0 && (
        <RowTable key={`${file.id} ${onlyProblems}`} file={file} first={first.data} onlyProblems={onlyProblems} />
      )}
    </section>
  )
}

function RowChoice({ to, isOn, name }: { to: string; isOn: boolean; name: string }) {
  return (
    <Link
      to={to}
      replace
      aria-current={isOn ? 'true' : undefined}
      className={`rounded px-2 py-1 ${isOn ? 'bg-accent-soft font-medium text-accent' : 'text-muted hover:text-ink'}`}
    >
      {name}
    </Link>
  )
}

function RowTable({ file, first, onlyProblems }: { file: UploadDetail; first: SourceRow[]; onlyProblems: boolean }) {
  const [more, setMore] = useState<SourceRow[]>([])
  const action = useAction()
  const rows = [...first, ...more]
  const total = onlyProblems ? file.rows_set_aside : file.row_count
  const loadMore = () =>
    action.run(async () => {
      const after = String(rows.at(-1)?.row_number ?? 0)
      const path = `/uploads/${file.id}/rows`
      const next = await get<SourceRow[]>(
        withQuery(path, { only_set_aside: onlyProblems ? 'true' : null, limit: String(PAGE), after }),
      )
      setMore((known) => [...known, ...next])
    })
  return (
    <>
      <TableBox>
        <table className="w-full border-collapse text-xs">
          <thead>
            <tr>
              <th className={HEAD}>Row</th>
              <th className={HEAD}>Problem</th>
              {file.headers.map((header) => (
                <th key={header} className={`${HEAD} whitespace-nowrap`}>
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td className={`${CELL} amount text-muted`}>{row.row_number}</td>
                <td className={`${CELL} min-w-56`}>
                  {row.issues.map((issue) => (
                    <p key={issue.code + issue.message}>
                      <Tag tone={issue.blocks ? 'bad' : 'warn'}>{issue.blocks ? 'Set aside' : 'Warning'}</Tag>{' '}
                      {issue.message}
                    </p>
                  ))}
                </td>
                {file.headers.map((header) => (
                  <td key={header} className={`${CELL} whitespace-nowrap`}>
                    {row.values[header]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </TableBox>
      <div className="mt-2 flex items-center gap-3 text-muted">
        Showing {count(rows.length)} of {count(total)}
        {rows.length < total && (
          <Button disabled={action.busy} onClick={loadMore}>
            Show more
          </Button>
        )}
      </div>
      {action.error && <Problem message={action.error} />}
    </>
  )
}
