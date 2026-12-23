import { useEffect, useRef, useState } from "react";
import { CheckCircle2, Circle, Download, Loader2, Play, Upload } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  appraise, getMemo, getSample, listSamples, type Change, type Decision, type GstMonthRow, type Report,
} from "@/lib/appraisal";

const AGENTS = [
  ["documents", "Documents", "completeness and consistency"],
  ["financials", "Financials", "ratios with the new loan"],
  ["gst", "GST", "2A, 3B and GSTR-1 reconciliation"],
  ["bank", "Bank", "bounces and circular payments"],
  ["diligence", "Site visit", "signals in the notes"],
  ["risk", "Risk", "Five Cs scorecard"],
  ["decision", "Decision", "policy rules"],
] as const;

const OUTCOME = {
  approve: { label: "Approve", className: "bg-safe text-white" },
  conditional: { label: "Conditional", className: "bg-warning text-white" },
  reject: { label: "Reject", className: "bg-destructive text-destructive-foreground" },
};

export default function LiveAppraisal() {
  const [samples, setSamples] = useState<{ id: string; company: string }[]>([]);
  const [application, setApplication] = useState<unknown>(null);
  const [name, setName] = useState("");
  const [reports, setReports] = useState<Record<string, Report>>({});
  const [changes, setChanges] = useState<Change[] | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const file = useRef<HTMLInputElement>(null);

  useEffect(() => {
    listSamples().then(setSamples).catch((e: Error) => setError(e.message));
  }, []);

  const start = async (load: () => Promise<unknown>) => {
    setRunning(true);
    setError("");
    setReports({});
    setChanges(null);
    setApplication(null);
    setName("");
    try {
      const app = await load();
      setName((app as { company?: string }).company ?? "");
      await appraise(app, (event) => {
        if (event.type === "report") setReports((r) => ({ ...r, [event.report.agent]: event.report }));
        else setChanges(event.items);
      });
      setApplication(app);
    } catch (e) {
      setError(e instanceof SyntaxError ? "That file is not valid JSON." : (e as Error).message);
    }
    setRunning(false);
  };

  const downloadMemo = async () => {
    try {
      const url = URL.createObjectURL(await getMemo(application));
      const link = Object.assign(document.createElement("a"), { href: url, download: "credit-appraisal-memo.docx" });
      link.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const decision = reports.decision?.details as unknown as Decision | undefined;
  const score = reports.risk?.evidence[0].value;
  const fiveCs = reports.risk?.details.five_cs as Record<string, number> | undefined;
  const weights = reports.risk?.details.weights as Record<string, number> | undefined;
  const months = reports.gst?.details.months as GstMonthRow[] | undefined;
  const flags = Object.values(reports).flatMap((r) => r.flags);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-display font-bold">Live Appraisal</h1>
        <p className="text-sm text-muted-foreground">Runs the backend's seven agents on an application. Amounts are in lakh rupees.</p>
      </header>

      <div className="flex flex-wrap gap-2">
        {samples.map((s) => (
          <Button key={s.id} variant="secondary" disabled={running} onClick={() => start(() => getSample(s.id))}>
            <Play className="mr-2 h-4 w-4" aria-hidden />
            {s.company}
          </Button>
        ))}
        <Button variant="outline" disabled={running} onClick={() => file.current?.click()}>
          <Upload className="mr-2 h-4 w-4" aria-hidden />
          Upload JSON
        </Button>
        <input
          ref={file}
          type="file"
          accept="application/json,.json"
          className="hidden"
          aria-label="Application file"
          onChange={(e) => {
            const chosen = e.target.files?.[0];
            e.target.value = "";
            if (chosen) start(async () => JSON.parse(await chosen.text()));
          }}
        />
      </div>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}

      <ol className="grid grid-cols-2 gap-2 md:grid-cols-4 xl:grid-cols-7">
        {AGENTS.map(([id, title, job]) => {
          const done = reports[id];
          const Icon = done ? CheckCircle2 : running ? Loader2 : Circle;
          return (
            <li key={id} className="rounded-lg border bg-card p-3">
              <div className="flex items-center gap-2 text-sm font-medium">
                <Icon className={`h-4 w-4 shrink-0 ${done ? "text-safe" : running ? "animate-spin text-primary" : "text-muted-foreground"}`} aria-hidden />
                {title}
              </div>
              <p className="mt-1 text-xs text-muted-foreground">{done ? done.summary : job}</p>
            </li>
          );
        })}
      </ol>

      {decision && score !== undefined && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader className="flex-row items-center justify-between space-y-0">
              <CardTitle className="text-base">{name}</CardTitle>
              <span className={`rounded-full px-3 py-1 text-sm font-semibold ${OUTCOME[decision.outcome].className}`}>
                {OUTCOME[decision.outcome].label}
              </span>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <p className="font-mono-numbers text-4xl font-bold">
                {score.toFixed(1)}
                <span className="text-base font-normal text-muted-foreground"> / 100</span>
              </p>
              <List title="Why" items={decision.reasons} />
              <List title="Resolve before sanction" items={decision.conditions} />
              <Button size="sm" onClick={downloadMemo} disabled={!application}>
                <Download className="mr-2 h-4 w-4" aria-hidden />
                Download memo (Word)
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle className="text-base">What would change the outcome</CardTitle></CardHeader>
            <CardContent className="text-sm">
              {changes === null && <p className="text-muted-foreground">Searching…</p>}
              {changes?.length === 0 && (
                <p className="text-muted-foreground">
                  {decision.outcome === "approve" ? "Nothing to change." : "No single change to the loan, collateral or equity is enough."}
                </p>
              )}
              <ul className="space-y-2">
                {changes?.map((c) => (
                  <li key={c.lever}>
                    {c.change} <span className="text-muted-foreground">{OUTCOME[c.outcome].label}, score {c.score.toFixed(1)}</span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle className="text-base">Five Cs (out of 10)</CardTitle></CardHeader>
            <CardContent className="space-y-3 text-sm">
              {fiveCs && Object.entries(fiveCs).map(([c, s]) => (
                <div key={c} className="grid grid-cols-12 items-center gap-2">
                  <span className="col-span-4 capitalize">{c} <span className="text-muted-foreground">{weights?.[c]}%</span></span>
                  <div className="col-span-7 h-2 rounded bg-secondary">
                    <div className="h-2 rounded bg-primary" style={{ width: `${s * 10}%` }} />
                  </div>
                  <span className="col-span-1 text-right font-mono-numbers">{s.toFixed(1)}</span>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle className="text-base">Input tax credit by month</CardTitle></CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={months} barGap={2}>
                  <CartesianGrid vertical={false} stroke="hsl(var(--border))" />
                  <XAxis dataKey="period" tickLine={false} axisLine={false} tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }} />
                  <YAxis width={36} tickLine={false} axisLine={false} tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }} />
                  <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", color: "hsl(var(--foreground))" }} cursor={{ fillOpacity: 0.1 }} />
                  <Legend wrapperStyle={{ fontSize: 12 }} formatter={(v) => <span className="text-muted-foreground">{v}</span>} />
                  <Bar dataKey="itc_2a" name="Reported by suppliers (2A)" fill="#3987e5" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="itc_3b" name="Claimed (3B)" fill="#d95926" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader><CardTitle className="text-base">Findings</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-sm">
              {flags.length === 0 && <p className="text-muted-foreground">No findings.</p>}
              {flags.map((f) => (
                <div key={f.code} className="flex items-start gap-3">
                  <Badge variant={f.severity === "critical" ? "destructive" : "secondary"} className="w-20 justify-center">{f.severity}</Badge>
                  <span>{f.message}</span>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader><CardTitle className="text-base">Evidence</CardTitle></CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-muted-foreground">
                  <tr><th className="py-1 pr-4">Figure</th><th className="py-1 pr-4 text-right">Value</th><th className="py-1 pr-4">Formula</th><th className="py-1">Source fields</th></tr>
                </thead>
                <tbody>
                  {Object.values(reports).flatMap((r) => r.evidence).map((e) => (
                    <tr key={e.metric} className="border-t align-top">
                      <td className="py-1.5 pr-4 font-medium">{e.metric.replace(/_/g, " ")}</td>
                      <td className="py-1.5 pr-4 text-right font-mono-numbers">{e.value.toFixed(3)}</td>
                      <td className="py-1.5 pr-4 text-muted-foreground">{e.formula}</td>
                      <td className="py-1.5 font-mono-numbers text-muted-foreground">
                        {e.sources.slice(0, 4).join(", ")}{e.sources.length > 4 && ` and ${e.sources.length - 4} more`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}

function List({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div>
      <p className="font-medium">{title}</p>
      <ul className="list-disc pl-5 text-muted-foreground">
        {items.map((i) => <li key={i}>{i}</li>)}
      </ul>
    </div>
  );
}
