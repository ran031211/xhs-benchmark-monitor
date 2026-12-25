from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .models import (
    AD_TYPE_LABELS,
    AdTypeCode,
    CampaignMetric,
    ComparisonReport,
    EvaluatedCell,
    EvaluatedRow,
    IndustryBenchmark,
    METRIC_HIGHER_IS_BETTER,
    METRIC_ORDER,
    MetricGrade,
    MetricKey,
    MetricRange,
    ProductLineReportGroup,
)

_RANGE_PATTERN = re.compile(
    r"^\s*([+-]?\d+(?:\.\d+)?)\s*(%?)\s*(?:~|-|至|～)\s*([+-]?\d+(?:\.\d+)?)\s*(%?)\s*$"
)

_ZERO_EVENT_LABELS: Dict[MetricKey, str] = {
    "cpc": "暂无点击",
    "cpe": "暂无互动",
    "cpti": "暂无深度种草",
}


def parse_benchmark_range(raw: Any, *, force_percent: bool = False) -> Optional[MetricRange]:
    """Parse an industry benchmark range string such as '10.13%~13.55%' or '0.45~0.59'."""
    if raw is None:
        return None
    if isinstance(raw, MetricRange):
        return raw
    if isinstance(raw, dict) and "low" in raw and "high" in raw:
        low, high = float(raw["low"]), float(raw["high"])
        if low > high:
            low, high = high, low
        return MetricRange(
            low=low,
            high=high,
            is_percent=bool(raw.get("is_percent", force_percent)),
        )

    text = str(raw).strip()
    if not text or text in {"-", "--", "N/A", "无"}:
        return None

    match = _RANGE_PATTERN.match(text)
    if not match:
        raise ValueError(f"Unable to parse benchmark range: {raw!r}")

    low = float(match.group(1))
    high = float(match.group(3))
    if low > high:
        low, high = high, low
    is_pct = force_percent or bool(match.group(2) or match.group(4))
    return MetricRange(low=low, high=high, is_percent=is_pct)


def parse_numeric_metric(raw: Any) -> Optional[float]:
    """Parse a campaign metric cell such as '12.02%', '¥0.47', '0.00', or '-'."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)

    cleaned = str(raw).strip().replace(",", "").replace("¥", "").replace("￥", "").replace("%", "")
    if not cleaned or cleaned in {"-", "--", "N/A"}:
        return None
    return float(cleaned)


def format_metric_value(metric: MetricKey, value: Optional[float]) -> str:
    if value is None:
        return "-"
    if metric == "ctr":
        return f"{value:.2f}%"
    return f"{value:.2f}"


def evaluate_metric(
    metric: MetricKey,
    value: Optional[float],
    benchmark: Optional[MetricRange],
    *,
    event_count: Optional[int] = None,
) -> EvaluatedCell:
    """Evaluate a single KPI against its industry benchmark range.

    Business rules:
    - CTR (higher is better):
        * value > benchmark.high -> 'good' (red highlight)
        * value < benchmark.low  -> 'bad'  (green highlight)
        * otherwise              -> 'mid'  (neutral)
    - CPC / CPE / CPTI (lower is better):
        * Guard against zero-event false positives: if value == 0 and event_count is 0 (or None
          for zero cost metrics), classify as 'na' instead of mistakenly rewarding 0.00 as low cost.
        * value < benchmark.low  -> 'good' (red highlight)
        * value > benchmark.high -> 'bad'  (green highlight)
        * otherwise              -> 'mid'  (neutral)
    """
    benchmark_text = benchmark.format_range() if benchmark else None

    if value is None:
        return EvaluatedCell(
            metric=metric,
            value=None,
            grade="na",
            display_text="-",
            benchmark_text=benchmark_text,
        )

    higher_is_better = METRIC_HIGHER_IS_BETTER[metric]

    # Guardrail: do not mark 0.00 cost (no clicks / no interactions / no deep seeding) as "good"
    if not higher_is_better and value <= 0.0 and (event_count is None or event_count == 0):
        reason = _ZERO_EVENT_LABELS.get(metric, "暂无数据")
        return EvaluatedCell(
            metric=metric,
            value=value,
            grade="na",
            display_text=f"0.00（{reason}）",
            benchmark_text=benchmark_text,
            note=reason,
        )

    formatted = format_metric_value(metric, value)
    if benchmark is None:
        return EvaluatedCell(
            metric=metric,
            value=value,
            grade="mid",
            display_text=formatted,
            benchmark_text=None,
        )

    grade: MetricGrade
    if higher_is_better:
        if value > benchmark.high:
            grade = "good"
        elif value < benchmark.low:
            grade = "bad"
        else:
            grade = "mid"
    else:
        if value < benchmark.low:
            grade = "good"
        elif value > benchmark.high:
            grade = "bad"
        else:
            grade = "mid"

    return EvaluatedCell(
        metric=metric,
        value=value,
        grade=grade,
        display_text=formatted,
        benchmark_text=benchmark_text,
    )


def build_comparison_report(
    config: Dict[str, Any],
    benchmarks: Iterable[IndustryBenchmark],
    campaigns: Iterable[CampaignMetric],
    *,
    campaign_date: str,
    campaign_updated_at: str,
    benchmark_start_date: str,
    benchmark_end_date: str,
    benchmark_data_updated_at: str,
    show_benchmark_values: Optional[bool] = None,
) -> ComparisonReport:
    """Join product-line campaign metrics with their mapped commercial category benchmarks."""
    category_name_map: Dict[str, str] = {
        cat["key"]: cat["name"] for cat in config["categories"]
    }
    benchmark_index: Dict[Tuple[str, AdTypeCode], IndustryBenchmark] = {
        (b.category_key, b.ad_type): b for b in benchmarks
    }
    campaign_index: Dict[Tuple[str, AdTypeCode], CampaignMetric] = {
        (c.product_line, c.ad_type): c for c in campaigns
    }

    ad_types: List[AdTypeCode] = [
        item["code"] for item in config.get("industry_filters", {}).get("ad_types", [{"code": "f"}, {"code": "s"}])
    ]

    groups: List[ProductLineReportGroup] = []
    notes: List[str] = []
    summary = {"good": 0, "bad": 0, "mid": 0, "na": 0, "missing_lines": 0, "evaluated_rows": 0}

    for line_cfg in config["product_lines"]:
        line_name = line_cfg["name"]
        cat_key = line_cfg["category_key"]
        cat_name = category_name_map[cat_key]

        matched_rows: List[EvaluatedRow] = []
        for ad_type in ad_types:
            campaign = campaign_index.get((line_name, ad_type))
            if campaign is None:
                continue

            bm = benchmark_index.get((cat_key, ad_type))
            cells: Dict[MetricKey, EvaluatedCell] = {}
            for metric in METRIC_ORDER:
                cell = evaluate_metric(
                    metric,
                    campaign.get_value(metric),
                    bm.get_range(metric) if bm else None,
                    event_count=campaign.get_event_count(metric),
                )
                cells[metric] = cell
                summary[cell.grade] += 1
                if cell.note:
                    notes.append(
                        f"{line_name}（{ad_type}）截至当前 {metric.upper()} 为 0.00（{cell.note}），已跳过标红以防误判。"
                    )

            matched_rows.append(
                EvaluatedRow(
                    product_line=line_name,
                    category_name=cat_name,
                    ad_type=ad_type,
                    ad_type_label=AD_TYPE_LABELS[ad_type],
                    cells=cells,
                )
            )
            summary["evaluated_rows"] += 1

        if not matched_rows:
            summary["missing_lines"] += 1
            notes.append(f"品线「{line_name}」在当日广告组列表中暂无投放数据。")
            groups.append(
                ProductLineReportGroup(
                    product_line=line_name,
                    category_key=cat_key,
                    category_name=cat_name,
                    rows=[],
                    is_missing=True,
                )
            )
        else:
            groups.append(
                ProductLineReportGroup(
                    product_line=line_name,
                    category_key=cat_key,
                    category_name=cat_name,
                    rows=matched_rows,
                    is_missing=False,
                )
            )

    if benchmark_data_updated_at and benchmark_data_updated_at < benchmark_end_date:
        notes.append(
            f"行业大盘页面最新「数据更新时间」为 {benchmark_data_updated_at}（存在 T+1/T+2 产出延迟），筛选区间已按 {benchmark_start_date} 至 {benchmark_end_date} 请求。"
        )

    show_bm = (
        show_benchmark_values
        if show_benchmark_values is not None
        else bool(config.get("report", {}).get("show_benchmark_values", False))
    )

    return ComparisonReport(
        account_name=config["account"]["display_name"],
        campaign_date=campaign_date,
        campaign_updated_at=campaign_updated_at,
        benchmark_start_date=benchmark_start_date,
        benchmark_end_date=benchmark_end_date,
        benchmark_data_updated_at=benchmark_data_updated_at,
        groups=groups,
        notes=notes,
        show_benchmark_values=show_bm,
        summary=summary,
    )
