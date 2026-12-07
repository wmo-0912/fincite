import type {AskResponse, AskSource} from "./api";

type Props = {
  answer: AskResponse;
  onSelectSource: (source: AskSource) => void;
};

export default function ForecastCard({answer, onSelectSource}: Props) {
  const forecast = answer.forecast;
  if (!forecast) return null;
  const sourceById = new Map(
    answer.sources.map((source) => [source.evidence_id, source]),
  );

  return (
    <section className="forecast-card">
      <header>
        <div>
          <p className="eyebrow">SCENARIO FORECAST</p>
          <h3>{forecast.target_year} 年营业收入预测</h3>
        </div>
        <span>预测值 · 非年报事实</span>
      </header>

      <div className="forecast-hero">
        <div>
          <small>基准情景</small>
          <strong>{forecast.base.display}</strong>
          <p>{forecast.base.description}</p>
        </div>
        <div className="forecast-range">
          <span>保守 {forecast.conservative.display}</span>
          <i />
          <span>乐观 {forecast.optimistic.display}</span>
        </div>
      </div>

      <div className="forecast-history">
        {forecast.historical.map((point) => (
          <button
            key={point.year}
            onClick={() => {
              const source = sourceById.get(point.evidence_id);
              if (source) onSelectSource(source);
            }}
          >
            <span>{point.year}</span>
            <strong>{point.display}</strong>
          </button>
        ))}
      </div>

      <details className="forecast-methods">
        <summary>查看计算方法</summary>
        <div>
          {forecast.methods.map((method) => (
            <div key={`${method.method}-${method.description}`}>
              <span>{method.description}</span>
              <strong>{method.display}</strong>
            </div>
          ))}
        </div>
      </details>

      <ul className="forecast-assumptions">
        {forecast.assumptions.map((assumption) => (
          <li key={assumption}>{assumption}</li>
        ))}
      </ul>
      <p className="forecast-disclaimer">{forecast.disclaimer}</p>
    </section>
  );
}
