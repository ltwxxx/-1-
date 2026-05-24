from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class MatchMode(str, Enum):
    FAST = "fast"
    FULL = "full"


class RawInput(BaseModel):
    name: str = Field(..., min_length=1, description="项目名称或材料名称")
    feature: str = Field(..., min_length=1, description="项目特征描述")
    unit: Optional[str] = Field(default=None, description="计量单位")
    quantity: Optional[float] = Field(default=None, description="工程量")
    country: Optional[str] = Field(default=None, description="国家或地区偏好，如 国内/泰国/越南/匈牙利")
    extra: dict[str, Any] = Field(default_factory=dict)


class ParsedRequirement(BaseModel):
    material_name: str = Field(..., min_length=1)
    category_hint: Optional[str] = None
    specs: list[str] = Field(default_factory=list)
    unit: Optional[str] = None
    quantity: Optional[float] = None
    brand_constraints: list[str] = Field(default_factory=list)
    country_constraints: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)

    @field_validator("specs", "brand_constraints", "country_constraints", "keywords")
    @classmethod
    def clean_string_list(cls, value: list[str]) -> list[str]:
        return [item.strip() for item in value if isinstance(item, str) and item.strip()]


class NormalizedRequirement(BaseModel):
    ok: Literal[True] = True
    raw: RawInput
    parsed: ParsedRequirement
    confidence: float = Field(..., ge=0, le=1)
    debug: list[str] = Field(default_factory=list)


class ParseErrorResult(BaseModel):
    ok: Literal[False] = False
    error_code: str = "INPUT_PARSE_FAILED"
    error_message: str
    raw_input: Optional[RawInput] = None
    model_output: Optional[str] = None
    debug: list[str] = Field(default_factory=list)


ParseInputResult = NormalizedRequirement | ParseErrorResult


class SearchPlan(BaseModel):
    material_name: str
    category_hints: list[str] = Field(default_factory=list)
    specs: list[str] = Field(default_factory=list)
    unit: Optional[str] = None
    countries: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    limit: int = Field(default=30, ge=1, le=200)
    debug: list[str] = Field(default_factory=list)


class DbCandidate(BaseModel):
    idx: str
    category: Optional[str] = Field(default=None, description="来自 decorate_index.profession 的当前实际分类")
    name: Optional[str] = None
    feature: Optional[str] = None
    unit: Optional[str] = None
    quantity: Optional[float] = None
    index_note: Optional[str] = None
    brand: Optional[str] = None
    country: Optional[str] = None
    price: Optional[float] = None
    price_note: Optional[str] = None
    labor_cost: float = 0
    anti_dumping_cost: float = 0
    shipping_cost: float = 0
    tariff_cost: float = 0
    cost_note: Optional[str] = None
    total_unit_cost: Optional[float] = None
    recall_score: float = 0
    recall_reasons: list[str] = Field(default_factory=list)


class RankedResult(DbCandidate):
    match_score: float = Field(default=0, ge=0, le=1)
    match_level: Literal["strong", "medium", "weak", "reject"] = "weak"
    match_reason: Optional[str] = None
    mismatch_reason: Optional[str] = None
    need_manual_review: bool = False
    debug: list[str] = Field(default_factory=list)


class SearchDbRequest(BaseModel):
    requirement: NormalizedRequirement
    plan: Optional[SearchPlan] = None
    limit: int = Field(default=30, ge=1, le=200)


class SearchDbResponse(BaseModel):
    ok: bool = True
    plan: SearchPlan
    candidates: list[DbCandidate]
    debug: list[str] = Field(default_factory=list)


class MatchRequest(BaseModel):
    input: RawInput
    mode: MatchMode = MatchMode.FAST
    limit: int = Field(default=30, ge=1, le=200)


class MatchResponse(BaseModel):
    ok: bool
    stage: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    requirement: Optional[NormalizedRequirement] = None
    plan: Optional[SearchPlan] = None
    results: list[RankedResult] = Field(default_factory=list)
    debug: list[str] = Field(default_factory=list)