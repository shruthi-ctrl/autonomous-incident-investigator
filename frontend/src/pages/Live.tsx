import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Square } from "lucide-react";
import { api, TimelineEvent } from "../api";
import { Badge, ErrorBanner, Page } from "../ui";

const agentLabel: Record<string, string> = {
  orchestrator: "Orchestrator", code_analysis: "Code analysis", log_analysis: "Log analysis",
  git_history: "Git history", root_cause: "Root cause", fix: "Fix & validation",
};

export default function Live() {
  const { id = "" } = useParams();
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [status, setStatus] = useState("running");
  const [err, setErr] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Real server-sent events from the backend: every row is an actual recorded workflow event.
    const es = new EventSource(`/api/investigations/${id}/stream`);
    es.onmessage = (m) => setEvents((prev) => [...prev, JSON.parse(m.data) as TimelineEvent]);
    es.addEventListener("done", (m) => { setStatus(JSON.parse((m as MessageEvent).data).status); es.close(); });
    es.onerror = () => { setErr("Lost connection to the live stream"); es.close(); };
    return () => es.close();
  }, [id]);
  useEffect(() => end.current?.scrollIntoView({ behavior: "smooth" }), [events.length]);

  const last = events[events.length - 1];
  const tools = events.filter((e) => e.kind === "tool_call");
  return (
    <Page title={`Investigation ${id}`} actions={status === "running"
      ? <button className="btn-ghost" onClick={() => api.cancel(id).catch((e) => setErr(e.message))}><Square className="h-4 w-4" />Cancel</button>
      : <Link className="btn" to={`/investigations/${id}`}>View results</Link>}>
      <ErrorBanner message={err} />
      <div className="mb-4 grid gap-3 md:grid-cols-3">
        <div className="card"><div className="text-xs text-slate-400">Status</div><Badge value={status} /></div>
        <div className="card"><div className="text-xs text-slate-400">Current agent</div><div>{last ? agentLabel[last.agent] ?? last.agent : "Starting..."}</div></div>
        <div className="card"><div className="text-xs text-slate-400">Tool calls</div><div className="text-xl">{tools.length}</div></div>
      </div>
      <div className="card" aria-live="polite">
        <h2 className="mb-3 text-sm font-medium text-slate-400">Timeline</h2>
        <ol className="space-y-2">
          {events.map((e) => (
            <li key={e.seq} className="flex gap-3 text-sm">
              <span className="w-6 text-right font-mono text-xs text-slate-500">{e.seq}</span>
              <span className="w-32 shrink-0 text-xs text-accent">{agentLabel[e.agent] ?? e.agent}</span>
              <span className={`min-w-0 break-words ${e.kind === "tool_call" ? "font-mono text-xs" : ""}`}>{e.summary}</span>
            </li>
          ))}
        </ol>
        <div ref={end} />
      </div>
    </Page>
  );
}
