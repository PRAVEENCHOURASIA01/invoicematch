import type { FormEvent, RefObject } from 'react'
import { useEffect, useRef, useState } from 'react'
import { send } from '../api/client'
import type { Draft, MessageText, ResultDetail } from '../api/types'
import { useAction } from '../lib/action'
import { useSession } from '../lib/session'
import { useEscape, useShortcuts } from '../lib/shortcuts'
import { Button, Key, Note, Panel, Problem, Tag } from '../ui/parts'

const WRITERS: Record<Draft['written_by'], string> = {
  template: 'Standard text',
  llm: 'Written by LLM',
  person: 'Edited by you',
}

interface MessageProps {
  result: ResultDetail
  refresh: () => void
  panel: RefObject<HTMLDivElement | null>
}

export function SupplierMessage({ result, refresh, panel }: MessageProps) {
  const { schema } = useSession()
  const [editing, setEditing] = useState(false)
  const [copied, setCopied] = useState(false)
  const [note, setNote] = useState('')
  const action = useAction()
  const draft = result.drafts.find((found) => found.kind === 'supplier_message')
  const text: MessageText | null = draft ?? result.standard_message
  const drafts = `/results/${result.id}/drafts`

  useShortcuts({
    e: () => {
      if (!text) return
      setEditing(true)
      panel.current?.scrollIntoView({ block: 'nearest' })
    },
  })

  if (!text) {
    return <Note tone="calm">The supplier cannot fix this, so there is no message. It needs a check on your side.</Note>
  }

  const write = (useLlm: boolean) =>
    send<Draft & { note: string }>('POST', drafts, { kind: 'supplier_message', use_llm: useLlm })
  const writeWithLlm = () =>
    action.run(async () => {
      const written = await write(true)
      setNote(written.note && `${written.note} The standard text is shown.`)
      refresh()
    })
  const approve = () =>
    action.run(async () => {
      const wanted = draft ?? (await write(false))
      await send('POST', `${drafts}/${wanted.id}/approval`)
      refresh()
    })
  const copy = () =>
    action.run(async () => {
      await navigator.clipboard.writeText(`${text.subject}\n\n${text.body}`)
      setCopied(true)
    })
  const save = (changed: MessageText) =>
    action.run(async () => {
      await send('PUT', `${drafts}/supplier_message`, changed)
      setNote('')
      setCopied(false)
      setEditing(false)
      refresh()
    })

  if (editing) {
    return (
      <Editor text={text} busy={action.busy} error={action.error} save={save} cancel={() => setEditing(false)} />
    )
  }
  const isApproved = draft?.status === 'approved'
  return (
    <Panel className="px-4 py-3">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <Tag tone={draft?.written_by === 'llm' ? 'warn' : 'plain'}>
          {WRITERS[draft?.written_by ?? 'template']}
          {draft?.model ? ` (${draft.model})` : ''}
        </Tag>
        {isApproved && <Tag tone="good">Approved, ready to copy</Tag>}
      </div>
      <p className="font-medium">{text.subject}</p>
      <p className="mt-2 max-w-3xl whitespace-pre-line">{text.body}</p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {isApproved ? (
          <Button onClick={copy}>{copied ? 'Copied' : 'Copy message'}</Button>
        ) : (
          <Button disabled={action.busy} onClick={approve}>
            Approve message
          </Button>
        )}
        <Button onClick={() => setEditing(true)}>
          Edit <Key>E</Key>
        </Button>
        {schema.llm && !isApproved && (
          <Button look="quiet" disabled={action.busy} onClick={writeWithLlm}>
            {action.busy ? 'Working…' : 'Write with LLM'}
          </Button>
        )}
        <span className="text-xs text-muted">InvoiceMatch never sends it. You copy it and send it yourself.</span>
      </div>
      <div className="mt-2 space-y-2 empty:hidden">
        {note && <Note tone="calm">{note}</Note>}
        {action.error && <Problem message={action.error} />}
      </div>
    </Panel>
  )
}

interface EditorProps {
  text: MessageText
  busy: boolean
  error: string | null
  save: (text: MessageText) => Promise<void>
  cancel: () => void
}

function Editor({ text, busy, error, save, cancel }: EditorProps) {
  const [subject, setSubject] = useState(text.subject)
  const [body, setBody] = useState(text.body)
  const area = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    area.current?.focus()
  }, [])
  useEscape(cancel)
  function submit(event: FormEvent) {
    event.preventDefault()
    void save({ subject, body })
  }
  return (
    <Panel className="px-4 py-3">
      <form onSubmit={submit} className="max-w-3xl space-y-3">
        <label className="block">
          <span className="mb-1 block font-medium">Subject</span>
          <input
            className="field w-full"
            maxLength={200}
            value={subject}
            onChange={(event) => setSubject(event.target.value)}
          />
        </label>
        <label className="block">
          <span className="mb-1 block font-medium">Message</span>
          <textarea
            ref={area}
            className="field w-full"
            rows={10}
            required
            maxLength={5000}
            value={body}
            onChange={(event) => setBody(event.target.value)}
          />
        </label>
        {error && <Problem message={error} />}
        <div className="flex gap-2">
          <Button type="submit" look="main" disabled={busy}>
            Save message
          </Button>
          <Button onClick={cancel}>Cancel</Button>
        </div>
      </form>
    </Panel>
  )
}
