# 80 题混合回归矩阵

## 构成

| 类别 | 数量 |
| --- | ---: |
| 原始核心指标题 | 30 |
| 指标题同义改写 | 30 |
| 原始文本题 | 4 |
| 文本题同义改写 | 4 |
| 原始与改写拒答题 | 10 |
| 新增拒答边界题 | 2 |
| **合计** | **80** |

## 用途

该集合用于路由、年份、指标别名、页码、引用和拒答的回归测试。

## 重要限制

- 60 道指标题来自 30 个已抽取事实的不同问法，独立事实数量仍为 30。
- 4 道文本题各有两种问法，独立事实数量为 4。
- 当前集合不等于 80 个独立人工黄金事实。
- 对外不能宣称“80 题独立黄金集完成”。

## 当前运行方式

先运行 72 道确定性题，不调用生成模型：

```powershell
.\.venv\Scripts\python.exe scripts\evaluate.py `
  evals\gold\mixed-v1.jsonl `
  --exclude-types text_explanation reason_explanation table_explanation disclosure `
  --name mixed-deterministic-v1
```

文本题需要使用双模型评测脚本单独运行。

## 最新结果

完整 80 条使用 `deepseek-v4.1-flash` 运行结果：

- any-hit@5：68/68。
- all-gold@5：68/68。
- 关键值匹配：68/68。
- 引用合法性：80/80。
- 拒答准确率：12/12。
- 平均延迟：470.07 ms。

完整记录见 `MIXED_RESULT.md`。
