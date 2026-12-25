from __future__ import annotations

from html import escape
from pathlib import Path

from .models import ComparisonReport, METRIC_ORDER


def render_html_report(report: ComparisonReport, *, title_prefix: str = "品线当日大盘对照看板") -> str:
    """Render a self-contained HTML dashboard with red/green benchmark highlighting."""
    title = f"{title_prefix}（{report.campaign_date} {report.campaign_updated_at}）"

    summary = report.summary
    good_cnt = summary.get("good", 0)
    bad_cnt = summary.get("bad", 0)
    mid_cnt = summary.get("mid", 0)
    na_cnt = summary.get("na", 0)

    body_rows: list[str] = []
    total_groups = len(report.groups)

    for g_idx, group in enumerate(report.groups):
        is_last_group = g_idx == total_groups - 1
        group_end_cls = "" if is_last_group else ' class="group-end"'

        if group.is_missing:
            body_rows.append(
                f"""        <tr{group_end_cls}>
          <td class="col-line">{escape(group.product_line)}</td>
          <td class="col-type"><span class="tag">f / s</span></td>
          <td class="empty" colspan="4">当日广告组列表中暂无该品线数据</td>
        </tr>"""
            )
            continue

        rowspan = len(group.rows)
        for r_idx, row in enumerate(group.rows):
            is_last_in_group = r_idx == rowspan - 1
            tr_cls = ' class="group-end"' if (is_last_in_group and not is_last_group) else ""

            line_td = ""
            if r_idx == 0:
                line_td = (
                    f'\n          <td class="col-line" rowspan="{rowspan}">'
                    f"{escape(row.product_line)}"
                    f'<div class="sub-cat">大盘：{escape(row.category_name)}</div></td>'
                )

            metric_tds: list[str] = []
            for metric in METRIC_ORDER:
                cell = row.cells[metric]
                bm_html = ""
                if report.show_benchmark_values and cell.benchmark_text:
                    bm_html = f'<div class="bm-hint">大盘 {escape(cell.benchmark_text)}</div>'
                metric_tds.append(
                    f'          <td class="{cell.grade}">{escape(cell.display_text)}{bm_html}</td>'
                )

            body_rows.append(
                f"""        <tr{tr_cls}>{line_td}
          <td class="col-type"><span class="tag">{escape(row.ad_type_label)}</span></td>
{chr(10).join(metric_tds)}
        </tr>"""
            )

    notes_html = ""
    if report.notes:
        items = "\n".join(f"      <li>{escape(n)}</li>" for n in report.notes)
        notes_html = f"""  <div class="notes">
    <div class="notes-title">异常与口径备注</div>
    <ul>
{items}
    </ul>
  </div>"""

    mode_badge = (
        "含大盘对照区间" if report.show_benchmark_values else "仅展示品线数据（不暴露大盘数值）"
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{escape(title)}</title>
<style>
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0;
    padding: 0;
    background: #f8fafc;
    color: #0f172a;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 13px;
    line-height: 1.45;
  }}
  .page {{
    max-width: 1020px;
    margin: 0 auto;
    padding: 20px 22px 24px;
  }}
  .card {{
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 18px 20px;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
  }}
  .header {{
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px 16px;
    margin-bottom: 14px;
  }}
  .title {{
    margin: 0 0 4px 0;
    font-size: 17px;
    font-weight: 700;
    color: #0f172a;
  }}
  .meta {{
    font-size: 12px;
    color: #64748b;
  }}
  .kpi-pills {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }}
  .pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    background: #f1f5f9;
    color: #334155;
  }}
  .pill-good {{ background: rgba(220, 38, 38, 0.10); color: #dc2626; }}
  .pill-bad {{ background: rgba(22, 163, 74, 0.10); color: #16a34a; }}
  .bar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px 16px;
    margin-bottom: 10px;
  }}
  .mode-chip {{
    font-size: 11.5px;
    color: #475569;
    background: #f1f5f9;
    padding: 2px 8px;
    border-radius: 4px;
  }}
  .legend {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
    font-size: 12px;
  }}
  .legend-item {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    color: #64748b;
  }}
  .dot {{
    width: 9px;
    height: 9px;
    border-radius: 2px;
    display: inline-block;
  }}
  .dot-good {{ background: #dc2626; }}
  .dot-bad {{ background: #16a34a; }}
  .dot-mid {{ background: #94a3b8; }}
  .table-wrap {{
    width: 100%;
    overflow-x: auto;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }}
  thead th {{
    background: #f8fafc;
    color: #475569;
    font-weight: 600;
    font-size: 12px;
    padding: 10px 14px;
    border-bottom: 1px solid #e2e8f0;
    white-space: nowrap;
  }}
  thead th:nth-child(1),
  thead th:nth-child(2) {{
    text-align: left;
  }}
  tbody td {{
    padding: 9px 14px;
    border-bottom: 1px solid #e2e8f0;
    white-space: nowrap;
  }}
  tbody tr:last-child td {{
    border-bottom: none;
  }}
  tbody tr.group-end td {{
    border-bottom: 1.5px solid #cbd5e1;
  }}
  td.col-line {{
    text-align: left;
    font-weight: 600;
    color: #0f172a;
    background: #ffffff;
  }}
  .sub-cat {{
    font-size: 11px;
    font-weight: 400;
    color: #94a3b8;
    margin-top: 2px;
  }}
  td.col-type {{
    text-align: left;
  }}
  .tag {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 11.5px;
    font-weight: 600;
    background: #f1f5f9;
    color: #334155;
  }}
  td.good {{
    color: #dc2626;
    font-weight: 700;
    background: rgba(220, 38, 38, 0.08);
  }}
  td.bad {{
    color: #16a34a;
    font-weight: 700;
    background: rgba(22, 163, 74, 0.08);
  }}
  td.mid {{
    color: #0f172a;
  }}
  td.na {{
    color: #94a3b8;
  }}
  td.empty {{
    color: #94a3b8;
    font-style: italic;
    text-align: center;
  }}
  .bm-hint {{
    font-size: 11px;
    font-weight: 400;
    color: #64748b;
    margin-top: 2px;
  }}
  .notes {{
    margin-top: 12px;
    padding: 10px 14px;
    border-radius: 8px;
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    font-size: 12px;
    color: #475569;
  }}
  .notes-title {{
    font-weight: 600;
    color: #334155;
    margin-bottom: 4px;
  }}
  .notes ul {{
    margin: 0;
    padding-left: 18px;
  }}
  .notes li {{
    margin: 2px 0;
  }}
  @media (prefers-color-scheme: dark) {{
    html, body {{ background: #0f172a; color: #f8fafc; }}
    .card {{ background: #1e293b; border-color: #334155; }}
    .title, td.col-line, td.mid {{ color: #f8fafc; background: transparent; }}
    thead th {{ background: #0f172a; color: #cbd5e1; border-color: #334155; }}
    tbody td {{ border-color: #334155; }}
    tbody tr.group-end td {{ border-color: #475569; }}
    .table-wrap, .notes {{ border-color: #334155; }}
    .notes {{ background: #0f172a; color: #cbd5e1; }}
    .tag, .mode-chip, .pill {{ background: #334155; color: #e2e8f0; }}
    td.good {{ color: #f87171; background: rgba(248, 113, 113, 0.14); }}
    td.bad {{ color: #4ade80; background: rgba(74, 222, 128, 0.14); }}
  }}
</style>
</head>
<body>
  <div class="page">
    <div class="card">
      <div class="header">
        <div>
          <h1 class="title">{escape(title)}</h1>
          <div class="meta">账户：{escape(report.account_name)} · 聚光当日：{escape(report.campaign_date)}（更新时间 {escape(report.campaign_updated_at)}） · 大盘筛选：{escape(report.benchmark_start_date)} 至 {escape(report.benchmark_end_date)}</div>
        </div>
        <div class="kpi-pills">
          <span class="pill pill-good">优于大盘 {good_cnt} 项</span>
          <span class="pill pill-bad">劣于大盘 {bad_cnt} 项</span>
          <span class="pill">区间内 {mid_cnt} 项</span>
          <span class="pill">无事件/待观察 {na_cnt} 项</span>
        </div>
      </div>
      <div class="bar">
        <span class="mode-chip">{escape(mode_badge)}</span>
        <div class="legend">
          <span class="legend-item"><span class="dot dot-good"></span>标红 = 优秀（CTR高于大盘 / 成本低于大盘）</span>
          <span class="legend-item"><span class="dot dot-bad"></span>标绿 = 待优化（CTR低于大盘 / 成本高于大盘）</span>
          <span class="legend-item"><span class="dot dot-mid"></span>无色 = 大盘区间内 / 暂无事件</span>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>投放品线</th>
              <th>广告类型</th>
              <th>CTR</th>
              <th>CPC</th>
              <th>CPE</th>
              <th>CPTI</th>
            </tr>
          </thead>
          <tbody>
{chr(10).join(body_rows)}
          </tbody>
        </table>
      </div>
{notes_html}
    </div>
  </div>
</body>
</html>
"""


def write_html_report(report: ComparisonReport, output_path: str | Path, *, title_prefix: str = "品线当日大盘对照看板") -> Path:
    """Write rendered HTML dashboard to disk and return the resolved path."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    html = render_html_report(report, title_prefix=title_prefix)
    path.write_text(html, encoding="utf-8")
    return path.resolve()
