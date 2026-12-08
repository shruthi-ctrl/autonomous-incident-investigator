import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Trash2 } from "lucide-react";
import { api, InvSummary } from "../api";
import { Badge, Empty, ErrorBanner, Page, Spinner } from "../ui";

export default function Reports() {
  const [rows, setRows] = useState<InvSummary[] | null>(null);
  const [q, setQ] = useState(""); const [status, setStatus] = useState(""); const [severity, setSeverity] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const load = () => api.investigations({ q, status, severity }).then(setRows).catch((e) => setErr(e.message));
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [q, status, severity]);

  return (
    <Page title="Incident reports">
      <ErrorBanner message={err} />
      <div className="mb-4 grid gap-2 md:grid-cols-3">
        <input className="input" placeholder="Search description..." aria-label="Search" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="input" aria-label="Status filter" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Any status</option><option value="completed">Completed</option><option value="insufficient_evidence">Insufficient evidence</option><option value="cancelled">Cancelled</option></select>
        <select className="input" aria-label="Severity filter" value={severity} onChange={(e) => setSeverity(e.target.value)}>
          <option value="">Any severity</option><option>critical</option><option>high</option><option>medium</option><option>low</option></select>
      </div>
      {!rows ? <Spinner /> : rows.length === 0 ? <Empty title="No matching investigations" /> : (
        <div className="space-y-2">{rows.map((r) => (
          <div key={r.id} className="card flex items-center justify-between gap-3">
            <Link to={`/investigations/${r.id}`} className="min-w-0 flex-1 truncate hover:text-accent"><span className="font-mono text-xs text-slate-400">{r.id}</span> {r.description}</Link>
            <Badge value={r.severity} /><Badge value={r.status} />
            <button className="btn-ghost" aria-label={`Delete ${r.id}`} onClick={() => confirm(`Delete ${r.id}?`) && api.deleteInvestigation(r.id).then(load).catch((e) => setErr(e.message))}><Trash2 className="h-4 w-4" /></button>
          </div>))}</div>
      )}
    </Page>
  );
}
