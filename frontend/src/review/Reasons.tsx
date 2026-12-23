import { send } from '../api/client'
import type { Draft, ResultDetail } from '../api/types'
import { useAction } from '../lib/action'
import { isZero, money } from '../lib/format'
import { EXCEPTIONS } from '../lib/labels'
import { useSession } from '../lib/session'
import { Button, Panel, Problem, Tag } from '../ui/parts'

export function Reasons({ result, refresh }: { result: ResultDetail; refresh: () => void }) {
  const { schema } = useSession()
  const action = useAction()
  const written = result.drafts.find((draft) => draft.kind === 'explanation' && draft.written_by === 'llm')
  const explain = () =>
    action.run(async () => {
      const body = { kind: 'explanation', use_llm: true }
      const draft = await send<Draft & { note: string }>('POST', `/results/${result.id}/drafts`, body)
      refresh()
      if (draft.note) throw new Error(`${draft.note} The standard reasons above still apply.`)
    })
  return (
    <Panel>
      <ol>
        {result.exceptions.map((found, place) => (
          <li key={place} className="flex gap-4 border-b border-line px-4 py-3 last:border-b-0">
            <div className="min-w-0 flex-1">
              <p className="mb-1">
                <Tag tone="warn">{EXCEPTIONS[found.type]}</Tag>{' '}
                <span className="font-mono text-[11px] text-muted">Rule {found.rule_id}</span>
              </p>
              <p className="max-w-3xl">{found.explanation}</p>
            </div>
            <dl className="shrink-0 text-right text-xs">
              <Risk name="Overpayment" amount={found.overpayment} />
              <Risk name="Credit" amount={found.credit} />
            </dl>
          </li>
        ))}
      </ol>
      {schema.llm && (
        <div className="space-y-2 border-t border-line px-4 py-2">
          {written ? (
            <>
              <Tag tone="warn">Reworded by LLM ({written.model})</Tag>
              <p className="max-w-3xl whitespace-pre-line">{written.body}</p>
            </>
          ) : (
            <Button look="quiet" disabled={action.busy} onClick={explain}>
              {action.busy ? 'Writing…' : 'Reword with LLM'}
            </Button>
          )}
          {action.error && <Problem message={action.error} />}
        </div>
      )}
    </Panel>
  )
}

function Risk({ name, amount }: { name: string; amount: string }) {
  if (isZero(amount)) return null
  return (
    <div>
      <dt className="text-muted">{name}</dt>
      <dd className="amount text-sm font-medium">{money(amount)}</dd>
    </div>
  )
}
