import { send } from '../api/client'
import { useAction } from '../lib/action'
import { go } from '../lib/location'
import { Button, Note, Problem } from '../ui/parts'

const STEPS = [
  ['Load', 'Orders, receipts, invoices and GSTR-2B, in whatever columns each system exports.'],
  ['Check', 'Every invoice is compared with what was ordered, what arrived and what the supplier reported.'],
  ['Decide', 'Clean invoices clear. You see only the rest, with the reason, the rows and a draft message.'],
]

export function Start({ ended, started }: { ended: boolean; started: () => void }) {
  const action = useAction()
  const start = (withSample: boolean) =>
    action.run(async () => {
      await send('POST', '/workspace')
      if (withSample) await send('POST', '/sample')
      go(withSample ? '/' : '/files', { replace: true })
      started()
    })
  return (
    <main className="mx-auto max-w-3xl px-5 py-16">
      <p className="font-semibold text-accent">InvoiceMatch</p>
      <h1 className="mt-3 max-w-xl text-3xl font-semibold tracking-tight">
        Find the invoices you should not pay yet
      </h1>
      <p className="mt-3 max-w-xl text-base text-muted">
        InvoiceMatch checks supplier invoices against orders, goods receipts and GSTR-2B before they are paid.
      </p>
      {ended && (
        <div className="mt-6">
          <Note tone="calm">Your last workspace has ended and its data was deleted. Start a new one.</Note>
        </div>
      )}
      <div className="mt-6 flex flex-wrap gap-3">
        <Button look="main" disabled={action.busy} onClick={() => start(true)}>
          {action.busy ? 'Loading…' : 'Load sample data'}
        </Button>
        <Button disabled={action.busy} onClick={() => start(false)}>
          Use my own files
        </Button>
      </div>
      {action.error && (
        <div className="mt-4">
          <Problem message={action.error} />
        </div>
      )}
      <ol className="mt-12 grid gap-6 border-t border-line pt-6 sm:grid-cols-3">
        {STEPS.map(([title, text]) => (
          <li key={title}>
            <h2 className="font-semibold">{title}</h2>
            <p className="mt-1 text-muted">{text}</p>
          </li>
        ))}
      </ol>
      <p className="mt-10 max-w-xl text-muted">
        The sample data is simulated. No sign-up is needed. Only you can see your workspace, and it is deleted after 24
        hours. This is a student project, not tax advice, so please do not upload confidential files.
      </p>
    </main>
  )
}
