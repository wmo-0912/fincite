import {lazy, Suspense, useEffect, useMemo, useRef, useState} from "react";
import {
  type AskResponse,
  type AskSource,
  type ConversationMessage,
  type ConversationSummary,
  type DocumentInfo,
  type ModelSettings,
  type ReadyResponse,
  ModelSettingsRequiredError,
  askStream,
  createConversation,
  deleteConversation,
  getConversation,
  getConversations,
  getDocuments,
  getModelSettings,
  getReady,
  listAvailableModels,
} from "./api";

const PdfEvidenceViewer = lazy(() => import("./PdfEvidenceViewer"));
const MetricChart = lazy(() => import("./MetricChart"));
const ForecastCard = lazy(() => import("./ForecastCard"));
const ModelSettingsDialog = lazy(() => import("./ModelSettingsDialog"));

type ConversationRound = {
  id: string;
  question: string;
  answer: AskResponse;
};

const EXAMPLES = [
  "比较2022—2025年营业收入和同比变化",
  "2024年年报如何描述研发投入的变化？",
  "2025年归母净利润是多少",
  "年报是否披露了公司2030年营业收入目标？",
];

const METRICS = [
  ["营业收入", "比较2022—2025年营业收入"],
  ["归母净利润", "比较2022—2025年归母净利润"],
  ["研发投入", "2024年年报如何描述研发投入的变化？"],
  ["经营现金流", "比较2022—2025年经营现金流"],
  ["海外收入", "比较2022—2025年海外收入"],
  ["每10股派息", "比较2022—2025年每10股派息"],
];

export default function App() {
  const initialQuestion =
    new URLSearchParams(window.location.search).get("q") ?? EXAMPLES[0];
  const [question, setQuestion] = useState(initialQuestion);
  const [rounds, setRounds] = useState<ConversationRound[]>([]);
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState("准备就绪");
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState<ReadyResponse | null>(null);
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [selectedSource, setSelectedSource] = useState<AskSource | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [activeRoundId, setActiveRoundId] = useState<string | null>(null);
  const [streamedText, setStreamedText] = useState("");
  const [modelSettings, setModelSettings] = useState<ModelSettings | null>(null);
  const [availableModels, setAvailableModels] = useState<string[]>([]);
  const [selectedModel, setSelectedModel] = useState("");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const autoAsked = useRef(false);
  const modelFetchSequence = useRef(0);
  const answerAreaRef = useRef<HTMLDivElement | null>(null);
  const stickToBottom = useRef(true);
  const [showJumpToLatest, setShowJumpToLatest] = useState(false);

  useEffect(() => {
    Promise.all([
      getReady(),
      getDocuments(),
      getConversations(),
      getModelSettings(),
    ])
      .then(([readyData, documentData, conversationData, settingsData]) => {
        setReady(readyData);
        setDocuments(documentData);
        setConversations(conversationData);
        setModelSettings(settingsData);
      })
      .catch((reason: Error) => setError(reason.message));
  }, []);

  useEffect(() => {
    if (stickToBottom.current) {
      requestAnimationFrame(() => scrollToLatest("auto"));
    }
  }, [rounds, loading, streamedText]);

  useEffect(() => {
    if (!modelSettings) return;
    void refreshAvailableModels(modelSettings);
  }, [modelSettings]);

  useEffect(() => {
    const linkedQuestion = new URLSearchParams(window.location.search).get("q");
    if (linkedQuestion && !autoAsked.current) {
      autoAsked.current = true;
      void submit(linkedQuestion);
    }
  }, []);

  const activeAnswer = useMemo(() => {
    const active = rounds.find((round) => round.id === activeRoundId);
    return active?.answer ?? rounds.at(-1)?.answer ?? null;
  }, [rounds, activeRoundId]);

  async function submit(nextQuestion = question) {
    const trimmed = nextQuestion.trim();
    if (!trimmed || loading) return;
    setQuestion(trimmed);
    setLoading(true);
    setError(null);
    setStreamedText("");
    setStatus("正在提交问题");
    stickToBottom.current = true;
    setShowJumpToLatest(false);
    let createdConversationId: string | null = null;
    try {
      let activeConversationId = conversationId;
      if (!activeConversationId) {
        const created = await createConversation(trimmed.slice(0, 80));
        activeConversationId = created.id;
        createdConversationId = created.id;
        setConversationId(created.id);
      }
      const result = await askStream(
        trimmed,
        activeConversationId,
        selectedModel,
        setStatus,
        (text) => setStreamedText((current) => current + text),
      );
      const roundId = result.request_id || `${Date.now()}`;
      setRounds((current) => [
        ...current,
        {id: roundId, question: trimmed, answer: result},
      ]);
      setActiveRoundId(roundId);
      setConversationId(result.conversation_id ?? activeConversationId);
      setStatus(result.status === "refused" ? "证据不足，已拒答" : "证据校验完成");
      if (result.sources.length) setSelectedSource(result.sources[0]);
      setConversations(await getConversations());
    } catch (reason) {
      if (reason instanceof ModelSettingsRequiredError) {
        if (createdConversationId) {
          await deleteConversation(createdConversationId);
          setConversationId(null);
        }
        setError(null);
        setStatus("请配置模型 API Key");
        setSettingsOpen(true);
      } else {
        setError(reason instanceof Error ? reason.message : String(reason));
        setStatus("请求失败");
      }
    } finally {
      setLoading(false);
      setStreamedText("");
    }
  }

  function startNewConversation() {
    setConversationId(null);
    setRounds([]);
    setActiveRoundId(null);
    setSelectedSource(null);
    setStreamedText("");
    setError(null);
    setStatus("准备新对话");
    stickToBottom.current = true;
    setShowJumpToLatest(false);
  }

  async function openConversation(id: string) {
    try {
      const detail = await getConversation(id);
      const restoredRounds = buildRounds(detail.messages);
      setConversationId(id);
      stickToBottom.current = true;
      setShowJumpToLatest(false);
      setRounds(restoredRounds);
      setQuestion("");
      const latestRound = restoredRounds.at(-1);
      setActiveRoundId(latestRound?.id ?? null);
      setSelectedSource(latestRound?.answer.sources[0] ?? null);
      setStatus(restoredRounds.length ? "已恢复全部历史对话" : "新对话");
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function removeConversation(id: string) {
    await deleteConversation(id);
    setConversations(await getConversations());
    if (conversationId === id) startNewConversation();
  }

  function selectRoundSource(roundId: string, source: AskSource) {
    setActiveRoundId(roundId);
    setSelectedSource(source);
  }

  function scrollToLatest(behavior: ScrollBehavior = "smooth") {
    const container = answerAreaRef.current;
    if (!container) return;
    container.scrollTo({top: container.scrollHeight, behavior});
    stickToBottom.current = true;
    setShowJumpToLatest(false);
  }

  function handleAnswerScroll() {
    const container = answerAreaRef.current;
    if (!container) return;
    const distance = container.scrollHeight - container.scrollTop - container.clientHeight;
    const atBottom = distance < 100;
    stickToBottom.current = atBottom;
    setShowJumpToLatest(!atBottom);
  }

  async function refreshAvailableModels(settings: ModelSettings) {
    const sequence = ++modelFetchSequence.current;
    const configuredModels = uniqueModels(
      settings.primary_model,
      settings.fallback_model,
    );
    setAvailableModels(configuredModels);
    setSelectedModel((current) =>
      configuredModels.includes(current)
        ? current
        : settings.primary_model || configuredModels[0] || "",
    );
    if (!settings.configured) return;

    try {
      const discovered = await listAvailableModels({
        base_url: "",
        api_key: "",
        primary_model: "",
        fallback_model: "",
      });
      if (sequence !== modelFetchSequence.current) return;
      const options = uniqueModels(
        settings.primary_model,
        settings.fallback_model,
        ...discovered,
      );
      setAvailableModels(options);
      setSelectedModel((current) =>
        options.includes(current)
          ? current
          : settings.primary_model || options[0] || "",
      );
    } catch {
      // Keep the configured primary/fallback choices when discovery is unavailable.
    }
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">FINANCIAL EVIDENCE RAG</p>
          <h1>FinCite</h1>
        </div>
        <div className="scope">
          <span className="company-dot" />
          美的集团 000333
          <span className="scope-years">2022—2025</span>
        </div>
        <div className={`ready-pill ${ready?.status ?? "unknown"}`}>
          {ready?.status === "ready" ? "系统就绪" : ready?.status ?? "检查中"}
        </div>
        <button
          className={
            modelSettings?.configured
              ? "settings-trigger configured"
              : "settings-trigger"
          }
          onClick={() => setSettingsOpen(true)}
        >
          模型设置
        </button>
      </header>

      <section className="workspace">
        <aside className="library-panel">
          <div className="panel-heading">
            <span>历史对话</span>
            <button className="new-conversation" onClick={startNewConversation}>
              + 新建
            </button>
          </div>
          <div className="history-list">
            {conversations.slice(0, 6).map((conversation) => (
              <div
                key={conversation.id}
                className={
                  conversation.id === conversationId
                    ? "history-item active"
                    : "history-item"
                }
              >
                <button onClick={() => void openConversation(conversation.id)}>
                  {conversation.title}
                </button>
                <button
                  className="history-delete"
                  aria-label="删除对话"
                  onClick={() => void removeConversation(conversation.id)}
                >
                  ×
                </button>
              </div>
            ))}
            {!conversations.length ? (
              <p className="empty-copy">提问后会自动保存到 MySQL。</p>
            ) : null}
          </div>
          <div className="panel-heading">
            <span>资料库</span>
            <strong>{documents.length} 份年报</strong>
          </div>
          <div className="document-list">
            {documents.map((document) => (
              <a
                key={document.document_id}
                href={document.pdf_url}
                target="_blank"
                rel="noreferrer"
                className="document-card"
              >
                <span>{document.report_year}</span>
                <div>
                  <strong>年度报告全文</strong>
                  <small>{document.page_count} 页 · {document.quality_status}</small>
                </div>
              </a>
            ))}
          </div>
          <div className="panel-heading metric-heading">
            <span>快捷分析</span>
          </div>
          <div className="metric-grid">
            {METRICS.map(([label, query]) => (
              <button key={label} onClick={() => submit(query)}>
                {label}
              </button>
            ))}
          </div>
          {ready?.reasons.length ? (
            <div className="warning-box">
              <strong>运行提示</strong>
              {ready.reasons.map((reason) => <p key={reason}>{reason}</p>)}
            </div>
          ) : null}
        </aside>

        <section className="conversation-panel">
          <div className="conversation-heading">
            <div>
              <p className="eyebrow">TRACEABLE ANALYST</p>
              <h2>从年报提问，到原文核对</h2>
            </div>
            <span className="status-text">{status}</span>
          </div>

          <div className="example-row">
            {EXAMPLES.slice(0, 3).map((example) => (
              <button key={example} onClick={() => submit(example)}>
                {example}
              </button>
            ))}
          </div>

          <div
            className="answer-area"
            ref={answerAreaRef}
            onScroll={handleAnswerScroll}
          >
            {error ? <div className="error-card">{error}</div> : null}
            {rounds.map((round, index) => (
              <section
                key={round.id}
                className={
                  round.id === activeRoundId
                    ? "conversation-round active"
                    : "conversation-round"
                }
              >
                <div className="user-bubble">
                  <span>第 {index + 1} 轮</span>
                  <p>{round.question}</p>
                </div>
                <AnswerCard
                  answer={round.answer}
                  onSelectSource={(source) =>
                    selectRoundSource(round.id, source)
                  }
                />
                {round.answer.metric_series ? (
                  <Suspense
                    fallback={
                      <div className="metric-chart-loading">
                        正在生成指标图…
                      </div>
                    }
                  >
                    <MetricChart
                      answer={round.answer}
                      onSelectSource={(source) =>
                        selectRoundSource(round.id, source)
                      }
                    />
                  </Suspense>
                ) : null}
                {round.answer.forecast ? (
                  <Suspense
                    fallback={
                      <div className="metric-chart-loading">
                        正在加载预测明细…
                      </div>
                    }
                  >
                    <ForecastCard
                      answer={round.answer}
                      onSelectSource={(source) =>
                        selectRoundSource(round.id, source)
                      }
                    />
                  </Suspense>
                ) : null}
              </section>
            ))}
            {loading ? (
              <LoadingState status={status} streamedText={streamedText} />
            ) : null}
            {!rounds.length && !loading && !error ? (
              <WelcomeState />
            ) : null}
          </div>

          {showJumpToLatest ? (
            <button
              className="jump-to-latest"
              onClick={() => scrollToLatest("smooth")}
            >
              回到最新
            </button>
          ) : null}

          <form
            className="composer"
            onSubmit={(event) => {
              event.preventDefault();
              void submit();
            }}
          >
            <textarea
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="询问美的集团年报中的财务指标、业务表现或管理层解释…"
              rows={3}
            />
            <div className="composer-footer">
              <div className="composer-context">
                <label className="composer-model-picker">
                  <span>回答模型</span>
                  <select
                    value={selectedModel}
                    disabled={!availableModels.length || loading}
                    onChange={(event) => setSelectedModel(event.target.value)}
                  >
                    {availableModels.length ? (
                      availableModels.map((model) => (
                        <option key={model} value={model}>{model}</option>
                      ))
                    ) : (
                      <option value="">请先配置模型</option>
                    )}
                  </select>
                </label>
                <span className="composer-note">
                  回答仅基于 2022—2025 年年报，不构成投资建议
                </span>
              </div>
              <button type="submit" disabled={loading || !question.trim()}>
                {loading ? "分析中" : "提问"}
              </button>
            </div>
          </form>
        </section>

        <aside className="evidence-panel">
          <div className="panel-heading">
            <span>证据与原文</span>
            <strong>{activeAnswer?.sources.length ?? 0} 处引用</strong>
          </div>
          <div className="source-list">
            {activeAnswer?.sources.map((source) => (
              <button
                key={source.evidence_id}
                className={selectedSource?.evidence_id === source.evidence_id ? "active" : ""}
                onClick={() => setSelectedSource(source)}
              >
                <span>{source.evidence_id}</span>
                <div>
                  <strong>{source.year} 年报</strong>
                  <small>
                    PDF 第 {source.pdf_page} 页
                    {source.reported_page ? ` · 正文第 ${source.reported_page} 页` : ""}
                  </small>
                  <p className="source-snippet">
                    {source.snippet.replace(/\s+/g, " ").slice(0, 150)}
                  </p>
                </div>
              </button>
            ))}
            {!activeAnswer?.sources.length ? (
              <p className="empty-copy">选择一轮回答后，这里会列出该轮真实引用。</p>
            ) : null}
          </div>

          {selectedSource ? (
            <div className="pdf-preview">
              <div className="pdf-preview-heading">
                <div>
                  <strong>{selectedSource.source_label}</strong>
                  <small>{selectedSource.section ?? "章节未识别"}</small>
                </div>
                <a href={selectedSource.pdf_url} target="_blank" rel="noreferrer">
                  新窗口打开
                </a>
              </div>
              <Suspense
                fallback={<div className="pdf-loading">正在加载 PDF 阅读器…</div>}
              >
                <PdfEvidenceViewer
                  url={selectedSource.pdf_url}
                  initialPage={selectedSource.pdf_page}
                  snippet={selectedSource.snippet}
                />
              </Suspense>
            </div>
          ) : (
            <div className="evidence-placeholder">
              <span>E</span>
              <p>引用页码由 MySQL chunk 元数据生成，模型不能自行编造。</p>
            </div>
          )}
        </aside>
      </section>
      <Suspense fallback={null}>
        <ModelSettingsDialog
          open={settingsOpen}
          initial={modelSettings}
          onClose={() => setSettingsOpen(false)}
          onChanged={setModelSettings}
        />
      </Suspense>
    </main>
  );
}

function AnswerCard({
  answer,
  onSelectSource,
}: {
  answer: AskResponse;
  onSelectSource: (source: AskSource) => void;
}) {
  return (
    <article className={`answer-card ${answer.status}`}>
      <div className="answer-meta">
        <span>{routeLabel(answer)}</span>
        {answer.status === "partial" ? <span>部分回答</span> : null}
        <span>{answer.retrieval_mode}</span>
        <span>{answer.model}</span>
        <span>{answer.latency_ms} ms</span>
      </div>
      <p className="answer-copy">{answer.answer}</p>
      {answer.claims.length ? (
        <div className="claim-list">
          {answer.claims.map((claim) => (
            <div key={claim.claim_id} className="claim-row">
              <span>{claim.claim_id}</span>
              <p>{claim.text}</p>
              <div>
                {claim.evidence_ids.map((evidenceId) => {
                  const source = answer.sources.find(
                    (item) => item.evidence_id === evidenceId,
                  );
                  return (
                    <button
                      key={evidenceId}
                      disabled={!source}
                      onClick={() => source && onSelectSource(source)}
                    >
                      {evidenceId}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      ) : null}
      <footer>
        基于当前收录年报生成。引用合法不等于投资建议。
      </footer>
    </article>
  );
}

function WelcomeState() {
  return (
    <div className="welcome-card">
      <p className="eyebrow">HOW IT WORKS</p>
      <h3>先检索证据，再生成答案</h3>
      <div className="flow-grid">
        <div><span>01</span>BM25 + BGE 混合检索</div>
        <div><span>02</span>MySQL 指标与页码绑定</div>
        <div><span>03</span>千问双模型结构化输出</div>
        <div><span>04</span>证据 ID 与数字校验</div>
      </div>
    </div>
  );
}

function buildRounds(messages: ConversationMessage[]): ConversationRound[] {
  const rounds: ConversationRound[] = [];
  let pendingQuestion: ConversationMessage | null = null;
  for (const message of messages) {
    if (message.role === "user") {
      pendingQuestion = message;
      continue;
    }
    if (message.role !== "assistant" || !pendingQuestion) continue;
    const stored = message.metadata as unknown as AskResponse;
    if (stored && typeof stored.answer === "string") {
      rounds.push({
        id: pendingQuestion.id,
        question: pendingQuestion.content,
        answer: stored,
      });
    }
    pendingQuestion = null;
  }
  return rounds;
}

function routeLabel(answer: AskResponse): string {
  if (answer.route === "revenue_forecast") return "营收预测";
  if (answer.route === "metric_decomposition") return "贡献分解";
  if (answer.route === "metric_contribution") return "贡献分析";
  if (answer.route === "metric_share") return "占比计算";
  if (answer.route.startsWith("metric")) return "确定性指标";
  if (answer.route === "general") return "证据问答";
  if (answer.refused) return "拒答";
  return answer.route;
}

function uniqueModels(...values: string[]): string[] {
  return [...new Set(values.map((value) => value.trim()).filter(Boolean))];
}

function LoadingState({
  status,
  streamedText,
}: {
  status: string;
  streamedText: string;
}) {
  return (
    <div className="loading-card">
      <span className="pulse" />
      <div>
        <strong>{status}</strong>
        <p>正在检查年报证据、模型输出和引用。</p>
        {streamedText ? <p className="stream-preview">{streamedText}</p> : null}
      </div>
    </div>
  );
}
