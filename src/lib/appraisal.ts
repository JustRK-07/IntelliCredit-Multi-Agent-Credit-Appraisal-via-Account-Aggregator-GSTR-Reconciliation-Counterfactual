export type Severity = "critical" | "high" | "medium" | "low";
export type Outcome = "approve" | "conditional" | "reject";

export interface Report {
  agent: string;
  summary: string;
  evidence: { metric: string; value: number; formula: string; sources: string[] }[];
  flags: { code: string; severity: Severity; message: string; agent: string }[];
  details: Record<string, unknown>;
}
export interface Change {
  lever: string;
  change: string;
  outcome: Outcome;
  score: number;
}
export interface Decision {
  outcome: Outcome;
  reasons: string[];
  conditions: string[];
}
export interface GstMonthRow {
  period: string;
  itc_2a: number;
  itc_3b: number;
  mismatch: boolean;
}
type StreamEvent = { type: "report"; report: Report } | { type: "counterfactuals"; items: Change[] };

export const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

async function request(path: string, body?: unknown): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, body === undefined ? undefined : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error("The backend is not running. See the README for the command that starts it.");
  }
  if (response.status === 422) {
    const { detail } = await response.json();
    const first = detail?.[0];
    throw new Error(`The file is not a valid application: ${first?.loc?.slice(1).join(".")} ${first?.msg ?? ""}`);
  }
  if (!response.ok) throw new Error(`The backend answered ${response.status}.`);
  return response;
}

export const listSamples = async (): Promise<{ id: string; company: string }[]> => (await request("/samples")).json();
export const getSample = async (id: string): Promise<unknown> => (await request(`/samples/${id}`)).json();
export const getMemo = async (application: unknown): Promise<Blob> => (await request("/memo", application)).blob();

/** Split a stream of text chunks into complete lines. */
export function lineSplitter(onLine: (line: string) => void) {
  let rest = "";
  return {
    push(chunk: string) {
      const lines = (rest + chunk).split("\n");
      rest = lines.pop() ?? "";
      lines.filter(Boolean).forEach(onLine);
    },
    end() {
      if (rest.trim()) onLine(rest);
      rest = "";
    },
  };
}

export async function appraise(application: unknown, onEvent: (event: StreamEvent) => void) {
  const response = await request("/appraise/stream", application);
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  const lines = lineSplitter((line) => onEvent(JSON.parse(line)));
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    lines.push(decoder.decode(value, { stream: true }));
  }
  lines.end();
}
