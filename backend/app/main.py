import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .db import close_db, ensure_indexes
from .routers import auth, chat, files, knowledge, patient, questions, report_agents, reports, specialties

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("hst")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    s.upload_dir.mkdir(parents=True, exist_ok=True)

    async def indexes() -> None:
        try:
            await ensure_indexes()
        except Exception as e:  # keep the API up so /api/health can report the problem
            log.error("Could not create MongoDB indexes (is MongoDB running?): %s", type(e).__name__)
    if os.environ.get("VERCEL"):
        # serverless: indexes already exist, so check them in the background instead of delaying the cold start
        task = asyncio.create_task(indexes())  # noqa: RUF006 - kept alive by app.state
        app.state.index_task = task
    else:
        await indexes()
    log.info("AI mode: %s (%s)", s.ai_provider, s.resolved_llm_model)
    yield
    await close_db()


app = FastAPI(title="HST Clinic Workflow API", version="1.0.0", lifespan=lifespan)

app.add_middleware(GZipMiddleware, minimum_size=1024)  # report details and lists are large JSON
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    # Return readable messages without echoing submitted values (may contain patient data).
    errors = []
    for e in exc.errors():
        loc = ".".join(str(p) for p in e.get("loc", []) if p != "body")
        errors.append({"field": loc, "message": e.get("msg", "Invalid value").removeprefix("Value error, ")})
    first = errors[0] if errors else {"field": "", "message": "Invalid input"}
    detail = f"{first['field']}: {first['message']}" if first["field"] else first["message"]
    return JSONResponse(status_code=422, content={"detail": detail, "errors": errors})


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Unhandled error: %s", type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong. Please try again."})


for r in (auth.router, questions.router, reports.router, patient.router, files.router,
          chat.router, specialties.router, knowledge.router, report_agents.router):
    app.include_router(r, prefix="/api")


@app.get("/api/health")
async def health():
    from .db import get_db

    s = get_settings()
    try:
        await get_db().command("ping")
        db_ok = True
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": db_ok, "ai_mode": s.ai_provider, "model": s.resolved_llm_model}
