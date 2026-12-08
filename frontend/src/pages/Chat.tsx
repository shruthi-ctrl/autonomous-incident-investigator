import { useEffect, useState } from "react";
import { Send } from "lucide-react";
import { api, Answer, Repo } from "../api";
import { Empty, ErrorBanner, Page, Spinner } from "../ui";

interface Turn { q: string; a?: Answer; error?: string }

export default function Chat() {
  const [repos, setRepos] = useState<Repo[] | null>(null);
  const [repoId, setRepoId] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [session, setSession] = useState<string | undefined>();
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api.repos().then((r) => { setRepos(r); if (r[0]) setRepoId(r[0].id); }).catch((e) => setErr(e.message)); }, []);

  const send = async () => {
    const q = text.trim(); if (!q) return;
    setText(""); setBusy(true);
    setTurns((t) => [...t, { q }]);
    try { const a = await api.ask(repoId, q, session); setSession(a.session_id); setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, a } : x))); }
    catch (e) { setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, error: (e as Error).message } : x))); }
    finally { setBusy(false); }
  };

  if (!repos) return <>{err ? <ErrorBanner message={err} /> : <Spinner />}</>;
  if (!repos.length) return <Page title="Codebase chat"><Empty title="Add a repository first" /></Page>;
  return (
    <Page title="Codebase chat" actions={
      <select className="input w-auto" aria-label="Repository" value={repoId} onChange={(e) => { setRepoId(e.target.value); setTurns([]); setSession(undefined); }}>
        {repos.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select>}>
      <div className="mb-4 space-y-3">
        {turns.length === 0 && <Empty title="Ask about this repository" hint="Example: Where is the database connection implemented?" />}
        {turns.map((t, i) => (
          <div key={i} className="space-y-2">
            <div className="ml-auto max-w-xl rounded-lg bg-accent/20 p-3 text-sm">{t.q}</div>
            <div className="card text-sm">
              {t.error ? <span className="text-red-300">{t.error}</span> : t.a ? (
                <><p className="whitespace-pre-wrap">{t.a.answer}</p>
                  <div className="mt-2 flex flex-wrap gap-2">{t.a.citations.map((c, k) => (
                    <span key={k} className="rounded bg-bg px-2 py-0.5 font-mono text-xs text-accent">{c.file}:{c.start_line}-{c.end_line}</span>))}</div></>
              ) : <Spinner label="Searching code..." />}
            </div>
          </div>))}
      </div>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); send(); }}>
        <input className="input" aria-label="Question" placeholder="Ask a question about the code..." value={text} onChange={(e) => setText(e.target.value)} />
        <button className="btn" disabled={busy || !text.trim()}><Send className="h-4 w-4" />Ask</button>
      </form>
    </Page>
  );
}
