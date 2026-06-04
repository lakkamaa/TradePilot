from __future__ import annotations

import httpx

from tradepilot.core.config import Settings
from tradepilot.models import Diagnosis


class LlmClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def explain_diagnosis(self, diagnosis: Diagnosis) -> str | None:
        if not self.settings.has_llm:
            return None

        url = self._chat_completions_url()
        prompt = self._prompt(diagnosis)
        headers = {
            "Authorization": f"Bearer {self.settings.llm_api_key.get_secret_value()}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.llm_model,
            "messages": [
                {
                    "role": "system",
                    "content": "你是 TradePilot 的交易辅助解释器。只基于输入数据解释，不承诺收益，不给自动下单指令。",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
        return data["choices"][0]["message"]["content"].strip()

    def _chat_completions_url(self) -> str:
        base = (self.settings.llm_base_url or "").rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions"

    def _prompt(self, diagnosis: Diagnosis) -> str:
        quote = diagnosis.quote.model_dump(mode="json") if diagnosis.quote else {}
        return (
            "请用中文给出简洁的交易辅助解释，结构为：状态、方向周期、预期收益风险、主要依据、风险、预案、禁止操作。\n"
            "不要使用绝对化表述，不要承诺收益。\n\n"
            f"股票：{diagnosis.stock_name}({diagnosis.stock_code})\n"
            f"行情：{quote}\n"
            f"机会分：{diagnosis.opportunity_score}\n"
            f"风险分：{diagnosis.risk_score}\n"
            f"评级：{diagnosis.rating}\n"
            f"建议动作：{diagnosis.action}\n"
            f"依据：{diagnosis.reasons}\n"
            f"风险标签：{diagnosis.risk_flags}\n"
            f"个股上下文：{diagnosis.stock_context}\n"
            f"市场上下文：{diagnosis.market_context}\n"
            f"方向周期：{diagnosis.theme_analysis}\n"
            f"主线核心度：{diagnosis.mainline_score}\n"
            f"预期收益风险：{diagnosis.expectation}\n"
            f"股票画像评分：{diagnosis.profile_scores}\n"
            f"交易预案：{diagnosis.trade_plan}\n"
        )
