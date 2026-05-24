from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .db import sqlite_connection
from .schemas import DbCandidate, NormalizedRequirement, SearchPlan


@dataclass(frozen=True)
class RecallStage:
    name: str
    where_sql: str
    params: tuple[Any, ...]
    reason: str


class QuoteSearchEngine:
    def build_plan(self, requirement: NormalizedRequirement, limit: int = 30) -> SearchPlan:
        parsed = requirement.parsed
        countries = parsed.country_constraints or ([requirement.raw.country] if requirement.raw.country else [])
        category_hints = [parsed.category_hint] if parsed.category_hint else []
        raw_keywords = self._split_text(
            " ".join(
                str(value or "")
                for value in [requirement.raw.name, requirement.raw.feature, requirement.raw.unit, requirement.raw.country]
            )
        )
        keywords = list(dict.fromkeys([*parsed.keywords, parsed.material_name, *raw_keywords]))[:20]
        return SearchPlan(
            material_name=parsed.material_name,
            category_hints=category_hints,
            specs=parsed.specs,
            unit=parsed.unit or requirement.raw.unit,
            countries=[c for c in countries if c],
            keywords=keywords,
            limit=limit,
            debug=["SearchPlan built from NormalizedRequirement"],
        )

    def search(self, plan: SearchPlan) -> tuple[list[DbCandidate], list[str]]:
        debug: list[str] = []
        candidates: dict[tuple[str, str | None, str | None], DbCandidate] = {}

        for stage in self._build_stages(plan):
            rows = self._run_stage(stage, plan.limit)
            debug.append(f"{stage.name}: {len(rows)} rows, {stage.reason}")
            for row in rows:
                candidate = self._row_to_candidate(row, stage)
                key = (candidate.idx, candidate.brand, candidate.country)
                old = candidates.get(key)
                if old is None or candidate.recall_score > old.recall_score:
                    candidates[key] = candidate
            if len(candidates) >= plan.limit:
                break

        sorted_candidates = sorted(
            candidates.values(),
            key=lambda item: (item.recall_score, item.price is not None, -(item.price or 0)),
            reverse=True,
        )[: plan.limit]
        if len(sorted_candidates) < plan.limit:
            fallback_candidates, fallback_debug = self._fallback_similarity_search(plan, existing_keys=set(candidates.keys()))
            debug.extend(fallback_debug)
            for candidate in fallback_candidates:
                key = (candidate.idx, candidate.brand, candidate.country)
                old = candidates.get(key)
                if old is None or candidate.recall_score > old.recall_score:
                    candidates[key] = candidate
            sorted_candidates = sorted(
                candidates.values(),
                key=lambda item: (item.recall_score, item.price is not None, -(item.price or 0)),
                reverse=True,
            )[: plan.limit]
        return sorted_candidates, debug

    def _build_stages(self, plan: SearchPlan) -> list[RecallStage]:
        stages: list[RecallStage] = []
        material_like = f"%{plan.material_name}%"

        country_clause = ""
        country_params: list[Any] = []
        if plan.countries:
            placeholders = ",".join("?" for _ in plan.countries)
            country_clause = f" and (p.country in ({placeholders}) or p.country is null)"
            country_params.extend(plan.countries)

        unit_clause = ""
        unit_params: list[Any] = []
        if plan.unit:
            unit_clause = " and (i.unit = ? or i.unit is null or i.unit = '')"
            unit_params.append(plan.unit)

        spec_clauses = []
        spec_params: list[Any] = []
        for spec in plan.specs:
            spec_clauses.append("i.feature like ?")
            spec_params.append(f"%{spec}%")

        if spec_clauses:
            stages.append(
                RecallStage(
                    name="strong_name_spec_unit_country",
                    where_sql=f"i.name like ? and {' and '.join(spec_clauses)}{unit_clause}{country_clause}",
                    params=(material_like, *spec_params, *unit_params, *country_params),
                    reason="名称、规格、单位、国家/地区强约束召回",
                )
            )

        spec_values = {spec.strip() for spec in plan.specs if spec.strip()}
        useful_keywords = sorted(
            {
                keyword.strip()
                for keyword in plan.keywords
                if keyword and keyword.strip() and keyword.strip() != plan.material_name and keyword.strip() not in spec_values
            },
            key=len,
            reverse=True,
        )
        if spec_clauses and useful_keywords:
            for keyword in useful_keywords[:5]:
                stages.append(
                    RecallStage(
                        name="keyword_spec_unit_country",
                        where_sql=f"(i.name like ? or i.feature like ?) and {' and '.join(spec_clauses)}{unit_clause}{country_clause}",
                        params=(f"%{keyword}%", f"%{keyword}%", *spec_params, *unit_params, *country_params),
                        reason=f"关键词、规格、单位、国家/地区强召回: {keyword}",
                    )
                )

        stages.append(
            RecallStage(
                name="name_unit_country",
                where_sql=f"i.name like ?{unit_clause}{country_clause}",
                params=(material_like, *unit_params, *country_params),
                reason="名称、单位、国家/地区召回",
            )
        )

        for keyword in useful_keywords[:5]:
            stages.append(
                RecallStage(
                    name=f"keyword:{keyword}",
                    where_sql=f"(i.name like ? or i.feature like ?){unit_clause}{country_clause}",
                    params=(f"%{keyword}%", f"%{keyword}%", *unit_params, *country_params),
                    reason=f"关键词召回: {keyword}",
                )
            )

        if plan.category_hints:
            placeholders = ",".join("?" for _ in plan.category_hints)
            stages.append(
                RecallStage(
                    name="category_keywords",
                    where_sql=f"i.profession in ({placeholders}){unit_clause}{country_clause}",
                    params=(*plan.category_hints, *unit_params, *country_params),
                    reason="按当前数据库 profession 分类字段召回",
                )
            )

        return stages

    def _run_stage(self, stage: RecallStage, limit: int) -> list[dict[str, Any]]:
        sql = f"""
            select
              i.idx, i.profession, i.name, i.feature, i.unit, i.quantity, i.note as index_note,
              p.brand, p.country, p.price, p.note as price_note,
              c.labor_cost, c.anti_dumping_cost, c.shipping_cost, c.tariff_cost, c.note as cost_note
            from decorate_index i
            left join decorate_price p on p.idx = i.idx
            left join decorate_cost c on c.idx = i.idx and c.country = p.country
            where {stage.where_sql}
            limit ?
        """
        with sqlite_connection() as conn:
            rows = conn.execute(sql, (*stage.params, limit)).fetchall()
        return [dict(row) for row in rows]

    def _fallback_similarity_search(
        self,
        plan: SearchPlan,
        existing_keys: set[tuple[str, str | None, str | None]],
    ) -> tuple[list[DbCandidate], list[str]]:
        terms = self._similarity_terms(plan)
        if not terms:
            return [], ["similarity_fallback: 0 rows, 没有可用于兜底相似度检索的关键词"]

        country_clause = ""
        params: list[Any] = []
        if plan.countries:
            placeholders = ",".join("?" for _ in plan.countries)
            country_clause = f"where p.country in ({placeholders}) or p.country is null"
            params.extend(plan.countries)

        sql = f"""
            select
              i.idx, i.profession, i.name, i.feature, i.unit, i.quantity, i.note as index_note,
              p.brand, p.country, p.price, p.note as price_note,
              c.labor_cost, c.anti_dumping_cost, c.shipping_cost, c.tariff_cost, c.note as cost_note
            from decorate_index i
            left join decorate_price p on p.idx = i.idx
            left join decorate_cost c on c.idx = i.idx and c.country = p.country
            {country_clause}
        """
        with sqlite_connection() as conn:
            rows = [dict(row) for row in conn.execute(sql, params).fetchall()]

        scored: list[tuple[float, DbCandidate]] = []
        stage = RecallStage(
            name="similarity_fallback",
            where_sql="全库相似度兜底",
            params=(),
            reason="小作文/模糊需求兜底：按名称、特征、分类、规格、单位、国家关键词命中计算置信度",
        )
        for row in rows:
            key = (str(row["idx"]), row.get("brand"), row.get("country"))
            if key in existing_keys:
                continue
            score, reasons = self._similarity_score(row, plan, terms)
            if score <= 0:
                continue
            candidate = self._row_to_candidate(row, stage).model_copy(
                update={
                    "recall_score": score,
                    "recall_reasons": reasons or [stage.reason],
                }
            )
            scored.append((score, candidate))

        scored.sort(key=lambda item: (item[0], item[1].price is not None, -(item[1].price or 0)), reverse=True)
        candidates = [candidate for _, candidate in scored[: plan.limit]]
        return candidates, [f"similarity_fallback: {len(candidates)} rows, {stage.reason}"]

    def _similarity_terms(self, plan: SearchPlan) -> list[str]:
        raw_terms = [plan.material_name, *plan.keywords, *plan.specs, *plan.category_hints, plan.unit or "", *plan.countries]
        terms: list[str] = []
        for raw in raw_terms:
            for term in self._split_text(str(raw or "")):
                if len(term) >= 2 and term not in terms:
                    terms.append(term)
        return sorted(terms, key=len, reverse=True)[:16]

    def _split_text(self, text: str) -> list[str]:
        separators = "\n\t ,，;；:：.。()（）[]【】/、|+-_"
        normalized = text
        for char in separators:
            normalized = normalized.replace(char, " ")
        return [token.strip() for token in normalized.split() if token.strip()]

    def _similarity_score(self, row: dict[str, Any], plan: SearchPlan, terms: list[str]) -> tuple[float, list[str]]:
        name = str(row.get("name") or "")
        feature = str(row.get("feature") or "")
        category = str(row.get("profession") or "")
        unit = str(row.get("unit") or "")
        country = str(row.get("country") or "")
        reasons: list[str] = []
        name_score = 0.0
        feature_score = 0.0
        category_score = 0.0
        context_score = 0.0

        for term in terms:
            if term in name or name in term:
                name_score += 0.24 if len(term) >= 4 else 0.14
                reasons.append(f"名称命中: {term}")
            elif term in feature or feature in term:
                feature_score += 0.04 if len(term) >= 4 else 0.02
                reasons.append(f"特征命中: {term}")
            elif term in category or category in term:
                category_score += 0.06
                reasons.append(f"分类命中: {term}")

        for spec in plan.specs:
            if spec and spec in feature:
                context_score += 0.14
                reasons.append(f"规格命中: {spec}")
        if plan.unit and unit == plan.unit:
            context_score += 0.06
            reasons.append(f"单位一致: {plan.unit}")
        if plan.countries and country in plan.countries:
            context_score += 0.04
            reasons.append(f"地区一致: {country}")

        score = name_score + min(feature_score, 0.18) + min(category_score, 0.12) + context_score
        if name_score == 0:
            score = min(score, 0.34)
        return min(score, 0.74), list(dict.fromkeys(reasons))[:8]

    def _row_to_candidate(self, row: dict[str, Any], stage: RecallStage) -> DbCandidate:
        price = row.get("price")
        labor_cost = float(row.get("labor_cost") or 0)
        anti_dumping_cost = float(row.get("anti_dumping_cost") or 0)
        shipping_cost = float(row.get("shipping_cost") or 0)
        tariff_cost = float(row.get("tariff_cost") or 0)
        total = None
        if price is not None:
            total = float(price) + labor_cost + anti_dumping_cost + shipping_cost + tariff_cost

        recall_score = {
            "strong_name_spec_unit_country": 0.95,
            "keyword_spec_unit_country": 0.9,
            "name_unit_country": 0.8,
            "category_keywords": 0.55,
        }.get(stage.name, 0.45)

        return DbCandidate(
            idx=str(row["idx"]),
            category=row.get("profession"),
            name=row.get("name"),
            feature=row.get("feature"),
            unit=row.get("unit"),
            quantity=row.get("quantity"),
            index_note=row.get("index_note"),
            brand=row.get("brand"),
            country=row.get("country"),
            price=price,
            price_note=row.get("price_note"),
            labor_cost=labor_cost,
            anti_dumping_cost=anti_dumping_cost,
            shipping_cost=shipping_cost,
            tariff_cost=tariff_cost,
            cost_note=row.get("cost_note"),
            total_unit_cost=total,
            recall_score=recall_score,
            recall_reasons=[stage.reason],
        )