from __future__ import annotations

from typing import TYPE_CHECKING

from ..schemas import NormalizedRequirement, SearchPlan
from .common import invoke_json

if TYPE_CHECKING:
    from langchain_core.language_models.chat_models import BaseChatModel


SYSTEM_PROMPT = """你是数据库检索规划智能体。
输入是已经校验过的工程材料需求。请输出严格 JSON，不要输出解释。
你不能写 SQL，只能输出用于查库引擎的检索计划。

输出格式：
{
  "material_name": "核心材料名",
  "category_hints": ["可能的数据库分类"],
  "specs": ["规格"],
  "unit": "单位",
  "countries": ["国家或地区"],
  "keywords": ["关键词"],
  "debug": ["规划原因"]
}
"""


class SearchPlannerAgent:
    def __init__(self, llm: "BaseChatModel" | None = None) -> None:
        self.llm = llm

    def plan(self, requirement: NormalizedRequirement, limit: int = 30) -> SearchPlan:
        parsed = requirement.parsed
        fallback = SearchPlan(
            material_name=parsed.material_name,
            category_hints=[parsed.category_hint] if parsed.category_hint else [],
            specs=parsed.specs,
            unit=parsed.unit or requirement.raw.unit,
            countries=parsed.country_constraints or ([requirement.raw.country] if requirement.raw.country else []),
            keywords=parsed.keywords,
            limit=limit,
            debug=["fallback plan from parsed requirement"],
        )
        if self.llm is None:
            return fallback

        try:
            payload, _ = invoke_json(
                self.llm,
                SYSTEM_PROMPT,
                {"requirement": requirement.model_dump(exclude_none=True)},
            )
            payload["limit"] = limit
            return SearchPlan.model_validate(payload)
        except Exception as exc:
            fallback.debug.append(f"SearchPlannerAgent failed, use fallback: {type(exc).__name__}: {exc}")
            return fallback