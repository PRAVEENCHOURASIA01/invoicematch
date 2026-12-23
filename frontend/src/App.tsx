import type { ReactNode } from 'react'
import { useEffect, useState } from 'react'
import { SESSION_ENDED, send } from './api/client'
import type { Dashboard, Schema, Workspace } from './api/types'
import { useAction } from './lib/action'
import { time } from './lib/format'
import { useLoad } from './lib/load'
import { Link, go, useAddress } from './lib/location'
import { SessionContext, useSession } from './lib/session'
import { FilePage } from './pages/FilePage'
import { Files } from './pages/Files'
import { InvoicePage } from './pages/InvoicePage'
import { Invoices } from './pages/Invoices'
import { Log } from './pages/Log'
import { Overview } from './pages/Overview'
import { Queue } from './pages/Queue'
import { Start } from './pages/Start'
import { Dialog } from './ui/Dialog'
import { Button, ButtonLink, Empty, Problem, Waiting } from './ui/parts'

export function App() {
  const workspace = useLoad<Workspace>('/workspace')
  const schema = useLoad<Schema>('/schema')
  const board = useLoad<Dashboard>(workspace.data ? '/dashboard' : null)
  const [ended, setEnded] = useState(false)
  const { reload } = workspace
  const open = workspace.data !== null

  useEffect(() => {
    if (!open) return
    function end() {
      setEnded(true)
      reload()
    }
    window.addEventListener(SESSION_ENDED, end)
    return () => window.removeEventListener(SESSION_ENDED, end)
  }, [open, reload])

  if (workspace.status === 401) return <Start ended={ended} started={workspace.reload} />
  const error = workspace.error ?? schema.error
  if (error) {
    const retry = () => [workspace, schema].forEach((part) => part.reload())
    return (
      <main className="mx-auto max-w-xl px-5 py-16">
        <Problem message={error} retry={retry} />
      </main>
    )
  }
  if (!workspace.data || !schema.data) {
    return (
      <main className="mx-auto max-w-xl px-5 py-16">
        <Waiting />
      </main>
    )
  }
  return (
    <SessionContext value={{ workspace: workspace.data, schema: schema.data, board }}>
      <Shell>
        <Page />
      </Shell>
    </SessionContext>
  )
}

function Page() {
  const { path } = useAddress()
  const [, page = '', id = ''] = path.split('/')
  if (id && !/^\d+$/.test(id)) return <NotFound />
  if (page === '') return <Overview />
  if (page === 'files') return id ? <FilePage key={id} id={id} /> : <Files />
  if (page === 'exceptions' && !id) return <Queue />
  if (page === 'invoices') return id ? <InvoicePage key={id} id={id} /> : <Invoices />
  if (page === 'log' && !id) return <Log />
  return <NotFound />
}

function NotFound() {
  return (
    <Empty title="This page does not exist" action={<ButtonLink to="/">Go to the overview</ButtonLink>}>
      The link may be old, or the address may have a typing mistake.
    </Empty>
  )
}

const TABS = [
  ['/', 'Overview'],
  ['/files', 'Files'],
  ['/exceptions', 'Exceptions'],
  ['/invoices', 'Invoices'],
  ['/log', 'Log'],
] as const

function Shell({ children }: { children: ReactNode }) {
  const { workspace, board } = useSession()
  const { path } = useAddress()
  const [erasing, setErasing] = useState(false)
  const waiting = board.data?.review_status.open ?? 0
  const isHere = (tab: string) => (tab === '/' ? path === '/' : path.startsWith(tab))
  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex flex-wrap items-center gap-x-6 border-b border-line bg-surface px-5">
        <Link to="/" className="py-2.5 font-semibold text-accent">
          InvoiceMatch
        </Link>
        <nav aria-label="Main" className="flex overflow-x-auto">
          {TABS.map(([to, name]) => (
            <Link
              key={to}
              to={to}
              aria-current={isHere(to) ? 'page' : undefined}
              className={`border-b-2 px-3 py-2.5 whitespace-nowrap ${
                isHere(to) ? 'border-accent font-medium' : 'border-transparent text-muted hover:text-ink'
              }`}
            >
              {name}
              {to === '/exceptions' && waiting > 0 && <span className="ml-0.5 text-xs text-muted"> {waiting}</span>}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-3 py-1.5 text-xs text-muted">
          <span>Your data is deleted on {time(workspace.expires_at)}</span>
          <Button look="quiet" onClick={() => setErasing(true)}>
            Delete my data
          </Button>
        </div>
      </header>
      <main className="mx-auto w-full max-w-[110rem] flex-1 px-5 py-5">{children}</main>
      <footer className="border-t border-line px-5 py-2 text-xs text-muted">
        Demo with simulated data. Not tax advice. No messages are sent and no payments are made.
      </footer>
      {erasing && <Erase close={() => setErasing(false)} />}
    </div>
  )
}

function Erase({ close }: { close: () => void }) {
  const action = useAction()
  const erase = () =>
    action.run(async () => {
      await send('DELETE', '/workspace')
      go('/', { replace: true })
      window.location.reload()
    })
  return (
    <Dialog title="Delete all your data?" close={close}>
      <p>This deletes your files, results, decisions and log now. It cannot be undone.</p>
      {action.error && <Problem message={action.error} />}
      <div className="mt-5 flex justify-end gap-2">
        <Button onClick={close}>Keep my data</Button>
        <Button look="bad" disabled={action.busy} onClick={erase}>
          Delete everything
        </Button>
      </div>
    </Dialog>
  )
}
