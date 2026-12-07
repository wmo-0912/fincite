# FinCite

## 美的集团年报可追溯问答与跨年指标分析系统

FinCite 是一个面向个人投研学习、课程展示和软件工程实习作品集的财报 RAG 项目。系统收录美的集团（股票代码 `000333`）2022—2025 年四份年度报告，回答单年事实、表格指标、跨年趋势和经营解释类问题，并把每个事实结论绑定到可核验的年报页面与原文片段。

项目的目标不是做一个“会聊天的 PDF”，而是建立一个证据优先的财报分析系统：

- 回答中的事实必须引用本次实际检索到的证据。
- 页码由程序根据证据渲染，不允许生成模型自由编写。
- 计算类指标由确定性计算器完成，并同时引用操作数来源。
- 当前语料无法支持结论时，明确拒答并说明检索范围。
- 所有检索、引用和跨年分析能力都通过固定评测集复现。

> 本项目只用于技术学习与研究辅助，不构成投资建议。年报解释以公司正式披露文件为准。

## 项目基线

本项目以 [TheSKY-3/maotai-annual-report-rag](https://github.com/TheSKY-3/maotai-annual-report-rag) 为工程参考，参考快照为 `6b90cb1c2ccba827ba4c83a2b9f96afc61d28087`。保留其“页内切块、混合检索、页级出处、拒答、评测、API 与 React 前端”的成熟思路，但重新定义美的集团的语料、指标、问题集、数据契约和验收标准。

与原项目相比，本项目优先完成以下工程升级：

1. 将公司和年份从硬编码逻辑中抽离为实体配置。
2. 将文本问答与结构化指标查询分开。
3. 使用证据 ID 和 claim 级校验闭环引用、数字和计算。
4. 为年报入库建立可审计 manifest、校验和与幂等重建机制。
5. 建立覆盖检索、答案、拒答和跨年指标的可重复评测。

## 固定范围

| 项目 | MVP 决策 |
| --- | --- |
| 公司 | 美的集团，`000333` |
| 语料 | 2022、2023、2024、2025 年年度报告全文 |
| 核心问题 | 单年事实、表格取数、跨年比较、原因解释、无答案问题 |
| 用户入口 | React Web + FastAPI |
| 引用粒度 | 页面 + 原文/表格区域 |
| 计算方式 | Python `Decimal` 确定性计算 |
| 检索 | BGE 向量 + BM25 混合检索 |
| 存储 | 文件索引 + SQLite（会话、指标与评测元数据） |

## 文档导航

| 文档 | 内容 |
| --- | --- |
| [docs/README.md](docs/README.md) | 文档总索引、阅读顺序和文档状态 |
| [docs/00-project-charter.md](docs/00-project-charter.md) | 项目使命、边界、角色和成功标准 |
| [docs/01-product-requirements.md](docs/01-product-requirements.md) | 用户故事、功能需求和非功能需求 |
| [docs/02-scope-and-acceptance.md](docs/02-scope-and-acceptance.md) | MVP 范围、验收标准和 Definition of Done |
| [docs/03-system-architecture.md](docs/03-system-architecture.md) | 离线入库与在线问答架构 |
| [docs/04-data-and-ingestion.md](docs/04-data-and-ingestion.md) | 年报获取、解析、切块和质量门禁 |
| [docs/05-rag-and-answer-design.md](docs/05-rag-and-answer-design.md) | 检索、重排、结构化答案、引用、计算和拒答 |
| [docs/06-api-contract.md](docs/06-api-contract.md) | REST、SSE、请求响应和错误码 |
| [docs/07-data-model-and-schema.md](docs/07-data-model-and-schema.md) | 文档、页面、证据、指标、会话和评测数据模型 |
| [docs/08-frontend-ux.md](docs/08-frontend-ux.md) | 页面结构、交互和状态设计 |
| [docs/09-evaluation.md](docs/09-evaluation.md) | 黄金集、指标、实验与发布门槛 |
| [docs/10-testing-and-quality.md](docs/10-testing-and-quality.md) | 测试分层、关键用例和 CI |
| [docs/11-security-and-observability.md](docs/11-security-and-observability.md) | 安全、日志、指标和成本治理 |
| [docs/12-deployment-and-operations.md](docs/12-deployment-and-operations.md) | 本地、演示和线上部署 |
| [docs/13-delivery-plan.md](docs/13-delivery-plan.md) | 四周交付计划与里程碑 |
| [docs/14-demo-and-interview.md](docs/14-demo-and-interview.md) | 演示脚本、面试讲法和简历表达 |
| [docs/15-risk-register.md](docs/15-risk-register.md) | 风险登记、触发条件与缓解措施 |
| [docs/16-repository-and-conventions.md](docs/16-repository-and-conventions.md) | 目录、分支、提交、评审和数据规范 |
| [docs/17-backlog.md](docs/17-backlog.md) | P0/P1/P2 需求池和扩展方向 |
| [docs/18-glossary-and-sources.md](docs/18-glossary-and-sources.md) | 财务与 RAG 术语、官方资料渠道 |
| [docs/adr](docs/adr/README.md) | 关键架构决策记录 |
| [docs/templates](docs/templates/README.md) | Manifest、评测题、实验、周报和发布模板 |

公开仓库中可直接阅读的文档：

- [系统架构](ARCHITECTURE.md)
- [评测汇总](EVALUATION.md)
- [安全说明](SECURITY.md)
- [发布说明](RELEASE_NOTES.md)
- [收入预测说明](FORECAST.md)
- [网页模型设置](MODEL_SETTINGS.md)

## MVP 完成标准

必须同时满足以下条件，才可以称为“MVP 已完成”：

- 四份美的集团年报完成入库，文件和页面校验均通过。
- 单年事实题能返回正确原文、年份和页码。
- 跨年指标题能返回逐年值、来源页和确定性计算结果。
- 所有 API 输出中的引用都可追溯到本次检索证据。
- 无答案题和语料外公司问题能够正确拒答。
- 黄金集评测脚本可重复执行，并生成带配置快照的结果文件。
- 前端支持对话、证据卡、PDF 定位和高亮。
- 全新环境可通过文档中的命令启动。
- 核心不变量具备自动化测试，CI 不依赖付费模型即可运行。

具体量化门槛见 [docs/02-scope-and-acceptance.md](docs/02-scope-and-acceptance.md) 和 [docs/09-evaluation.md](docs/09-evaluation.md)。

## 当前状态

| 阶段 | 状态 |
| --- | --- |
| 项目定位与文档 | 已完成 |
| 年报 manifest | 待填写并核验官方来源 |
| 领域骨架 | 已完成：页内切块、证据注册、引用校验、Decimal 计算 |
| API 基线 | 已完成：健康检查、就绪检查、指标计算 |
| 数据管线 | 已完成首版：4 份年报、1,139 页、3,186 个页内 chunk |
| MySQL 持久化 | 已完成：报告、页面、chunk、指标、向量和索引运行记录 |
| 检索 | 已完成 BM25 + BGE 向量混合检索 |
| 指标分析 | 已完成 46 个指标及同比、地区、产品口径和分红证据 |
| 问答生成 | 已完成 OpenAI 兼容平台双模型、claim 校验与拒答；默认实测 qwen3.8-max |
| 前端 | 已完成 React 问答、PDF.js 页码定位与高亮、跨年柱状图和来源联动 |
| 会话记忆 | 已完成 MySQL 持久化、历史侧栏和追问上下文继承 |
| 评测 | 已完成 80 条混合回归矩阵；独立人工黄金题仍需扩展 |
| 部署与演示 | 待完成 |

文档中的指标是工程目标，不代表系统已经取得该成绩。所有最终简历数字必须来自实际运行结果。

## 本地开发

开发文档保存在本机 `docs/`，根据仓库策略不进入 Git。运行环境：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe scripts\init_db.py
.\.venv\Scripts\python.exe scripts\import_to_mysql.py --manifest data\manifests\midea_000333_reports.json
.\.venv\Scripts\python.exe scripts\download_embedding_model.py
.\.venv\Scripts\python.exe scripts\build_dense_index.py
.\.venv\Scripts\python.exe scripts\build_metrics.py
.\.venv\Scripts\python.exe -m pytest
cd web
npm ci
npm run build
cd ..
.\.venv\Scripts\python.exe -m uvicorn fincite.api.app:app --reload
```

当前可访问：

- `GET /health`
- `GET /api/v1/ready`
- `POST /api/v1/ask`
- `POST /api/v1/ask/stream`
- `POST /api/v1/search`
- `POST /api/v1/metrics/query`
- `POST /api/v1/metrics/calculate`
- `GET /api/v1/documents`
- `GET /api/v1/documents/{document_id}/pdf`
- `GET /api/v1/model-settings`
- `PUT /api/v1/model-settings`
- `DELETE /api/v1/model-settings`
- `POST /api/v1/model-settings/models`
- `POST /api/v1/model-settings/test`
- `POST /api/v1/conversations`
- `GET /api/v1/conversations`
- `GET /api/v1/conversations/{id}`
- `DELETE /api/v1/conversations/{id}`

持久化使用本机 MySQL `fincite` 数据库。原始 PDF、模型、pip 缓存和临时文件位于
`D:\project\fincite`，不写入 C 盘用户缓存或仓库历史。

生成模型使用 OpenAI 兼容接口。服务端可通过 `.env` 配置默认平台：

```text
QWEN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_API_KEY=your-api-key
QWEN_PRIMARY_MODEL=qwen3.8-max
QWEN_FALLBACK_MODEL=deepseek-v4.1-flash
```

主模型调用失败时自动尝试备用模型。若平台实际模型 ID 与本配置不同，只需修改
`QWEN_PRIMARY_MODEL` 和 `QWEN_FALLBACK_MODEL`，无需改动代码。

网页右上角“模型设置”支持任意 OpenAI 兼容平台。用户可以填写平台名称、Base URL、
API Key，并通过平台 `/models` 接口读取模型列表后选择主模型和备用模型。列表读取和
连接测试直接使用表单中的值，无需先保存。用户 Key 使用 AES-GCM 加密保存到 MySQL，
只按当前 HttpOnly 会话读取；浏览器和 API 不会收到已保存的明文 Key。环境变量配置
仅作为可选的服务端默认值。

配置完成后，提问框下方会显示“回答模型”下拉框。用户可以在每次提问前切换平台返回
的其他模型；后端优先调用所选模型，并在调用失败时尝试已保存的备用模型。

公网平台必须使用 HTTPS。私有地址和本地 Ollama 等端点默认禁用；仅在本机开发时，
可在被忽略的 `.env` 中设置 `ALLOW_PRIVATE_MODEL_ENDPOINTS=true`。

未配置 Key 时提交开放式问题，系统会发送 `MODEL_NOT_CONFIGURED`，网页自动弹出
“模型设置”对话框。指标、预测、占比和贡献分析等确定性功能不依赖 Key。

PDF 证据查看器使用 PDF.js 按需加载：首屏不加载 PDF 引擎，只有打开引用时才加载
Viewer 与 Worker。若文本层无法精确匹配，仍会展示正确页码、证据摘要和新窗口入口。

SSE 问答会发送状态心跳和多个 `delta` 文本增量，最后发送经过证据校验的 `done`
结果。会话和消息保存在 MySQL；例如先问“2025 年营业收入是多少”，再问
“那净利润呢”，系统会继承 2025 年并切换为归母净利润。

多轮历史使用固定高度的聊天滚动区，不随对话轮数拉长整个页面。用户向上查看旧消息时
会停止自动跟随，并提供“回到最新”按钮。

收入预测使用独立的 `forecast` 状态和 `value_kind=forecast`。例如预测 2026 年
营业收入时，系统明确显示“预测值·非年报事实”，并给出保守、基准、乐观区间。
2022—2025 年内没有同口径披露的问题仍返回事实不足，不会用预测值补数。

当前可复现评测结果见 [evals/BASELINE.md](evals/BASELINE.md)。指标种子集当前为
页面 any-hit 30/30、数值匹配 30/30、引用合法性 35/35、拒答 5/5；该结果不覆盖
完整开放式问答，不能等同为项目总准确率。

4 道文本题的双模型真实对照见
[evals/TEXT_MODEL_COMPARISON.md](evals/TEXT_MODEL_COMPARISON.md)：
两个模型均为关键值 4/4、引用合法 4/4，`deepseek-v4.1-flash` 平均延迟明显更低。
原始检索候选本身为页面 all-gold 4/4；回答引用页 all-gold 为 3/4，差异来自模型
未引用第二个候选页，详见 [检索对照](D:\project\fincite\evals\RETRIEVAL_ADJACENT.md)。

80 条混合回归使用 `deepseek-v4.1-flash` 达到：可答题 68/68、引用合法 80/80、
拒答 12/12，平均延迟 470.07 ms。该矩阵含同义与跨年问法，不是 80 个独立事实，
详见 [回归结果](D:\project\fincite\evals\MIXED_RESULT.md)。

新增国内外收入 10 题跨年评测，页面召回、数值和引用均为 10/10，详见
[地区指标结果](D:\project\fincite\evals\REGIONAL_RESULT.md)。

新旧产品口径分别建模并通过 15/15 评测，详见
[产品指标结果](D:\project\fincite\evals\PRODUCT_RESULT.md)。

分项收入占营业收入比例支持分子、分母双证据计算，6/6 评测通过，详见
[占比计算结果](D:\project\fincite\evals\SHARE_RESULT.md)。

支持计算分项收入对总营收增长的贡献百分点，使用本期分项、上期分项和上期总营收
三点证据，11/11 评测通过，详见
[增长贡献结果](D:\project\fincite\evals\CONTRIBUTION_RESULT.md)。

支持多业务贡献分解和未覆盖业务残差对账，2023/2025 两组口径均通过，详见
[贡献分解结果](D:\project\fincite\evals\DECOMPOSITION_RESULT.md)。

另建立 55 条去重事实集，其中 46 个独立年度指标事实和 5 个拒答边界已完成
确定性评测，页面、数值和引用均全部通过，详见
[独立事实结果](D:\project\fincite\evals\INDEPENDENT_RESULT.md)。

新增 11 道独立文本披露题，使用 `deepseek-v4.1-flash` 达到页面、关键值和
引用全部 11/11，详见
[独立文本事实结果](D:\project\fincite\evals\TEXT_INDEPENDENT_RESULT.md)。

每轮开发结束可运行：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/checkpoint.ps1 -Message "feat: describe change"
```

## Docker 运行

容器只承载 FinCite API 和前端，继续连接宿主机 MySQL。PDF、模型和缓存从 D 盘挂载：

```powershell
docker compose config
docker compose up --build
```

打开 `http://localhost:8000`。`docker-compose.yml` 通过
`DOCKER_MYSQL_HOST=host.docker.internal` 连接宿主机 MySQL，数据库仍为 `fincite`。

API Key、MySQL 密码和本地模型目录仍由被忽略的 `.env` 提供。
