export interface Repo { id: string; name: string; source: string; status: string; file_count: number; chunk_count: number }
export interface InvSummary { id: string; repo_id: string; description: string; status: string; severity: string; fix_status: string | null }
export interface TimelineEvent { seq: number; agent: string; kind: string; summary: string }
export interface RootCause {
  sufficient_evidence?: boolean; suspected_root_cause?: string; error_category?: string; file?: string | null;
  function?: string | null; lines?: number[] | null; alternative_hypotheses?: string[]; severity?: string;
  confidence?: string; confidence_justification?: string; missing_evidence?: string[];
}
export interface Report {
  incident_id: string; generated_at: string; status: string; description: string;
  error_analysis: Record<string, unknown>; timeline: TimelineEvent[]; root_cause: RootCause;
  supporting_evidence: { id: number; tool: string; summary: string }[];
  proposed_solution: { file: string; diff: string; explanation: string; side_effects: string[]; approved: boolean } | null;
  validation: { status: string; details?: string; syntax_ok?: boolean } | null;
  preventive_recommendations: string[]; remaining_uncertainties: string[];
  metrics: { tool_calls: number; tokens: number; input_tokens?: number; output_tokens?: number; estimated_cost_usd?: number | null };
}
export interface Patch { file: string; original: string; fixed: string; diff: string; explanation: string; side_effects: string[]; approved: boolean }
export interface Answer { session_id?: string; answer: string; citations: { file: string; start_line: number; end_line: number; symbol: string }[] }

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, init);
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch { /* non-JSON error body */ }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}
const json = (body: unknown): RequestInit => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  health: () => call<{ status: string; llm_provider: string; store: string }>("/health"),
  repos: () => call<Repo[]>("/repositories"),
  addGithub: (url: string) => call<Repo>("/repositories/github", json({ url })),
  uploadZip: (file: File) => { const f = new FormData(); f.append("file", file); return call<Repo>("/repositories/upload", { method: "POST", body: f }); },
  repoFiles: (id: string) => call<{ files: string[] }>(`/repositories/${id}/files`),
  reindex: (id: string) => call<Repo>(`/repositories/${id}/reindex`, { method: "POST" }),
  deleteRepo: (id: string) => call<void>(`/repositories/${id}`, { method: "DELETE" }),
  startInvestigation: (repo_id: string, description: string, log_text: string) =>
    call<{ incident_id: string }>("/investigations", json({ repo_id, description, log_text })),
  cancel: (id: string) => call<unknown>(`/investigations/${id}/cancel`, { method: "POST" }),
  investigations: (p: { status?: string; severity?: string; q?: string } = {}) => {
    const qs = new URLSearchParams(Object.entries(p).filter(([, v]) => v) as [string, string][]).toString();
    return call<InvSummary[]>(`/investigations${qs ? `?${qs}` : ""}`);
  },
  report: (id: string) => call<Report>(`/investigations/${id}`),
  patch: (id: string) => call<Patch>(`/investigations/${id}/patch`),
  approve: (id: string) => call<{ approved: boolean; diff: string }>(`/investigations/${id}/patch/approve`, { method: "POST" }),
  deleteInvestigation: (id: string) => call<void>(`/investigations/${id}`, { method: "DELETE" }),
  ask: (repo_id: string, question: string, session_id?: string) => call<Answer>("/qa", json({ repo_id, question, session_id })),
};
