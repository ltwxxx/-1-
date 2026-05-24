from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import PROJECT_DIR, get_settings
from .orchestrator import MatchOrchestrator
from .quote_search_engine import QuoteSearchEngine
from .schemas import MatchRequest, MatchResponse, ParseInputResult, RawInput, SearchDbRequest, SearchDbResponse

app = FastAPI(title="报价检索系统", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def build_llm() -> Any | None:
    settings = get_settings()
    try:
        from langchain_openai import ChatOpenAI
    except ImportError:
        return None

    if settings.llm_provider in {"auto", "aliyun"} and settings.aliyun_api_key:
        return ChatOpenAI(
            api_key=settings.aliyun_api_key,
            base_url=settings.qwen_base_url,
            model=settings.qwen_model,
            temperature=0,
        )

    if settings.llm_provider in {"auto", "ark"} and settings.ark_api_key and settings.ark_model:
        return ChatOpenAI(
            api_key=settings.ark_api_key,
            base_url=settings.ark_base_url,
            model=settings.ark_model,
            temperature=0,
        )

    return None


def get_orchestrator() -> MatchOrchestrator:
    return MatchOrchestrator(llm=build_llm())


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"ok": "true"}


@app.post("/api/parse-input", response_model=ParseInputResult)
def parse_input(raw: RawInput) -> ParseInputResult:
    return get_orchestrator().parse_input(raw)


@app.post("/api/search-db", response_model=SearchDbResponse)
def search_db(request: SearchDbRequest) -> SearchDbResponse:
    engine = QuoteSearchEngine()
    plan = request.plan or engine.build_plan(request.requirement, limit=request.limit)
    candidates, debug = engine.search(plan)
    return SearchDbResponse(plan=plan, candidates=candidates, debug=debug)


@app.post("/api/match", response_model=MatchResponse)
def match(request: MatchRequest) -> MatchResponse:
    return get_orchestrator().match(request)


frontend_dir = PROJECT_DIR / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")