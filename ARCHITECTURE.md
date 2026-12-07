# FinCite Architecture

## Overview

FinCite is a source-grounded financial-report question answering system for
Midea Group's 2022—2025 annual reports.

```mermaid
flowchart LR
  U["React workspace"] --> API["FastAPI"]
  API --> Q["Query router"]
  Q -->|single metric or comparison| M["MySQL metric catalog"]
  Q -->|share or contribution| C["Decimal calculation"]
  Q -->|text question| R["Hybrid retrieval<br/>BM25 + BGE"]
  R --> DB["MySQL chunks and embeddings"]
  M --> E["Evidence registry"]
  C --> E
  R --> E
  E --> L["qwen3.8-max"]
  L -->|failure| F["deepseek-v4.1-flash"]
  L --> V["Claim and citation validator"]
  F --> V
  V --> API
  API --> U
  U --> P["PDF.js viewer"]
  P --> PDF["PDF endpoint<br/>D-drive source files"]
```

## Persistence

MySQL database `fincite` is the persistent source of truth:

- companies
- reports
- pages
- chunks
- chunk embeddings
- metrics
- index runs
- conversations, messages and claims

The current corpus contains four annual reports, 1,139 pages, 3,186 chunks,
3,186 dense vectors and 46 structured metrics.

## Retrieval

- Chinese BM25 uses deterministic character bigrams and ASCII terms.
- Dense retrieval uses `BAAI/bge-small-zh-v1.5` with normalized 512-dimensional
  vectors stored as float32 binary in MySQL.
- Hybrid scores combine normalized BM25 and dense scores with `alpha=0.5`.
- Years are hard metadata filters.
- Top evidence can be expanded with adjacent pages for continuation tables.

## Answer Contract

The model never authors page numbers.

1. Retrieval assigns request-scoped evidence IDs such as `E1`.
2. The model returns claims with evidence IDs and numeric values.
3. The validator checks evidence-ID membership and numeric grounding.
4. Citations are rendered from chunk metadata.
5. Calculated values are produced by deterministic Decimal tools.

Metric, share, contribution and decomposition questions bypass model arithmetic.
Next-year revenue forecast is a separate deterministic module with
`status=forecast` and `value_kind=forecast`.

## Generation

The generation endpoint is OpenAI-compatible:

```text
QWEN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_PRIMARY_MODEL=qwen3.8-max
QWEN_FALLBACK_MODEL=deepseek-v4.1-flash
```

If the primary model fails, the fallback model is attempted. Empty or invalid
JSON triggers one retry without `response_format`.

## Frontend

- React + Vite.
- Answers, claim-to-evidence links and metric charts.
- PDF.js is lazy-loaded only when an evidence page is opened.
- PDF text-layer matching produces evidence-region highlights.
- If text matching fails, the correct page and source excerpt remain available.
- Conversation history is loaded from MySQL and short follow-ups inherit the
  previous question's year and subject.
- SSE emits heartbeat status events, answer `delta` events and a validated
  `done` payload.
- Per-session model credentials are encrypted with AES-GCM before MySQL storage.
  The generation gateway resolves the current session key before the optional
  server environment fallback.

## Deployment

- Multi-stage Dockerfile builds the React application and Python runtime.
- Compose connects to host MySQL and mounts D-drive data/model directories.
- `/health` is a liveness check.
- `/api/v1/ready` validates the corpus, index and model configuration.

## Key Trade-offs

- No distributed vector database: the current corpus is small enough for
  in-memory NumPy search.
- Structured metrics are separate from text retrieval to prevent unit and
  accounting-scope confusion.
- Incompatible product cohorts are modeled separately instead of producing a
  misleading trend.
