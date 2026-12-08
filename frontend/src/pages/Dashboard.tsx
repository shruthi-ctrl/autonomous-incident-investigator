import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, InvSummary, Repo } from "../api";
import { Badge, Empty, ErrorBanner, Page, Spinner } from "../ui";

export default function Dashboard() {
  const [repos, setRepos] = useState<Repo[] | null>(null);
  const [invs, setInvs] = useState<InvSummary[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    Promise.all([api.repos(), api.investigations()]).then(([r, i]) => { setRepos(r); setInvs(i); }).catch((e) => setErr(e.message));
  }, []);
  if (!repos || !invs) return <>{err ? <ErrorBanner message={err} /> : <Spinner />}</>;
  const stats = [
    ["Repositories", repos.length],
    ["Investigations", invs.length],
    ["Completed", invs.filter((i) => i.status === "completed").length],
    ["Validated fixes", invs.filter((i) => i.fix_status === "passed").length],
  ];
  return (
    <Page title="Dashboard">
      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        {stats.map(([k, v]) => <div key={k as string} className="card"><div className="text-2xl font-semibold">{v}</div><div className="text-xs text-slate-400">{k}</div></div>)}
      </div>
      <h2 className="mb-2 text-sm font-medium text-slate-400">Recent incidents</h2>
      {invs.length === 0 ? <Empty title="No investigations yet" hint="Add a repository, then start a new investigation." /> : (
        <div className="space-y-2">
          {invs.slice(0, 8).map((i) => (
            <Link key={i.id} to={`/investigations/${i.id}`} className="card flex items-center justify-between hover:border-accent">
              <span className="truncate pr-4"><span className="font-mono text-xs text-slate-400">{i.id}</span> {i.description}</span>
              <span className="flex gap-2"><Badge value={i.severity} /><Badge value={i.status} /></span>
            </Link>
          ))}
        </div>
      )}
    </Page>
  );
}
