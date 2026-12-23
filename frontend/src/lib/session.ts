import { createContext, useContext } from 'react'
import type { Dashboard, Schema, Workspace } from '../api/types'
import type { Loading } from './load'

export interface Session {
  workspace: Workspace
  schema: Schema
  board: Loading<Dashboard>
}

export const SessionContext = createContext<Session | null>(null)

export function useSession(): Session {
  const session = useContext(SessionContext)
  if (!session) throw new Error('This part needs a workspace.')
  return session
}
