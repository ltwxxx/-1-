from __future__ import annotations

from typing import TYPE_CHECKING

from .agents.candidate_ranker_agent import CandidateRankerAgent
from .agents.critic_agent import CriticAgent
from .agents.search_planner_agent import SearchPlannerAgent
from .input_parser import InputParser
from .quote_search_engine import QuoteSearchEngine
from .schemas import MatchMode, MatchRequest, MatchResponse, NormalizedRequirement, ParseErrorResult, SearchDbResponse

if TYPE_CHECKING:
    from langchain_core.language_models.chat_models import BaseChatModel


class MatchOrchestrator:
    def __init__(self, llm: "BaseChatModel" | None = None) -> None:
        self.input_parser = InputParser(llm=llm)
        self.search_planner = SearchPlannerAgent(llm=llm)
        self.search_engine = QuoteSearchEngine()
        self.ranker = CandidateRankerAgent(llm=llm)
        self.critic = CriticAgent()

    def parse_input(self, request_input) -> NormalizedRequirement | ParseErrorResult:
        return self.input_parser.parse(request_input)

    def search_db(self, requirement: NormalizedRequirement, limit: int = 30) -> SearchDbResponse:
        plan = self.search_planner.plan(requirement, limit=limit)
        candidates, debug = self.search_engine.search(plan)
        return SearchDbResponse(plan=plan, candidates=candidates, debug=debug)

    def match(self, request: MatchRequest) -> MatchResponse:
        parsed = self.parse_input(request.input)
        if isinstance(parsed, ParseErrorResult):
            return MatchResponse(
                ok=False,
                stage="parse_input",
                error_code=parsed.error_code,
                error_message=parsed.error_message,
                results=[],
                debug=parsed.debug,
            )

        search_response = self.search_db(parsed, limit=request.limit)
        if request.mode == MatchMode.FAST:
            ranked = [self.ranker._fallback_rank(candidate) for candidate in search_response.candidates]
        else:
            ranked = self.ranker.rank(parsed, search_response.candidates)
        reviewed = self.critic.review(search_response.candidates, ranked)
        return MatchResponse(
            ok=True,
            requirement=parsed,
            plan=search_response.plan,
            results=reviewed,
            debug=[*parsed.debug, *search_response.debug],
        )