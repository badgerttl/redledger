import os
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from backend.authorization import authorize
from backend.security import session_signing_key
from backend.migrations import migrate, preflight
from backend.logging_security import configure_private_logging

configure_private_logging()
from backend.routers import auth, remediation

from backend.database import engine, Base, ensure_sqlite_schema

from backend.routers import (
    engagements, scope, assets, notes, tool_output,
    screenshots, phases, findings, credentials,
    checklists, activity_log, tags, assistant, nmap_import, burp_import, reports,
    engagement_io, app_settings, chat_history, code_scanner, semgrep, wstg,
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR.parent / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
REPORT_DIR = DATA_DIR / "reports"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    preflight(engine)
    Base.metadata.create_all(bind=engine)
    migrate(engine)
    auth.bootstrap()
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    from backend.routers.code_scanner import cleanup_orphaned_jobs
    cleanup_orphaned_jobs()
    from backend import semgrep_runner
    semgrep_runner.recover_interrupted()
    from backend import chat_runs
    chat_runs.recover_interrupted()
    try:
        yield
    finally:
        await chat_runs.shutdown()
        await semgrep_runner.shutdown()


app = FastAPI(title="RedLedger", lifespan=lifespan, dependencies=[Depends(authorize)])
app.add_middleware(SessionMiddleware, secret_key=session_signing_key(),
                   session_cookie="rl_oidc", same_site="lax", https_only=auth.secure_cookie(), max_age=600)
app.include_router(auth.router, prefix="/api")


@app.exception_handler(RequestValidationError)
async def validation_error(_request, error):
    # Validation responses must not echo submitted passwords, secrets or prompts.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(item["loc"]), "msg": item["msg"], "type": item["type"]}
        for item in error.errors()
    ]})


@app.middleware("http")
async def private_api_responses(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
    return response



@app.get("/api/health")
def health():
    return {"status": "ok"}

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.environ.get(
        "REDLEDGER_CORS_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000"
    ).split(",") if origin.strip() and origin.strip() != "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(engagements.router, prefix="/api")
app.include_router(scope.router, prefix="/api")
app.include_router(assets.router, prefix="/api")
app.include_router(notes.router, prefix="/api")
app.include_router(tool_output.router, prefix="/api")
app.include_router(screenshots.router, prefix="/api")
app.include_router(phases.router, prefix="/api")
app.include_router(findings.router, prefix="/api")
app.include_router(credentials.router, prefix="/api")
app.include_router(checklists.router, prefix="/api")
app.include_router(activity_log.router, prefix="/api")
app.include_router(tags.router, prefix="/api")
app.include_router(assistant.router, prefix="/api")
app.include_router(nmap_import.router, prefix="/api")
app.include_router(burp_import.router, prefix="/api")

app.include_router(reports.router, prefix="/api")
app.include_router(engagement_io.router, prefix="/api")
app.include_router(app_settings.router, prefix="/api")
app.include_router(chat_history.router, prefix="/api")
app.include_router(code_scanner.router, prefix="/api")
app.include_router(semgrep.router, prefix="/api")
app.include_router(remediation.router, prefix="/api")
app.include_router(wstg.router, prefix="/api")

FRONTEND_DIR = BASE_DIR.parent / "frontend" / "dist"
if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="static-assets")

    from fastapi.responses import FileResponse
    from fastapi import HTTPException

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        file_path = (FRONTEND_DIR / full_path).resolve()
        if not file_path.is_relative_to(FRONTEND_DIR.resolve()):
            raise HTTPException(404, "File not found")
        if file_path.exists() and file_path.is_file():
            return FileResponse(file_path)
        return FileResponse(FRONTEND_DIR / "index.html")
