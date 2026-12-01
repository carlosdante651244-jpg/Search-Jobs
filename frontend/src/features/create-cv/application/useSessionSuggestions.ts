import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CVSession, Suggestion } from '@/shared/api/types'
import { sessionsApi } from '@/features/create-cv/infrastructure/sessionsApi'

export const sessionQueryKey = (sessionId: string) => ['cv-session', sessionId] as const

export function useSession(sessionId: string | null) {
  return useQuery({
    queryKey: sessionQueryKey(sessionId || ''),
    queryFn: () => sessionsApi.get(sessionId || ''),
    enabled: Boolean(sessionId),
  })
}

export function useGenerateSuggestions(sessionId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => sessionsApi.suggest(sessionId),
    onSuccess: (session: CVSession) => {
      queryClient.setQueryData(sessionQueryKey(sessionId), session)
    },
  })
}

export function useReviewSuggestion(sessionId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({
      suggestionId,
      action,
      userEdit,
    }: {
      suggestionId: string
      action: 'APPROVE' | 'REJECT' | 'EDIT'
      userEdit?: string
    }) => sessionsApi.review(sessionId, suggestionId, action, userEdit),
    onSuccess: (updated: Suggestion) => {
      queryClient.setQueryData<CVSession>(sessionQueryKey(sessionId), (session) =>
        session
          ? {
              ...session,
              suggestions: session.suggestions.map((suggestion) =>
                suggestion.id === updated.id ? updated : suggestion
              ),
            }
          : session
      )
    },
  })
}

export function useApproveAllSuggestions(sessionId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => sessionsApi.approveAll(sessionId),
    onSuccess: (updatedSuggestions: Suggestion[]) => {
      queryClient.setQueryData<CVSession>(sessionQueryKey(sessionId), (session) => {
        if (!session) return session
        const updatedById = new Map(
          updatedSuggestions.map((suggestion) => [suggestion.id, suggestion])
        )
        return {
          ...session,
          suggestions: session.suggestions.map(
            (suggestion) => updatedById.get(suggestion.id) || suggestion
          ),
        }
      })
    },
  })
}
