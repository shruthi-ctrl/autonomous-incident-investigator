import { useEffect, useRef, useState } from "react";
import { RefreshCw, Trash2, Upload, GitBranch } from "lucide-react";
import { api, Repo } from "../api";
import { Empty, ErrorBanner, Page, Spinner } from "../ui";

export default function Repositories() {
  const [repos, setRepos] = useState<Repo[] | null>(null);
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [tree, setTree] = useState<{ id: string; files: string[] } | null>(null);
  const zip = useRef<HTMLInputElement>(null);

  const load = () => api.repos().then(setRepos).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, []);
  const run = async (label: string, fn: () => Promise<unknown>) => {
    setBusy(label); setErr(null);
    try { await fn(); await load(); } catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  };

  return (
    <Page title="Repositories">
      <ErrorBanner message={err} />
      <div className="card mb-6 grid gap-4 md:grid-cols-2">
        <form onSubmit={(e) => { e.preventDefault(); run("clone", () => api.addGithub(url).then(() => setUrl(""))); }}>
          <label className="label" htmlFor="gh">Public GitHub repository</label>
          <div className="flex gap-2">
            <input id="gh" className="input" placeholder="https://github.com/owner/repo" value={url} onChange={(e) => setUrl(e.target.value)} required />
            <button className="btn" disabled={!!busy}><GitBranch className="h-4 w-4" />Add</button>
          </div>
        </form>
        <div>
          <label className="label" htmlFor="zip">Upload ZIP</label>
          <input id="zip" ref={zip} type="file" accept=".zip" className="hidden"
            onChange={(e) => { const f = e.target.files?.[0]; if (f) run("upload", () => api.uploadZip(f)); e.target.value = ""; }} />
          <button className="btn-ghost" disabled={!!busy} onClick={() => zip.current?.click()}><Upload className="h-4 w-4" />Choose .zip</button>
        </div>
        {busy && <div className="md:col-span-2"><Spinner label={busy === "clone" ? "Cloning and indexing..." : busy === "upload" ? "Extracting and indexing..." : "Working..."} /></div>}
      </div>
      {!repos ? <Spinner /> : repos.length === 0 ? <Empty title="No repositories" hint="Add a public GitHub repo or upload a ZIP." /> : (
        <div className="space-y-2">
          {repos.map((r) => (
            <div key={r.id} className="card">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div><div className="font-medium">{r.name}</div>
                  <div className="text-xs text-slate-400">{r.status} - {r.file_count} files - {r.chunk_count} chunks - {r.source === "zip" ? "ZIP upload" : "GitHub"}</div></div>
                <div className="flex gap-2">
                  <button className="btn-ghost" onClick={() => api.repoFiles(r.id).then((d) => setTree({ id: r.id, files: d.files })).catch((e) => setErr(e.message))}>Files</button>
                  <button className="btn-ghost" disabled={!!busy} onClick={() => run("reindex", () => api.reindex(r.id))}><RefreshCw className="h-4 w-4" />Re-index</button>
                  <button className="btn-ghost" disabled={!!busy} aria-label={`Delete ${r.name}`}
                    onClick={() => confirm(`Delete ${r.name}?`) && run("delete", () => api.deleteRepo(r.id))}><Trash2 className="h-4 w-4" /></button>
                </div>
              </div>
              {tree?.id === r.id && <ul className="mt-3 max-h-56 overflow-auto rounded bg-bg p-3 font-mono text-xs">{tree.files.map((f) => <li key={f}>{f}</li>)}</ul>}
            </div>
          ))}
        </div>
      )}
    </Page>
  );
}
