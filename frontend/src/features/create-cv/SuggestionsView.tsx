import React, { useState } from 'react'
import { AlertTriangle, Check, CheckCheck, Loader2, Pencil, X } from 'lucide-react'
import {
  useApproveAllSuggestions,
  useGenerateSuggestions,
  useReviewSuggestion,
} from '@/features/create-cv/application/useSessionSuggestions'
import { CVSession, JobAnalysis, Suggestion } from '@/shared/api/types'

interface SuggestionsViewProps {
  session: CVSession
  analysis: JobAnalysis
  onBack: () => void
  onSessionUpdate: (session: CVSession) => void
  isGenerating?: boolean
}

export const SuggestionsView: React.FC<SuggestionsViewProps> = ({
  session,
  analysis,
  onBack,
  onSessionUpdate,
  isGenerating = false,
}) => {
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editText, setEditText] = useState('')
  const review = useReviewSuggestion(session.id)
  const approveAll = useApproveAllSuggestions(session.id)
  const generate = useGenerateSuggestions(session.id)
  const pendingCount = session.suggestions.filter((suggestion) => suggestion.status === 'PENDING').length
  const uncoveredGaps = analysis.gaps.filter((gap) => gap.transferable_evidence_ids.length === 0)

  const reviewOne = (suggestion: Suggestion, action: 'APPROVE' | 'REJECT' | 'EDIT') => {
    review.mutate(
      { suggestionId: suggestion.id, action, userEdit: action === 'EDIT' ? editText : undefined },
      {
        onSuccess: () => {
          setEditingId(null)
          setEditText('')
        },
      }
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 rounded-3xl border border-slate-200 bg-white p-6 shadow-xs sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h3 className="text-2xl font-black text-slate-900">Suggestions & Approval</h3>
          <p className="mt-1 text-sm text-slate-500">
            Review evidence-backed changes before they are applied to your CV.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={onBack}
            className="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-bold text-slate-700 hover:bg-slate-50"
          >
            Back to Analysis
          </button>
          {(session.status === 'SUGGESTION_FAILED' || session.status === 'ANALYZED') && (
            <button
              type="button"
              onClick={() =>
                generate.mutate(undefined, {
                  onSuccess: onSessionUpdate,
                })
              }
              disabled={generate.isPending}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-bold text-white disabled:opacity-50"
            >
              {generate.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              {session.status === 'ANALYZED' ? 'Generate Suggestions' : 'Retry Suggestions'}
            </button>
          )}
          {pendingCount > 0 && (
            <button
              type="button"
              onClick={() =>
                approveAll.mutate(undefined, {
                  onSuccess: () => setEditingId(null),
                })
              }
              disabled={approveAll.isPending}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {approveAll.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <CheckCheck className="h-4 w-4" />
              )}
              Approve all ({pendingCount})
            </button>
          )}
        </div>
      </div>

      {(review.isError || approveAll.isError || generate.isError) && (
        <div role="alert" className="flex items-center gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          <AlertTriangle className="h-5 w-5 shrink-0" />
          {review.error?.message || approveAll.error?.message || generate.error?.message}
        </div>
      )}

      {(isGenerating || session.status === 'SUGGESTING') && (
        <div className="flex items-center gap-3 rounded-2xl border border-indigo-200 bg-indigo-50 p-5 text-sm font-semibold text-indigo-800">
          <Loader2 className="h-5 w-5 animate-spin" />
          Generating evidence-backed suggestions...
        </div>
      )}

      {session.suggestions.map((suggestion) => (
        <article
          key={suggestion.id}
          className="space-y-4 rounded-3xl border border-slate-200 bg-white p-6 shadow-xs"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <span className="rounded-lg bg-indigo-50 px-3 py-1 text-xs font-black text-indigo-700">
                {suggestion.action}
              </span>
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                {suggestion.section}
              </span>
            </div>
            <span className="rounded-lg bg-slate-100 px-3 py-1 text-xs font-bold text-slate-600">
              {suggestion.status}
            </span>
          </div>

          <div className="grid gap-3 md:grid-cols-[1fr_auto_1fr] md:items-stretch">
            <div className="rounded-2xl border border-rose-100 bg-rose-50/50 p-4">
              <p className="mb-2 text-[11px] font-bold uppercase tracking-wide text-rose-600">Before</p>
              <p className="whitespace-pre-wrap text-sm text-slate-700">{suggestion.before || 'No existing text'}</p>
            </div>
            <div className="hidden items-center text-slate-400 md:flex" aria-hidden="true">→</div>
            <div className="rounded-2xl border border-emerald-100 bg-emerald-50/50 p-4">
              <p className="mb-2 text-[11px] font-bold uppercase tracking-wide text-emerald-700">After</p>
              <p className="whitespace-pre-wrap text-sm font-medium text-slate-800">
                {suggestion.after || 'No proposed text'}
              </p>
            </div>
          </div>

          <div>
            <p className="text-xs font-bold uppercase tracking-wide text-slate-500">Reason</p>
            <p className="mt-1 text-sm leading-relaxed text-slate-700">{suggestion.reason}</p>
          </div>

          {suggestion.keywords_covered.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-bold text-slate-500">Keywords covered:</span>
              {suggestion.keywords_covered.map((keyword) => (
                <span key={keyword} className="rounded-lg bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-700">
                  {keyword}
                </span>
              ))}
            </div>
          )}

          {editingId === suggestion.id ? (
            <div className="space-y-3 border-t border-slate-100 pt-4">
              <label htmlFor={`suggestion-edit-${suggestion.id}`} className="block text-sm font-bold text-slate-700">
                Edit proposed text
              </label>
              <textarea
                id={`suggestion-edit-${suggestion.id}`}
                value={editText}
                onChange={(event) => setEditText(event.target.value)}
                rows={3}
                className="w-full rounded-xl border border-slate-200 p-3 text-sm outline-none focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100"
              />
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={!editText.trim() || review.isPending}
                  onClick={() => reviewOne(suggestion, 'EDIT')}
                  className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-bold text-white disabled:opacity-50"
                >
                  Save edit
                </button>
                <button
                  type="button"
                  onClick={() => setEditingId(null)}
                  className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-bold text-slate-600"
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-4">
              <button
                type="button"
                disabled={suggestion.status !== 'PENDING' || review.isPending}
                onClick={() => reviewOne(suggestion, 'APPROVE')}
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-bold text-white hover:bg-emerald-700 disabled:opacity-40"
              >
                <Check className="h-4 w-4" /> Approve
              </button>
              <button
                type="button"
                disabled={suggestion.status !== 'PENDING' || review.isPending}
                onClick={() => reviewOne(suggestion, 'REJECT')}
                className="inline-flex items-center gap-2 rounded-xl border border-rose-200 px-4 py-2 text-sm font-bold text-rose-700 hover:bg-rose-50 disabled:opacity-40"
              >
                <X className="h-4 w-4" /> Reject
              </button>
              <button
                type="button"
                disabled={suggestion.status !== 'PENDING' || review.isPending}
                onClick={() => {
                  setEditingId(suggestion.id)
                  setEditText(suggestion.after || '')
                }}
                className="inline-flex items-center gap-2 rounded-xl border border-slate-200 px-4 py-2 text-sm font-bold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <Pencil className="h-4 w-4" /> Edit
              </button>
            </div>
          )}
        </article>
      ))}

      {session.status === 'AWAITING_APPROVAL' && session.suggestions.length === 0 && (
        <p className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
          No evidence-backed suggestions were found for this CV.
        </p>
      )}

      <section className="space-y-3 rounded-3xl border border-amber-200 bg-amber-50/60 p-6">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-5 w-5 text-amber-700" />
          <h4 className="text-base font-bold text-slate-900">Gaps you can&apos;t cover</h4>
        </div>
        <p className="text-sm text-slate-600">
          These requirements have no supporting evidence in your Master CV. Add experience only if it is accurate.
        </p>
        {uncoveredGaps.length > 0 ? (
          <ul className="list-inside list-disc space-y-2 text-sm font-medium text-slate-800">
            {uncoveredGaps.map((gap, index) => (
              <li key={`${gap.requirement}-${index}`}>{gap.requirement}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-emerald-700">No unsupported requirements were identified.</p>
        )}
      </section>
    </div>
  )
}
