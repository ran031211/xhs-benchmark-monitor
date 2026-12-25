from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional

AdTypeCode = Literal["f", "s"]
MetricKey = Literal["ctr", "cpc", "cpe", "cpti"]
MetricGrade = Literal["good", "bad", "mid", "na"]

METRIC_ORDER: tuple[MetricKey, ...] = ("ctr", "cpc", "cpe", "cpti")

# Higher-is-better vs. lower-is-better polarity for each KPI
METRIC_HIGHER_IS_BETTER: Dict[MetricKey, bool] = {
    "ctr": True,
    "cpc": False,
    "cpe": False,
    "cpti": False,
}

AD_TYPE_LABELS: Dict[AdTypeCode, str] = {
    "f": "信息流（f）",
    "s": "搜索（s）",
}


@dataclass(frozen=True)
class MetricRange:
    """Industry benchmark [low, high] interval for a single metric."""

    low: float
    high: float
    is_percent: bool = False

    def format_range(self) -> str:
        if self.is_percent:
            return f"{self.low:.2f}%~{self.high:.2f}%"
        return f"{self.low:.2f}~{self.high:.2f}"


@dataclass(frozen=True)
class IndustryBenchmark:
    """Benchmark ranges for one commercial category and one ad type (f / s)."""

    category_key: str
    category_name: str
    ad_type: AdTypeCode
    ctr: Optional[MetricRange] = None
    cpc: Optional[MetricRange] = None
    cpe: Optional[MetricRange] = None
    cpti: Optional[MetricRange] = None

    def get_range(self, metric: MetricKey) -> Optional[MetricRange]:
        return getattr(self, metric)


@dataclass(frozen=True)
class CampaignMetric:
    """Intraday Juguang metrics for one product line and one ad type (f / s)."""

    product_line: str
    ad_type: AdTypeCode
    ctr: Optional[float] = None  # Percentage value, e.g. 11.28 means 11.28%
    cpc: Optional[float] = None
    cpe: Optional[float] = None
    cpti: Optional[float] = None
    # Event counts used to prevent false-positive "good" grading on 0.00 cost metrics
    clicks: Optional[int] = None
    interactions: Optional[int] = None
    deep_seeding_users: Optional[int] = None
    spend: Optional[float] = None

    def get_value(self, metric: MetricKey) -> Optional[float]:
        return getattr(self, metric)

    def get_event_count(self, metric: MetricKey) -> Optional[int]:
        if metric == "cpc":
            return self.clicks
        if metric == "cpe":
            return self.interactions
        if metric == "cpti":
            return self.deep_seeding_users
        return None


@dataclass(frozen=True)
class EvaluatedCell:
    """Evaluation outcome for a single metric cell."""

    metric: MetricKey
    value: Optional[float]
    grade: MetricGrade
    display_text: str
    benchmark_text: Optional[str] = None
    note: Optional[str] = None


@dataclass
class EvaluatedRow:
    """One rendered row (one product line × one ad type)."""

    product_line: str
    category_name: str
    ad_type: AdTypeCode
    ad_type_label: str
    cells: Dict[MetricKey, EvaluatedCell] = field(default_factory=dict)


@dataclass
class ProductLineReportGroup:
    """Grouped rows for one configured product line (or an empty placeholder)."""

    product_line: str
    category_key: str
    category_name: str
    rows: List[EvaluatedRow] = field(default_factory=list)
    is_missing: bool = False


@dataclass
class ComparisonReport:
    """Full structured comparison result ready for HTML/JSON/CLI output."""

    account_name: str
    campaign_date: str
    campaign_updated_at: str
    benchmark_start_date: str
    benchmark_end_date: str
    benchmark_data_updated_at: str
    groups: List[ProductLineReportGroup]
    notes: List[str] = field(default_factory=list)
    show_benchmark_values: bool = False
    summary: Dict[str, int] = field(default_factory=dict)
