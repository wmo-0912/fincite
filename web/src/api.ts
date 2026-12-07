export type AskClaim = {
  claim_id: string;
  text: string;
  claim_type: string;
  evidence_ids: string[];
  verified: boolean;
};

export type AskSource = {
  evidence_id: string;
  document_id: string;
  chunk_id: string;
  year: number;
  pdf_page: number;
  reported_page: string | null;
  section: string | null;
  source_label: string;
  snippet: string;
  pdf_url: string;
};

export type AskResponse = {
  request_id: string;
  status: "answered" | "partial" | "refused";
  answer: string;
  refused: boolean;
  route: string;
  retrieval_mode: string;
  model: string;
  claims: AskClaim[];
  sources: AskSource[];
  metric_series: MetricSeries | null;
  latency_ms: number;
};

export type MetricSeries = {
  metric: string;
  requested_years: number[];
  missing_years: number[];
  points: Array<{
    year: number;
    value: string;
    unit: string;
    display: string;
    evidence_id: string;
    document_id: string;
    chunk_id: string;
    pdf_page: number;
    reported_page: string | null;
    section: string | null;
    source_label: string;
    snippet: string;
    label: string | null;
  }>;
  calculations: Array<{
    name: string;
    expression: string;
    result: string;
    display: string;
    evidence_ids: string[];
  }>;
};

export type ReadyResponse = {
  status: "ready" | "degraded" | "not_ready";
  company_code: string;
  expected_years: number[];
  indexed_years: number[];
  missing_years: number[];
  reasons: string[];
};

export type DocumentInfo = {
  document_id: string;
  report_year: number;
  title: string;
  page_count: number;
  quality_status: string;
  pdf_url: string;
};

type StreamEvent = {
  event: string;
  data: unknown;
};

export async function getReady(): Promise<ReadyResponse> {
  const response = await fetch("/api/v1/ready");
  if (!response.ok) {
    throw new Error(`readiness failed: ${response.status}`);
  }
  return response.json();
}

export async function getDocuments(): Promise<DocumentInfo[]> {
  const response = await fetch("/api/v1/documents");
  if (!response.ok) {
    throw new Error(`documents failed: ${response.status}`);
  }
  return response.json();
}

export async function askStream(
  question: string,
  onStatus: (label: string) => void,
): Promise<AskResponse> {
  const response = await fetch("/api/v1/ask/stream", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({question, top_k: 5}),
  });
  if (!response.ok || !response.body) {
    const detail = await response.text();
    throw new Error(detail || `request failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let result: AskResponse | null = null;

  while (true) {
    const {value, done} = await reader.read();
    buffer += decoder.decode(value ?? new Uint8Array(), {stream: !done});
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      const parsed = parseEvent(frame);
      if (!parsed) continue;
      if (parsed.event === "status") {
        const data = parsed.data as {label?: string};
        onStatus(data.label ?? "处理中");
      } else if (parsed.event === "done") {
        const data = parsed.data as {result: AskResponse};
        result = data.result;
      } else if (parsed.event === "error") {
        const data = parsed.data as {message?: string};
        throw new Error(data.message ?? "问答失败");
      }
    }
    if (done) break;
  }
  if (!result) {
    throw new Error("服务未返回完整问答结果");
  }
  return result;
}

function parseEvent(frame: string): StreamEvent | null {
  let event = "message";
  const dataLines: string[] = [];
  for (const line of frame.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
  }
  if (!dataLines.length) return null;
  try {
    return {event, data: JSON.parse(dataLines.join("\n"))};
  } catch {
    return null;
  }
}
