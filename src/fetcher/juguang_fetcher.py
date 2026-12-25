from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from ..benchmark_engine import parse_numeric_metric
from ..models import AdTypeCode, CampaignMetric
from .browser import JUGUANG_CAMPAIGN_GROUP_URL


def infer_ad_type_from_name(campaign_name: str) -> Optional[AdTypeCode]:
    """Infer ad placement type ('f' for feed, 's' for search) from standardized campaign naming."""
    lower = campaign_name.lower()
    if any(token in lower for token in ("信息流", "feed", "-f-", "_f_", "(f)", "（f）")) or lower.endswith("-f"):
        return "f"
    if any(token in lower for token in ("搜索", "sem", "-s-", "_s_", "(s)", "（s）")) or lower.endswith("-s"):
        return "s"
    return None


def match_product_line(campaign_name: str, product_lines_cfg: List[Dict[str, Any]]) -> Optional[str]:
    """Map a Juguang campaign group name to a configured product line via keyword rules."""
    for line_cfg in product_lines_cfg:
        keywords = line_cfg.get("campaign_keywords", [line_cfg["name"]])
        if any(kw in campaign_name for kw in keywords):
            return line_cfg["name"]
    return None


def _extract_juguang_updated_time(page: Any) -> str:
    body_text = page.locator("body").inner_text()
    match = re.search(r"更新时间[：:]\s*([0-9\-: ]+)", body_text)
    return match.group(1).strip() if match else ""


def fetch_today_campaigns(
    context: Any,
    cfg: Dict[str, Any],
    *,
    target_date: str,
) -> Tuple[List[CampaignMetric], str]:
    """Scrape intraday campaign-group metrics from Juguang platform for today only."""
    vseller_id = cfg["account"].get("vseller_id", "").strip()
    if not vseller_id or vseller_id == "YOUR_VSELLER_ID":
        raise ValueError(
            "config.json 中尚未配置有效的 account.vseller_id（或环境变量 XHS_VSELLER_ID）。"
        )

    page = context.new_page()
    url = JUGUANG_CAMPAIGN_GROUP_URL.format(vseller_id=vseller_id)
    page.goto(url, wait_until="domcontentloaded")
    page.wait_for_timeout(2500)

    if "login" in page.url.lower():
        raise RuntimeError("检测到聚光后台未登录，请先执行 `python run_monitor.py --login` 并从合作伙伴平台进入一次聚光。")

    # Ensure date picker is set to today -> today
    today_btn = page.get_by_text("今天", exact=True)
    if today_btn.count() > 0:
        today_btn.first.click()
        page.wait_for_timeout(1200)

    updated_at = _extract_juguang_updated_time(page) or f"{target_date} 实时"

    table = page.locator("table").first
    headers = [h.inner_text().strip() for h in table.locator("thead th").all()]
    header_idx = {name: idx for idx, name in enumerate(headers)}

    def _col(cells: List[str], *candidates: str) -> Optional[str]:
        for name in candidates:
            for hdr, idx in header_idx.items():
                if name in hdr and idx < len(cells):
                    return cells[idx]
        return None

    metrics: List[CampaignMetric] = []
    rows = table.locator("tbody tr")
    for i in range(rows.count()):
        cells = [c.inner_text().strip() for c in rows.nth(i).locator("td").all()]
        if not cells:
            continue
        group_name = _col(cells, "广告组名称", "广告组") or cells[0]
        product_line = match_product_line(group_name, cfg["product_lines"])
        ad_type = infer_ad_type_from_name(group_name)
        if not product_line or not ad_type:
            continue

        interactions_val = parse_numeric_metric(_col(cells, "互动量"))
        clicks_val = parse_numeric_metric(_col(cells, "点击量"))
        deep_seeding_val = parse_numeric_metric(_col(cells, "新增深度种草人群"))

        metrics.append(
            CampaignMetric(
                product_line=product_line,
                ad_type=ad_type,
                ctr=parse_numeric_metric(_col(cells, "点击率", "CTR")),
                cpc=parse_numeric_metric(_col(cells, "平均点击成本", "CPC")),
                cpe=parse_numeric_metric(_col(cells, "平均互动成本", "CPE")),
                cpti=parse_numeric_metric(_col(cells, "新增深度种草人群成本", "CPTI")),
                clicks=int(clicks_val) if clicks_val is not None else None,
                interactions=int(interactions_val) if interactions_val is not None else None,
                deep_seeding_users=int(deep_seeding_val) if deep_seeding_val is not None else None,
                spend=parse_numeric_metric(_col(cells, "消费")),
            )
        )

    page.close()
    return metrics, updated_at
