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
const theme = computed(() => props.diagnosis.theme_analysis);
const stockContext = computed(() => props.diagnosis.stock_context);
const expectation = computed(() => props.diagnosis.expectation);
const profile = computed(() => props.diagnosis.profile_scores);
const mainline = computed(() => props.diagnosis.mainline_score);
const edgeScore = computed(() => props.diagnosis.opportunity_score - props.diagnosis.risk_score);
const riskFlags = computed(() => props.diagnosis.risk_flags || []);
const triggerCards = computed(() => planItems<PlanTrigger>(plan.value.trigger_cards));
const noTradeConditions = computed(() => planItems<string>(plan.value.no_trade_conditions));
const riskControls = computed(() => planItems<string>(plan.value.risk_controls));
const checkpoints = computed(() => planItems<string>(plan.value.next_checkpoints));
const radarMetrics = computed(() => profile.value?.radar || []);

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

function planClass(planType?: string | null) {
  if (["reduce", "no_data"].includes(planType || "")) return "action-badge danger";
  if (["candidate", "hold_or_add"].includes(planType || "")) return "action-badge positive";
  if (["watch", "hold"].includes(planType || "")) return "action-badge neutral";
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

function payoffClass(grade?: string | null) {
  if (grade === "A" || grade === "B") return "payoff good";
  if (grade === "C") return "payoff medium";
  return "payoff weak";
}

function scoreClass(value: number, kind: "opportunity" | "risk") {
  if (kind === "opportunity") return value >= 70 ? "score good" : value >= 55 ? "score medium" : "score weak";
  return value >= 70 ? "score weak" : value >= 55 ? "score medium" : "score good";
}

function scoreBarStyle(value: number) {
  return { width: `${Math.max(0, Math.min(100, value))}%` };
}

function mainlineClass(level?: string | null) {
  if (level === "mainline_core") return "mainline-badge core";
  if (level === "mainline_edge") return "mainline-badge edge";
  if (level === "rotation_candidate") return "mainline-badge rotation";
  if (level === "theme_shadow") return "mainline-badge shadow";
  return "mainline-badge weak";
}

function executableLabel() {
  if ((plan.value.max_position_pct || 0) > 0) return "满足开仓/持仓预案";
  if (plan.value.plan_type === "reduce") return "优先降风险";
  return "不可开仓或仅观察";
}

function radarPoint(index: number, score = 100, radius = 62) {
  const count = Math.max(1, radarMetrics.value.length);
  const angle = -Math.PI / 2 + (Math.PI * 2 * index) / count;
  const distance = (Math.max(0, Math.min(100, score)) / 100) * radius;
  return {
    x: 90 + Math.cos(angle) * distance,
    y: 90 + Math.sin(angle) * distance
  };
}

function radarPolygon(scoreScale = 1) {
  if (!radarMetrics.value.length) return "";
  return radarMetrics.value
    .map((item, index) => {
      const point = radarPoint(index, item.score * scoreScale);
      return `${point.x.toFixed(1)},${point.y.toFixed(1)}`;
    })
    .join(" ");
}

function radarRingPoints(score: number) {
  if (!radarMetrics.value.length) return "";
  return radarMetrics.value
    .map((_, index) => {
      const point = radarPoint(index, score);
      return `${point.x.toFixed(1)},${point.y.toFixed(1)}`;
    })
    .join(" ");
}

function radarLabelPoint(index: number) {
  return radarPoint(index, 100, 79);
}

function radarAnchor(index: number) {
  const point = radarLabelPoint(index);
  if (point.x < 72) return "end";
  if (point.x > 108) return "start";
  return "middle";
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
        <strong :class="planClass(plan.plan_type)">{{ plan.plan_label || actionLabel(diagnosis.action) }}</strong>
        <span>评级 {{ diagnosis.rating }} · 动作 {{ actionLabel(diagnosis.action) }}</span>
      </div>
    </header>

    <section class="decision-strip">
      <span>最终执行预案</span>
      <strong>{{ plan.primary_action }}</strong>
      <small>优先看这里；评分评级、动作码和排名只作为依据。</small>
    </section>

    <div class="decision-guide">
      <div>
        <span>最终预案</span>
        <strong>{{ plan.plan_label || plan.plan_type }}</strong>
        <small>{{ executableLabel() }}</small>
      </div>
      <div>
        <span>评分评级</span>
        <strong>{{ diagnosis.rating }}</strong>
        <small>机会 {{ diagnosis.opportunity_score }} / 风险 {{ diagnosis.risk_score }}</small>
      </div>
      <div>
        <span>评分动作</span>
        <strong>{{ actionLabel(diagnosis.action) }}</strong>
        <small>内部动作码 {{ diagnosis.action }}</small>
      </div>
    </div>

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
        <span>预期 / 赔率</span>
        <strong>{{ formatSignedPercent(expectation?.expected_return_pct) }}</strong>
        <small>赔率 {{ formatNumber(expectation?.risk_reward_ratio) }}</small>
      </div>
      <div class="metric-cell">
        <span>进攻 / 轮动</span>
        <strong>{{ formatPercent(plan.risk_position_pct ?? plan.max_position_pct) }}</strong>
        <small>轮动 {{ formatPercent(plan.rotation_position_pct ?? plan.max_position_pct) }}</small>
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
      <span v-if="theme">{{ theme.primary_theme }}</span>
      <span v-if="theme">{{ theme.cycle_stage_label }}</span>
      <span v-if="theme">持续 {{ theme.sustainability_score }}</span>
      <span v-if="mainline" :class="mainlineClass(mainline.level)">主线 {{ mainline.label }} {{ mainline.score }}</span>
      <span v-if="profile">{{ profile.profile_label }}</span>
      <span v-if="expectation" :class="payoffClass(expectation.payoff_grade)">赔率 {{ expectation.payoff_grade }}</span>
      <span v-if="expectation">{{ expectation.position_zone_label }}</span>
      <span v-if="expectation">{{ expectation.holding_period }}</span>
      <span v-if="plan.current_position_pct !== null && plan.current_position_pct !== undefined">当前仓位 {{ formatPercent(plan.current_position_pct) }}</span>
      <span v-if="plan.profit_pct !== null && plan.profit_pct !== undefined">浮盈亏 {{ formatSignedPercent(plan.profit_pct) }}</span>
      <span>{{ plan.market_mood_label }}</span>
    </div>

    <p v-if="plan.position_warning" class="plan-warning">{{ plan.position_warning }}</p>
    <p v-if="compact" class="compact-note">{{ diagnosis.explanation }}</p>

    <template v-if="!compact">
      <section v-if="mainline" class="card-section mainline-section">
        <div class="section-head">
          <strong>主线核心度</strong>
          <span>{{ mainline.label }} · {{ mainline.score }} · {{ mainline.style_label }}</span>
        </div>
        <div class="mainline-hero">
          <div>
            <span>主线层级</span>
            <strong :class="mainlineClass(mainline.level)">{{ mainline.label }}</strong>
            <p>{{ mainline.summary }}</p>
          </div>
          <div>
            <span>匹配板块</span>
            <strong>{{ mainline.board_matches[0]?.name || "未匹配强板块" }}</strong>
            <small v-if="mainline.board_matches[0]">
              {{ mainline.board_matches[0].rank_bucket === "leading" ? "领先" : "落后" }}
              · 5日 {{ formatSignedPercent(mainline.board_matches[0].ret5) }}
              · 20日 {{ formatSignedPercent(mainline.board_matches[0].ret20) }}
            </small>
            <small v-else>可能是边缘方向、主题沾边或数据不足</small>
          </div>
        </div>
        <div class="mainline-dimensions">
          <div v-for="item in mainline.dimensions" :key="item.key" :title="item.hint">
            <span>{{ item.label }}</span>
            <strong>{{ item.score }}</strong>
            <div class="bar-track"><i :style="scoreBarStyle(item.score)"></i></div>
          </div>
        </div>
        <div class="reason-grid">
          <div>
            <span>主线依据</span>
            <ul>
              <li v-for="item in mainline.evidence" :key="item">{{ item }}</li>
            </ul>
          </div>
          <div>
            <span>交易提示</span>
            <ul>
              <li v-for="item in mainline.decision_notes" :key="item">{{ item }}</li>
            </ul>
          </div>
          <div>
            <span>主线风险</span>
            <ul>
              <li v-for="item in mainline.risk_notes" :key="item">{{ item }}</li>
            </ul>
          </div>
          <div>
            <span>数据边界</span>
            <ul>
              <li v-for="item in mainline.data_limits" :key="item">{{ item }}</li>
            </ul>
          </div>
        </div>
      </section>

      <section v-if="profile" class="card-section profile-section">
        <div class="section-head">
          <strong>股票画像</strong>
          <span>{{ profile.profile_label }} · {{ profile.intraday.state }}</span>
        </div>
        <div class="profile-layout">
          <div class="radar-wrap">
            <svg viewBox="0 0 180 180" role="img" :aria-label="`${diagnosis.stock_name} 画像雷达图`">
              <polygon
                v-for="ring in [25, 50, 75, 100]"
                :key="ring"
                class="radar-ring"
                :points="radarRingPoints(ring)"
              />
              <line
                v-for="(_, index) in radarMetrics"
                :key="`axis-${index}`"
                class="radar-axis"
                x1="90"
                y1="90"
                :x2="radarPoint(index).x"
                :y2="radarPoint(index).y"
              />
              <polygon class="radar-shape" :points="radarPolygon()" />
              <circle
                v-for="(item, index) in radarMetrics"
                :key="`dot-${item.key}`"
                class="radar-dot"
                :cx="radarPoint(index, item.score).x"
                :cy="radarPoint(index, item.score).y"
                r="2.5"
              />
              <text
                v-for="(item, index) in radarMetrics"
                :key="`label-${item.key}`"
                class="radar-label"
                :x="radarLabelPoint(index).x"
                :y="radarLabelPoint(index).y"
                :text-anchor="radarAnchor(index)"
              >
                {{ item.label }}
              </text>
            </svg>
          </div>
          <div class="profile-detail">
            <div>
              <span>画像类型</span>
              <strong>{{ profile.profile_label }}</strong>
              <p>{{ profile.profile_summary }}</p>
            </div>
            <div class="profile-metrics">
              <span v-for="item in radarMetrics" :key="item.key" :title="item.hint">
                {{ item.label }} {{ item.score }}
              </span>
            </div>
          </div>
        </div>
        <div class="intraday-grid">
          <div>
            <span>日内状态</span>
            <strong>{{ profile.intraday.state }}</strong>
            <small>承接 {{ profile.intraday.score }} · 区间 {{ formatPercent(profile.intraday.day_position_pct, 0) }}</small>
          </div>
          <div>
            <span>反转确认</span>
            <strong>{{ formatNumber(profile.intraday.watch_price) }}</strong>
            <small>{{ profile.intraday.reversal_signal }}</small>
          </div>
          <div>
            <span>失效/风险</span>
            <strong>{{ formatNumber(profile.intraday.risk_price) }}</strong>
            <small>{{ profile.intraday.support_signal }}</small>
          </div>
          <div>
            <span>启动观察</span>
            <strong>{{ formatNumber(profile.intraday.breakout_price) }}</strong>
            <small>{{ profile.intraday.breakout_signal }}</small>
          </div>
        </div>
        <div class="reason-grid">
          <div>
            <span>日内依据</span>
            <ul>
              <li v-for="item in profile.intraday.evidence" :key="item">{{ item }}</li>
            </ul>
          </div>
          <div>
            <span>执行焦点</span>
            <ul>
              <li v-for="item in profile.execution_focus" :key="item">{{ item }}</li>
            </ul>
          </div>
          <div>
            <span>画像比较</span>
            <ul>
              <li v-for="item in profile.comparison_notes" :key="item">{{ item }}</li>
            </ul>
          </div>
          <div>
            <span>数据边界</span>
            <ul>
              <li v-for="item in profile.data_limits" :key="item">{{ item }}</li>
            </ul>
          </div>
        </div>
      </section>

      <section v-if="theme" class="card-section theme-section">
        <div class="section-head">
          <strong>方向周期</strong>
          <span>{{ theme.direction_relation_label }} · {{ theme.cycle_horizon_label }}</span>
        </div>
        <div class="theme-grid">
          <div>
            <span>所属方向</span>
            <strong>{{ theme.themes.join(" / ") }}</strong>
          </div>
          <div v-if="stockContext">
            <span>行业归属</span>
            <strong>{{ stockContext.ths_industry || stockContext.industry?.level4 || "-" }}</strong>
            <small>行业可信 {{ stockContext.reliability?.industry || "-" }}</small>
          </div>
          <div>
            <span>周期阶段</span>
            <strong>{{ theme.cycle_stage_label }}</strong>
          </div>
          <div>
            <span>持续性</span>
            <strong>{{ theme.sustainability_label }}</strong>
            <small>{{ theme.sustainability_score }} / 100</small>
          </div>
          <div>
            <span>热度</span>
            <strong>{{ theme.theme_temperature }}</strong>
          </div>
        </div>
        <p class="theme-bias">{{ theme.operation_bias }}</p>
        <div class="reason-grid">
          <div>
            <span>周期依据</span>
            <ul>
              <li v-for="item in theme.evidence" :key="item">{{ item }}</li>
            </ul>
          </div>
          <div>
            <span>持续性风险</span>
            <ul>
              <li v-for="item in theme.risks" :key="item">{{ item }}</li>
            </ul>
          </div>
        </div>
        <div class="message-box">
          <strong>消息面</strong>
          <p>{{ theme.message_assessment.impact }}</p>
          <small>{{ theme.message_assessment.credibility }}</small>
        </div>
      </section>

      <section v-if="expectation" class="card-section expectation-section">
        <div class="section-head">
          <strong>预期收益风险</strong>
          <span>{{ expectation.decision_label }} · {{ expectation.style_label }}</span>
        </div>
        <div class="expectation-grid">
          <div>
            <span>期望收益</span>
            <strong>{{ formatSignedPercent(expectation.expected_return_pct) }}</strong>
            <small>胜率估算 {{ formatPercent(expectation.win_probability, 0) }}</small>
          </div>
          <div>
            <span>目标空间</span>
            <strong>{{ formatSignedPercent(expectation.upside_pct) }}</strong>
            <small>扩展 {{ formatSignedPercent(expectation.stretch_upside_pct) }}</small>
          </div>
          <div>
            <span>止损风险</span>
            <strong>{{ formatSignedPercent(expectation.expected_loss_pct) }}</strong>
            <small>赔率 {{ formatNumber(expectation.risk_reward_ratio) }}</small>
          </div>
          <div>
            <span>资金适配</span>
            <strong>{{ expectation.capital_fit?.rotation_lots ?? 0 }} 手</strong>
            <small>一手约 {{ formatNumber(expectation.capital_fit?.one_lot_value, 0) }}</small>
          </div>
        </div>
        <p v-if="plan.position_guidance" class="theme-bias">{{ plan.position_guidance }}</p>
        <div class="scenario-grid">
          <div v-for="scenario in expectation.scenarios" :key="scenario.name">
            <span>{{ scenario.name }} · {{ formatPercent(scenario.probability, 0) }}</span>
            <strong>{{ formatNumber(scenario.target_price) }} / {{ formatSignedPercent(scenario.return_pct) }}</strong>
            <p>{{ scenario.trigger }}</p>
            <small>{{ scenario.action }}</small>
          </div>
        </div>
        <div class="reason-grid">
          <div>
            <span>判断逻辑</span>
            <ul>
              <li v-for="item in expectation.key_logic" :key="item">{{ item }}</li>
            </ul>
          </div>
          <div>
            <span>时间分层</span>
            <ul>
              <li v-for="item in expectation.time_layers" :key="`${item.timeframe}-${item.focus}`">
                {{ item.timeframe }}：{{ item.condition }} {{ item.action }}
              </li>
            </ul>
          </div>
        </div>
      </section>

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
