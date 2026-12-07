# 评测数据集

## 当前版本

`v1` 是 **指标与拒答种子集**，不是完整的 80 题人工黄金集。

| 文件 | 数量 | 来源 |
| --- | ---: | --- |
| `gold/metrics-v1.jsonl` | 30 | 6 个核心指标 × 4 个单年，加 6 个跨年题，由 MySQL 已抽取指标与页码生成 |
| `gold/refusal-v1.jsonl` | 5 | 语料外公司和未收录年份的确定性规则题 |
| `gold/text-v1.jsonl` | 4 | 研发、现金流原因、分产品收入和分红，已从 PDF 抽查 |
| `gold/regional-v1.jsonl` | 10 | 国内外收入四个年度及两条跨年比较 |
| `gold/product-v1.jsonl` | 15 | 新旧产品口径单年问题和各自时间范围内的跨年比较 |
| `gold/share-v1.jsonl` | 6 | 国内收入 4 年和智能家居收入 2 年占营业收入比例 |
| `gold/contribution-v1.jsonl` | 11 | 同口径分项收入对总营收增长的贡献百分点 |
| `gold/decomposition-v1.jsonl` | 2 | 2023 旧口径与 2025 新口径的多业务贡献分解和残差 |
| `gold/independent-v1.jsonl` | 55 | 46 个不同年度指标事实、4 道文本题和 5 道拒答题 |
| `gold/text-independent-v1.jsonl` | 11 | 研发人员、海外布局、OBM、事业部和 ToB 的独立文本事实 |
| `gold/mixed-v1.jsonl` | 80 | 由上述题集和同义改写组成的回归矩阵 |

这些题用于验证路由、MySQL 指标、页码出处和拒答，不覆盖复杂跨页解释、
业务分部口径、错误前提和大规模语义问法。

## 运行

```powershell
.\.venv\Scripts\python.exe scripts\build_metric_gold.py
.\.venv\Scripts\python.exe scripts\evaluate.py `
  evals\gold\metrics-v1.jsonl `
  evals\gold\refusal-v1.jsonl `
  --name metrics-seed-v3
```

结果写入 `evals/results/`，该目录不进入 Git。运行结果包含：

- Git SHA
- 主模型与备用模型
- 数据集文件
- 逐题实际答案、预期值、命中页面
- 页面 any-hit/all-gold
- 数值匹配、引用合法性、拒答与延迟

检索页面与回答引用页需要分开解释。对照见 `RETRIEVAL_ADJACENT.md`。

## 已知边界

- 指标题由同一套抽取规则生成，仍需要人工逐项核对年报。
- 当前核心指标只有 6 类，分业务、分地区指标尚未纳入。
- 通用文本问答目前只有 4 题双模型对照，尚未形成完整冻结测试集。
- 当前 4 题双模型对照见 `TEXT_MODEL_COMPARISON.md`，样本不足以证明整体性能差异。
- `mixed-v1` 的 80 条不是 80 个独立事实，详见 `MIXED_SET.md`。
- 最新 80 条 `deepseek-v4.1-flash` 回归结果见 `MIXED_RESULT.md`。
- 国内外收入 10 题评测结果见 `REGIONAL_RESULT.md`。
- 新旧产品口径 15 题评测结果见 `PRODUCT_RESULT.md`。
- 收入占比 6 题评测结果见 `SHARE_RESULT.md`。
- 业务增长贡献 11 题评测结果见 `CONTRIBUTION_RESULT.md`。
- 多业务贡献分解 2 题评测结果见 `DECOMPOSITION_RESULT.md`。
- 独立事实集 51 条确定性评测见 `INDEPENDENT_RESULT.md`。
- 独立文本事实 11 题真实模型评测见 `TEXT_INDEPENDENT_RESULT.md`。
- 不能把当前种子集成绩写成完整 RAG 准确率。
