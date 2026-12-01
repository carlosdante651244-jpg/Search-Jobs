import { CVSession, Suggestion } from '@/shared/api/types'

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: {
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...init?.headers,
    },
  })
  if (!response.ok) {
    const problem = (await response.json().catch(() => null)) as
      | { detail?: string; title?: string }
      | null
    throw new Error(problem?.detail || problem?.title || 'The request could not be completed.')
  }
  return response.json() as Promise<T>
}

export const sessionsApi = {
  get: (sessionId: string) => request<CVSession>(`/api/v1/sessions/${sessionId}`),
  suggest: (sessionId: string) =>
    request<CVSession>(`/api/v1/sessions/${sessionId}/suggest`, { method: 'POST' }),
  review: (
    sessionId: string,
    suggestionId: string,
    action: 'APPROVE' | 'REJECT' | 'EDIT',
    userEdit?: string
  ) =>
    request<Suggestion>(`/api/v1/sessions/${sessionId}/suggestions/${suggestionId}`, {
      method: 'PATCH',
      body: JSON.stringify({ action, user_edit: userEdit }),
    }),
  approveAll: (sessionId: string) =>
    request<Suggestion[]>(`/api/v1/sessions/${sessionId}/suggestions/approve-all`, {
      method: 'POST',
    }),
}
