# 小红书竞价行业大盘 × 聚光品线当日对照监控系统

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Playwright](https://img.shields.io/badge/Automation-Playwright-2EAD33?logo=playwright&logoColor=white)](https://playwright.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

一套面向小红书信息流（FEED）与搜索（SEM）投放运营的 **盘中大盘对照自动化监控系统**：自动从**小红书合作伙伴平台（竞价行业大盘）**拉取多类目 × 双广告类型的行业基准区间，与**聚光平台**当日品线实时指标（`CTR / CPC / CPE / CPTI`）进行双向规则比对，自动过滤「零互动误判」并生成红绿高亮 HTML 监控看板。

> **设计目标**：解决投放运营盘中巡检时「跨平台反复切筛选、四级类目易选错、人工比对 10+ 组大盘区间耗时长、0.00 成本易误判」等痛点，将单次盘中大盘对照从 **25–30 分钟人工操作** 压缩至 **1–2 分钟一键完成**。

---

## 看板效果预览（脱敏 Demo 数据）

![品线当日大盘对照看板预览](docs/preview-dashboard.png)

> 上图由本项目内置的离线演练模式（`python run_monitor.py --demo`）实时渲染生成；所有品牌、品线与指标均为脱敏构造数据，完整展示 **优于大盘（标红）**、**劣于大盘（标绿）**、**大盘区间内（无色）**、**0 互动防误判（灰标跳过）** 以及 **待上线品线自动占位** 五种业务状态。

---

## 系统架构与数据流

```mermaid
flowchart LR
    A["小红书合作伙伴平台<br/>竞价行业大盘 (波段起始日~今天)"] --> B["Playwright 自动化采集<br/>5 商业类目 × 信息流/搜索"]
    C["小红书聚光平台<br/>推广 › 广告组 (当日实时)"] --> D["品线映射与流量分类<br/>config.json 关键词规则"]
    B --> E["核心比对引擎<br/>benchmark_engine.py"]
    D --> E
    E --> F{"防误判校验<br/>0.00 且事件数=0?"}
    F -- 是 --> G["标灰跳过（暂无互动/种草）"]
    F -- 否 --> H["双向极性判定<br/>CTR 高红低绿 / 成本低红高绿"]
    G --> I["HTML 看板 + JSON 明细<br/>report_renderer.py"]
    H --> I
```

---

## 核心特性

1. **四级商业类目精确匹配与分流量推广目标口径**
   - 通过 `config.json` 配置四级类目精确路径与 `exclude_keywords`（如筛选「眼部精华」时自动排除「眼部精华油」，筛选「眼罩」时排除「蒸汽眼罩」），避免搜索下拉误选。
   - 支持按广告类型独立配置行业大盘的「推广目标」多选组合：默认 **信息流（f）同时筛选「点击量 + 互动量」**、**搜索（s）筛选「点击量」**。
2. **多维度双向 KPI 判定引擎**
   - **效率型指标（CTR）**：高于大盘上限标红（优秀），低于大盘下限标绿（待优化），区间内保持无色。
   - **成本型指标（CPC / CPE / CPTI）**：低于大盘下限标红（优秀），高于大盘上限标绿（待优化），区间内保持无色。
3. **盘中「零事件」防误判护栏**
   - 盘中早期某些搜索广告组尚无互动或深度种草，后台成本显示 `0.00`。引擎结合事件量校验，自动将其标注为 `0.00（暂无互动）` 并保持中性色，杜绝将无转化误判为「极低成本优秀」。
4. **双模式驱动：独立脚本 + AI Agent / MCP SOP**
   - **独立脚本模式**：`run_monitor.py` 支持 `--demo`（离线演示）、`--login`（持久化登录）、`--live`（实时抓取并出图）。
   - **AI Agent + Playwright MCP 模式**：业务规则与操作步骤同步沉淀在 [`docs/SOP_AGENT_MCP.md`](docs/SOP_AGENT_MCP.md)，可直接接入支持 MCP 的 AI Agent，实现对话中说一句「更新今天的大盘数据」即可自动巡检出表。
5. **零敏感信息与汇报脱敏视图**
   - 默认输出「仅展示品线数据，不暴露行业大盘具体区间」的简洁视图（适合团队群汇报），同时支持 `--show-benchmarks` 参数展开区间用于深度复盘。
   - `.gitignore` 严格隔离 `browser_profile/`、`config.json`、`output/` 与 Cookie 文件，源码库零凭据、零真实业务数据。

---

## 快速体验（30 秒离线运行 Demo）

核心比对引擎与看板渲染器 **仅依赖 Python 标准库**，克隆后无需安装浏览器或登录账号即可直接运行：

```bash
git clone https://github.com/ran031211/xhs-benchmark-monitor.git
cd xhs-benchmark-monitor

# 1. 运行离线脱敏 Demo（自动在 ./output 生成 HTML 看板与 JSON 明细）
python run_monitor.py --demo

# 2. 若希望在看板中同步展示行业大盘区间（复盘模式）
python run_monitor.py --demo --show-benchmarks

# 3. 运行单元测试
python -m unittest discover -s tests -v
```

打开 `./output/benchmark-report-demo-2026-12-25.html` 即可查看交互式红绿监控看板（支持浏览器浅色/深色模式自动适配）。

---

## 实盘接入指南（连接真实投放账户）

### 1. 安装浏览器自动化依赖

```bash
pip install -r requirements.txt
```

> 默认复用本机已安装的 Google Chrome（`channel: "chrome"`），并将登录态保存在本地 `./browser_profile` 目录中。

### 2. 创建本地配置

```bash
cp config.example.json config.json
```

在 `config.json` 中填入你的子账户 `vseller_id`、波段起始日期 `benchmark_start_date` 以及品线关键词映射（也可通过环境变量 `XHS_VSELLER_ID` 注入，避免写入文件）。

### 3. 首次登录与实时运行

```bash
# 首次运行：弹出浏览器完成合作伙伴平台登录并保存本地会话
python run_monitor.py --login

# 日常盘中巡检：自动拉取大盘 + 聚光当日数据并生成红绿看板
python run_monitor.py --live
```

---

## 项目目录结构

```text
xhs-benchmark-monitor/
├── run_monitor.py                 # CLI 统一入口（--demo / --live / --login）
├── config.example.json            # 类目路径、品线映射与筛选口径配置模板
├── requirements.txt               # 依赖清单（核心引擎零第三方依赖，实盘抓取需 Playwright）
├── src/
│   ├── models.py                  # 类型化数据结构（MetricRange / CampaignMetric / ComparisonReport）
│   ├── config_loader.py           # 配置加载、校验与环境变量覆盖
│   ├── benchmark_engine.py        # 区间解析、双向标色判定、零事件防误判与缺失品线检测
│   ├── report_renderer.py         # 自适应明暗主题 HTML 看板生成器
│   └── fetcher/
│       ├── browser.py             # Playwright 持久化 Chrome 会话管理
│       ├── industry_fetcher.py    # 合作伙伴平台「竞价行业大盘」多类目×双类型抓取
│       └── juguang_fetcher.py     # 聚光平台当日广告组数据解析与品线归类
├── demo/
│   ├── sample_benchmarks.json     # 脱敏行业大盘区间示例数据
│   └── sample_campaigns.json      # 脱敏聚光当日品线示例数据
├── docs/
│   ├── SOP_AGENT_MCP.md           # AI Agent + Playwright MCP 交互式执行 SOP
│   └── preview-dashboard.png      # 看板效果预览图
└── tests/
    └── test_benchmark_engine.py   # 单元测试与端到端 CLI 回归测试
```

---

## 业务提效与工程思考

| 维度 | 改造前（人工盘中巡检） | 改造后（自动化监控系统） |
| --- | --- | --- |
| **单次耗时** | 25–30 分钟（5 类目 × 2 广告类型切换 + 聚光核对 + 手动标色） | **1–2 分钟**（一键执行 / 对话触发） |
| **类目准确性** | 下拉模糊匹配易误选近似类目（如眼部精华油 / 蒸汽眼罩混选） | 四级类目精确路径 + 排除词校验 |
| **口径一致性** | 易把盘中 0 互动的 `0.00` 成本误标为低成本优秀 | 内置零事件防误判护栏，统一标灰备注 |
| **可复现性** | 依赖个人操作记忆，难以交接 | 配置与代码解耦 + 完整单元测试 + Agent MCP SOP |

---

## 安全与免责声明

- **无费用与只读约束**：本工具全程仅执行只读页面查询与本地看板渲染，不会修改任何广告计划/预算/出价，也不会产生额外广告投放费用或发送外部消息。
- 本仓库为投放数据运营自动化工具框架，内置数据均为脱敏演示样本，不包含任何真实品牌商业数据、账户 ID 或登录凭据。
- 使用实盘抓取模式时，请遵守平台合规规范，控制采集频率，仅用于已获授权的自有/代运营投放账户的数据监控。
