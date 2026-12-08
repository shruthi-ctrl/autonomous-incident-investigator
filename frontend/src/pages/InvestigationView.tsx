import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { DiffEditor } from "@monaco-editor/react";
import { CheckCircle2, Download } from "lucide-react";
import { api, Patch, Report } from "../api";
import { Badge, ErrorBanner, Page, Spinner } from "../ui";

export default function InvestigationView() {
  const { id = "" } = useParams();
  const [rep, setRep] = useState<Report | null>(null);
  const [patch, setPatch] = useState<Patch | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    api.report(id).then((r) => { setRep(r); if (r.proposed_solution) api.patch(id).then(setPatch).catch(() => undefined); })
      .catch((e) => setErr(e.message));
  }, [id]);
  if (!rep) return <>{err ? <ErrorBanner message={err} /> : <Spinner />}</>;
  const rc = rep.root_cause;
  const ok = rc.sufficient_evidence;
  return (
    <Page title={`Incident ${rep.incident_id}`} actions={
      <div className="flex gap-2">
        <a className="btn-ghost" href={`/api/investigations/${id}/report?format=md`} download={`${id}.md`}><Download className="h-4 w-4" />Markdown</a>
        <a className="btn-ghost" href={`/api/investigations/${id}/report?format=pdf`} download={`${id}.pdf`}><Download className="h-4 w-4" />PDF</a>
        <a className="btn-ghost" href={`/api/investigations/${id}/report?format=json`} download={`${id}.json`}><Download className="h-4 w-4" />JSON</a>
      </div>}>
      <ErrorBanner message={err} />
      <div className="card mb-4">
        <div className="mb-2 flex flex-wrap items-center gap-2"><h2 className="font-medium">Root cause</h2><Badge value={rep.status} />{ok && <Badge value={rc.severity} />}</div>
        {ok ? (
          <>
            <p className="mb-2">{rc.suspected_root_cause}</p>
            <p className="mb-1 text-xs text-slate-400">Hypothesis based on collected evidence, not a confirmed fact.</p>
            <dl className="grid gap-2 text-sm md:grid-cols-2">
              <div><dt className="text-xs text-slate-400">Location</dt><dd className="font-mono">{rc.file} {rc.function && `- ${rc.function}`} {rc.lines && `(lines ${rc.lines.join("-")})`}</dd></div>
              <div><dt className="text-xs text-slate-400">Category</dt><dd>{rc.error_category}</dd></div>
              <div className="md:col-span-2"><dt className="text-xs text-slate-400">Confidence: {rc.confidence}</dt><dd>{rc.confidence_justification}</dd></div>
            </dl>
            {!!rc.alternative_hypotheses?.length && <><h3 className="mb-1 mt-3 text-xs uppercase text-slate-400">Alternative hypotheses</h3>
              <ul className="list-disc pl-5 text-sm">{rc.alternative_hypotheses.map((a) => <li key={a}>{a}</li>)}</ul></>}
          </>
        ) : <p className="text-yellow-300">Insufficient evidence to identify a root cause. {rc.missing_evidence?.join("; ")}</p>}
      </div>

      {rep.proposed_solution && (
        <div className="card mb-4">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2"><h2 className="font-medium">Proposed fix</h2><Badge value={rep.validation?.status ?? "unverified"} /></div>
            <button className="btn" disabled={rep.proposed_solution.approved}
              onClick={() => confirm("Approve this patch? ACII will not modify your repository; you apply the diff yourself.") &&
                api.approve(id).then(() => setRep({ ...rep, proposed_solution: { ...rep.proposed_solution!, approved: true } })).catch((e) => setErr(e.message))}>
              <CheckCircle2 className="h-4 w-4" />{rep.proposed_solution.approved ? "Approved" : "Approve patch"}</button>
          </div>
          <p className="mb-2 text-sm">{rep.proposed_solution.explanation}</p>
          {patch ? <div className="overflow-hidden rounded border border-line">
            <DiffEditor height="260px" theme="vs-dark" original={patch.original} modified={patch.fixed}
              language={patch.file.endsWith(".py") ? "python" : "javascript"} options={{ readOnly: true, renderSideBySide: true, minimap: { enabled: false } }} /></div> : <Spinner />}
          {!!rep.proposed_solution.side_effects?.length && <p className="mt-2 text-sm text-slate-400">Possible side effects: {rep.proposed_solution.side_effects.join("; ")}</p>}
          {rep.validation?.details && <p className="mt-1 text-xs text-slate-400">{rep.validation.details}</p>}
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <div className="card"><h2 className="mb-2 font-medium">Evidence</h2>
          <ul className="space-y-1 text-xs">{rep.supporting_evidence.map((e) => <li key={e.id} className="break-words"><span className="text-accent">#{e.id} {e.tool}</span> {e.summary}</li>)}</ul></div>
        <div className="card"><h2 className="mb-2 font-medium">Timeline</h2>
          <ol className="space-y-1 text-xs">{rep.timeline.map((e) => <li key={e.seq}>{e.seq}. [{e.agent}] {e.summary}</li>)}</ol></div>
      </div>
      <p className="mt-4 text-xs text-slate-400">
        {rep.metrics.tool_calls} tool calls - {rep.metrics.tokens} tokens
        {rep.metrics.estimated_cost_usd != null && ` - est. $${rep.metrics.estimated_cost_usd}`}
        {rep.metrics.estimated_cost_usd == null && " - cost not shown (set PRICE_INPUT_PER_M / PRICE_OUTPUT_PER_M)"}
      </p>
      {!!rep.remaining_uncertainties.length && <div className="card mt-4"><h2 className="mb-2 font-medium">Remaining uncertainties</h2>
        <ul className="list-disc pl-5 text-sm">{rep.remaining_uncertainties.map((u) => <li key={u}>{u}</li>)}</ul></div>}
    </Page>
  );
}
