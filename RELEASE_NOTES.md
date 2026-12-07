# Release Notes

## v1.4.3-rc

### Included

- Reworked the README around a complete fresh-clone quick start.
- Added verified Windows setup commands for MySQL, Python, Node.js, report
  ingestion, index building and local startup.
- Added a tracked public Midea report manifest so downloaded PDFs and generated
  artifacts remain out of Git while the data pipeline stays reproducible.
- Documented model configuration, per-question model selection, development
  mode, Docker prerequisites and common troubleshooting steps.
- Removed broken local-only documentation links and corrected the persistence
  description from SQLite to MySQL.

## v1.4.2-rc

### Included

- Added a model selector directly below the main question composer.
- The selector combines the configured primary/fallback models with model IDs
  discovered from the active OpenAI-compatible platform.
- Each question can use a different available model without changing the saved
  default configuration.
- The selected model is sent through the SSE API and configured fallback logic
  remains active.

## v1.4.1-rc

### Included

- Loaded platform models are now shown in explicit primary and fallback
  drop-down selectors instead of browser-dependent datalist suggestions.
- Either model selector can switch to manual input for providers that do not
  expose a complete or usable model list.
- Changing the Base URL or API Key clears stale model choices.

## v1.4.0-rc

### Included

- Any OpenAI-compatible model platform can be configured from the web UI.
- Editable platform name, Base URL, API Key, primary model and fallback model.
- Model list discovery through the configured platform's `/models` endpoint.
- Encrypted, session-scoped model settings remain in MySQL.
- Endpoint validation blocks unsafe schemes, embedded credentials, fragments
  and private-network targets by default.
- Model-list and connection tests use unsaved form values, with actionable 422
  errors instead of Internal Server Error responses.

### Validation

- Generic-platform and endpoint-validation regression tests pass.
- Ruff and TypeScript/Vite builds pass.

## v1.3.1-rc

### Included

- Four Midea annual reports, 2022—2025.
- 1,139 source pages and 3,186 page-bound chunks.
- MySQL persistence for reports, pages, chunks, metrics and embeddings.
- BM25 + BGE hybrid retrieval.
- 46 structured metrics, including regions, product cohorts and dividends.
- Share, contribution and multi-business decomposition calculations.
- Qwen primary/fallback model gateway.
- Structured claims, evidence validation and refusal.
- React workspace, metric charts and PDF.js highlighting.
- MySQL-backed conversation memory and history sidebar.
- Full multi-round transcript restoration for saved conversations.
- SSE heartbeat and incremental answer output.
- Fixed-height chat transcript with independent scrolling and jump-to-latest.
- Deterministic next-year revenue forecasting with explicit forecast metadata
  and conservative/base/optimistic scenarios.
- Natural-language forecast routing for phrases such as “帮我预测2026年的收入”.
- More visible typewriter streaming at 3 characters per 40 ms, configurable via
  `STREAM_CHUNK_CHARS` and `STREAM_DELAY_MS`.
- Web model settings for session-scoped Qwen API keys and editable primary/fallback
  model IDs, with encrypted MySQL persistence.
- Automatic model-settings dialog when an open-ended question requires an
  unconfigured API key.
- Dockerfile and Docker Compose.
- Automated metric, refusal and text evaluations.

### Validation

- 71 automated tests.
- Ruff and TypeScript/Vite builds pass.
- Local API readiness is `ready`.

### Known Limitations

- Source PDFs currently come from a public announcement attachment mirror;
  canonical CNINFO static links still need to be recorded.
- Product cohorts changed between 2023 and 2024 and are intentionally separated.
- The collection contains paraphrased regression questions; it is not yet a
  fully independent 80-question human-authored gold set.
- PDF highlighting is text-region based and may fall back to page-only citation.
- Actual Docker image build and cloud deployment are not yet validated.
- qwen3.8-max can be slow; production requires strict timeouts and budgets.

### Before Public Release

- Rotate any exposed API key.
- Fill canonical source URLs and complete manual data review.
- Run the full release checklist.
- Record final model versions and evaluation snapshots.
- Choose and add a license explicitly.
