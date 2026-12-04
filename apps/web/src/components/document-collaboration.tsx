"use client";

import { CheckCircle2, MessageSquare, Plus, Reply, ShieldCheck, Trash2, XCircle } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

type CommentItem = {
  id: string;
  document_id: string;
  author_id: string;
  author_name: string;
  author_email: string;
  parent_comment_id: string | null;
  body: string;
  is_resolved: boolean;
  resolved_by: string | null;
  resolved_at: string | null;
  created_at: string;
};

type CommentListOut = {
  document_id: string;
  comments: CommentItem[];
};

type ApprovalStep = {
  id: string;
  step_order: number;
  title: string;
  required_role: "reviewer" | "admin" | "owner";
  status: "PENDING" | "APPROVED" | "REJECTED";
  decided_by: string | null;
  decided_by_email: string | null;
  decided_at: string | null;
  notes: string | null;
  created_at: string;
};

type ApprovalWorkflowOut = {
  document_id: string;
  document_status: string;
  steps: ApprovalStep[];
  current_step_order: number | null;
};

type DraftStep = {
  title: string;
  required_role: "reviewer" | "admin" | "owner";
};

export function DocumentCollaborationPanel({
  documentId,
  onStatusChange,
}: {
  documentId: string;
  onStatusChange?: () => void;
}) {
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [workflow, setWorkflow] = useState<ApprovalWorkflowOut | null>(null);
  const [newComment, setNewComment] = useState("");
  const [replyTo, setReplyTo] = useState<CommentItem | null>(null);
  const [stepNotes, setStepNotes] = useState("");
  const [configuring, setConfiguring] = useState(false);
  const [draftSteps, setDraftSteps] = useState<DraftStep[]>([
    { title: "Tax & GST Review", required_role: "reviewer" },
    { title: "Finance Sign-off", required_role: "admin" },
  ]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadCollaboration = useCallback(async () => {
    try {
      const [cRes, wRes] = await Promise.all([
        apiFetch<CommentListOut>(`/api/v1/documents/${documentId}/comments`),
        apiFetch<ApprovalWorkflowOut>(`/api/v1/documents/${documentId}/approval-steps`),
      ]);
      setComments(cRes.comments);
      setWorkflow(wRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load collaboration data");
    }
  }, [documentId]);

  useEffect(() => {
    void loadCollaboration();
  }, [loadCollaboration]);

  async function handlePostComment(e: React.FormEvent) {
    e.preventDefault();
    if (!newComment.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/documents/${documentId}/comments`, {
        method: "POST",
        body: JSON.stringify({
          body: newComment.trim(),
          parent_comment_id: replyTo?.id ?? null,
        }),
      });
      setNewComment("");
      setReplyTo(null);
      await loadCollaboration();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to post comment");
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleResolve(comment: CommentItem) {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/documents/${documentId}/comments/${comment.id}/resolve`, {
        method: "POST",
        body: JSON.stringify({ resolved: !comment.is_resolved }),
      });
      await loadCollaboration();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update thread");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveWorkflow() {
    const valid = draftSteps.filter((s) => s.title.trim().length > 0);
    if (valid.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await apiFetch<ApprovalWorkflowOut>(
        `/api/v1/documents/${documentId}/approval-steps`,
        {
          method: "POST",
          body: JSON.stringify({ steps: valid }),
        }
      );
      setWorkflow(updated);
      setConfiguring(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to configure workflow");
    } finally {
      setBusy(false);
    }
  }

  async function handleStepDecision(stepId: string, decision: "APPROVED" | "REJECTED") {
    setBusy(true);
    setError(null);
    try {
      const updated = await apiFetch<ApprovalWorkflowOut>(
        `/api/v1/documents/${documentId}/approval-steps/${stepId}/decision`,
        {
          method: "POST",
          body: JSON.stringify({ decision, notes: stepNotes.trim() || null }),
        }
      );
      setWorkflow(updated);
      setStepNotes("");
      onStatusChange?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to ${decision.toLowerCase()} step`);
    } finally {
      setBusy(false);
    }
  }

  const rootComments = comments.filter((c) => c.parent_comment_id === null);
  const repliesByParent = new Map<string, CommentItem[]>();
  for (const c of comments) {
    if (c.parent_comment_id) {
      const list = repliesByParent.get(c.parent_comment_id) ?? [];
      list.push(c);
      repliesByParent.set(c.parent_comment_id, list);
    }
  }

  const canConfigure =
    workflow !== null &&
    workflow.document_status !== "APPROVED" &&
    workflow.document_status !== "REJECTED" &&
    workflow.steps.every((s) => s.status === "PENDING");

  return (
    <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
      {/* Multi-Step Approval Workflow */}
      <section className="surface-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[var(--accent)]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[var(--ink)]">
              Multi-Step Approval Workflow
            </h2>
          </div>
          {canConfigure && !configuring && (
            <button
              type="button"
              onClick={() => setConfiguring(true)}
              className="rounded-lg border border-[var(--border)] px-2.5 py-1 text-xs font-medium text-[var(--ink-soft)] hover:bg-[var(--bg-soft)]"
            >
              {workflow.steps.length === 0 ? "Configure Steps" : "Edit Steps"}
            </button>
          )}
        </div>

        {error && (
          <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {error}
          </div>
        )}

        {configuring ? (
          <div className="mt-4 space-y-3">
            {draftSteps.map((s, idx) => (
              <div key={idx} className="flex items-center gap-2">
                <span className="w-6 text-xs font-semibold text-[var(--ink-muted)]">
                  #{idx + 1}
                </span>
                <input
                  type="text"
                  value={s.title}
                  onChange={(e) => {
                    const next = [...draftSteps];
                    next[idx] = { ...s, title: e.target.value };
                    setDraftSteps(next);
                  }}
                  placeholder="Step title (e.g., Tax Review)"
                  className="flex-1 rounded-lg border border-[var(--border)] px-2.5 py-1.5 text-xs"
                />
                <select
                  value={s.required_role}
                  onChange={(e) => {
                    const next = [...draftSteps];
                    next[idx] = {
                      ...s,
                      required_role: e.target.value as DraftStep["required_role"],
                    };
                    setDraftSteps(next);
                  }}
                  className="rounded-lg border border-[var(--border)] px-2 py-1.5 text-xs"
                >
                  <option value="reviewer">Reviewer+</option>
                  <option value="admin">Admin+</option>
                  <option value="owner">Owner</option>
                </select>
                {draftSteps.length > 1 && (
                  <button
                    type="button"
                    onClick={() =>
                      setDraftSteps(draftSteps.filter((_, i) => i !== idx))
                    }
                    className="rounded p-1 text-rose-600 hover:bg-rose-50"
                    aria-label="Remove step"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            ))}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
              {draftSteps.length < 5 && (
                <button
                  type="button"
                  onClick={() =>
                    setDraftSteps([
                      ...draftSteps,
                      { title: "", required_role: "admin" },
                    ])
                  }
                  className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent)] hover:underline"
                >
                  <Plus className="h-3.5 w-3.5" /> Add Step
                </button>
              )}
              <div className="ml-auto flex gap-2">
                <button
                  type="button"
                  onClick={() => setConfiguring(false)}
                  className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-xs font-medium text-[var(--ink-soft)]"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleSaveWorkflow()}
                  className="rounded-lg bg-[var(--accent)] px-3 py-1.5 text-xs font-semibold text-white hover:opacity-95 disabled:opacity-50"
                >
                  Save Workflow
                </button>
              </div>
            </div>
          </div>
        ) : workflow && workflow.steps.length > 0 ? (
          <div className="mt-4 space-y-3">
            {workflow.steps.map((step) => {
              const isActive =
                workflow.document_status === "NEEDS_REVIEW" &&
                workflow.current_step_order === step.step_order;
              return (
                <div
                  key={step.id}
                  className={`rounded-xl border p-3 ${
                    isActive
                      ? "border-[var(--accent)] bg-emerald-50/40"
                      : "border-[var(--border)] bg-white"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <span className="text-xs font-semibold text-[var(--ink)]">
                        Step {step.step_order}: {step.title}
                      </span>
                      <span className="ml-2 rounded bg-[var(--bg-soft)] px-1.5 py-0.5 text-[10px] font-medium uppercase text-[var(--ink-muted)]">
                        {step.required_role}+
                      </span>
                    </div>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        step.status === "APPROVED"
                          ? "bg-emerald-100 text-emerald-800"
                          : step.status === "REJECTED"
                          ? "bg-rose-100 text-rose-800"
                          : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {step.status}
                    </span>
                  </div>
                  {step.decided_by_email && (
                    <p className="mt-1 text-[11px] text-[var(--ink-muted)]">
                      By {step.decided_by_email}
                      {step.notes ? ` — "${step.notes}"` : ""}
                    </p>
                  )}
                  {isActive && (
                    <div className="mt-3 space-y-2 border-t border-[var(--border)] pt-2.5">
                      <input
                        type="text"
                        value={stepNotes}
                        onChange={(e) => setStepNotes(e.target.value)}
                        placeholder="Optional approval/rejection notes..."
                        className="w-full rounded-lg border border-[var(--border)] bg-white px-2.5 py-1.5 text-xs"
                      />
                      <div className="flex gap-2">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleStepDecision(step.id, "APPROVED")}
                          className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Approve Step
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleStepDecision(step.id, "REJECTED")}
                          className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
                        >
                          <XCircle className="h-3.5 w-3.5" /> Reject
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        ) : (
          <p className="mt-3 text-xs text-[var(--ink-muted)]">
            No multi-step workflow configured. Single-step review is active, or click{" "}
            <strong className="text-[var(--ink-soft)]">Configure Steps</strong> to require ordered
            multi-tier sign-off.
          </p>
        )}
      </section>

      {/* In-Document Collaboration & Comment Threads */}
      <section className="surface-card p-5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <MessageSquare className="h-4 w-4 text-[var(--accent)]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[var(--ink)]">
              Team Discussion ({comments.length})
            </h2>
          </div>
        </div>

        <div className="mt-4 max-h-80 space-y-3 overflow-y-auto pr-1">
          {rootComments.length === 0 ? (
            <p className="text-xs text-[var(--ink-muted)]">
              No comments yet. Start a discussion with your team about this invoice.
            </p>
          ) : (
            rootComments.map((c) => {
              const replies = repliesByParent.get(c.id) ?? [];
              return (
                <div
                  key={c.id}
                  className={`rounded-xl border p-3 ${
                    c.is_resolved
                      ? "border-[var(--border)] bg-[var(--bg-soft)] opacity-80"
                      : "border-[var(--border)] bg-white"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="text-xs font-semibold text-[var(--ink)]">
                        {c.author_name}
                      </span>
                      <span className="ml-2 text-[11px] text-[var(--ink-muted)]">
                        {new Date(c.created_at).toLocaleString()}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setReplyTo(c)}
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-[var(--ink-soft)] hover:text-[var(--accent)]"
                      >
                        <Reply className="h-3 w-3" /> Reply
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleToggleResolve(c)}
                        className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                          c.is_resolved
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-gray-100 text-gray-700 hover:bg-gray-200"
                        }`}
                      >
                        {c.is_resolved ? "Resolved (Reopen)" : "Resolve"}
                      </button>
                    </div>
                  </div>
                  <p className="mt-1.5 whitespace-pre-wrap text-xs text-[var(--ink-soft)]">
                    {c.body}
                  </p>

                  {replies.length > 0 && (
                    <div className="mt-2.5 space-y-2 border-l-2 border-[var(--border)] pl-3">
                      {replies.map((r) => (
                        <div key={r.id} className="text-xs">
                          <span className="font-semibold text-[var(--ink)]">
                            {r.author_name}
                          </span>
                          <span className="ml-2 text-[10px] text-[var(--ink-muted)]">
                            {new Date(r.created_at).toLocaleString()}
                          </span>
                          <p className="mt-0.5 whitespace-pre-wrap text-[var(--ink-soft)]">
                            {r.body}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>

        <form onSubmit={(e) => void handlePostComment(e)} className="mt-4 space-y-2">
          {replyTo && (
            <div className="flex items-center justify-between rounded-lg bg-[var(--bg-soft)] px-2.5 py-1 text-[11px] text-[var(--ink-soft)]">
              <span>Replying to {replyTo.author_name}</span>
              <button
                type="button"
                onClick={() => setReplyTo(null)}
                className="font-semibold text-rose-600 hover:underline"
              >
                Cancel
              </button>
            </div>
          )}
          <div className="flex gap-2">
            <input
              type="text"
              value={newComment}
              onChange={(e) => setNewComment(e.target.value)}
              placeholder={
                replyTo
                  ? `Reply to ${replyTo.author_name}...`
                  : "Add a comment or note for your team..."
              }
              className="flex-1 rounded-lg border border-[var(--border)] px-3 py-2 text-xs"
            />
            <button
              type="submit"
              disabled={busy || !newComment.trim()}
              className="rounded-lg bg-[var(--accent)] px-3.5 py-2 text-xs font-semibold text-white hover:opacity-95 disabled:opacity-50"
            >
              Post
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
