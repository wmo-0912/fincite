# FinCite Evaluation

All results below are from reproducible local runs. They are not a claim of
general financial-report accuracy.

## Current Results

| Evaluation | Questions | Key result |
| --- | ---: | --- |
| Metric and refusal seed | 35 | pages 30/30, values 30/30, refusals 5/5 |
| Full mixed regression | 80 | pages 68/68, values 68/68, citations 80/80, refusals 12/12 |
| Domestic/overseas revenue | 10 | pages 10/10, values 10/10 |
| Product cohorts | 15 | pages 15/15, values 15/15 |
| Revenue shares | 6 | values 6/6, citations 6/6 |
| Growth contribution | 11 | values 11/11, citations 11/11 |
| Multi-business decomposition | 2 | decomposition 2/2 |
| Independent metric facts | 46 | pages 46/46, values 46/46 |
| Independent text disclosures | 11 | pages 11/11, values 11/11 |

## Forecast Validation

- 2026 revenue forecast base: 5016.76亿元.
- Conservative/optimistic range: 4937.73—5117.24亿元.
- Forecast answers use `status=forecast` and `value_kind=forecast`.
- Asking for missing 2022—2025 metrics returns `value_kind=none`, not a forecast.
- Forecast accuracy cannot be evaluated until 2026 actual results are available.

## Text Model Comparison

Four verified text questions:

| Metric | qwen3.8-max | deepseek-v4.1-flash |
| --- | ---: | ---: |
| Key-value match | 4/4 | 4/4 |
| Citation validity | 4/4 | 4/4 |
| Answer-citation all-gold | 3/4 | 3/4 |
| Mean latency | 48,090 ms | 4,693 ms |

Retrieval candidates were all-gold 4/4. The missing citation is a generation
coverage issue, not a retrieval miss.

## Reproduction

```powershell
# Deterministic metric and refusal matrix
.\.venv\Scripts\python.exe scripts\evaluate.py `
  evals\gold\mixed-v1.jsonl `
  --exclude-types text_explanation reason_explanation table_explanation disclosure `
  --name mixed-deterministic

# Independent facts without model
.\.venv\Scripts\python.exe scripts\evaluate.py `
  evals\gold\independent-v1.jsonl `
  --exclude-types text_explanation reason_explanation table_explanation disclosure `
  --name independent-deterministic

# Model comparison
.\.venv\Scripts\python.exe scripts\evaluate_models.py `
  evals\gold\text-v1.jsonl `
  --name text-model-comparison
```

## Caveats

- Some datasets contain paraphrases rather than independent facts.
- The 46 metric facts still require final domain-expert review.
- Citation validity is enforced by code; semantic citation support is evaluated
  with human spot checks.
- Qwen latency is highly variable and requires streaming and budget controls.
