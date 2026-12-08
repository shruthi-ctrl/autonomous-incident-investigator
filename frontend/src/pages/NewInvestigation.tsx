import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Play } from "lucide-react";
import { api, Repo } from "../api";
import { Empty, ErrorBanner, Page, Spinner } from "../ui";

export default function NewInvestigation() {
  const nav = useNavigate();
  const [repos, setRepos] = useState<Repo[] | null>(null);
  const [repoId, setRepoId] = useState("");
  const [desc, setDesc] = useState("");
  const [log, setLog] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api.repos().then((r) => { setRepos(r); if (r[0]) setRepoId(r[0].id); }).catch((e) => setErr(e.message)); }, []);

  const onFile = (f?: File) => {
    if (!f) return;
    if (f.size > 1_000_000) { setErr("Log file is larger than 1 MB"); return; }
    f.text().then(setLog);
  };
  const start = async () => {
    setBusy(true); setErr(null);
    try { const { incident_id } = await api.startInvestigation(repoId, desc, log); nav(`/live/${incident_id}`); }
    catch (e) { setErr((e as Error).message); setBusy(false); }
  };

  if (!repos) return <>{err ? <ErrorBanner message={err} /> : <Spinner />}</>;
  if (repos.length === 0) return <Page title="New investigation"><Empty title="Add a repository first" hint="Go to Repositories to clone or upload code." /></Page>;
  return (
    <Page title="New investigation">
      <ErrorBanner message={err} />
      <div className="card space-y-4">
        <div><label className="label" htmlFor="repo">Repository</label>
          <select id="repo" className="input" value={repoId} onChange={(e) => setRepoId(e.target.value)}>
            {repos.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select></div>
        <div><label className="label" htmlFor="desc">Incident description</label>
          <textarea id="desc" className="input h-24" value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="What went wrong?" /></div>
        <div><label className="label" htmlFor="log">Error log / stack trace (secrets are redacted before reaching the LLM)</label>
          <textarea id="log" className="input h-48 font-mono text-xs" value={log} onChange={(e) => setLog(e.target.value)} />
          <input type="file" accept=".log,.txt" className="mt-2 text-xs" aria-label="Upload log file" onChange={(e) => onFile(e.target.files?.[0])} /></div>
        <button className="btn" disabled={busy || !repoId || (!desc.trim() && !log.trim())} onClick={start}><Play className="h-4 w-4" />Start investigation</button>
      </div>
    </Page>
  );
}
