# TradePilot

TradePilot 是一个面向 A 股短线交易的本地辅助决策系统。它不是自动交易程序，也不承诺收益；它的目标是把持仓、自选股、候选股、交易预案和实际买卖记录串起来，帮助盘中/盘尾交易时减少无计划操作、追涨杀跌和弱市重仓。

> 当前版本：v0.1  
> 运行方式：本地运行  
> 市场范围：A 股  
> 产品定位：交易辅助、诊断解释、预案约束、交易记录，不自动下单

## 功能概览

- 市场状态：查看主要指数、市场情绪、总仓位/单票仓位建议。
- 持仓管理：维护当前持仓，支持手动校正持仓。
- 自选池：维护关注股票，支持添加、删除、诊断和排序。
- 单票诊断：根据行情、技术结构、市场状态输出机会分、风险分、建议动作。
- 交易预案：生成止损、止盈、仓位上限、做 T 条件、禁止操作和复核点。
- 换股比较：比较候选股与当前持仓，避免为了换股而换股。
- 交易闭环：记录买入/卖出，自动更新持仓数量和成本，保存交易记录。
- AI 解释：可选接入 OpenAI 兼容 API，用于解释诊断结果和交易预案。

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
│  ├─ core/                  # 配置和初始数据
│  ├─ providers/             # 多数据源行情 Provider
│  ├─ services/              # 评分、市场状态、诊断、预案、AI
│  ├─ app.py                 # FastAPI 入口
│  ├─ database.py            # DuckDB 表结构和数据操作
│  └─ models.py              # Pydantic 模型
├─ frontend/                 # Vue 前端
│  ├─ src/
│  └─ package.json
├─ scripts/                  # 数据源检测脚本
├─ docs/                     # 产品规划和数据源说明
├─ data/                     # 本地 DuckDB 数据库
├─ .env.example              # 环境变量模板
└─ pyproject.toml            # Python 项目配置
```

## 环境准备

要求：

- Python 3.12+
- Node.js 18+
- uv
- npm

安装后端依赖：

```powershell
uv sync
```

安装前端依赖：

```powershell
cd frontend
npm install
```

## 环境变量

复制 `.env.example` 为 `.env`：

```powershell
Copy-Item .env.example .env
```

可配置项：

```env
TUSHARE_TOKEN=
JQDATA_USERNAME=
JQDATA_PASSWORD=
LLM_API_KEY=
LLM_BASE_URL=
LLM_MODEL=
```

说明：

- `.env` 不要提交到 Git。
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

## 常用流程

### 1. 刷新市场和持仓诊断

进入前端后点击「刷新诊断」。系统会：

- 获取市场状态。
- 诊断当前持仓。
- 诊断自选池股票。
- 生成持仓诊断卡、自选候选排序和交易预案。

### 2. 查看单票诊断

在「单票诊断」中输入股票代码，例如：

```text
603002
```

系统会返回：

- 当前价格和涨跌幅。
- 机会分、风险分、评级和动作。
- 持有/观察/减仓/候选等结论。
- 止损价、止盈目标、仓位上限。
- 触发条件、禁止操作和风控约束。

### 3. 记录买入/卖出

在「记录买卖」中选择买入或卖出：

- 买入：填写股票代码、成交价、数量。股票名称可以留空，后端会尽量自动补全。
- 卖出：从当前持仓下拉选择股票，填写成交价和数量。
- 数量必须是 100 股的整数倍。
- 买入会自动新增或加权更新持仓成本。
- 卖出会自动扣减持仓数量。
- 清仓后该股票会从当前持仓中移出。

### 4. 手动校正持仓

「手动校正持仓」只用于补录或修正数据，例如证券软件里的真实持仓和 TradePilot 不一致时。

日常交易应优先使用「记录买卖」，这样交易记录和后续复盘才是连续的。

### 5. 维护自选池

- 新增自选股：填写股票代码即可，股票名称可自动补全。
- 删除自选股：点击自选股卡片右侧删除按钮。
- 点击自选股主体可以进行单票诊断。

## 如何理解诊断结果

诊断结果不是单一的“买/卖”指令，而是分层判断：

- 个股判断：这只股票本身是否还值得持有或观察。
- 市场约束：当前市场是否允许进攻、是否需要控制总仓位。
- 仓位约束：当前单票仓位是否超过系统建议上限。
- 预案触发：跌破止损、冲高回落、放量滞涨、回踩转强等条件出现后怎么处理。

例如一只股票显示「持有」，同时预案里写「冲高回落减仓」，通常表示：

- 个股结构还没有坏，不是立刻无条件清仓。
- 但当前仓位、市场或风险条件不支持继续激进持有。
- 如果出现冲高无力、跌破关键价位等触发条件，就应优先降低风险。

## 数据源检测

检测单只股票数据源：

```powershell
uv run python scripts/check_data_sources.py --stock 603002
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

GET  /api/positions
POST /api/positions

GET  /api/watchlist
POST /api/watchlist
DELETE /api/watchlist/{stock_code}

GET  /api/trades
POST /api/trades

POST /api/diagnose
POST /api/analyze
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

## 当前限制

- 不接券商账户，不自动下单。
- 当前交易记录需要手动录入。
- 新闻、龙虎榜、板块资金、完整复盘和回测仍未完成。
- 行情源依赖公开接口，可能受网络、代理、接口变更影响。
- 评分和预案仍是 v0.1 规则，后续需要结合交易记录继续校准。

## 风险声明

TradePilot 只提供辅助分析、交易纪律约束和复盘记录，不构成投资建议。A 股短线交易风险较高，所有交易决策和盈亏结果均由使用者自行承担。
