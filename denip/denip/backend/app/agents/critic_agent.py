from __future__ import annotations

from ..schemas import DbCandidate, RankedResult


class CriticAgent:
    def review(self, candidates: list[DbCandidate], ranked: list[RankedResult]) -> list[RankedResult]:
        allowed = {(item.idx, item.brand, item.country) for item in candidates}
        reviewed: list[RankedResult] = []
        for item in ranked:
            if (item.idx, item.brand, item.country) not in allowed:
                continue
            if item.unit is None or item.price is None:
                item.need_manual_review = True
                item.debug.append("CriticAgent: missing unit or price")
            if item.match_level == "reject":
                item.need_manual_review = True
            item.debug.append("CriticAgent reviewed database-bound result")
            reviewed.append(item)
        return sorted(reviewed, key=lambda x: x.match_score, reverse=True)