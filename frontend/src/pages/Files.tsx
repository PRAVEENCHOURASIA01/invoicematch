import type { FormEvent } from 'react'
import { useState } from 'react'
import { send } from '../api/client'
import type { Kind, Upload, UploadDetail } from '../api/types'
import { useAction } from '../lib/action'
import { plural } from '../lib/format'
import { KINDS } from '../lib/labels'
import { useLoad } from '../lib/load'
import { Link, go } from '../lib/location'
import { useSession } from '../lib/session'
import { Dialog } from '../ui/Dialog'
import { Button, Note, PageTitle, Panel, Problem, Tag, Waiting } from '../ui/parts'

export function Files() {
  const { board } = useSession()
  const uploads = useLoad<Upload[]>('/uploads')
  const action = useAction()
  const [removing, setRemoving] = useState<Upload | null>(null)

  const loadAndShow = (path: '/runs' | '/sample') =>
    action.run(async () => {
      await send('POST', path)
      board.reload()
      go('/')
    })

  if (uploads.error) return <Problem message={uploads.error} retry={uploads.reload} />
  if (!uploads.data) return <Waiting />
  const files = uploads.data
  const unmapped = files.filter((file) => file.status === 'needs_mapping').length
  const canCheck = files.some((file) => file.kind === 'invoice' && file.status === 'ready')
  const missing = (Object.keys(KINDS) as Kind[]).filter(
    (kind) => !files.some((file) => file.kind === kind && file.status === 'ready'),
  )
  return (
    <>
      <PageTitle title="Files">
        {files.length === 0 && (
          <Button disabled={action.busy} onClick={() => loadAndShow('/sample')}>
            Load sample data
          </Button>
        )}
        <Button look="main" disabled={!canCheck || action.busy} onClick={() => loadAndShow('/runs')}>
          {action.busy ? 'Working…' : 'Check invoices'}
        </Button>
      </PageTitle>
      <div className="mb-4 space-y-2">
        {action.error && <Problem message={action.error} />}
        {unmapped > 0 && (
          <Note tone="warn">{plural(unmapped, 'file')} not in use yet. Open it and approve the columns.</Note>
        )}
        {canCheck && missing.length > 0 && (
          <Note tone="calm">
            Not loaded: {missing.map((kind) => KINDS[kind].name).join(', ')}. You can still check, but more invoices
            will need review.
          </Note>
        )}
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {(Object.keys(KINDS) as Kind[]).map((kind) => (
          <KindPanel key={kind} kind={kind} files={files} remove={setRemoving} />
        ))}
      </div>
      {removing && (
        <Remove
          file={removing}
          close={() => setRemoving(null)}
          removed={() => {
            setRemoving(null)
            uploads.reload()
            board.reload()
          }}
        />
      )}
    </>
  )
}

interface KindPanelProps {
  kind: Kind
  files: Upload[]
  remove: (file: Upload) => void
}

function KindPanel({ kind, files, remove }: KindPanelProps) {
  const [adding, setAdding] = useState(false)
  const own = files.filter((file) => file.kind === kind)
  const sources = [...new Set(files.map((file) => file.source_name))]
  return (
    <Panel>
      <div className="flex items-start justify-between gap-3 px-4 py-3">
        <div>
          <h2 className="font-semibold">{KINDS[kind].name}</h2>
          <p className="text-muted">{KINDS[kind].what}</p>
        </div>
        {!adding && (
          <Button onClick={() => setAdding(true)} aria-label={`Add file to ${KINDS[kind].name}`}>
            Add file
          </Button>
        )}
      </div>
      {own.length > 0 && (
        <ul>
          {own.map((file) => (
            <li key={file.id} className="flex items-center gap-3 border-t border-line px-4 py-2">
              <div className="min-w-0 flex-1">
                <Link to={`/files/${file.id}`} className="font-medium text-accent hover:underline">
                  {file.file_name}
                </Link>
                <p className="text-xs text-muted">
                  {file.source_name} · {plural(file.row_count, 'row')}
                </p>
              </div>
              {file.rows_set_aside > 0 && (
                <Link to={`/files/${file.id}?rows=problems`} className="hover:underline">
                  <Tag tone="warn">{plural(file.rows_set_aside, 'row')} set aside</Tag>
                </Link>
              )}
              {file.status === 'ready' ? <Tag tone="good">In use</Tag> : <Tag tone="warn">Approve columns</Tag>}
              <Button look="quiet" onClick={() => remove(file)} aria-label={`Remove ${file.file_name}`}>
                Remove
              </Button>
            </li>
          ))}
        </ul>
      )}
      {adding && <AddFile kind={kind} sources={sources} cancel={() => setAdding(false)} />}
    </Panel>
  )
}

interface AddFileProps {
  kind: Kind
  sources: string[]
  cancel: () => void
}

function AddFile({ kind, sources, cancel }: AddFileProps) {
  const { schema } = useSession()
  const action = useAction()
  const largest = `${schema.max_file_bytes / 1_000_000} MB`
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    form.set('kind', kind)
    const file = form.get('file')
    void action.run(async () => {
      if (file instanceof File && file.size > schema.max_file_bytes) {
        throw new Error(`This file is larger than ${largest}. Split it and load the parts.`)
      }
      const added = await send<UploadDetail>('POST', '/uploads', form)
      go(`/files/${added.id}`)
    })
  }
  return (
    <form onSubmit={submit} className="space-y-3 border-t border-line px-4 py-3">
      <label className="block">
        <span className="mb-1 block font-medium">Which system is it from?</span>
        <input
          name="source_name"
          required
          maxLength={80}
          list="known-sources"
          placeholder="For example: SAP Pune"
          className="field w-full"
        />
        <span className="mt-1 block text-xs text-muted">Your approved columns are remembered under this name.</span>
      </label>
      <datalist id="known-sources">
        {sources.map((name) => (
          <option key={name} value={name}>
            {name}
          </option>
        ))}
      </datalist>
      <label className="block">
        <span className="mb-1 block font-medium">CSV or XLSX file, up to {largest}</span>
        <input name="file" type="file" required accept=".csv,.xlsx" className="field w-full" />
      </label>
      {action.error && <Problem message={action.error} />}
      <div className="flex gap-2">
        <Button type="submit" look="main" disabled={action.busy}>
          {action.busy ? 'Reading…' : 'Add file'}
        </Button>
        <Button onClick={cancel}>Cancel</Button>
      </div>
    </form>
  )
}

interface RemoveProps {
  file: Upload
  close: () => void
  removed: () => void
}

function Remove({ file, close, removed }: RemoveProps) {
  const action = useAction()
  const remove = () =>
    action.run(async () => {
      await send('DELETE', `/uploads/${file.id}`)
      removed()
    })
  return (
    <Dialog title={`Remove ${file.file_name}?`} close={close}>
      <p>Its rows will no longer be used, and the invoices must be checked again. Earlier decisions stay in the log.</p>
      {action.error && <Problem message={action.error} />}
      <div className="mt-5 flex justify-end gap-2">
        <Button onClick={close}>Keep file</Button>
        <Button look="bad" disabled={action.busy} onClick={remove}>
          Remove file
        </Button>
      </div>
    </Dialog>
  )
}
