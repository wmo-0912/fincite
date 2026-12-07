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

## 快速开始

下面是从全新克隆到打开网页的完整路径。首次安装需要下载 Python 依赖、年报 PDF
和 BGE 模型，建议预留至少 3 GB 磁盘空间。

### 1. 环境要求

| 工具 | 版本 |
| --- | --- |
| Python | 3.12+ |
| Node.js | 22+，推荐 24 |
| MySQL | 8.0+ |
| Git | 最新稳定版 |

Windows PowerShell 用户可先执行：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

从 GitHub 页面点击 `Code`，复制仓库地址，然后克隆并进入目录：

```powershell
git clone <YOUR_REPOSITORY_URL>
cd fincite
```

如果 C 盘空间紧张，请先把仓库放在 D 盘，并在后续命令中继续使用该目录。

### 2. 创建配置

```powershell
Copy-Item .env.example .env
```

编辑 `.env`，至少确认以下配置：

```dotenv
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=你的MySQL密码
MYSQL_DATABASE=fincite

DATA_DIR=./data
MODEL_DIR=./cache/models
MODEL_SETTINGS_ENCRYPTION_KEY=请替换为至少16位的随机字符串
```

`.env` 已被 Git 忽略。不要把 API Key、MySQL 密码或加密主密钥提交到 GitHub。

### 3. 创建 MySQL 数据库

先创建数据库：

```powershell
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS fincite CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
```

使用 MySQL Workbench 的用户也可以先手动创建 `fincite` 数据库。

### 4. 安装项目

如果希望把 pip 和 npm 缓存放到 D 盘，先执行：

```powershell
$env:PIP_CACHE_DIR="D:\fincite-cache\pip"
npm config set cache "D:\fincite-cache\npm"
```

然后创建虚拟环境并安装依赖：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -U pip
.\.venv\Scripts\python.exe -m pip install -e ".[data,rag,dev]"
npm ci --prefix web
```

### 5. 下载并导入四份年报

年报 PDF、解析结果和向量不会进入 Git。项目提供了一个经过校验的公开 manifest：

```powershell
.\.venv\Scripts\python.exe scripts\init_db.py
New-Item -ItemType Directory -Force data\manifests | Out-Null
Copy-Item examples\midea_000333_reports.json data\manifests\midea_000333_reports.json

.\.venv\Scripts\python.exe scripts\fetch_reports.py --manifest data\manifests\midea_000333_reports.json
.\.venv\Scripts\python.exe scripts\ingest_reports.py --manifest data\manifests\midea_000333_reports.json
.\.venv\Scripts\python.exe scripts\import_to_mysql.py --manifest data\manifests\midea_000333_reports.json
.\.venv\Scripts\python.exe scripts\build_metrics.py
```

下载后会得到 4 份 PDF、1,139 个页面和 3,186 个页内 chunk。脚本会校验文件哈希和
页数，避免把损坏或不完整的年报写入资料库。

### 6. 构建 BGE 向量库

```powershell
.\.venv\Scripts\python.exe scripts\download_embedding_model.py
.\.venv\Scripts\python.exe scripts\build_dense_index.py
```

模型会保存到 `.env` 中 `MODEL_DIR` 指定的位置。首次运行下载量较大；如果暂时不需要
向量检索，可跳过这一步，系统仍可使用 BM25 检索，但状态会显示为 `DEGRADED`。

### 7. 构建并启动网页

```powershell
npm run build --prefix web
.\.venv\Scripts\python.exe -m uvicorn fincite.api.app:app --host 127.0.0.1 --port 8000
```

浏览器打开 <http://127.0.0.1:8000>。

### 8. 配置回答模型

1. 点击页面右上角“模型设置”。
2. 填写任意 OpenAI 兼容平台名称、Base URL 和 API Key。
3. 点击“读取模型列表”。
4. 选择主模型和备用模型，点击“加密保存”。
5. 在提问框下方的“回答模型”下拉框中按问题切换模型。

API Key 由当前浏览器会话使用 AES-GCM 加密后写入 MySQL，网页不会读取已保存的
明文 Key。没有配置 Key 时，财务指标、同比、占比、贡献分解和营收预测仍可使用；
开放式问答会弹出模型设置窗口。

### Linux / macOS 命令差异

```bash
python3 -m venv .venv
source .venv/bin/activate
cp .env.example .env
python -m pip install -e ".[data,rag,dev]"
```

后续将 `.\.venv\Scripts\python.exe` 替换为 `python`，并将 Windows 风格的反斜杠
路径替换为 `/` 即可。

## 功能

- 单年事实问答：返回答案、原文片段、PDF 页码和证据 ID。
- 跨年指标分析：营业收入、净利润、研发、现金流、海外收入和分红等。
- 确定性计算：同比、占比、增长贡献和多业务贡献分解。
- 混合检索：BM25 + BGE 向量检索，按页面上下文扩展候选证据。
- 证据约束生成：模型只能基于本次检索返回的证据组织答案。
- 预测与事实分离：2026 年营收页面明确标记“预测值”，不冒充年报数据。
- 多轮会话：MySQL 持久化历史、完整恢复对话和追问上下文。
- 模型自由配置：支持任意 OpenAI 兼容平台、模型列表发现和按题选择。
- 原文核对：PDF.js 页码定位、文本区域高亮和证据联动。
- 流式输出：SSE 心跳、增量文本和可调整的流式速度。

## 可以问什么

```text
2025 年营业收入是多少？
比较 2022—2025 年营业收入和同比变化。
2024 年年报如何描述研发投入的变化？
海外收入占营业收入的比重是多少？
帮我预测 2026 年营业收入。
```

系统会把“年报事实”和“模型预测”分开显示。资料库未收录年份、公司或指标时，系统会
拒答，不会让生成模型自行补数。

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
| 存储 | MySQL 8：页面、chunk、指标、向量、会话和模型配置 |

## 文档导航

| 文档 | 内容 |
| --- | --- |
| [系统架构](ARCHITECTURE.md) | 数据流、检索、生成和持久化设计 |
| [模型设置](MODEL_SETTINGS.md) | 自定义平台、模型列表和加密存储 |
| [收入预测](FORECAST.md) | 预测口径、状态隔离和使用边界 |
| [评测汇总](EVALUATION.md) | 检索、引用、拒答和回归指标 |
| [评测用例](evals/README.md) | 黄金集、运行方式和结果快照 |
| [安全说明](SECURITY.md) | 密钥、会话、SSRF 和部署边界 |
| [发布记录](RELEASE_NOTES.md) | 各候选版本的功能和已知限制 |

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

当前可复现结果和评测边界见 [EVALUATION.md](EVALUATION.md)。

## 项目结构

```text
src/fincite/          FastAPI、检索、证据校验、计算、预测和 MySQL 持久化
web/                  React 前端、PDF.js 阅读器和模型设置
database/schema.sql   MySQL 8 数据表和索引
scripts/              下载、解析、导入、建索引、评测和质量检查
tests/                自动化回归测试
evals/                黄金集、评测说明和可复现结果
examples/             公开年报 manifest 示例
```

## 当前状态

| 阶段 | 状态 |
| --- | --- |
| 项目定位与文档 | 已完成 |
| 年报 manifest | 已提供可执行示例；官方静态链接仍待最终核验 |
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

## 开发者模式

如果已经完成快速开始中的数据导入，可以同时启动 API 和 Vite 开发服务器：

```powershell
# 终端 1
.\.venv\Scripts\python.exe -m uvicorn fincite.api.app:app --reload --port 8000

# 终端 2
npm run dev --prefix web
```

打开 <http://127.0.0.1:5173>。Vite 会把 `/api` 和 `/health` 代理到 8000 端口。

提交前运行完整检查：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/checkpoint.ps1 -Message "feat: describe change"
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

持久化统一使用 MySQL `fincite` 数据库，不使用 SQLite。原始 PDF、模型和生成索引默认
位于仓库的 `data/`、`cache/` 和 `tmp/` 目录，均被 Git 忽略。C 盘空间有限时，可通过
`DATA_DIR`、`MODEL_DIR` 和缓存环境变量把它们迁移到 D 盘。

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
未引用第二个候选页，详见 [检索对照](evals/RETRIEVAL_ADJACENT.md)。

80 条混合回归使用 `deepseek-v4.1-flash` 达到：可答题 68/68、引用合法 80/80、
拒答 12/12，平均延迟 470.07 ms。该矩阵含同义与跨年问法，不是 80 个独立事实，
详见 [回归结果](evals/MIXED_RESULT.md)。

新增国内外收入 10 题跨年评测，页面召回、数值和引用均为 10/10，详见
[地区指标结果](evals/REGIONAL_RESULT.md)。

新旧产品口径分别建模并通过 15/15 评测，详见
[产品指标结果](evals/PRODUCT_RESULT.md)。

分项收入占营业收入比例支持分子、分母双证据计算，6/6 评测通过，详见
[占比计算结果](evals/SHARE_RESULT.md)。

支持计算分项收入对总营收增长的贡献百分点，使用本期分项、上期分项和上期总营收
三点证据，11/11 评测通过，详见
[增长贡献结果](evals/CONTRIBUTION_RESULT.md)。

支持多业务贡献分解和未覆盖业务残差对账，2023/2025 两组口径均通过，详见
[贡献分解结果](evals/DECOMPOSITION_RESULT.md)。

另建立 55 条去重事实集，其中 46 个独立年度指标事实和 5 个拒答边界已完成
确定性评测，页面、数值和引用均全部通过，详见
[独立事实结果](evals/INDEPENDENT_RESULT.md)。

新增 11 道独立文本披露题，使用 `deepseek-v4.1-flash` 达到页面、关键值和
引用全部 11/11，详见
[独立文本事实结果](evals/TEXT_INDEPENDENT_RESULT.md)。

## Docker 运行

先完成数据库初始化和年报数据导入。容器只承载 FinCite API 和前端，继续连接宿主机
MySQL，并挂载仓库中的 `data/` 与 `cache/models/`：

```powershell
docker compose config
docker compose up --build
```

打开 `http://localhost:8000`。`docker-compose.yml` 通过
`DOCKER_MYSQL_HOST=host.docker.internal` 连接宿主机 MySQL，数据库仍为 `fincite`。

API Key、MySQL 密码和本地模型目录仍由被忽略的 `.env` 提供。如果你把
`DATA_DIR` 或 `MODEL_DIR` 移到了 D 盘，需要同步修改 `docker-compose.yml` 的 volumes。

## 常见问题

### 页面显示 `DEGRADED` 或资料库为 0 份

通常是数据尚未导入。按“快速开始”执行 `init_db.py`、年报下载、解析、MySQL 导入和
指标构建。访问 `GET /api/v1/ready` 可查看缺少的年份和索引状态。

### 出现 `Unknown database 'fincite'`

先创建 `fincite` 数据库，再执行 `scripts/init_db.py`。数据库名必须与 `.env` 中
`MYSQL_DATABASE` 一致。

### “读取模型列表”提示未配置 API Key

在模型设置表单中填写 API Key 后再读取。该按钮会直接使用表单里的 Base URL 和 Key，
不需要先保存；修改 Base URL 后也必须重新输入 Key。

### “回答模型”下拉框不可用

先完成模型设置并加密保存。平台模型列表读取失败时，下拉框仍会保留配置中的主模型和
备用模型。

### C 盘空间不足

把仓库、虚拟环境、`data/`、`cache/` 和 pip/npm 缓存放到 D 盘。已经安装好后，可修改
`.env` 的 `DATA_DIR`、`MODEL_DIR`，并把现有目录迁移到对应位置。

### 不想下载 BGE 向量模型

可以跳过 `download_embedding_model.py` 和 `build_dense_index.py`。系统会退回 BM25
检索，功能仍可使用，但召回效果和就绪状态会下降。

### 端口 8000 已被占用

改用其他端口，例如：

```powershell
.\.venv\Scripts\python.exe -m uvicorn fincite.api.app:app --port 8001
```

如果修改端口，请同步调整 `.env` 中的 `APP_BASE_URL`。
