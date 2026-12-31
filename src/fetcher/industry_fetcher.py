from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from ..benchmark_engine import parse_benchmark_range
from ..models import AdTypeCode, IndustryBenchmark
from .browser import INDUSTRY_DASHBOARD_URL


def _extract_data_updated_date(page: Any) -> str:
    """Extract the '数据更新时间：YYYY-MM-DD' indicator shown on the dashboard."""
    body_text = page.locator("body").inner_text()
    match = re.search(r"数据更新时间[：:]\s*(\d{4}-\d{2}-\d{2})", body_text)
    return match.group(1) if match else ""


def _select_date_range(page: Any, start_date: str, end_date: str) -> None:
    """Switch time selector to '自定义' and fill start/end date inputs."""
    page.get_by_text("自定义", exact=True).click()
    date_inputs = page.locator("input[placeholder*='日期'], input[value*='-']")
    if date_inputs.count() >= 2:
        date_inputs.nth(0).fill(start_date)
        date_inputs.nth(0).press("Enter")
        date_inputs.nth(1).fill(end_date)
        date_inputs.nth(1).press("Enter")


def _select_commercial_category(page: Any, category_cfg: Dict[str, Any]) -> None:
    """Select an exact 4-level commercial category while avoiding sibling false matches."""
    keyword = category_cfg["search_keyword"]
    exact_path: List[str] = category_cfg["exact_path"]
    exclude_keywords: List[str] = category_cfg.get("exclude_keywords", [])
    leaf_name = exact_path[-1]

    cat_input = page.locator("text=商业类目").locator("..").locator("input").first
    cat_input.click()
    cat_input.fill(keyword)
    page.wait_for_timeout(800)

    # Prefer matching the exact 4-level cascade text while rejecting excluded terms
    candidates = page.locator(f"li:has-text('{leaf_name}'), div[role='option']:has-text('{leaf_name}')")
    count = candidates.count()
    for idx in range(count):
        item = candidates.nth(idx)
        text = item.inner_text().strip()
        if any(ex in text for ex in exclude_keywords):
            continue
        if leaf_name in text and (exact_path[0] in text or text == leaf_name):
            item.click()
            break

    # Click the top-level query button
    page.get_by_role("button", name="查询").first.click()
    page.wait_for_timeout(1200)


def resolve_optimization_goals(
    filters_cfg: Dict[str, Any],
    ad_type_cfg: Dict[str, Any],
) -> List[str]:
    """Resolve one or more optimization goals for an ad type (e.g. 信息流 -> 点击量+互动量, 搜索 -> 点击量)."""
    raw = (
        ad_type_cfg.get("optimization_goals")
        or ad_type_cfg.get("optimization_goal")
        or filters_cfg.get("optimization_goals")
        or filters_cfg.get("optimization_goal")
        or "点击量"
    )
    if isinstance(raw, str):
        goals = [raw.strip()] if raw.strip() else []
    else:
        goals = [str(item).strip() for item in raw if str(item).strip()]
    return goals or ["点击量"]


def _apply_conversion_filters(
    page: Any,
    filters_cfg: Dict[str, Any],
    ad_type_cfg: Dict[str, Any],
) -> None:
    """Apply lower-section filters and switch ad type with per-type optimization goals."""
    section = page.locator("text=行业转化&成本分析").locator("..")

    def _pick_dropdown(label: str, values: List[str], *, clear_existing: bool = False) -> None:
        field = section.locator(f"text={label}").locator("..").first
        field.click()
        page.wait_for_timeout(300)
        if clear_existing:
            clear_icons = field.locator("[aria-label='close'], .close, .clear")
            for i in range(clear_icons.count()):
                clear_icons.nth(i).click()
                page.wait_for_timeout(150)
        for value in values:
            page.get_by_text(value, exact=True).last.click()
            page.wait_for_timeout(250)

    optimization_goals = resolve_optimization_goals(filters_cfg, ad_type_cfg)
    _pick_dropdown("营销目的", [filters_cfg["marketing_objective"]])
    _pick_dropdown("推广目标", optimization_goals, clear_existing=True)
    _pick_dropdown("投放平台", [filters_cfg["platform"]])
    _pick_dropdown("广告类型", [ad_type_cfg["label"]], clear_existing=True)

    # Trigger lower-section query
    page.get_by_role("button", name="查询").last.click()
    page.wait_for_timeout(1500)


def _parse_category_table_row(page: Any, exact_path: List[str]) -> Dict[str, str]:
    """Read header indices dynamically and extract CTR / CPC / CPE / CPTI for the exact 4-level row."""
    table = page.locator("table").first
    headers = [h.inner_text().strip() for h in table.locator("thead th").all()]
    header_idx = {name: idx for idx, name in enumerate(headers)}

    rows = table.locator("tbody tr")
    for i in range(rows.count()):
        cells = [c.inner_text().strip() for c in rows.nth(i).locator("td").all()]
        if len(cells) < 4:
            continue
        if cells[:4] == exact_path or cells[3] == exact_path[-1]:
            return {
                "ctr": cells[header_idx["CTR"]] if "CTR" in header_idx else "",
                "cpc": cells[header_idx["CPC"]] if "CPC" in header_idx else "",
                "cpe": cells[header_idx["CPE"]] if "CPE" in header_idx else "",
                "cpti": (
                    cells[header_idx["新增深度种草人群成本"]]
                    if "新增深度种草人群成本" in header_idx
                    else ""
                ),
            }
    return {}


def fetch_industry_benchmarks(
    context: Any,
    cfg: Dict[str, Any],
    *,
    start_date: str,
    end_date: str,
) -> Tuple[List[IndustryBenchmark], str]:
    """Scrape 5 commercial categories × 2 ad types from Xiaohongshu Industry Dashboard."""
    page = context.pages[0] if context.pages else context.new_page()
    page.goto(INDUSTRY_DASHBOARD_URL, wait_until="domcontentloaded")
    page.wait_for_timeout(2000)

    if "login" in page.url.lower():
        raise RuntimeError("检测到合作伙伴平台未登录或会话已过期，请先执行 `python run_monitor.py --login`。")

    filters_cfg = cfg["industry_filters"]
    page.get_by_text(filters_cfg.get("dimension", "商业类目"), exact=True).click()
    page.wait_for_timeout(600)

    data_updated_at = _extract_data_updated_date(page)
    _select_date_range(page, start_date, end_date)

    results: List[IndustryBenchmark] = []
    for cat_cfg in cfg["categories"]:
        _select_commercial_category(page, cat_cfg)
        for ad_type_cfg in filters_cfg["ad_types"]:
            ad_code: AdTypeCode = ad_type_cfg["code"]
            _apply_conversion_filters(page, filters_cfg, ad_type_cfg)
            raw_metrics = _parse_category_table_row(page, cat_cfg["exact_path"])
            results.append(
                IndustryBenchmark(
                    category_key=cat_cfg["key"],
                    category_name=cat_cfg["name"],
                    ad_type=ad_code,
                    ctr=parse_benchmark_range(raw_metrics.get("ctr"), force_percent=True),
                    cpc=parse_benchmark_range(raw_metrics.get("cpc")),
                    cpe=parse_benchmark_range(raw_metrics.get("cpe")),
                    cpti=parse_benchmark_range(raw_metrics.get("cpti")),
                )
            )

    return results, data_updated_at
