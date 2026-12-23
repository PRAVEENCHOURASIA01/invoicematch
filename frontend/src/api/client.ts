export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export const SESSION_ENDED = 'invoicematch:session-ended'

async function request(path: string, options: RequestInit = {}): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, options)
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new ApiError(0, 'The server could not be reached. Check your connection and try again.')
  }
  if (response.ok) return response
  if (response.status === 401) window.dispatchEvent(new Event(SESSION_ENDED))
  throw new ApiError(response.status, await messageIn(response))
}

async function messageIn(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null)
  const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null
  if (typeof detail === 'string') return detail
  return response.status >= 500
    ? 'Something went wrong on the server. Try again.'
    : 'The server did not accept this request.'
}

export async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  return (await request(path, { signal: signal ?? null })).json()
}

export async function send<T>(method: 'POST' | 'PUT' | 'DELETE', path: string, body?: unknown): Promise<T> {
  const isForm = body instanceof FormData
  const response = await request(path, {
    method,
    headers: body && !isForm ? { 'Content-Type': 'application/json' } : {},
    body: isForm ? body : body ? JSON.stringify(body) : null,
  })
  return response.status === 204 ? (undefined as T) : response.json()
}

export async function download(path: string, fileName: string): Promise<void> {
  const content = await (await request(path)).blob()
  const link = document.createElement('a')
  link.href = URL.createObjectURL(content)
  link.download = fileName
  link.click()
  URL.revokeObjectURL(link.href)
}

export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : 'Something went wrong. Try again.'
}
