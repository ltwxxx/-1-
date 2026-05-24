from __future__ import annotations

from typing import TYPE_CHECKING

from ..schemas import DbCandidate, NormalizedRequirement, RankedResult
from .common import invoke_json

if TYPE_CHECKING:
    from langchain_core.language_models.chat_models import BaseChatModel


SYSTEM_PROMPT = """你是工程报价候选评价智能体。
输入包含用户需求和数据库真实候选。你只能评价输入候选，不允许新增候选、不允许编造价格、不允许改品牌。
输出严格 JSON，不要输出 markdown。

输出格式：
{
  "results": [
    {
      "idx": "候选 idx",
      "brand": "候选 brand",
      "country": "候选 country",
      "match_score": 0.0到1.0,
      "match_level": "strong|medium|weak|reject",
      "match_reason": "匹配理由",
      "mismatch_reason": "不匹配点，没有则 null",
      "need_manual_review": true或false
    }
  ]
}
"""


class CandidateRankerAgent:
    def __init__(self, llm: "BaseChatModel" | None = None) -> None:
        self.llm = llm

    def rank(self, requirement: NormalizedRequirement, candidates: list[DbCandidate]) -> list[RankedResult]:
        if not candidates:
            return []
        if self.llm is None:
            return [self._fallback_rank(item) for item in candidates]

        candidate_map = {(item.idx, item.brand, item.country): item for item in candidates}
        try:
            payload, _ = invoke_json(
                self.llm,
                SYSTEM_PROMPT,
                {
                    "requirement": requirement.model_dump(exclude_none=True),
                    "candidates": [item.model_dump(exclude_none=True) for item in candidates],
                },
            )
            ranked: list[RankedResult] = []
            for item in payload.get("results", []):
                key = (str(item.get("idx")), item.get("brand"), item.get("country"))
                candidate = candidate_map.get(key)
                if candidate is None:
                    continue
                ranked.append(
                    RankedResult(
                        **candidate.model_dump(),
                        match_score=float(item.get("match_score", 0)),
                        match_level=item.get("match_level", "weak"),
                        match_reason=item.get("match_reason"),
                        mismatch_reason=item.get("mismatch_reason"),
                        need_manual_review=bool(item.get("need_manual_review", False)),
                        debug=["CandidateRankerAgent scored candidate"],
                    )
                )
            return sorted(ranked or [self._fallback_rank(item) for item in candidates], key=lambda x: x.match_score, reverse=True)
        except Exception as exc:
            return [self._fallback_rank(item, f"CandidateRankerAgent failed: {type(exc).__name__}: {exc}") for item in candidates]

    def _fallback_rank(self, candidate: DbCandidate, debug: str | None = None) -> RankedResult:
        score = min(max(candidate.recall_score, 0), 1)
        if score >= 0.85:
            level = "strong"
        elif score >= 0.65:
            level = "medium"
        else:
            level = "weak"
        return RankedResult(
            **candidate.model_dump(),
            match_score=score,
            match_level=level,
            match_reason="使用查库召回分数作为兜底评分",
            need_manual_review=score < 0.85,
            debug=[debug] if debug else ["fallback ranking by recall_score"],
        )