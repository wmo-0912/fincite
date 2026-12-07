import type {AskResponse, AskSource} from "./api";

type Props = {
  answer: AskResponse;
  onSelectSource: (source: AskSource) => void;
};

type ChartPoint = {
  year: number;
  value: number;
  label: string;
  axisLabel: string;
  evidenceId: string;
};

const WIDTH = 680;
const HEIGHT = 250;
const PADDING = {left: 54, right: 20, top: 24, bottom: 44};

export default function MetricChart({answer, onSelectSource}: Props) {
  const series = answer.metric_series;
  if (!series?.points.length) return null;
  const chartPoints = series.points.map(toChartPoint);
  const maxValue = Math.max(...chartPoints.map((point) => Math.abs(point.value)), 1);
  const innerWidth = WIDTH - PADDING.left - PADDING.right;
  const innerHeight = HEIGHT - PADDING.top - PADDING.bottom;
  const slotWidth = innerWidth / chartPoints.length;
  const barWidth = Math.min(72, slotWidth * 0.56);
  const baseline = PADDING.top + innerHeight;
  const yTick = [0, 0.5, 1].map((ratio) => ({
    value: maxValue * ratio,
    y: baseline - innerHeight * ratio,
  }));

  function selectPoint(evidenceId: string) {
    const source = answer.sources.find(
      (item) => item.evidence_id === evidenceId,
    );
    if (source) onSelectSource(source);
  }

  return (
    <section className="metric-chart-card" aria-label="跨年指标柱状图">
      <div className="metric-chart-heading">
        <div>
          <p className="eyebrow">YEAR-OVER-YEAR</p>
          <h3>{metricLabel(series.metric)}</h3>
        </div>
        <span>点击柱子查看来源</span>
      </div>
      <svg
        className="metric-chart"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label={`${metricLabel(series.metric)}年度柱状图`}
      >
        {yTick.map((tick) => (
          <g key={tick.y}>
            <line
              x1={PADDING.left}
              x2={WIDTH - PADDING.right}
              y1={tick.y}
              y2={tick.y}
              className="chart-grid-line"
            />
            <text
              x={PADDING.left - 9}
              y={tick.y + 4}
              textAnchor="end"
              className="chart-axis-label"
            >
              {formatAxis(tick.value)}
            </text>
          </g>
        ))}
        {chartPoints.map((point, index) => {
          const height = Math.max(2, (Math.abs(point.value) / maxValue) * innerHeight);
          const x = PADDING.left + slotWidth * index + (slotWidth - barWidth) / 2;
          const y = baseline - height;
          return (
            <g
              key={`${point.year}-${point.axisLabel}`}
              className="chart-bar"
              onClick={() => selectPoint(point.evidenceId)}
              tabIndex={0}
              role="button"
              aria-label={`${point.axisLabel} ${point.label}`}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  selectPoint(point.evidenceId);
                }
              }}
            >
              <rect
                x={x}
                y={y}
                width={barWidth}
                height={height}
                rx={4}
              />
              <text
                x={x + barWidth / 2}
                y={y - 8}
                textAnchor="middle"
                className="chart-value-label"
              >
                {point.label}
              </text>
              <text
                x={x + barWidth / 2}
                y={baseline + 22}
                textAnchor="middle"
                className="chart-year-label"
              >
                {point.axisLabel}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="metric-calculation-strip">
        {series.calculations.map((calculation, index) => (
          <span key={`${calculation.expression}-${index}`}>
            {calculation.name === "share"
              ? "占比"
              : calculation.name === "contribution"
                ? "贡献"
                : "同比"}{" "}
            {calculation.display}
          </span>
        ))}
      </div>
      {series.missing_years.length ? (
        <p className="metric-gap-note">
          未收录 {series.missing_years.join("、")} 年同口径数据，不跨缺失年份计算同比。
        </p>
      ) : null}
    </section>
  );
}

function toChartPoint(point: {
  year: number;
  value: string;
  unit: string;
  display: string;
  evidence_id: string;
  label: string | null;
}): ChartPoint {
  const numeric = Number(point.value);
  if (!Number.isFinite(numeric)) {
    return {
      year: point.year,
      value: 0,
      label: point.display,
      axisLabel: point.label ?? String(point.year),
      evidenceId: point.evidence_id,
    };
  }
  if (point.unit === "CNY") {
    const billions = numeric / 100_000_000;
    return {
      year: point.year,
      value: billions,
      label: `${billions.toLocaleString("zh-CN", {maximumFractionDigits: 2})}亿`,
      axisLabel: point.label ?? String(point.year),
      evidenceId: point.evidence_id,
    };
  }
  if (point.unit === "RATIO") {
    const percentage = numeric * 100;
    return {
      year: point.year,
      value: percentage,
      label: `${percentage.toFixed(2)}%`,
      axisLabel: point.label ?? String(point.year),
      evidenceId: point.evidence_id,
    };
  }
  return {
    year: point.year,
    value: numeric,
    label: point.display,
    axisLabel: point.label ?? String(point.year),
    evidenceId: point.evidence_id,
  };
}

function formatAxis(value: number): string {
  const absolute = Math.abs(value);
  if (absolute >= 1000) return `${(value / 1000).toFixed(1)}k`;
  if (absolute >= 100) return value.toFixed(0);
  if (absolute >= 10) return value.toFixed(1);
  return value.toFixed(2);
}

function metricLabel(metric: string): string {
  if (metric === "revenue_growth_decomposition") {
    return "营业收入增长贡献分解";
  }
  if (metric.endsWith("_contribution_to_revenue_growth")) {
    const component = metric.replace(/_contribution_to_revenue_growth$/, "");
    return `${metricLabel(component)}对营收增长贡献`;
  }
  if (metric.endsWith("_share_of_revenue")) {
    const component = metric.replace(/_share_of_revenue$/, "");
    return `${metricLabel(component)}占营业收入比例`;
  }
  const labels: Record<string, string> = {
    revenue: "营业收入",
    net_profit_parent: "归母净利润",
    net_profit_deducted: "扣非归母净利润",
    operating_cash_flow: "经营活动现金流量净额",
    basic_eps: "基本每股收益",
    weighted_roe: "加权平均净资产收益率",
    dividend_per_10_shares: "每 10 股派息",
    domestic_revenue: "国内收入",
    overseas_revenue: "海外收入",
    smart_home_revenue: "智能家居业务收入",
    commercial_industrial_revenue: "商业及工业解决方案收入",
    hvac_revenue: "暖通空调收入",
    consumer_appliance_revenue: "消费电器收入",
    legacy_robotics_revenue: "机器人及自动化系统收入",
  };
  return labels[metric] ?? metric;
}
