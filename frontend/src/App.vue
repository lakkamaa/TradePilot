<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import {
  AlertTriangle,
  GitCompareArrows,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck
} from "lucide-vue-next";

import { api } from "./api";
import type { AnalyzeResponse, CompareResponse, Diagnosis, Position, SettingsStatus, WatchlistItem } from "./types";

const settings = ref<SettingsStatus | null>(null);
const positions = ref<Position[]>([]);
const watchlist = ref<WatchlistItem[]>([]);
const analysis = ref<AnalyzeResponse | null>(null);
const selectedDiagnosis = ref<Diagnosis | null>(null);
const compareResult = ref<CompareResponse | null>(null);
const includeAi = ref(false);
const loading = ref(false);
const error = ref("");

const diagnoseForm = reactive({ stockCode: "603002" });
const compareForm = reactive({ candidateCode: "600503" });
const watchForm = reactive({ stock_code: "", stock_name: "", source_type: "temporary" as WatchlistItem["source_type"], source_note: "" });
const positionForm = reactive({ stock_code: "", stock_name: "", cost_price: 0, quantity: 100, original_reason: "" });

const sortedWatchlistDiagnostics = computed(() => {
  return [...(analysis.value?.watchlist || [])].sort(
    (a, b) => b.opportunity_score - b.risk_score - (a.opportunity_score - a.risk_score)
  );
});

async function bootstrap() {
  await withLoading(async () => {
    const [status, positionItems, watchItems] = await Promise.all([api.settings(), api.positions(), api.watchlist()]);
    settings.value = status;
    positions.value = positionItems;
    watchlist.value = watchItems;
  });
}

async function analyze() {
  await withLoading(async () => {
    analysis.value = await api.analyze(includeAi.value);
  });
}

async function diagnose() {
  await withLoading(async () => {
    selectedDiagnosis.value = await api.diagnose(diagnoseForm.stockCode, includeAi.value);
  });
}

async function compare() {
  await withLoading(async () => {
    compareResult.value = await api.compare(compareForm.candidateCode, includeAi.value);
  });
}

async function addWatchlist() {
  await withLoading(async () => {
    await api.addWatchlist({ ...watchForm });
    watchForm.stock_code = "";
    watchForm.stock_name = "";
    watchForm.source_note = "";
    watchlist.value = await api.watchlist();
  });
}

async function addPosition() {
  await withLoading(async () => {
    await api.addPosition({ ...positionForm });
    positionForm.stock_code = "";
    positionForm.stock_name = "";
    positionForm.cost_price = 0;
    positionForm.quantity = 100;
    positionForm.original_reason = "";
    positions.value = await api.positions();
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

function actionLabel(action: string) {
  const labels: Record<string, string> = {
    HOLD: "持有",
    REDUCE: "减仓",
    ADD: "加仓",
    EXIT: "退出",
    WATCH: "观察",
    SWITCH_CANDIDATE: "换股候选",
    NO_ACTION: "不动"
  };
  return labels[action] || action;
}

function formatNumber(value?: number | null, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(value)) return "-";
  return value.toFixed(digits);
}

function scoreClass(value: number, kind: "opportunity" | "risk") {
  if (kind === "opportunity") return value >= 70 ? "score good" : value >= 55 ? "score medium" : "score weak";
  return value >= 70 ? "score weak" : value >= 55 ? "score medium" : "score good";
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
        <span>数据</span>
        <strong>{{ settings?.has_tushare ? "Tushare 已配置" : "Tushare 未配置" }}</strong>
      </div>
      <div>
        <span>AI</span>
        <strong>{{ settings?.has_llm ? "已配置" : "未配置" }}</strong>
      </div>
      <div>
        <span>刷新点</span>
        <strong>{{ settings?.refresh_times.join(" / ") || "-" }}</strong>
      </div>
      <div>
        <span>策略</span>
        <strong>{{ settings?.strategy_version || "-" }}</strong>
      </div>
    </section>

    <p v-if="error" class="error">
      <AlertTriangle :size="16" />
      {{ error }}
    </p>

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
                  <button class="icon-button" title="诊断" @click="diagnoseForm.stockCode = item.stock_code; diagnose()">
                    <Search :size="16" />
                  </button>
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
          <button
            v-for="item in watchlist"
            :key="item.id"
            class="stock-chip"
            :title="`诊断 ${item.stock_name}`"
            @click="diagnoseForm.stockCode = item.stock_code; diagnose()"
          >
            <span>{{ item.stock_name }}</span>
            <small>{{ item.stock_code }}</small>
          </button>
        </div>
      </div>
    </section>

    <section class="grid two">
      <form class="panel form-panel" @submit.prevent="addPosition">
        <h2>新增/更新持仓</h2>
        <div class="form-grid">
          <input v-model="positionForm.stock_code" required maxlength="6" placeholder="股票代码" />
          <input v-model="positionForm.stock_name" required placeholder="股票名称" />
          <input v-model.number="positionForm.cost_price" required min="0" step="0.001" type="number" placeholder="成本价" />
          <input v-model.number="positionForm.quantity" required min="1" step="100" type="number" placeholder="数量" />
        </div>
        <input v-model="positionForm.original_reason" placeholder="买入理由" />
        <button class="secondary" type="submit" :disabled="loading">
          <Plus :size="16" />
          保存持仓
        </button>
      </form>

      <form class="panel form-panel" @submit.prevent="addWatchlist">
        <h2>新增自选股</h2>
        <div class="form-grid">
          <input v-model="watchForm.stock_code" required maxlength="6" placeholder="股票代码" />
          <input v-model="watchForm.stock_name" required placeholder="股票名称" />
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

    <section class="grid two">
      <div class="panel">
        <div class="panel-head">
          <div>
            <h2>单票诊断</h2>
            <p>适合随时输入新票或持仓请求分析</p>
          </div>
        </div>
        <form class="inline-form" @submit.prevent="diagnose">
          <input v-model="diagnoseForm.stockCode" maxlength="6" required placeholder="股票代码" />
          <button class="primary" type="submit" :disabled="loading">
            <Search :size="16" />
            诊断
          </button>
        </form>
        <DiagnosisView v-if="selectedDiagnosis" :diagnosis="selectedDiagnosis" />
      </div>

      <div class="panel">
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
          <DiagnosisView :diagnosis="compareResult.candidate" compact />
          <div v-if="compareResult.weakest_holding" class="weakest">
            <span>当前最弱持仓</span>
            <strong>{{ compareResult.weakest_holding.stock_name }}</strong>
            <small>差值 {{ formatNumber(compareResult.edge_gap, 0) }}</small>
          </div>
        </div>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <div>
          <h2>自选池排序</h2>
          <p>按机会分减风险分排序，刷新诊断后更新</p>
        </div>
      </div>
      <div class="diagnosis-grid">
        <DiagnosisView v-for="item in sortedWatchlistDiagnostics" :key="item.stock_code" :diagnosis="item" compact />
      </div>
    </section>
  </main>
</template>

<script lang="ts">
import type { PropType } from "vue";
import type { Diagnosis as DiagnosisType } from "./types";

export default {
  components: {
    DiagnosisView: {
      props: {
        diagnosis: { type: Object as PropType<DiagnosisType>, required: true },
        compact: { type: Boolean, default: false }
      },
      methods: {
        actionLabel(action: string) {
          const labels: Record<string, string> = {
            HOLD: "持有",
            REDUCE: "减仓",
            ADD: "加仓",
            EXIT: "退出",
            WATCH: "观察",
            SWITCH_CANDIDATE: "换股候选",
            NO_ACTION: "不动"
          };
          return labels[action] || action;
        },
        formatNumber(value?: number | null, digits = 2) {
          if (value === null || value === undefined || Number.isNaN(value)) return "-";
          return value.toFixed(digits);
        },
        scoreClass(value: number, kind: "opportunity" | "risk") {
          if (kind === "opportunity") return value >= 70 ? "score good" : value >= 55 ? "score medium" : "score weak";
          return value >= 70 ? "score weak" : value >= 55 ? "score medium" : "score good";
        }
      },
      template: `
        <article class="diagnosis" :class="{ compact }">
          <header>
            <div>
              <h3>{{ diagnosis.stock_name }}</h3>
              <span>{{ diagnosis.stock_code }} · {{ diagnosis.quote?.source || '-' }} · {{ diagnosis.quote?.status || '-' }}</span>
            </div>
            <strong>{{ actionLabel(diagnosis.action) }}</strong>
          </header>
          <div class="quote-line">
            <span>现价 {{ formatNumber(diagnosis.quote?.current_price) }}</span>
            <span :class="{ up: (diagnosis.quote?.pct_change || 0) >= 0, down: (diagnosis.quote?.pct_change || 0) < 0 }">
              {{ formatNumber(diagnosis.quote?.pct_change) }}%
            </span>
            <span>{{ diagnosis.rating }}</span>
          </div>
          <div class="scores">
            <span :class="scoreClass(diagnosis.opportunity_score, 'opportunity')">机会 {{ diagnosis.opportunity_score }}</span>
            <span :class="scoreClass(diagnosis.risk_score, 'risk')">风险 {{ diagnosis.risk_score }}</span>
          </div>
          <p>{{ diagnosis.explanation }}</p>
          <ul v-if="!compact">
            <li v-for="reason in diagnosis.reasons" :key="reason">{{ reason }}</li>
          </ul>
          <div class="plan">
            <span>止损 {{ formatNumber(diagnosis.trade_plan.stop_loss_price) }}</span>
            <span>仓位 {{ formatNumber((diagnosis.trade_plan.max_position_pct || 0) * 100, 0) }}%</span>
          </div>
          <p v-if="diagnosis.ai_commentary" class="ai-text">
            {{ diagnosis.ai_commentary }}
          </p>
        </article>
      `
    }
  }
};
</script>
