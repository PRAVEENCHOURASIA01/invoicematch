import type { ReactNode } from 'react'
import { send } from '../api/client'
import type { Dashboard } from '../api/types'
import { useAction } from '../lib/action'
import { useSession } from '../lib/session'
import { Button, ButtonLink, Empty, Note, Problem, Waiting } from './parts'

export function Checked({ children }: { children: (board: Dashboard) => ReactNode }) {
  const { board } = useSession()
  const action = useAction()
  const run = (path: '/runs' | '/sample') =>
    action.run(async () => {
      await send('POST', path)
      board.reload()
    })
  if (board.busy) return <Waiting lines={9} />
  if (board.status === 404) {
    return (
      <>
        <Empty
          title="Nothing has been checked yet"
          action={
            <>
              <Button look="main" disabled={action.busy} onClick={() => run('/sample')}>
                {action.busy ? 'Loading…' : 'Load sample data'}
              </Button>
              <ButtonLink to="/files">Go to files</ButtonLink>
            </>
          }
        >
          Add your files, approve their columns and check the invoices. Or look around with simulated sample data.
        </Empty>
        {action.error && <Problem message={action.error} />}
      </>
    )
  }
  if (!board.data) return <Problem message={board.error ?? 'Try again.'} retry={board.reload} />
  return (
    <>
      {board.data.is_stale && (
        <div className="mb-4 space-y-2">
          <Note
            tone="warn"
            action={
              <Button disabled={action.busy} onClick={() => run('/runs')}>
                {action.busy ? 'Checking…' : 'Check again'}
              </Button>
            }
          >
            The data changed after this check. Check again before you decide or export.
          </Note>
          {action.error && <Problem message={action.error} />}
        </div>
      )}
      {children(board.data)}
    </>
  )
}
