import type { ComponentProps, ReactNode } from 'react'
import { isZero, money } from '../lib/format'
import { Link } from '../lib/location'
import type { Tone } from '../lib/labels'

const TONES: Record<Tone, string> = {
  good: 'bg-good-soft text-good',
  warn: 'bg-warn-soft text-warn',
  bad: 'bg-bad-soft text-bad',
  calm: 'bg-calm-soft text-calm',
  plain: 'bg-sunken text-muted',
}

const LOOKS = {
  main: 'border-accent bg-accent text-on-accent hover:opacity-90',
  plain: 'border-strong bg-surface text-ink hover:bg-sunken',
  bad: 'border-bad bg-surface text-bad hover:bg-bad-soft',
  quiet: 'border-transparent text-accent hover:bg-accent-soft',
}

const SHAPE =
  'inline-flex items-center justify-center gap-2 rounded border px-3 py-1.5 font-medium whitespace-nowrap disabled:opacity-50'

export type Look = keyof typeof LOOKS

export function Button({ look = 'plain', className = '', ...rest }: ComponentProps<'button'> & { look?: Look }) {
  return <button type="button" className={`${SHAPE} ${LOOKS[look]} ${className}`} {...rest} />
}

export function ButtonLink({ look = 'plain', ...rest }: ComponentProps<typeof Link> & { look?: Look }) {
  return <Link className={`${SHAPE} ${LOOKS[look]}`} {...rest} />
}

export function Key({ children }: { children: string }) {
  return (
    <kbd className="rounded border border-current px-1 font-mono text-[11px] leading-4 opacity-75">{children}</kbd>
  )
}

export function Tag({ tone = 'plain', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-block rounded px-1.5 py-0.5 text-xs font-medium whitespace-nowrap ${TONES[tone]}`}>
      {children}
    </span>
  )
}

export function Money({ amount }: { amount: string }) {
  return <span className={isZero(amount) ? 'text-muted' : ''}>{money(amount)}</span>
}

export function Note({ tone, children, action }: { tone: Tone; children: ReactNode; action?: ReactNode }) {
  return (
    <div
      role={tone === 'bad' ? 'alert' : 'status'}
      className={`flex flex-wrap items-center justify-between gap-3 rounded px-3 py-2 ${TONES[tone]}`}
    >
      <div>{children}</div>
      {action}
    </div>
  )
}

export function Problem({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <Note tone="bad" action={retry && <Button onClick={retry}>Try again</Button>}>
      {message}
    </Note>
  )
}

export function Waiting({ lines = 6 }: { lines?: number }) {
  return (
    <div role="status" aria-label="Loading" className="animate-pulse space-y-3 py-2 motion-reduce:animate-none">
      {Array.from({ length: lines }, (_, line) => (
        <div key={line} className="h-4 rounded bg-sunken" style={{ width: `${92 - (line % 3) * 14}%` }} />
      ))}
    </div>
  )
}

export function Empty({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <div className="mx-auto max-w-md py-14 text-center">
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="mt-1 text-muted">{children}</p>
      {action && <div className="mt-4 flex justify-center gap-2">{action}</div>}
    </div>
  )
}

export function PageTitle({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  )
}

export function Panel({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <section className={`rounded border border-line bg-surface ${className}`}>{children}</section>
}

export function TableBox({ children }: { children: ReactNode }) {
  return <div className="relative overflow-x-auto rounded border border-line bg-surface">{children}</div>
}

export const HEAD = 'border-b border-line bg-sunken px-3 py-1.5 text-xs font-medium text-muted'
export const CELL = 'border-b border-line px-3 py-1.5 align-top'
