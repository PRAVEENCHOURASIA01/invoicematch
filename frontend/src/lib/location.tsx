import type { ComponentProps, MouseEvent } from 'react'
import { useSyncExternalStore } from 'react'

const MOVED = 'invoicematch:moved'

function listen(changed: () => void): () => void {
  window.addEventListener('popstate', changed)
  window.addEventListener(MOVED, changed)
  return () => {
    window.removeEventListener('popstate', changed)
    window.removeEventListener(MOVED, changed)
  }
}

const address = () => window.location.pathname + window.location.search

export function useAddress(): { path: string; query: URLSearchParams } {
  const [path = '/', search = ''] = useSyncExternalStore(listen, address).split('?')
  return { path, query: new URLSearchParams(search) }
}

export function go(to: string, { replace = false } = {}): void {
  if (to === address()) return
  window.history[replace ? 'replaceState' : 'pushState'](null, '', to)
  window.dispatchEvent(new Event(MOVED))
  if (!replace) window.scrollTo(0, 0)
}

export function withQuery(path: string, values: Record<string, string | null | undefined>): string {
  const query = new URLSearchParams()
  for (const [name, value] of Object.entries(values)) if (value) query.set(name, value)
  const text = query.toString()
  return text ? `${path}?${text}` : path
}

interface LinkProps extends ComponentProps<'a'> {
  to: string
  replace?: boolean
}

export function Link({ to, replace = false, children, ...rest }: LinkProps) {
  function follow(event: MouseEvent) {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return
    event.preventDefault()
    go(to, { replace })
  }
  return (
    <a href={to} onClick={follow} {...rest}>
      {children}
    </a>
  )
}
