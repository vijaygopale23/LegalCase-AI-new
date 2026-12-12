from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from sqlalchemy import text
from sqlalchemy.orm import Session

from .api import account_settings, admin, advocate_research, advocate_studio, auth, cases, citizen_documents, connections, conversations, discovery, documents, drafts, evidence_checklists, intelligence, investigation, legal_aid, preparation, professional, research, resolution, sharing, workbench
from .api import xai
from .config import Settings, load_settings
from .db import make_engine
from .documents.storage import drain_deletions
from .intelligence.provider import Gemini
from .intelligence.case_diff import mutation, track
from .intelligence.xai import SemanticExplanations
from .legal.retrieval import PublicRetrieval
from .migrations import migrate
from .security import Database


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings)
        app.state.engine = engine
        try:
            migrate(engine)
            with Session(engine) as db:
                drain_deletions(db, settings)
            yield
        finally:
            app.state.xai.close()
            client = app.state.gemini.__dict__.get("client") if isinstance(app.state.gemini, Gemini) else None
            if client:
                client.close()
            engine.dispose()

    app = FastAPI(
        title="LegalCase-AI",
        version="0.4.0",
        docs_url="/api/docs" if settings.environment != "production" else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.environment != "production" else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.gemini = Gemini(settings)
    app.state.retrieval = PublicRetrieval(settings.legal_corpus_path, settings.embedding_model_path)
    app.state.xai = SemanticExplanations(app.state.retrieval)

    @app.middleware("http")
    async def protect_api(request: Request, call_next):
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("X-LegalCase-Request") != "1":
            response = JSONResponse({"detail": "Missing application request header."}, 403)
        else:
            change = mutation(request)
            if change:
                await run_in_threadpool(track, request, *change, before=True)
            response = await call_next(request)
            if change and 200 <= response.status_code < 300:
                await run_in_threadpool(track, request, *change)
                if change[1] in ("Evidence uploaded", "Evidence removed", "Document extraction retried", "Case details changed"):
                    await run_in_threadpool(professional.track_professional, request, change[0])
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(RequestValidationError)
    async def safe_validation_errors(_request: Request, error: RequestValidationError):
        return JSONResponse(
            {"detail": [{"loc": issue["loc"], "msg": issue["msg"]} for issue in error.errors()]},
            status_code=422,
        )

    @app.get("/api/health", tags=["System"])
    def health(db: Database):
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    for router in (auth.router, cases.router, admin.router, documents.router, intelligence.router, preparation.router, investigation.router, resolution.router,
                   sharing.router, workbench.router, research.router, drafts.router, citizen_documents.router, legal_aid.router,
                   connections.router, conversations.router, evidence_checklists.router, professional.router, advocate_research.router, advocate_studio.router, account_settings.router, discovery.router):
        app.include_router(router, prefix="/api")
    app.include_router(xai.router, prefix="/api")
    return app
