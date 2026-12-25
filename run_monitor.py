#!/usr/bin/env python3
"""CLI entry point for the Xiaohongshu Industry Benchmark vs. Juguang Intraday Monitor."""
from __future__ import annotations

import argparse
import dataclasses
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from src.benchmark_engine import build_comparison_report, parse_benchmark_range
from src.config_loader import load_config
from src.models import CampaignMetric, ComparisonReport, IndustryBenchmark
from src.report_renderer import write_html_report


def _load_demo_inputs(demo_dir: Path) -> Tuple[List[IndustryBenchmark], List[CampaignMetric], Dict[str, str]]:
    bm_payload = json.loads((demo_dir / "sample_benchmarks.json").read_text(encoding="utf-8"))
    cp_payload = json.loads((demo_dir / "sample_campaigns.json").read_text(encoding="utf-8"))

    benchmarks = [
        IndustryBenchmark(
            category_key=item["category_key"],
            category_name=item["category_name"],
            ad_type=item["ad_type"],
            ctr=parse_benchmark_range(item.get("ctr"), force_percent=True),
            cpc=parse_benchmark_range(item.get("cpc")),
            cpe=parse_benchmark_range(item.get("cpe")),
            cpti=parse_benchmark_range(item.get("cpti")),
        )
        for item in bm_payload["benchmarks"]
    ]

    campaigns = [
        CampaignMetric(
            product_line=item["product_line"],
            ad_type=item["ad_type"],
            ctr=item.get("ctr"),
            cpc=item.get("cpc"),
            cpe=item.get("cpe"),
            cpti=item.get("cpti"),
            clicks=item.get("clicks"),
            interactions=item.get("interactions"),
            deep_seeding_users=item.get("deep_seeding_users"),
            spend=item.get("spend"),
        )
        for item in cp_payload["campaigns"]
    ]

    meta = {
        "benchmark_start_date": bm_payload["meta"]["start_date"],
        "benchmark_end_date": bm_payload["meta"]["end_date"],
        "benchmark_data_updated_at": bm_payload["meta"]["data_updated_at"],
        "campaign_date": cp_payload["meta"]["campaign_date"],
        "campaign_updated_at": cp_payload["meta"]["updated_at"],
    }
    return benchmarks, campaigns, meta


def _serialize_report_json(report: ComparisonReport, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(dataclasses.asdict(report), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return output_path.resolve()


def _print_console_summary(report: ComparisonReport, html_path: Path, json_path: Path) -> None:
    s = report.summary
    print("=" * 68)
    print(f"账户：{report.account_name}")
    print(f"聚光当日：{report.campaign_date}（更新时间：{report.campaign_updated_at}）")
    print(
        f"行业大盘：{report.benchmark_start_date} 至 {report.benchmark_end_date}"
        f"（页面数据更新至：{report.benchmark_data_updated_at or '实时'}）"
    )
    print("-" * 68)
    print(
        f"评估行数：{s.get('evaluated_rows', 0)} 行 | "
        f"优于大盘（标红）：{s.get('good', 0)} 项 | "
        f"劣于大盘（标绿）：{s.get('bad', 0)} 项 | "
        f"区间内：{s.get('mid', 0)} 项 | "
        f"无事件/跳过：{s.get('na', 0)} 项 | "
        f"待上线品线：{s.get('missing_lines', 0)} 条"
    )
    print(f"HTML 看板：{html_path}")
    print(f"JSON 明细：{json_path}")
    print("=" * 68)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="小红书行业大盘 vs. 聚光当日品线红绿对照监控系统"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--demo",
        action="store_true",
        help="使用脱敏示例数据离线运行（无需登录，开箱即用，自动生成 HTML 看板）",
    )
    mode.add_argument(
        "--live",
        action="store_true",
        help="启动 Playwright 实时拉取合作伙伴平台行业大盘与聚光当日数据并生成看板",
    )
    mode.add_argument(
        "--login",
        action="store_true",
        help="打开 Chrome 持久化浏览器手动完成小红书合作伙伴平台登录",
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="自定义配置文件路径（默认读取 config.json，--demo 模式可回退至 config.example.json）",
    )
    parser.add_argument(
        "--start-date",
        type=str,
        default=None,
        help="覆盖大盘起始日期（格式 YYYY-MM-DD）",
    )
    parser.add_argument(
        "--end-date",
        type=str,
        default=None,
        help="覆盖大盘截止日期（默认今天，格式 YYYY-MM-DD）",
    )
    parser.add_argument(
        "--show-benchmarks",
        action="store_true",
        help="在看板单元格下方附带显示行业大盘区间（默认仅展示品线数据）",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="报告输出目录（默认读取配置中的 report.output_dir，通常为 ./output）",
    )
    return parser


def main(argv: List[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    # Default to --demo if no mode flag is passed so first-time users get an immediate result
    use_demo = args.demo or (not args.live and not args.login)
    cfg = load_config(args.config, allow_example_fallback=use_demo)

    if args.login:
        from src.fetcher.browser import interactive_login

        interactive_login(cfg)
        return 0

    output_dir = Path(args.output_dir or cfg.get("report", {}).get("output_dir", "./output"))
    title_prefix = cfg.get("report", {}).get("title_prefix", "品线当日大盘对照看板")

    if use_demo:
        demo_dir = Path(__file__).resolve().parent / "demo"
        benchmarks, campaigns, meta = _load_demo_inputs(demo_dir)
        report = build_comparison_report(
            cfg,
            benchmarks,
            campaigns,
            campaign_date=meta["campaign_date"],
            campaign_updated_at=meta["campaign_updated_at"],
            benchmark_start_date=args.start_date or meta["benchmark_start_date"],
            benchmark_end_date=args.end_date or meta["benchmark_end_date"],
            benchmark_data_updated_at=meta["benchmark_data_updated_at"],
            show_benchmark_values=True if args.show_benchmarks else None,
        )
        stamp = f"demo-{meta['campaign_date']}"
    else:
        from src.fetcher.browser import open_persistent_context
        from src.fetcher.industry_fetcher import fetch_industry_benchmarks
        from src.fetcher.juguang_fetcher import fetch_today_campaigns

        today_str = date.today().isoformat()
        start_date = args.start_date or cfg["schedule"]["benchmark_start_date"]
        end_date = args.end_date or today_str

        with open_persistent_context(cfg) as context:
            benchmarks, bm_updated_at = fetch_industry_benchmarks(
                context, cfg, start_date=start_date, end_date=end_date
            )
            campaigns, cp_updated_at = fetch_today_campaigns(
                context, cfg, target_date=today_str
            )

        report = build_comparison_report(
            cfg,
            benchmarks,
            campaigns,
            campaign_date=today_str,
            campaign_updated_at=cp_updated_at,
            benchmark_start_date=start_date,
            benchmark_end_date=end_date,
            benchmark_data_updated_at=bm_updated_at,
            show_benchmark_values=True if args.show_benchmarks else None,
        )
        stamp = datetime.now().strftime("%Y%m%d-%H%M")

    html_path = write_html_report(report, output_dir / f"benchmark-report-{stamp}.html", title_prefix=title_prefix)
    json_path = _serialize_report_json(report, output_dir / f"benchmark-report-{stamp}.json")
    _print_console_summary(report, html_path, json_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
