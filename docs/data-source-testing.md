# 数据源连通性测试

TradePilot v0.1 当前数据源策略：

```text
优先：东方财富直连、腾讯行情
兜底：新浪行情、Yahoo Finance
增强：AKShare
备选：Tushare Pro、JQData、其他付费源
```

AKShare 不是单一数据源，它是很多公开网页和接口的 Python 封装。A 股实时行情、日线和分钟线中有不少接口依赖东方财富。如果当前网络环境、代理、证书或目标接口限制导致东方财富链路失败，AKShare 对应函数也会失败。

因此 v0.1 不再把 AKShare 当作唯一取数入口。指定股票的持仓诊断、单票诊断和换股比较优先走轻量直连 Provider：

```text
EastmoneyProvider -> TencentProvider -> SinaProvider -> YahooProvider -> AkshareProvider -> TushareProvider
```

## 1. 一键检测

在项目根目录运行：

```powershell
uv run python scripts/check_data_sources.py --stock 603002
```

换股票测试：

```powershell
uv run python scripts/check_data_sources.py --stock 002952
uv run python scripts/check_data_sources.py --stock 601988
```

检测项说明：

- `environment proxy keys`：是否存在代理环境变量。
- `eastmoney direct http`：直接访问东方财富接口是否可用。
- `eastmoney quote direct`：东方财富单票实时快照是否可用。
- `eastmoney daily direct`：东方财富单票日 K 是否可用。
- `tencent quote`：腾讯单票实时快照是否可用。
- `tencent daily`：腾讯单票日 K 是否可用。
- `yahoo quote`：Yahoo Finance 单票快照是否可用。
- `yahoo daily`：Yahoo Finance 单票日 K 是否可用。
- `akshare spot eastmoney`：AKShare 全市场实时行情是否可用。
- `akshare daily eastmoney`：AKShare 日 K 是否可用。
- `akshare minute eastmoney`：AKShare 分钟 K 是否可用。
- `sina quote fallback`：新浪实时行情兜底是否可用。
- `sina daily fallback`：新浪日 K 兜底是否可用。
- `tradepilot provider path`：TradePilot 当前实际取数路径是否可用。
- `tushare daily permission`：Tushare 日线权限是否可用。

市场状态接口：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/market/status
```

当前市场状态主要依赖：

- 腾讯行情：指数涨跌。
- 东方财富列表：涨跌家数或样本涨跌家数。

如果东方财富列表接口不稳定，`breadth.status` 会显示错误或采样状态，但系统仍会使用指数数据给出市场状态和仓位约束。

## 2. 结果解读

如果出现：

```text
eastmoney quote direct: OK
tencent quote: OK
yahoo quote: OK
akshare spot eastmoney: FAIL
tradepilot provider path: OK
```

说明 AKShare 的东方财富封装层不可用，但 TradePilot 仍可通过直连东方财富、腾讯、Yahoo 或新浪完成持仓和自选股的基础诊断。

影响较大的功能：

- 全市场实时行情扫描。
- 涨跌家数、市场宽度。
- 东方财富板块、概念、资金流。
- AKShare 分钟线。
- 依赖 AKShare 东方财富接口的盘中批量分析。

影响较小的功能：

- 指定股票实时快照。
- 指定股票近期日 K。
- 持仓诊断。
- 自选池基础排序。
- 换股比较。

## 3. 单独测试 AKShare

测试全市场实时行情：

```powershell
@'
import akshare as ak
df = ak.stock_zh_a_spot_em()
print(df.shape)
print(df.head())
'@ | uv run python -
```

测试单只股票日 K：

```powershell
@'
import akshare as ak
df = ak.stock_zh_a_hist(
    symbol="603002",
    period="daily",
    start_date="20260501",
    end_date="20260527",
    adjust="qfq",
)
print(df.shape)
print(df.tail())
'@ | uv run python -
```

测试分钟线：

```powershell
@'
import akshare as ak
df = ak.stock_zh_a_hist_min_em(
    symbol="603002",
    period="5",
    start_date="2026-05-27 09:30:00",
    end_date="2026-05-27 15:00:00",
    adjust="",
)
print(df.shape)
print(df.tail())
'@ | uv run python -
```

## 4. 测试 TradePilot API

确保后端已启动：

```powershell
uv run uvicorn tradepilot.app:app --host 127.0.0.1 --port 8000
```

测试持仓：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/positions
```

测试诊断：

```powershell
Invoke-RestMethod `
  -Uri http://127.0.0.1:8000/api/diagnose `
  -Method Post `
  -ContentType "application/json" `
  -Body '{"stock_code":"603002","include_ai":false}'
```

如果返回里的 `quote.source` 是 `tencent`、`sina` 或 `yahoo`，说明东方财富或 AKShare 不稳定时已走对应兜底源。

## 5. 后续优化方向

- 增加更多免费兜底源，例如 MSN 财经、交易所公开数据。
- 增加分钟线 Provider 的多源兜底。
- 对 AKShare 接口做健康检查和熔断，避免刷新全部诊断时长时间卡住。
- 对不同数据源标注实时性、更新时间和可信度。
