import { ReactNode } from "react";
import { AlertTriangle, Loader2 } from "lucide-react";

export function Spinner({ label = "Loading..." }: { label?: string }) {
  return <div className="flex items-center gap-2 text-sm text-slate-400" role="status"><Loader2 className="h-4 w-4 animate-spin" />{label}</div>;
}
export function ErrorBanner({ message }: { message: string | null }) {
  if (!message) return null;
  return <div role="alert" className="mb-3 flex items-center gap-2 rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-300"><AlertTriangle className="h-4 w-4" />{message}</div>;
}
export function Empty({ title, hint }: { title: string; hint?: string }) {
  return <div className="card text-center text-slate-400"><p className="font-medium text-slate-300">{title}</p>{hint && <p className="mt-1 text-sm">{hint}</p>}</div>;
}
const colors: Record<string, string> = {
  completed: "bg-green-500/15 text-green-300", running: "bg-blue-500/15 text-blue-300",
  insufficient_evidence: "bg-yellow-500/15 text-yellow-300", cancelled: "bg-slate-500/20 text-slate-300",
  passed: "bg-green-500/15 text-green-300", failed: "bg-red-500/15 text-red-300", unverified: "bg-yellow-500/15 text-yellow-300",
  critical: "bg-red-500/15 text-red-300", high: "bg-orange-500/15 text-orange-300", medium: "bg-yellow-500/15 text-yellow-300", low: "bg-slate-500/20 text-slate-300",
};
export function Badge({ value }: { value: string | null | undefined }) {
  const v = value ?? "unknown";
  return <span className={`rounded px-2 py-0.5 text-xs ${colors[v] ?? "bg-slate-500/20 text-slate-300"}`}>{v.replace("_", " ")}</span>;
}
export function Page({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) {
  return <section><div className="mb-4 flex items-center justify-between"><h1 className="text-xl font-semibold">{title}</h1>{actions}</div>{children}</section>;
}
