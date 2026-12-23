import type { FormEvent } from 'react'
import { useEffect, useRef, useState } from 'react'
import { send } from '../api/client'
import type { ResultDetail } from '../api/types'
import { useAction } from '../lib/action'
import { statusOf } from '../lib/labels'
import { useEscape, useShortcuts } from '../lib/shortcuts'
import { Button, Key, Problem, Tag } from '../ui/parts'

export type Choice = 'approved' | 'rejected'

const REASONS: Record<Choice, string[]> = {
  approved: ['Checked with the supplier', 'Price change was agreed', 'Goods arrived, receipt is late'],
  rejected: ['Waiting for a corrected invoice', 'Copy of another invoice', 'Goods did not arrive'],
}

interface DecisionProps {
  result: ResultDetail
  decided: (result: ResultDetail, choice: Choice) => void
}

export function Decision({ result, decided }: DecisionProps) {
  const [choice, setChoice] = useState<Choice | null>(null)
  const action = useAction()
  const status = result.review_status
  const choose = (wanted: Choice) => {
    if (status === wanted) return
    action.clear()
    setChoice(wanted)
  }
  useShortcuts({ a: () => choose('approved'), r: () => choose('rejected') })
  const submit = (reason: string) =>
    action.run(async () => {
      const body = { decision: choice, reason }
      const reviewed = await send<ResultDetail>('POST', `/results/${result.id}/review`, body)
      setChoice(null)
      if (choice) decided(reviewed, choice)
    })
  return (
    <div className="sticky bottom-0 z-10 mt-5 border-t border-line bg-paper py-3">
      {choice ? (
        <ReasonForm
          key={choice}
          choice={choice}
          busy={action.busy}
          submit={submit}
          cancel={() => setChoice(null)}
        />
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          {status !== 'open' && (
            <span className="mr-2">
              Your decision: <Tag tone={statusOf(result).tone}>{statusOf(result).text}</Tag>
            </span>
          )}
          {status !== 'approved' && (
            <Button look={status === 'open' ? 'main' : 'plain'} onClick={() => choose('approved')}>
              {status === 'open' ? 'Approve invoice' : 'Change to approved'} <Key>A</Key>
            </Button>
          )}
          {status !== 'rejected' && (
            <Button look="bad" onClick={() => choose('rejected')}>
              {status === 'open' ? 'Reject invoice' : 'Change to rejected'} <Key>R</Key>
            </Button>
          )}
        </div>
      )}
      {action.error && (
        <div className="mt-2">
          <Problem message={action.error} />
        </div>
      )}
    </div>
  )
}

interface ReasonFormProps {
  choice: Choice
  busy: boolean
  submit: (reason: string) => Promise<void>
  cancel: () => void
}

function ReasonForm({ choice, busy, submit, cancel }: ReasonFormProps) {
  const [reason, setReason] = useState('')
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    input.current?.focus()
  }, [])
  useEscape(cancel)
  const isApproval = choice === 'approved'
  function finish(event: FormEvent) {
    event.preventDefault()
    void submit(reason)
  }
  return (
    <form onSubmit={finish}>
      <label className="mb-1 block font-medium" htmlFor="reason">
        {isApproval ? 'Why can this invoice be paid?' : 'Why is this invoice rejected?'}
      </label>
      <div className="flex flex-wrap gap-2">
        <input
          id="reason"
          ref={input}
          className="field min-w-64 flex-1"
          required
          minLength={3}
          maxLength={500}
          autoComplete="off"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
        <Button type="submit" look={isApproval ? 'main' : 'bad'} disabled={busy}>
          {isApproval ? 'Approve invoice' : 'Reject invoice'} <Key>Enter</Key>
        </Button>
        <Button onClick={cancel}>
          Cancel <Key>Esc</Key>
        </Button>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1 text-xs text-muted">
        Common reasons:
        {REASONS[choice].map((text) => (
          <button
            key={text}
            type="button"
            className="rounded border border-line bg-surface px-2 py-0.5 hover:bg-sunken"
            onClick={() => {
              setReason(text)
              input.current?.focus()
            }}
          >
            {text}
          </button>
        ))}
      </div>
    </form>
  )
}
