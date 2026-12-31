from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from run_monitor import main as cli_main
from src.benchmark_engine import (
    build_comparison_report,
    evaluate_metric,
    parse_benchmark_range,
    parse_numeric_metric,
)
from src.config_loader import load_config
from src.fetcher.industry_fetcher import resolve_optimization_goals
from src.fetcher.juguang_fetcher import infer_ad_type_from_name, match_product_line
from src.models import CampaignMetric, IndustryBenchmark, MetricRange
from src.report_renderer import render_html_report


class BenchmarkEngineTests(unittest.TestCase):
    def test_parse_benchmark_range_formats(self) -> None:
        r_pct = parse_benchmark_range("10.13%~13.55%")
        self.assertEqual(r_pct, MetricRange(low=10.13, high=13.55, is_percent=True))

        r_cost = parse_benchmark_range("0.45~0.59")
        self.assertEqual(r_cost, MetricRange(low=0.45, high=0.59, is_percent=False))

        # Reversed order is normalized automatically
        r_rev = parse_benchmark_range("15.0 - 8.5")
        self.assertEqual(r_rev, MetricRange(low=8.5, high=15.0, is_percent=False))

        self.assertIsNone(parse_benchmark_range("--"))
        self.assertIsNone(parse_benchmark_range(None))

    def test_parse_numeric_metric(self) -> None:
        self.assertAlmostEqual(parse_numeric_metric("12.02%"), 12.02)
        self.assertAlmostEqual(parse_numeric_metric("¥0.47"), 0.47)
        self.assertAlmostEqual(parse_numeric_metric("1,234.50"), 1234.50)
        self.assertIsNone(parse_numeric_metric("-"))

    def test_ctr_polarity_higher_is_better(self) -> None:
        bm = MetricRange(low=8.0, high=11.0, is_percent=True)
        self.assertEqual(evaluate_metric("ctr", 11.5, bm).grade, "good")
        self.assertEqual(evaluate_metric("ctr", 7.5, bm).grade, "bad")
        self.assertEqual(evaluate_metric("ctr", 8.0, bm).grade, "mid")
        self.assertEqual(evaluate_metric("ctr", 11.0, bm).grade, "mid")

    def test_cost_polarity_lower_is_better(self) -> None:
        bm = MetricRange(low=0.45, high=0.60)
        self.assertEqual(evaluate_metric("cpc", 0.40, bm, event_count=100).grade, "good")
        self.assertEqual(evaluate_metric("cpc", 0.65, bm, event_count=100).grade, "bad")
        self.assertEqual(evaluate_metric("cpc", 0.50, bm, event_count=100).grade, "mid")

    def test_zero_event_guardrail_prevents_false_good(self) -> None:
        bm = MetricRange(low=15.0, high=28.0)
        cell = evaluate_metric("cpe", 0.0, bm, event_count=0)
        self.assertEqual(cell.grade, "na")
        self.assertIn("暂无互动", cell.display_text)

        cpti_cell = evaluate_metric("cpti", 0.0, bm, event_count=0)
        self.assertEqual(cpti_cell.grade, "na")
        self.assertIn("暂无深度种草", cpti_cell.display_text)

    def test_campaign_name_matching(self) -> None:
        self.assertEqual(infer_ad_type_from_name("12月-蒸汽眼罩-经典-信息流"), "f")
        self.assertEqual(infer_ad_type_from_name("12月-眼部精华-SEM搜索"), "s")
        self.assertIsNone(infer_ad_type_from_name("12月-品牌专区"))

        cfg = load_config("config.example.json")
        self.assertEqual(
            match_product_line("12月-护眼贴-信息流-放量组", cfg["product_lines"]),
            "护眼贴·叶黄素款",
        )

    def test_comparison_report_and_html_rendering(self) -> None:
        cfg = load_config("config.example.json")
        benchmarks = [
            IndustryBenchmark(
                category_key="steam_eye_mask",
                category_name="蒸汽眼罩",
                ad_type="f",
                ctr=MetricRange(8.0, 11.0, is_percent=True),
                cpc=MetricRange(0.45, 0.60),
                cpe=MetricRange(12.0, 20.0),
                cpti=MetricRange(15.0, 30.0),
            )
        ]
        campaigns = [
            CampaignMetric(
                product_line="蒸汽眼罩·经典款",
                ad_type="f",
                ctr=12.5,
                cpc=0.40,
                cpe=0.0,
                cpti=35.0,
                clicks=200,
                interactions=0,
                deep_seeding_users=5,
            )
        ]

        report = build_comparison_report(
            cfg,
            benchmarks,
            campaigns,
            campaign_date="2026-12-25",
            campaign_updated_at="14:46",
            benchmark_start_date="2026-12-14",
            benchmark_end_date="2026-12-25",
            benchmark_data_updated_at="2026-12-23",
            show_benchmark_values=False,
        )

        self.assertEqual(report.summary["good"], 2)
        self.assertEqual(report.summary["bad"], 1)
        self.assertEqual(report.summary["na"], 1)
        self.assertGreaterEqual(report.summary["missing_lines"], 1)

        html = render_html_report(report)
        self.assertIn("12.50%", html)
        self.assertIn("0.00（暂无互动）", html)
        self.assertIn("当日广告组列表中暂无该品线数据", html)
        # Benchmark range text must stay hidden when show_benchmark_values=False
        self.assertNotIn("大盘 8.00%~11.00%", html)

    def test_cli_demo_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            code = cli_main(["--demo", "--output-dir", tmpdir])
            self.assertEqual(code, 0)
            html_files = list(Path(tmpdir).glob("*.html"))
            json_files = list(Path(tmpdir).glob("*.json"))
            self.assertEqual(len(html_files), 1)
            self.assertEqual(len(json_files), 1)

            payload = json.loads(json_files[0].read_text(encoding="utf-8"))
            self.assertEqual(payload["summary"]["evaluated_rows"], 12)
            self.assertEqual(payload["summary"]["missing_lines"], 1)

    def test_resolve_optimization_goals_by_ad_type(self) -> None:
        cfg = load_config("config.example.json")
        filters_cfg = cfg["industry_filters"]
        ad_types = {item["code"]: item for item in filters_cfg["ad_types"]}

        self.assertEqual(
            resolve_optimization_goals(filters_cfg, ad_types["f"]),
            ["点击量", "互动量"],
        )
        self.assertEqual(
            resolve_optimization_goals(filters_cfg, ad_types["s"]),
            ["点击量"],
        )
        # Fallback to top-level optimization_goal when ad_type omits optimization_goals
        self.assertEqual(
            resolve_optimization_goals({"optimization_goal": "点击量"}, {"code": "s", "label": "搜索"}),
            ["点击量"],
        )


if __name__ == "__main__":
    unittest.main()
