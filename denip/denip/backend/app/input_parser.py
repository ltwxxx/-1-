from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError

from .config import get_settings
from .schemas import NormalizedRequirement, ParsedRequirement, ParseErrorResult, RawInput

if TYPE_CHECKING:
    from langchain_core.language_models.chat_models import BaseChatModel


SYSTEM_PROMPT = """你是工程造价材料需求解析器。
你的任务是把输入的项目名称、项目特征、单位、工程量解析成严格 JSON。
不要输出 markdown，不要输出解释，只输出 JSON。

输出成功格式：
{
  "ok": true,
  "parsed": {
    "material_name": "材料或产品标准名称",
    "category_hint": "可为空，数据库分类提示，如 地面/墙面/吊顶/门/管道部分/空调设备",
    "specs": ["规格、型号、厚度、尺寸等"],
    "unit": "计量单位",
    "quantity": 1.0,
    "brand_constraints": ["品牌要求，没有则空数组"],
    "country_constraints": ["国家或地区要求，没有则空数组，国内优先可写国内"],
    "keywords": ["用于查库的关键词"]
  },
  "confidence": 0.0到1.0之间的数字
}

输出失败格式：
{
  "ok": false,
  "error_code": "INPUT_PARSE_FAILED",
  "error_message": "说明为什么无法可靠解析"
}

约束：
1. 不要猜测输入中不存在的硬性参数。
2. 可以从项目特征中抽取隐含材料名、规格、做法、品牌和国家要求。
3. material_name 优先使用能用于数据库检索的核心产品名。
4. 如果需求描述不清晰，也不要直接失败；尽量抽取可检索的材料大类、做法、空间、规格和关键词，并用较低 confidence 表示不确定。
5. 只有输入完全没有可检索线索时才返回 ok=false。
"""


def _extract_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`").strip()
        if stripped.startswith("json"):
            stripped = stripped[4:].strip()
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start >= 0 and end > start:
            return json.loads(stripped[start : end + 1])
        raise


def _text_terms(raw: RawInput) -> list[str]:
    text = " ".join(str(value or "") for value in [raw.name, raw.feature, raw.unit, raw.country])
    separators = "\n\t ,，;；:：.。()（）[]【】/、|+-_"
    normalized = text
    for char in separators:
        normalized = normalized.replace(char, " ")
    terms: list[str] = []
    for token in normalized.split():
        token = token.strip()
        if len(token) >= 2 and token not in terms:
            terms.append(token)
    return terms[:12]


def _best_effort_requirement(
    raw: RawInput,
    *,
    confidence: float = 0.35,
    model_output: str | None = None,
    debug_reason: str,
) -> NormalizedRequirement | ParseErrorResult:
    terms = _text_terms(raw)
    material_name = raw.name.strip() if raw.name.strip() else (terms[0] if terms else "")
    if not material_name and not terms:
        return ParseErrorResult(
            error_code="INPUT_PARSE_FAILED",
            error_message="输入中没有可用于检索的文本线索",
            raw_input=raw,
            model_output=model_output,
            debug=[debug_reason, "best_effort_failed_no_terms"],
        )
    keywords = [term for term in [material_name, *terms] if term]
    return NormalizedRequirement(
        raw=raw,
        parsed=ParsedRequirement(
            material_name=material_name,
            specs=[],
            unit=raw.unit,
            quantity=raw.quantity,
            country_constraints=[raw.country] if raw.country else [],
            keywords=list(dict.fromkeys(keywords))[:12],
        ),
        confidence=max(min(confidence, 0.59), 0.05),
        debug=[debug_reason, "best_effort_parse_used", f"keywords={keywords[:8]}"],
    )


class InputParser:
    def __init__(self, llm: "BaseChatModel" | None = None, confidence_threshold: float | None = None) -> None:
        self.llm = llm
        settings = get_settings()
        self.confidence_threshold = confidence_threshold or settings.parse_confidence_threshold

    def parse(self, raw: RawInput) -> NormalizedRequirement | ParseErrorResult:
        if self.llm is None:
            return ParseErrorResult(
                error_code="LLM_NOT_CONFIGURED",
                error_message="输入解析需要配置 LangChain ChatModel，但当前未提供 llm",
                raw_input=raw,
                debug=["InputParser.llm is None"],
            )

        user_payload = raw.model_dump(exclude_none=True)
        try:
            response = self.llm.invoke(
                [
                    SystemMessage(content=SYSTEM_PROMPT),
                    HumanMessage(content=json.dumps(user_payload, ensure_ascii=False)),
                ]
            )
            model_output = str(response.content)
        except Exception as exc:
            return ParseErrorResult(
                error_code="LLM_CALL_FAILED",
                error_message=f"调用 AI 解析输入失败: {exc}",
                raw_input=raw,
                debug=[type(exc).__name__],
            )

        try:
            payload = _extract_json_object(model_output)
        except Exception as exc:
            return _best_effort_requirement(
                raw,
                confidence=0.25,
                model_output=model_output,
                debug_reason=f"json_parse_error, fallback to best-effort search: {exc}",
            )

        if payload.get("ok") is False:
            return _best_effort_requirement(
                raw,
                confidence=0.3,
                model_output=model_output,
                debug_reason="RequirementAgent returned ok=false, fallback to best-effort search",
            )

        try:
            parsed = ParsedRequirement.model_validate(payload.get("parsed"))
            confidence = float(payload.get("confidence"))
        except (ValidationError, TypeError, ValueError) as exc:
            return _best_effort_requirement(
                raw,
                confidence=0.3,
                model_output=model_output,
                debug_reason=f"schema_validation_error, fallback to best-effort search: {exc}",
            )

        if confidence < self.confidence_threshold:
            return NormalizedRequirement(
                raw=raw,
                parsed=parsed,
                confidence=confidence,
                debug=[
                    "AI input parse low confidence, continue best-effort search",
                    f"confidence={confidence}",
                    f"threshold={self.confidence_threshold}",
                ],
            )

        return NormalizedRequirement(
            raw=raw,
            parsed=parsed,
            confidence=confidence,
            debug=["AI input parse succeeded"],
        )