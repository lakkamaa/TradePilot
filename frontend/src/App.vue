<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import {
  AlertTriangle,
  GitCompareArrows,
  Plus,
  ReceiptText,
  RefreshCw,
  Search,
  ShieldCheck,
  Trash2
} from "lucide-vue-next";

import { api } from "./api";
import DiagnosisCard from "./components/DiagnosisCard.vue";
import type {
  AnalyzeResponse,
  CompareResponse,
  Diagnosis,
  DirectionAction,
  DirectionPlan,
  MarketContext,
  MarketStatus,
  Position,
  SettingsStatus,
  TradeRecord,
  TradeSide,
  WatchlistItem
} from "./types";

const settings = ref<SettingsStatus | null>(null);
const market = ref<MarketStatus | null>(null);
const marketContext = ref<MarketContext | null>(null);
const positions = ref<Position[]>([]);
const watchlist = ref<WatchlistItem[]>([]);
const trades = ref<TradeRecord[]>([]);
const analysis = ref<AnalyzeResponse | null>(null);
const directionPlan = ref<DirectionPlan | null>(null);
const selectedDiagnosis = ref<Diagnosis | null>(null);
const compareResult = ref<CompareResponse | null>(null);
const tradeResult = ref<TradeRecord | null>(null);
const includeAi = ref(false);
const loading = ref(false);
const error = ref("");

const diagnoseForm = reactive({ stockCode: "600000" });
const compareForm = reactive({ candidateCode: "601398" });
const watchForm = reactive({ stock_code: "", stock_name: "", source_type: "temporary" as WatchlistItem["source_type"], source_note: "" });
const positionForm = reactive({ stock_code: "", stock_name: "", cost_price: 0, quantity: 100, original_reason: "" });
const tradeForm = reactive({
  side: "BUY" as TradeSide,
  stock_code: "",
  stock_name: "",
  price: 0,
  quantity: 100,
  trade_time: toDatetimeLocal(),
  execution_type: "active",
  notes: ""
});

const sortedWatchlistDiagnostics = computed(() => {
  return [...(analysis.value?.watchlist || [])].sort(
    (a, b) => b.opportunity_score - b.risk_score - (a.opportunity_score - a.risk_score)
  );
});

const positionDiagnostics = computed(() => analysis.value?.positions || []);
const activeDirectionPlan = computed(() => analysis.value?.direction_plan || directionPlan.value);
const activeMarketContext = computed(
  () => analysis.value?.market_context || activeDirectionPlan.value?.market_context || marketContext.value
);
const topDirectionActions = computed(() => activeDirectionPlan.value?.direction_actions.slice(0, 4) || []);
const styleScoreItems = computed(() => Object.entries(activeMarketContext.value?.style_scores || {}));

const riskyHoldings = computed(() => {
  return positionDiagnostics.value.filter(
    (item) =>
      item.risk_score >= 65 ||
      ["REDUCE", "EXIT"].includes(item.action) ||
      item.trade_plan.plan_type === "reduce" ||
      Boolean(item.trade_plan.position_warning)
  );
});

const topWatchlist = computed(() => sortedWatchlistDiagnostics.value.slice(0, 5));

const actionableWatchlist = computed(() => {
  return sortedWatchlistDiagnostics.value.filter((item) => item.trade_plan.max_position_pct > 0);
});

const bestCandidate = computed(() => sortedWatchlistDiagnostics.value[0] || null);
const topActionableWatchlist = computed(() => actionableWatchlist.value.slice(0, 5));
const bestActionableCandidate = computed(() => actionableWatchlist.value[0] || null);

async function bootstrap() {
  await withLoading(async () => {
    const [status, marketStatus, positionItems, watchItems, tradeItems] = await Promise.all([
      api.settings(),
      api.market(),
      api.positions(),
      api.watchlist(),
      api.trades(20)
    ]);
    settings.value = status;
    market.value = marketStatus;
    positions.value = positionItems;
    watchlist.value = watchItems;
    trades.value = tradeItems;
  });
}

async function analyze() {
  await withLoading(async () => {
    analysis.value = await api.analyze(includeAi.value);
    directionPlan.value = analysis.value.direction_plan || null;
    marketContext.value = analysis.value.market_context || null;
    market.value = analysis.value.market;
  });
}

async function loadDirectionPlan() {
  await withLoading(async () => {
    directionPlan.value = await api.directionPlan(includeAi.value);
    marketContext.value = (directionPlan.value.market_context as MarketContext) || marketContext.value;
  });
}

async function loadMarketContext(forceRefresh = false) {
  await withLoading(async () => {
    marketContext.value = await api.marketContext(forceRefresh);
  });
}

async function diagnose() {
  await withLoading(async () => {
    selectedDiagnosis.value = await api.diagnose(diagnoseForm.stockCode, includeAi.value);
    market.value = selectedDiagnosis.value.market_status || market.value;
  });
}

async function compare() {
  await withLoading(async () => {
    compareResult.value = await api.compare(compareForm.candidateCode, includeAi.value);
    market.value = compareResult.value.market || market.value;
  });
}

async function addWatchlist() {
  await withLoading(async () => {
    await api.addWatchlist({ ...watchForm, stock_name: watchForm.stock_name || undefined });
    watchForm.stock_code = "";
    watchForm.stock_name = "";
    watchForm.source_note = "";
    watchlist.value = await api.watchlist();
  });
}

async function addPosition() {
  await withLoading(async () => {
    await api.addPosition({ ...positionForm, stock_name: positionForm.stock_name || undefined });
    positionForm.stock_code = "";
    positionForm.stock_name = "";
    positionForm.cost_price = 0;
    positionForm.quantity = 100;
    positionForm.original_reason = "";
    positions.value = await api.positions();
  });
}

async function removeWatchlistItem(stockCode: string) {
  await withLoading(async () => {
    await api.removeWatchlist(stockCode);
    watchlist.value = await api.watchlist();
    if (analysis.value) {
      analysis.value.watchlist = analysis.value.watchlist.filter((item) => item.stock_code !== stockCode);
    }
  });
}

async function recordTrade() {
  await withLoading(async () => {
    const result = await api.recordTrade({
      side: tradeForm.side,
      stock_code: tradeForm.stock_code,
      stock_name: tradeForm.stock_name || null,
      price: tradeForm.price,
      quantity: tradeForm.quantity,
      trade_time: tradeForm.trade_time || null,
      execution_type: tradeForm.execution_type,
      notes: tradeForm.notes || null
    });
    tradeResult.value = result.record;
    const [positionItems, tradeItems] = await Promise.all([api.positions(), api.trades(20)]);
    positions.value = positionItems;
    trades.value = tradeItems;
    analysis.value = null;
    resetTradeForm(tradeForm.side);
  });
}

async function withLoading(task: () => Promise<void>) {
  loading.value = true;
  error.value = "";
  try {
    await task();
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err);
  } finally {
    loading.value = false;
  }
}

function formatNumber(value?: number | null, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(value)) return "-";
  return value.toFixed(digits);
}

function formatDateTime(value?: string | null) {
  if (!value) return "-";
  return value.replace("T", " ").slice(0, 16);
}

function formatPercent(value?: number | null, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(value)) return "-";
  return `${(value * 100).toFixed(digits)}%`;
}

function formatSignedPercent(value?: number | null, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(value)) return "-";
  const prefix = value > 0 ? "+" : "";
  return `${prefix}${value.toFixed(digits)}%`;
}

function marketMoodClass(mood?: string) {
  if (mood === "strong") return "mood strong";
  if (mood === "weak" || mood === "very_weak") return "mood weak";
  return "mood neutral";
}

function breadthText(status?: MarketStatus | null) {
  const breadth = status?.breadth;
  if (!breadth || !breadth.total_count) return "不可用";
  return `${breadth.rising_count} / ${breadth.falling_count}`;
}

function edgeScore(item?: Diagnosis | null) {
  if (!item) return "-";
  return item.opportunity_score - item.risk_score;
}

function openDiagnosis(item: Diagnosis) {
  selectedDiagnosis.value = item;
  diagnoseForm.stockCode = item.stock_code;
}

function riskReason(item: Diagnosis) {
  if (item.trade_plan.position_warning) return item.trade_plan.position_warning;
  if (["REDUCE", "EXIT"].includes(item.action) || item.trade_plan.plan_type === "reduce") {
    return item.trade_plan.plan_label || "减仓/降风险";
  }
  if (item.risk_score >= 70) return `风险分 ${item.risk_score}，优先降风险`;
  if (item.risk_score >= 65) return `风险分 ${item.risk_score}，需复核仓位`;
  return item.trade_plan.primary_action;
}

function candidateStatusLabel(item: Diagnosis) {
  if (item.trade_plan.max_position_pct > 0) return "可开仓";
  if (item.risk_score >= 70) return "高风险";
  if (item.opportunity_score - item.risk_score >= 15) return "强观察";
  return "观察";
}

function candidateStatusClass(item: Diagnosis) {
  if (item.trade_plan.max_position_pct > 0) return "candidate-status actionable";
  if (item.risk_score >= 70) return "candidate-status danger";
  if (item.opportunity_score - item.risk_score >= 15) return "candidate-status watch";
  return "candidate-status neutral";
}

function candidateReason(item: Diagnosis) {
  const mainline = item.mainline_score ? `${item.mainline_score.label} ${item.mainline_score.score}` : "主线 -";
  const maxPosition = formatPercent(item.trade_plan.max_position_pct);
  return `${item.trade_plan.plan_label} · ${mainline} · 上限 ${maxPosition}`;
}

function toDatetimeLocal(date = new Date()) {
  const localTime = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return localTime.toISOString().slice(0, 16);
}

function setTradeSide(side: TradeSide) {
  tradeForm.side = side;
  tradeResult.value = null;
  if (side === "SELL" && positions.value.length > 0) {
    const first = positions.value[0];
    tradeForm.stock_code = first.stock_code;
    tradeForm.stock_name = first.stock_name;
    tradeForm.quantity = first.quantity;
  } else if (side === "BUY") {
    tradeForm.stock_code = "";
    tradeForm.stock_name = "";
    tradeForm.quantity = 100;
  }
}

function applySellPosition() {
  const position = positions.value.find((item) => item.stock_code === tradeForm.stock_code);
  if (!position) return;
  tradeForm.stock_name = position.stock_name;
  tradeForm.quantity = position.quantity;
}

function resetTradeForm(side: TradeSide) {
  tradeForm.side = side;
  tradeForm.price = 0;
  tradeForm.trade_time = toDatetimeLocal();
  tradeForm.execution_type = "active";
  tradeForm.notes = "";
  if (side === "SELL") {
    applySellPosition();
  } else {
    tradeForm.stock_code = "";
    tradeForm.stock_name = "";
    tradeForm.quantity = 100;
  }
}

function tradeSideLabel(side: TradeSide) {
  return side === "BUY" ? "买入" : "卖出";
}

function executionLabel(value: string) {
  const labels: Record<string, string> = {
    active: "主动",
    limit_order: "挂单",
    conditional: "条件单",
    other: "其他"
  };
  return labels[value] || value;
}

function snapshotSummary(item: TradeRecord) {
  const snapshot = item.decision_snapshot;
  if (!snapshot || snapshot.status !== "ok") return "未记录诊断快照";
  const mainline = snapshot.mainline?.label || "主线未知";
  const mainlineScore = snapshot.mainline?.score ?? "-";
  const intraday = snapshot.profile?.intraday_state || "日内未知";
  const action = snapshot.action || "-";
  return `${mainline} ${mainlineScore} · ${intraday} · ${action}`;
}

function riskStyleLabel(value: string) {
  const labels: Record<string, string> = {
    defensive: "防守",
    cyclical: "周期",
    growth: "成长",
    neutral: "中性"
  };
  return labels[value] || value;
}

function stanceClass(item: DirectionAction) {
  if (["build", "hold_build", "defensive_hold"].includes(item.stance_code)) return "stance positive";
  if (["reduce", "avoid"].includes(item.stance_code)) return "stance danger";
  return "stance neutral";
}

onMounted(bootstrap);
</script>

<template>
  <main class="app-shell">
    <header class="topbar">
      <div>
        <p class="eyebrow">TradePilot v0.1</p>
        <h1>A 股短线决策台</h1>
      </div>
      <div class="topbar-actions">
        <label class="toggle">
          <input v-model="includeAi" type="checkbox" />
          <span>AI 解释</span>
        </label>
        <button class="primary" :disabled="loading" title="刷新全部诊断" @click="analyze">
          <RefreshCw :size="17" />
          刷新诊断
        </button>
      </div>
    </header>

    <section class="status-strip">
      <div>
        <span>市场</span>
        <strong :class="marketMoodClass(market?.mood)">{{ market?.mood_label || "加载中" }} · {{ market?.score ?? "-" }}</strong>
      </div>
      <div>
        <span>总仓位上限</span>
        <strong>{{ formatPercent(market?.recommended_total_position_pct) }}</strong>
      </div>
      <div>
        <span>上涨/下跌</span>
        <strong>{{ breadthText(market) }}</strong>
      </div>
      <div>
        <span>刷新点</span>
        <strong>{{ settings?.refresh_times.join(" / ") || "-" }}</strong>
      </div>
    </section>

    <section v-if="market" class="market-panel">
      <div>
        <h2>市场状态</h2>
        <p>{{ market.summary }}</p>
      </div>
      <div class="index-list">
        <span v-for="item in market.indices" :key="item.code" :class="{ up: (item.pct_change || 0) >= 0, down: (item.pct_change || 0) < 0 }">
          {{ item.name }} {{ formatNumber(item.pct_change) }}%
        </span>
      </div>
    </section>

    <section class="panel market-context-panel">
      <div class="panel-head">
        <div>
          <h2>市场上下文</h2>
          <p>用行业指数和个股行业归属判断当前风格，不扩展成泛消息流</p>
        </div>
        <button class="secondary" :disabled="loading" title="刷新市场上下文" @click="loadMarketContext(true)">
          <RefreshCw :size="16" />
          刷新上下文
        </button>
      </div>
      <template v-if="activeMarketContext">
        <div class="context-summary">
          <div>
            <span>主风格</span>
            <strong>{{ activeMarketContext.dominant_style_label }}</strong>
            <small>样本 {{ activeMarketContext.board_count ?? "-" }} 个行业</small>
          </div>
          <p>{{ activeMarketContext.headline }}</p>
        </div>
        <div class="style-score-grid">
          <div v-for="[key, item] in styleScoreItems" :key="key">
            <span>{{ item.label }}</span>
            <strong>{{ formatNumber(item.score, 1) }}</strong>
            <small>{{ item.leaders?.join(" / ") || "-" }}</small>
          </div>
        </div>
        <div class="board-lists">
          <div>
            <span>领先行业</span>
            <div class="board-list">
              <button
                v-for="item in activeMarketContext.leading_boards?.slice(0, 6)"
                :key="`${item.style}-${item.name}`"
                type="button"
              >
                <strong>{{ item.name }}</strong>
                <small>5日 {{ formatSignedPercent(item.ret5) }} · 20日 {{ formatSignedPercent(item.ret20) }}</small>
              </button>
            </div>
          </div>
          <div>
            <span>落后行业</span>
            <div class="board-list muted">
              <button
                v-for="item in activeMarketContext.lagging_boards?.slice(0, 6)"
                :key="`${item.style}-${item.name}`"
                type="button"
              >
                <strong>{{ item.name }}</strong>
                <small>5日 {{ formatSignedPercent(item.ret5) }} · 20日 {{ formatSignedPercent(item.ret20) }}</small>
              </button>
            </div>
          </div>
        </div>
        <p class="source-note">
          行业强弱：{{ activeMarketContext.reliability?.industry_board_strength || "-" }}；
          个股行业：{{ activeMarketContext.reliability?.stock_industry || "-" }}；
          概念标签：{{ activeMarketContext.reliability?.stock_concepts || "-" }}
        </p>
      </template>
      <p v-else class="empty-state">刷新上下文后，会显示当前市场偏成长、周期还是防守。</p>
    </section>

    <p v-if="error" class="error">
      <AlertTriangle :size="16" />
      {{ error }}
    </p>

    <section class="decision-workbench">
      <section class="panel focus-panel">
        <div class="panel-head">
          <div>
            <h2>单票诊断</h2>
            <p>先看当前判断、预期收益风险和执行条件</p>
          </div>
        </div>
        <form class="inline-form focus-form" @submit.prevent="diagnose">
          <input v-model="diagnoseForm.stockCode" maxlength="6" required placeholder="股票代码" />
          <button class="primary" type="submit" :disabled="loading">
            <Search :size="16" />
            诊断
          </button>
        </form>
        <DiagnosisCard v-if="selectedDiagnosis" :diagnosis="selectedDiagnosis" />
        <p v-else class="empty-state">输入股票代码后查看完整诊断</p>
      </section>

      <section class="panel direction-plan-panel">
        <div class="panel-head">
          <div>
            <h2>方向与建仓</h2>
            <p>根据市场、持仓和自选池生成轮动方向</p>
          </div>
          <button class="secondary" :disabled="loading" title="刷新方向建议" @click="loadDirectionPlan">
            <RefreshCw :size="16" />
            刷新方向
          </button>
        </div>
        <template v-if="activeDirectionPlan">
          <div class="direction-hero">
            <span>{{ activeDirectionPlan.market_posture }} · {{ activeDirectionPlan.scope }}</span>
            <strong>{{ activeDirectionPlan.headline }}</strong>
          </div>
          <div class="capital-mode">
            <div>
              <span>{{ activeDirectionPlan.capital_mode.label }}</span>
              <strong>{{ formatPercent(activeDirectionPlan.capital_mode.target_total_position_pct) }}</strong>
              <small>目标总仓</small>
            </div>
            <div>
              <span>进攻仓</span>
              <strong>{{ formatPercent(activeDirectionPlan.capital_mode.aggressive_position_pct) }}</strong>
              <small>高波动/题材</small>
            </div>
            <div>
              <span>防守仓</span>
              <strong>{{ formatPercent(activeDirectionPlan.capital_mode.defensive_position_pct) }}</strong>
              <small>低波动/替代</small>
            </div>
            <div>
              <span>现金缓冲</span>
              <strong>{{ formatPercent(activeDirectionPlan.capital_mode.cash_buffer_pct) }}</strong>
              <small>不强制空仓</small>
            </div>
          </div>
          <p class="capital-note">{{ activeDirectionPlan.capital_mode.explanation }}</p>
          <div class="direction-actions">
            <div v-for="item in topDirectionActions" :key="item.direction" class="direction-action">
              <div class="direction-action-head">
                <div>
                  <span>{{ riskStyleLabel(item.risk_style) }} · {{ item.stage }}</span>
                  <strong>{{ item.direction }}</strong>
                </div>
                <span :class="stanceClass(item)">{{ item.stance }}</span>
              </div>
              <p>{{ item.reason }}</p>
              <small>{{ item.risk }}</small>
              <div class="direction-candidates">
                <button
                  v-for="stock in item.candidate_stocks"
                  :key="stock.stock_code"
                  type="button"
                  @click="diagnoseForm.stockCode = stock.stock_code; diagnose()"
                >
                  <span>{{ stock.stock_name }}</span>
                  <strong>{{ stock.mainline_label || stock.payoff_grade || "-" }}</strong>
                  <small>
                    主线 {{ stock.mainline_score ?? "-" }} · 差值 {{ stock.edge }} · 期望 {{ formatSignedPercent(stock.expected_return_pct) }}
                  </small>
                </button>
              </div>
            </div>
          </div>
          <ul class="direction-advice">
            <li v-for="item in activeDirectionPlan.recommended_actions" :key="item">{{ item }}</li>
          </ul>
        </template>
        <p v-else class="empty-state">点击刷新方向，或刷新全部诊断后生成方向建议</p>
      </section>
    </section>

    <section v-if="analysis" class="analysis-overview">
      <div class="overview-main">
        <span>全量诊断</span>
        <strong>持仓 {{ positionDiagnostics.length }} 只，自选 {{ sortedWatchlistDiagnostics.length }} 只</strong>
        <p>{{ analysis.market.summary }}</p>
      </div>
      <div class="overview-metrics">
        <div>
          <span>优先处理</span>
          <strong>{{ riskyHoldings.length }}</strong>
          <small>风险持仓</small>
        </div>
        <div>
          <span>可开仓候选</span>
          <strong>{{ actionableWatchlist.length }}</strong>
          <small>满足仓位约束</small>
        </div>
        <div>
          <span>最强可开仓</span>
          <strong>{{ bestActionableCandidate?.stock_name || "-" }}</strong>
          <small>差值 {{ edgeScore(bestActionableCandidate) }}</small>
        </div>
      </div>
      <div class="attention-lists">
        <div>
          <span>风险持仓</span>
          <button
            v-for="item in riskyHoldings"
            :key="item.stock_code"
            type="button"
            class="attention-item danger"
            @click="openDiagnosis(item)"
          >
            <strong>{{ item.stock_name }}</strong>
            <small>{{ riskReason(item) }}</small>
          </button>
          <p v-if="riskyHoldings.length === 0">暂无需要优先处理的风险持仓</p>
        </div>
        <div>
          <span>可开仓候选</span>
          <button
            v-for="item in topActionableWatchlist"
            :key="item.stock_code"
            type="button"
            class="attention-item positive"
            @click="openDiagnosis(item)"
          >
            <strong>{{ item.stock_name }}</strong>
            <small>{{ candidateReason(item) }}</small>
          </button>
          <p v-if="topActionableWatchlist.length === 0">当前自选池没有满足开仓预案的候选</p>
        </div>
      </div>
    </section>

    <section v-if="analysis?.theme_overview?.length" class="panel theme-overview-panel">
      <div class="panel-head">
        <div>
          <h2>方向周期概览</h2>
          <p>按当前持仓和自选池归类，观察哪些方向更可能具备持续性</p>
        </div>
      </div>
      <div class="theme-overview-grid">
        <div v-for="item in analysis.theme_overview" :key="item.theme" class="theme-overview-card">
          <span>{{ item.theme }}</span>
          <strong>{{ item.bias }}</strong>
          <small>{{ item.stage_label }} · 持续 {{ item.avg_sustainability }} · 差值 {{ item.avg_edge }}</small>
          <p>代表：{{ item.leader_stock }} {{ item.leader_code }}，覆盖 {{ item.count }} 只</p>
        </div>
      </div>
    </section>

    <section class="grid two">
      <div class="panel">
        <div class="panel-head">
          <div>
            <h2>持仓</h2>
            <p>当前 2-4 只持仓的诊断和预案入口</p>
          </div>
          <button class="ghost" :disabled="loading" title="刷新持仓和自选池" @click="bootstrap">
            <RefreshCw :size="16" />
          </button>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>股票</th>
                <th>成本</th>
                <th>数量</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in positions" :key="item.id">
                <td>
                  <strong>{{ item.stock_name }}</strong>
                  <span>{{ item.stock_code }}</span>
                </td>
                <td>{{ formatNumber(item.cost_price, 3) }}</td>
                <td>{{ item.quantity }}</td>
                <td>
                  <div class="row-actions">
                    <button class="icon-button" title="诊断" @click="diagnoseForm.stockCode = item.stock_code; diagnose()">
                      <Search :size="16" />
                    </button>
                    <button
                      class="icon-button"
                      title="记录卖出"
                      @click="setTradeSide('SELL'); tradeForm.stock_code = item.stock_code; applySellPosition()"
                    >
                      <ReceiptText :size="16" />
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <div class="panel-head">
          <div>
            <h2>自选池</h2>
            <p>朋友推荐、临时关注和自选股统一比较</p>
          </div>
        </div>
        <div class="watchlist">
          <div
            v-for="item in watchlist"
            :key="item.id"
            class="stock-chip"
          >
            <button class="chip-main" :title="`诊断 ${item.stock_name}`" @click="diagnoseForm.stockCode = item.stock_code; diagnose()">
              <span>{{ item.stock_name }}</span>
              <small>{{ item.stock_code }}</small>
            </button>
            <button class="chip-remove" :title="`删除 ${item.stock_name}`" @click="removeWatchlistItem(item.stock_code)">
              <Trash2 :size="14" />
            </button>
          </div>
        </div>
      </div>
    </section>

    <section class="panel trade-panel">
      <div class="panel-head">
        <div>
          <h2>记录买卖</h2>
          <p>买入会新增或加权更新持仓，卖出会扣减数量，清仓后自动移出当前持仓</p>
        </div>
        <div class="result-toolbar">
          <span>最近记录 {{ trades.length }}</span>
        </div>
      </div>
      <div class="trade-layout">
        <form class="trade-form" @submit.prevent="recordTrade">
          <div class="segmented">
            <button type="button" :class="{ active: tradeForm.side === 'BUY' }" @click="setTradeSide('BUY')">买入</button>
            <button type="button" :class="{ active: tradeForm.side === 'SELL' }" @click="setTradeSide('SELL')">卖出</button>
          </div>

          <div class="form-grid">
            <template v-if="tradeForm.side === 'SELL'">
              <select v-model="tradeForm.stock_code" required @change="applySellPosition">
                <option disabled value="">选择持仓股</option>
                <option v-for="item in positions" :key="item.stock_code" :value="item.stock_code">
                  {{ item.stock_name }} {{ item.stock_code }} · 可卖 {{ item.quantity }}
                </option>
              </select>
              <input v-model="tradeForm.stock_name" readonly placeholder="股票名称" />
            </template>
            <template v-else>
              <input v-model="tradeForm.stock_code" required maxlength="6" placeholder="股票代码" />
              <input v-model="tradeForm.stock_name" placeholder="股票名称，可自动补全" />
            </template>
            <input v-model.number="tradeForm.price" required min="0" step="0.001" type="number" placeholder="成交价" />
            <input v-model.number="tradeForm.quantity" required min="100" step="100" type="number" placeholder="成交数量" />
            <input v-model="tradeForm.trade_time" type="datetime-local" />
            <select v-model="tradeForm.execution_type">
              <option value="active">主动</option>
              <option value="limit_order">挂单</option>
              <option value="conditional">条件单</option>
              <option value="other">其他</option>
            </select>
          </div>
          <input v-model="tradeForm.notes" placeholder="备注，可选" />
          <button class="primary" type="submit" :disabled="loading || !tradeForm.stock_code">
            <ReceiptText :size="16" />
            记录{{ tradeSideLabel(tradeForm.side) }}
          </button>
          <p v-if="tradeResult" class="trade-result">
            已记录 {{ tradeSideLabel(tradeResult.side) }}：{{ tradeResult.stock_name }}
            {{ tradeResult.quantity }} 股，成交额 {{ formatNumber(tradeResult.amount, 0) }}
          </p>
        </form>

        <div class="trade-history">
          <div class="section-head">
            <strong>最近交易</strong>
            <span>按交易时间倒序</span>
          </div>
          <div v-if="trades.length" class="trade-list">
            <div v-for="item in trades" :key="item.id" class="trade-row" :class="item.side.toLowerCase()">
              <div>
                <strong>{{ item.stock_name }}</strong>
                <span>{{ item.stock_code }} · {{ formatDateTime(item.trade_time) }}</span>
              </div>
              <div>
                <strong>{{ tradeSideLabel(item.side) }} {{ item.quantity }}</strong>
                <span>{{ formatNumber(item.price, 3) }} · {{ executionLabel(item.execution_type) }}</span>
              </div>
              <div>
                <strong>{{ formatNumber(item.amount, 0) }}</strong>
                <span>剩余 {{ item.position_after_quantity }}</span>
                <small>{{ snapshotSummary(item) }}</small>
              </div>
            </div>
          </div>
          <p v-else class="empty-state">还没有交易记录</p>
        </div>
      </div>
    </section>

    <section v-if="positionDiagnostics.length" class="panel results-panel">
      <div class="panel-head">
        <div>
          <h2>持仓诊断结果</h2>
          <p>按当前市场状态生成的持仓判断、仓位约束和执行预案</p>
        </div>
        <div class="result-toolbar">
          <span>市场 {{ analysis?.market.mood_label }}</span>
          <span>风险持仓 {{ riskyHoldings.length }}</span>
        </div>
      </div>
      <div class="diagnosis-grid holdings-grid">
        <DiagnosisCard v-for="item in positionDiagnostics" :key="item.stock_code" :diagnosis="item" />
      </div>
    </section>

    <section v-if="sortedWatchlistDiagnostics.length" class="panel results-panel">
      <div class="panel-head">
        <div>
          <h2>自选候选排序</h2>
          <p>按机会分减风险分排序，同时展示是否满足买入预案</p>
        </div>
        <div class="result-toolbar">
          <span>可开仓 {{ actionableWatchlist.length }}</span>
          <span>最高差值 {{ edgeScore(bestCandidate) }}</span>
        </div>
      </div>
      <div v-if="topWatchlist.length" class="candidate-strip">
        <button
          v-for="item in topWatchlist"
          :key="item.stock_code"
          class="candidate-row"
          :class="{ actionable: item.trade_plan.max_position_pct > 0, blocked: item.trade_plan.max_position_pct <= 0 }"
          :title="`查看 ${item.stock_name}`"
          @click="openDiagnosis(item)"
        >
          <span>{{ item.stock_name }}</span>
          <strong>{{ item.trade_plan.plan_label }}</strong>
          <small>
            主线 {{ item.mainline_score?.label || "-" }} {{ item.mainline_score?.score ?? "-" }}
            · 机会 {{ item.opportunity_score }} · 风险 {{ item.risk_score }}
          </small>
          <em :class="candidateStatusClass(item)">{{ candidateStatusLabel(item) }}</em>
        </button>
      </div>
      <div class="diagnosis-grid compact-grid">
        <DiagnosisCard
          v-for="(item, index) in sortedWatchlistDiagnostics"
          :key="item.stock_code"
          :diagnosis="item"
          :rank="index + 1"
          compact
        />
      </div>
    </section>

    <section class="grid two">
      <form class="panel form-panel" @submit.prevent="addPosition">
        <h2>手动校正持仓</h2>
        <p>仅用于补录或修正数据，正常买卖请优先使用“记录买卖”。</p>
        <div class="form-grid">
          <input v-model="positionForm.stock_code" required maxlength="6" placeholder="股票代码" />
          <input v-model="positionForm.stock_name" placeholder="股票名称，可自动补全" />
          <input v-model.number="positionForm.cost_price" required min="0" step="0.001" type="number" placeholder="成本价" />
          <input v-model.number="positionForm.quantity" required min="100" step="100" type="number" placeholder="数量" />
        </div>
        <input v-model="positionForm.original_reason" placeholder="买入理由" />
        <button class="secondary" type="submit" :disabled="loading">
          <Plus :size="16" />
          保存校正
        </button>
      </form>

      <form class="panel form-panel" @submit.prevent="addWatchlist">
        <h2>新增自选股</h2>
        <div class="form-grid">
          <input v-model="watchForm.stock_code" required maxlength="6" placeholder="股票代码" />
          <input v-model="watchForm.stock_name" placeholder="股票名称，可自动补全" />
          <select v-model="watchForm.source_type">
            <option value="temporary">临时关注</option>
            <option value="self_selected">自选</option>
            <option value="friend_recommended">朋友推荐</option>
          </select>
          <input v-model="watchForm.source_note" placeholder="来源/备注" />
        </div>
        <button class="secondary" type="submit" :disabled="loading">
          <Plus :size="16" />
          加入自选池
        </button>
      </form>
    </section>

    <section class="panel compare-panel">
        <div class="panel-head">
          <div>
            <h2>换股比较</h2>
            <p>候选股和当前持仓的机会成本比较</p>
          </div>
        </div>
        <form class="inline-form" @submit.prevent="compare">
          <input v-model="compareForm.candidateCode" maxlength="6" required placeholder="候选股代码" />
          <button class="primary" type="submit" :disabled="loading">
            <GitCompareArrows :size="16" />
            比较
          </button>
        </form>
        <div v-if="compareResult" class="compare-result">
          <p class="decision">
            <ShieldCheck :size="16" />
            {{ compareResult.decision }}
          </p>
          <DiagnosisCard :diagnosis="compareResult.candidate" compact />
          <div v-if="compareResult.weakest_holding" class="weakest">
            <span>当前最弱持仓</span>
            <strong>{{ compareResult.weakest_holding.stock_name }}</strong>
            <small>差值 {{ formatNumber(compareResult.edge_gap, 0) }}</small>
          </div>
        </div>
    </section>
  </main>
</template>
