import { useState } from 'react'
import { get } from '../api/client'
import type { Result } from '../api/types'
import type { Action } from './action'
import { useAction } from './action'
import type { Loading } from './load'
import { useLoad } from './load'
import { withQuery } from './location'

export const PAGE_SIZE = 100

export interface Pages {
  first: Loading<Result[]>
  rows: Result[]
  hasMore: boolean
  more: Action
  loadMore: () => Promise<void>
}

export function useResults(filters: Record<string, string | null>): Pages {
  const pathAfter = (after: string | null) =>
    withQuery('/results', { ...filters, limit: String(PAGE_SIZE), after })
  const path = pathAfter(null)
  const first = useLoad<Result[]>(path)
  const [extra, setExtra] = useState<{ first: Result[] | null; rows: Result[] }>({ first: null, rows: [] })
  const more = useAction()
  const later = extra.first === first.data ? extra.rows : []
  const rows = [...(first.data ?? []), ...later]
  const hasMore = rows.length > 0 && rows.length % PAGE_SIZE === 0 && extra.rows.length % PAGE_SIZE === 0
  const loadMore = () =>
    more.run(async () => {
      const next = await get<Result[]>(pathAfter(String(rows.at(-1)?.id)))
      setExtra({ first: first.data, rows: [...later, ...next] })
    })
  return { first, rows, hasMore, more, loadMore }
}
