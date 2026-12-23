import { useState } from 'react'
import { get } from '../api/client'
import type { AuditEntry } from '../api/types'
import { useAction } from '../lib/action'
import type { Tone } from '../lib/labels'
import { useLoad } from '../lib/load'
import { go, useAddress, withQuery } from '../lib/location'
import { Button, CELL, HEAD, PageTitle, Problem, TableBox, Tag, Waiting } from '../ui/parts'

const PAGE = 100
const ACTORS: Record<AuditEntry['actor_type'], { name: string; tone: Tone }> = {
  person: { name: 'You', tone: 'good' },
  engine: { name: 'Matching engine', tone: 'calm' },
  system: { name: 'App', tone: 'plain' },
}
const exact = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'medium' })

function inWords(action: string): string {
  const text = action.replaceAll('_', ' ').replace('gstr2b', 'GSTR-2B')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export function Log() {
  const { query } = useAddress()
  const who = query.get('who')
  const actor = who && who in ACTORS ? who : null
  return (
    <>
      <PageTitle title="Log">
        <label className="flex items-center gap-1.5">
          <span className="text-muted">Who</span>
          <select
            className="field"
            value={actor ?? ''}
            onChange={(event) => go(withQuery('/log', { who: event.target.value }))}
          >
            <option value="">Everyone</option>
            {Object.entries(ACTORS).map(([name, { name: text }]) => (
              <option key={name} value={name}>
                {text}
              </option>
            ))}
          </select>
        </label>
      </PageTitle>
      <p className="-mt-2 mb-3 text-muted">Every step and decision, newest first. Entries cannot be changed.</p>
      <Entries key={actor} actor={actor} />
    </>
  )
}

function Entries({ actor }: { actor: string | null }) {
  const pathBefore = (before: string | null) =>
    withQuery('/audit', { limit: String(PAGE), actor_type: actor, before })
  const first = useLoad<AuditEntry[]>(pathBefore(null))
  const [older, setOlder] = useState<AuditEntry[]>([])
  const [isEnd, setIsEnd] = useState(false)
  const action = useAction()
  const entries = [...(first.data ?? []), ...older]
  const loadMore = () =>
    action.run(async () => {
      const before = String(entries.at(-1)?.id)
      const next = await get<AuditEntry[]>(pathBefore(before))
      setOlder([...older, ...next])
      setIsEnd(next.length < PAGE)
    })
  return (
    <>
      {first.error && <Problem message={first.error} retry={first.reload} />}
      {first.busy && <Waiting lines={12} />}
      {entries.length > 0 && (
        <TableBox>
          <table className="w-full border-collapse">
            <thead>
              <tr>
                {['When', 'Who', 'What', 'About', 'Why', 'Details'].map((name) => (
                  <th key={name} className={HEAD}>
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <EntryRow key={entry.id} entry={entry} />
              ))}
            </tbody>
          </table>
        </TableBox>
      )}
      {(first.data?.length ?? 0) === PAGE && !isEnd && (
        <div className="mt-2">
          <Button disabled={action.busy} onClick={loadMore}>
            Show older
          </Button>
        </div>
      )}
      {action.error && <Problem message={action.error} />}
    </>
  )
}

function EntryRow({ entry }: { entry: AuditEntry }) {
  const actor = ACTORS[entry.actor_type]
  return (
    <tr>
      <td className={`${CELL} whitespace-nowrap tabular-nums`}>{exact.format(new Date(entry.occurred_at))}</td>
      <td className={CELL}>
        <Tag tone={actor.tone}>{actor.name}</Tag>
      </td>
      <td className={`${CELL} whitespace-nowrap`}>{inWords(entry.action)}</td>
      <td className={`${CELL} whitespace-nowrap`}>{entry.subject}</td>
      <td className={`${CELL} break-words`}>{entry.reason}</td>
      <td className={`${CELL} text-xs`}>
        {Object.keys(entry.details).length > 0 && (
          <details>
            <summary className="text-accent">Show</summary>
            <pre className="mt-1 max-w-md whitespace-pre-wrap">{JSON.stringify(entry.details, null, 2)}</pre>
          </details>
        )}
      </td>
    </tr>
  )
}
