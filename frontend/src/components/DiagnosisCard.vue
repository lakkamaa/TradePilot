<script setup lang="ts">
import { computed } from "vue";

import type { Diagnosis, PlanTrigger } from "../types";

const props = defineProps<{
  diagnosis: Diagnosis;
  compact?: boolean;
  rank?: number;
}>();

const plan = computed(() => props.diagnosis.trade_plan);
const quote = computed(() => props.diagnosis.quote);
const edgeScore = computed(() => props.diagnosis.opportunity_score - props.diagnosis.risk_score);
const riskFlags = computed(() => props.diagnosis.risk_flags || []);
const triggerCards = computed(() => planItems<PlanTrigger>(plan.value.trigger_cards));
const noTradeConditions = computed(() => planItems<string>(plan.value.no_trade_conditions));
const riskControls = computed(() => planItems<string>(plan.value.risk_controls));
const checkpoints = computed(() => planItems<string>(plan.value.next_checkpoints));

function actionLabel(action: string) {
  const labels: Record<string, string> = {
    HOLD: "持有",
    REDUCE: "减仓",
    ADD: "加仓",
    EXIT: "退出",
    WATCH: "观察",
    SWITCH_CANDIDATE: "候选",
    NO_ACTION: "不动"
  };
  return labels[action] || action;
}

function actionClass(action: string) {
  if (["REDUCE", "EXIT"].includes(action)) return "action-badge danger";
  if (["ADD", "SWITCH_CANDIDATE"].includes(action)) return "action-badge positive";
  if (action === "WATCH" || action === "NO_ACTION") return "action-badge neutral";
  return "action-badge";
}

function formatNumber(value?: number | null, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(value)) return "-";
  return value.toFixed(digits);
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

function formatPlanPrices(values?: number[] | null) {
  if (!Array.isArray(values) || values.length === 0) return "-";
  return values.map((value) => value.toFixed(2)).join(" / ");
}

function scoreClass(value: number, kind: "opportunity" | "risk") {
  if (kind === "opportunity") return value >= 70 ? "score good" : value >= 55 ? "score medium" : "score weak";
  return value >= 70 ? "score weak" : value >= 55 ? "score medium" : "score good";
}

function scoreBarStyle(value: number) {
  return { width: `${Math.max(0, Math.min(100, value))}%` };
}

function priorityLabel(priority?: string) {
  const labels: Record<string, string> = {
    high: "高",
    medium: "中",
    low: "低"
  };
  return labels[priority || ""] || "-";
}

function priorityClass(priority?: string) {
  return ["priority", priority || "medium"];
}

function planItems<T>(value: T[] | undefined | null): T[] {
  return Array.isArray(value) ? value : [];
}
</script>

<template>
  <article class="diagnosis-card" :class="{ compact, urgent: diagnosis.risk_score >= 70 || ['REDUCE', 'EXIT'].includes(diagnosis.action) }">
    <header class="diagnosis-card-head">
      <div class="stock-title">
        <span v-if="rank" class="rank">#{{ rank }}</span>
        <div>
          <h3>{{ diagnosis.stock_name }}</h3>
          <small>{{ diagnosis.stock_code }} · {{ quote?.source || "-" }} · {{ quote?.status || "-" }}</small>
        </div>
      </div>
      <div class="action-stack">
        <strong :class="actionClass(diagnosis.action)">{{ actionLabel(diagnosis.action) }}</strong>
        <span>{{ diagnosis.rating }}</span>
      </div>
    </header>

    <section class="decision-strip">
      <span>当前判断</span>
      <strong>{{ plan.primary_action }}</strong>
    </section>

    <div class="metric-grid">
      <div class="metric-cell">
        <span>现价</span>
        <strong>{{ formatNumber(quote?.current_price) }}</strong>
        <small :class="{ up: (quote?.pct_change || 0) >= 0, down: (quote?.pct_change || 0) < 0 }">
          {{ formatSignedPercent(quote?.pct_change) }}
        </small>
      </div>
      <div class="metric-cell">
        <span>机会 / 风险</span>
        <strong>{{ diagnosis.opportunity_score }} / {{ diagnosis.risk_score }}</strong>
        <small>差值 {{ edgeScore }}</small>
      </div>
      <div class="metric-cell">
        <span>预案仓位</span>
        <strong>{{ formatPercent(plan.max_position_pct) }}</strong>
        <small>约 {{ formatNumber(plan.max_position_value, 0) }}</small>
      </div>
      <div class="metric-cell">
        <span>止损 / 止盈</span>
        <strong>{{ formatNumber(plan.stop_loss_price) }}</strong>
        <small>{{ formatPlanPrices(plan.take_profit_prices) }}</small>
      </div>
    </div>

    <div class="score-bars">
      <div>
        <span :class="scoreClass(diagnosis.opportunity_score, 'opportunity')">机会 {{ diagnosis.opportunity_score }}</span>
        <div class="bar-track"><i :style="scoreBarStyle(diagnosis.opportunity_score)"></i></div>
      </div>
      <div>
        <span :class="scoreClass(diagnosis.risk_score, 'risk')">风险 {{ diagnosis.risk_score }}</span>
        <div class="bar-track risk"><i :style="scoreBarStyle(diagnosis.risk_score)"></i></div>
      </div>
    </div>

    <div class="plan-tags">
      <span>{{ plan.plan_label || plan.plan_type }}</span>
      <span>{{ plan.stance }}</span>
      <span v-if="plan.current_position_pct !== null && plan.current_position_pct !== undefined">当前仓位 {{ formatPercent(plan.current_position_pct) }}</span>
      <span v-if="plan.profit_pct !== null && plan.profit_pct !== undefined">浮盈亏 {{ formatSignedPercent(plan.profit_pct) }}</span>
      <span>{{ plan.market_mood_label }}</span>
    </div>

    <p v-if="plan.position_warning" class="plan-warning">{{ plan.position_warning }}</p>
    <p v-if="compact" class="compact-note">{{ diagnosis.explanation }}</p>

    <template v-if="!compact">
      <section class="card-section">
        <div class="section-head">
          <strong>判断依据</strong>
          <span>{{ diagnosis.diagnosis_time.replace("T", " ").slice(0, 19) }}</span>
        </div>
        <div class="reason-grid">
          <div>
            <span>正向依据</span>
            <ul>
              <li v-for="reason in diagnosis.reasons" :key="reason">{{ reason }}</li>
            </ul>
          </div>
          <div>
            <span>风险标签</span>
            <ul>
              <li v-if="riskFlags.length === 0">暂无明显硬风险</li>
              <li v-for="flag in riskFlags" :key="flag">{{ flag }}</li>
            </ul>
          </div>
        </div>
      </section>

      <section class="card-section strategy-section">
        <div class="section-head">
          <strong>执行策略</strong>
          <span>止损、止盈、做 T</span>
        </div>
        <div class="strategy-grid">
          <div>
            <span>买入/加仓</span>
            <p>{{ plan.entry_plan }}</p>
            <small>{{ plan.add_position_condition }}</small>
          </div>
          <div>
            <span>持有/减仓</span>
            <p>{{ plan.hold_plan }}</p>
            <small>{{ plan.reduce_position_condition }}</small>
          </div>
          <div>
            <span>止盈/止损</span>
            <p>{{ plan.take_profit_plan }}</p>
            <small>{{ plan.stop_loss_plan }}</small>
          </div>
          <div>
            <span>做 T</span>
            <p>{{ plan.t_plan }}</p>
            <small>移动止盈 {{ formatNumber(plan.trailing_stop_price) }}</small>
          </div>
        </div>
      </section>

      <section class="card-section">
        <div class="section-head">
          <strong>触发条件</strong>
          <span>{{ triggerCards.length }} 条</span>
        </div>
        <div class="trigger-list">
          <div v-for="trigger in triggerCards" :key="trigger.title" class="trigger-item">
            <span :class="priorityClass(trigger.priority)">{{ priorityLabel(trigger.priority) }}</span>
            <div>
              <strong>{{ trigger.title }}</strong>
              <p>{{ trigger.condition }}</p>
              <small>{{ trigger.action }}</small>
            </div>
          </div>
        </div>
      </section>

      <section class="card-section guard-section">
        <div>
          <strong>禁止操作</strong>
          <ul>
            <li v-for="condition in noTradeConditions" :key="condition">{{ condition }}</li>
          </ul>
        </div>
        <div>
          <strong>风控约束</strong>
          <ul>
            <li v-for="control in riskControls" :key="control">{{ control }}</li>
          </ul>
        </div>
      </section>

      <section class="card-section">
        <div class="section-head">
          <strong>复核点</strong>
          <span>盘中纪律</span>
        </div>
        <div class="checkpoint-list">
          <span v-for="checkpoint in checkpoints" :key="checkpoint">{{ checkpoint }}</span>
        </div>
      </section>

      <p v-if="diagnosis.ai_commentary" class="ai-text">{{ diagnosis.ai_commentary }}</p>
    </template>
  </article>
</template>
