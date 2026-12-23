import { useCallback, useEffect, useState } from 'react'
import { ApiError, get, messageOf } from '../api/client'

interface Loaded<T> {
  path: string | null
  data: T | null
  error: string | null
  status: number | null
}

export interface Loading<T> extends Loaded<T> {
  busy: boolean
  reload: () => void
  replace: (data: T) => void
}

const NOTHING = { path: null, data: null, error: null, status: null }

export function useLoad<T>(path: string | null): Loading<T> {
  const [loaded, setLoaded] = useState<Loaded<T>>(NOTHING)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (path === null) return
    const stop = new AbortController()
    get<T>(path, stop.signal).then(
      (data) => setLoaded({ path, data, error: null, status: 200 }),
      (error: unknown) => {
        if (stop.signal.aborted) return
        const status = error instanceof ApiError ? error.status : null
        setLoaded({ path, data: null, error: messageOf(error), status })
      },
    )
    return () => stop.abort()
  }, [path, attempt])

  const reload = useCallback(() => setAttempt((count) => count + 1), [])
  const replace = useCallback((data: T) => setLoaded({ path, data, error: null, status: 200 }), [path])
  const current = loaded.path === path ? loaded : NOTHING
  return { ...current, busy: path !== null && current.path === null, reload, replace }
}
