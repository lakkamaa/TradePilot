# TradePilot

TradePilot 是一个面向 A 股短线交易的本地辅助决策系统。它不自动下单，不承诺收益，也不替代你的判断；它更像一张盘中/盘尾的交易纪律工作台，把市场状态、持仓、自选股、候选股、交易预案和交易记录放在同一条流程里，帮助使用者减少无计划操作、追涨杀跌和弱市重仓。

> 当前版本：v0.1  
> 运行方式：本地运行  
> 市场范围：A 股  
> 项目定位：交易辅助、诊断解释、预案约束、交易记录，不自动下单

## 为什么做 TradePilot

很多交易工具会强调“发现机会”，但短线交易里更难的常常是执行纪律：什么情况下不追、什么情况下减仓、换股是否真的值得、弱市是否还应该扩大仓位。

TradePilot 的核心目标不是给出一句简单的“买/卖”，而是把每次操作拆成可复核的层次：

- 当前市场是否支持进攻。
- 单票机会和风险是否匹配。
- 当前仓位是否超过系统建议上限。
- 止损、止盈、做 T、禁买条件是否清楚。
- 候选股是否明显优于当前持仓。
- 实际操作是否能留下记录，方便后续复盘。

## 界面展示

### 市场概览

![TradePilot 市场概览](docs/assets/tradepilot-overview.png)

### 单票诊断

![TradePilot 单票诊断](docs/assets/single-stock-diagnosis.png)

### 自选候选排序

![TradePilot 自选候选排序](docs/assets/watchlist-ranking.png)

> 截图来自本地演示视图和公开行情信息。交易记录页面涉及个人交易隐私，公开文档中不展示。

## 功能概览

- 市场状态：查看主要指数、市场情绪、涨跌家数、总仓位上限和刷新点。
- 市场上下文：用行业指数和个股行业归属判断当前风格偏成长、周期还是防守。
- 持仓管理：维护当前持仓，支持手动校正持仓。
- 自选池：维护关注股票，支持添加、删除、诊断和排序。
- 单票诊断：根据行情、技术结构、市场状态输出机会分、风险分、建议动作和执行预案。
- 交易预案：生成止损、止盈、仓位上限、做 T 条件、禁止操作和复核点。
- 方向与建仓：结合市场、持仓和自选池，生成轮动方向和候选分组。
- 换股比较：比较候选股与当前持仓，避免为了换股而换股。
- 交易闭环：记录买入/卖出，自动更新持仓数量和成本，保存交易记录。
- AI 解释：可选接入 OpenAI 兼容 API，用于解释诊断结果和交易预案。

## 它不是什么

- 不是荐股系统。
- 不是自动交易程序。
- 不连接券商账户。
- 不保证数据实时、完整或准确。
- 不承诺收益，也不承担任何交易结果。

完整责任边界见 [免责声明](DISCLAIMER.md)。

## 技术栈

- 后端：FastAPI、DuckDB、Pandas、HTTPX
- 行情源：东方财富直连、腾讯、新浪、Yahoo、AKShare、Tushare 兜底
- 前端：Vue 3、TypeScript、Vite、lucide-vue-next
- 运行管理：uv、npm

## 目录结构

```text
TradePilot/
├─ tradepilot/               # 后端应用
│  ├─ api/                   # FastAPI 路由
│  ├─ core/                  # 配置
│  ├─ providers/             # 多数据源行情 Provider
│  ├─ services/              # 评分、市场状态、诊断、预案、AI
│  ├─ app.py                 # FastAPI 入口
│  ├─ database.py            # DuckDB 表结构和数据操作
│  └─ models.py              # Pydantic 模型
├─ frontend/                 # Vue 前端
│  ├─ src/
│  └─ package.json
├─ scripts/                  # 数据源检测脚本
├─ docs/                     # 产品规划、数据源说明和截图
├─ data/                     # 本地 DuckDB 数据库，默认不提交
├─ .env.example              # 环境变量模板
└─ pyproject.toml            # Python 项目配置
```

## 环境要求

- Python 3.12+
- Node.js 18+
- uv
- npm

## 安装配置

安装后端依赖：

```powershell
uv sync
```

安装前端依赖：

```powershell
cd frontend
npm install
```

复制环境变量模板：

```powershell
Copy-Item .env.example .env
```

按需填写 `.env`：

```env
TUSHARE_TOKEN=
ACCOUNT_EQUITY=100000
RISK_PROFILE=balanced
JQDATA_USERNAME=
JQDATA_PASSWORD=
LLM_API_KEY=
LLM_BASE_URL=
LLM_MODEL=
```

说明：

- `.env`、`.env.*`、本地数据库和日志不要提交到 Git。
- `ACCOUNT_EQUITY` 只用于仓位和风险测算，请在本地填写自己的假设值。
- Tushare 当前主要作为可用时的补充源。
- JQData 目前不是 v0.1 必需项。
- AI API 使用 OpenAI 兼容的 `/chat/completions` 格式，提供商不限。

## 启动项目

启动后端：

```powershell
uv run uvicorn tradepilot.app:app --host 127.0.0.1 --port 8000
```

启动前端：

```powershell
cd frontend
npm run dev
```

访问：

```text
http://127.0.0.1:5173
```

首次启动会自动创建本地 DuckDB 数据库。默认不会写入任何真实持仓或交易记录，使用者可以在前端自行添加持仓、自选股和交易记录。

## 常用流程

1. 打开前端，查看市场状态和市场上下文。
2. 添加当前持仓和自选池。
3. 点击「刷新诊断」，生成持仓诊断、自选候选排序和方向建议。
4. 查看单票诊断，确认机会分、风险分、主线核心度、预期收益风险和交易预案。
5. 若需要换股，使用「换股比较」检查候选股是否明显优于当前持仓。
6. 执行真实交易前，在券商软件中独立确认价格、盘口、公告、风险和个人仓位。
7. 交易后用「记录买卖」保存操作，后续复盘时对照当时的诊断快照。

## 如何理解诊断结果

诊断结果不是单一的“买/卖”指令，而是分层判断：

- 个股判断：这只股票本身是否还值得持有或观察。
- 市场约束：当前市场是否允许进攻，是否需要控制总仓位。
- 仓位约束：当前单票仓位是否超过系统建议上限。
- 预案触发：跌破止损、冲高回落、放量滞涨、回踩转强等条件出现后怎么处理。

例如一只股票显示「持有」，同时预案里写「冲高回落减仓」，通常表示个股结构尚未完全破坏，但当前仓位、市场或风险条件不支持继续激进持有；如果出现触发条件，就应优先降低风险。

## 数据源检测

检测单只股票数据源：

```powershell
uv run python scripts/check_data_sources.py --stock 600000
```

测试市场状态接口：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/market/status
```

更多说明见：

- [数据源连通性测试](docs/data-source-testing.md)
- [TradePilot v0.1 产品规划](docs/tradepilot-v0.1-product-plan.md)

## API 概览

```text
GET  /api/health
GET  /api/settings/status
GET  /api/market/status
POST /api/market/context

GET  /api/positions
POST /api/positions

GET  /api/watchlist
POST /api/watchlist
DELETE /api/watchlist/{stock_code}

GET  /api/trades
POST /api/trades

POST /api/diagnose
POST /api/analyze
POST /api/direction-plan
POST /api/compare
```

## 开发验证

后端编译检查：

```powershell
uv run python -m compileall tradepilot scripts
```

前端构建检查：

```powershell
cd frontend
npm run build
```

## 隐私与安全

TradePilot 默认本地运行，本地数据库位于 `data/`。公开仓库、截图、issue 或 PR 前，请确认没有包含：

- API token、模型供应商 key、数据源账号和密码。
- 真实持仓成本、数量、交易记录、备注和账户规模。
- 券商页面、账户截图或能够定位个人身份的信息。
- 本地 `.env`、`.env.*`、DuckDB 文件和日志。

更多说明见 [安全说明](SECURITY.md)。

## 当前限制

- 不接券商账户，不自动下单。
- 当前交易记录需要手动录入。
- 新闻、龙虎榜、板块资金、完整复盘和回测仍未完成。
- 行情源依赖公开接口或用户自备权限，可能受网络、代理、接口变更、访问频率和服务条款影响。
- 评分和预案仍是 v0.1 规则，后续需要结合更多复盘样本继续校准。

## 路线图

- 更稳定的数据源降级和缓存策略。
- 更完整的复盘视图，包括胜率、盈亏来源和执行偏差。
- 新闻、公告、龙虎榜和板块资金接入。
- 面向个人风格的评分校准。
- 更完整的测试覆盖。

## 许可证

TradePilot 采用 [MIT 许可证](LICENSE)。简而言之，你可以自由使用、复制、修改和分发本项目，但需要保留原始版权和许可证声明；项目按现状提供，不对使用结果承担担保或赔偿责任。

如果你更习惯中文说明，可以先看 [MIT 许可证中文说明](LICENSE.zh-CN.md)。正式法律文本以 [LICENSE](LICENSE) 中的英文 MIT 原文为准。

## 风险声明

TradePilot 只提供辅助分析、交易纪律约束和复盘记录，不构成投资建议。A 股短线交易风险较高，所有交易决策和盈亏结果均由使用者自行承担。
