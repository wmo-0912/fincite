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
  status: "answered" | "partial" | "refused" | "forecast";
  value_kind: "fact" | "forecast" | "none";
  answer: string;
  refused: boolean;
  route: string;
  retrieval_mode: string;
  model: string;
  claims: AskClaim[];
  sources: AskSource[];
  metric_series: MetricSeries | null;
  forecast: RevenueForecast | null;
  conversation_id: string | null;
  latency_ms: number;
};

export type ForecastMethod = {
  method: string;
  description: string;
  value: string;
  display: string;
};

export type RevenueForecast = {
  target_year: number;
  metric: "revenue";
  model_version: string;
  historical: Array<{
    year: number;
    value: string;
    display: string;
    evidence_id: string;
    source_label: string;
  }>;
  conservative: ForecastMethod;
  base: ForecastMethod;
  optimistic: ForecastMethod;
  methods: ForecastMethod[];
  assumptions: string[];
  disclaimer: string;
};

export type ConversationSummary = {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
};

export type ConversationMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  status: string;
  request_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
};

export type ConversationDetail = ConversationSummary & {
  messages: ConversationMessage[];
};

export type ModelSettings = {
  configured: boolean;
  source: "user" | "environment" | "none";
  provider_name: string;
  base_url: string;
  primary_model: string;
  fallback_model: string;
  masked_api_key: string | null;
};

export type ModelTestResult = {
  ok: boolean;
  models: string[];
  primary_available: boolean;
  fallback_available: boolean;
  message: string;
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

export class ModelSettingsRequiredError extends Error {
  readonly code = "MODEL_NOT_CONFIGURED";

  constructor(message: string) {
    super(message);
    this.name = "ModelSettingsRequiredError";
  }
}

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

export async function getModelSettings(): Promise<ModelSettings> {
  const response = await fetch("/api/v1/model-settings");
  if (!response.ok) throw new Error(`model settings failed: ${response.status}`);
  return response.json();
}

export async function updateModelSettings(input: {
  provider_name: string;
  base_url: string;
  api_key: string;
  primary_model: string;
  fallback_model: string;
}): Promise<ModelSettings> {
  const response = await fetch("/api/v1/model-settings", {
    method: "PUT",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(input),
  });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json();
}

export async function deleteModelSettings(): Promise<void> {
  const response = await fetch("/api/v1/model-settings", {method: "DELETE"});
  if (!response.ok) throw new Error(`delete model settings failed: ${response.status}`);
}

export type ModelProbeInput = {
  base_url: string;
  api_key: string;
  primary_model: string;
  fallback_model: string;
};

export async function listAvailableModels(
  input: ModelProbeInput,
): Promise<string[]> {
  const response = await fetch("/api/v1/model-settings/models", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(input),
  });
  if (!response.ok) throw new Error(await responseError(response));
  return response.json();
}

export async function testModelSettings(
  input: ModelProbeInput,
): Promise<ModelTestResult> {
  const response = await fetch("/api/v1/model-settings/test", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(input),
  });
  if (!response.ok) throw new Error(await responseError(response));
  return response.json();
}

async function responseError(response: Response): Promise<string> {
  const text = await response.text();
  try {
    const payload = JSON.parse(text) as {detail?: string};
    return payload.detail ?? text;
  } catch {
    return text || `request failed: ${response.status}`;
  }
}

export async function askStream(
  question: string,
  conversationId: string | null,
  model: string,
  onStatus: (label: string) => void,
  onDelta: (text: string) => void,
): Promise<AskResponse> {
  const response = await fetch("/api/v1/ask/stream", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      question,
      top_k: 5,
      conversation_id: conversationId,
      model: model || null,
    }),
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
      } else if (parsed.event === "delta") {
        const data = parsed.data as {text?: string};
        if (data.text) onDelta(data.text);
      } else if (parsed.event === "done") {
        const data = parsed.data as {result: AskResponse};
        result = data.result;
      } else if (parsed.event === "error") {
        const data = parsed.data as {message?: string; code?: string};
        if (data.code === "MODEL_NOT_CONFIGURED") {
          throw new ModelSettingsRequiredError(
            data.message ?? "请先配置模型 API Key",
          );
        }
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

export async function getConversations(): Promise<ConversationSummary[]> {
  const response = await fetch("/api/v1/conversations");
  if (!response.ok) throw new Error(`conversations failed: ${response.status}`);
  return response.json();
}

export async function createConversation(
  title = "新对话",
): Promise<ConversationDetail> {
  const response = await fetch("/api/v1/conversations", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({title}),
  });
  if (!response.ok) throw new Error(`create conversation failed: ${response.status}`);
  return response.json();
}

export async function getConversation(
  conversationId: string,
): Promise<ConversationDetail> {
  const response = await fetch(`/api/v1/conversations/${conversationId}`);
  if (!response.ok) throw new Error(`get conversation failed: ${response.status}`);
  return response.json();
}

export async function deleteConversation(conversationId: string): Promise<void> {
  const response = await fetch(`/api/v1/conversations/${conversationId}`, {
    method: "DELETE",
  });
  if (!response.ok) throw new Error(`delete conversation failed: ${response.status}`);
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
