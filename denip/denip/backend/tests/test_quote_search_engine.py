from backend.app.agents.critic_agent import CriticAgent
from backend.app.quote_search_engine import QuoteSearchEngine
from backend.app.schemas import NormalizedRequirement, ParsedRequirement, RankedResult, RawInput
from backend.tests.test_input_parser import build_requirement


def test_quote_search_engine_strong_match_existing_db():
    requirement = build_requirement()
    engine = QuoteSearchEngine()
    plan = engine.build_plan(requirement, limit=20)
    candidates, debug = engine.search(plan)
    assert candidates
    assert any(item.idx == "2" for item in candidates)
    assert any(item.price is not None for item in candidates)
    assert debug


def test_quote_search_engine_fuzzy_story_returns_ranked_candidates():
    raw = RawInput(
        name="地面想做耐磨一点的环氧效果",
        feature="地下车库地面，想找接近的地坪或环氧做法，不确定具体规格，给我最相近的报价项",
    )
    parsed = ParsedRequirement(
        material_name="地面环氧地坪",
        category_hint="地面",
        keywords=["地面", "耐磨", "环氧", "地坪", "地下车库"],
    )
    requirement = NormalizedRequirement(raw=raw, parsed=parsed, confidence=0.35)
    engine = QuoteSearchEngine()
    plan = engine.build_plan(requirement, limit=10)
    candidates, debug = engine.search(plan)
    assert candidates
    assert candidates == sorted(candidates, key=lambda item: item.recall_score, reverse=True)
    assert any("环氧" in (item.name or "") or "环氧" in (item.feature or "") for item in candidates)
    assert any("similarity_fallback" in line or "keyword" in line for line in debug)


def test_critic_drops_hallucinated_candidate():
    requirement = build_requirement()
    engine = QuoteSearchEngine()
    plan = engine.build_plan(requirement, limit=5)
    candidates, _ = engine.search(plan)
    assert candidates
    real = candidates[0]
    hallucinated = RankedResult(
        **real.model_dump(exclude={"idx", "brand", "country"}),
        idx="not-in-db",
        brand="不存在品牌",
        country="火星",
        match_score=1,
        match_level="strong",
    )
    reviewed = CriticAgent().review(candidates, [hallucinated])
    assert reviewed == []