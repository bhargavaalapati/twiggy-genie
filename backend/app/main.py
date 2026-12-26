import asyncio
from contextlib import asynccontextmanager


from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse


from app.api.auth import router as auth_router
from app.api.commerce import router as commerce_router
from app.api.deps import resolve_user_from_token
from app.config import settings
from app.db.session import init_db
from app.domain.simulator import run_order_simulator
from app.mcp_server import context as mcp_ctx
from app.mcp_server.server import mcp, mcp_http_app
from app.api.chat import router as chat_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    stop_event = asyncio.Event()
    sim_task = asyncio.create_task(run_order_simulator(stop_event))
    # Required when mounting MCP Streamable HTTP inside FastAPI
    async with mcp.session_manager.run():
        yield
    stop_event.set()
    sim_task.cancel()


app = FastAPI(
    title="Twiggy Genie API",
    version="0.3.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def mcp_bearer_auth_middleware(request: Request, call_next):
    """Enforce per-user Bearer token authentication on /mcp requests."""
    if request.url.path == "/mcp" or request.url.path.startswith("/mcp/"):
        if request.method == "OPTIONS":
            return await call_next(request)

        auth_header = request.headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            return JSONResponse(
                status_code=401,
                content={"error": "UNAUTHORIZED", "message": "Missing Bearer token for /mcp"},
            )

        raw_token = auth_header.split(" ", 1)[1].strip()
        async with mcp_ctx.mcp_session_factory() as db:
            user = await resolve_user_from_token(raw_token, db)

        if not user:
            return JSONResponse(
                status_code=401,
                content={"error": "UNAUTHORIZED", "message": "Invalid or expired Bearer token"},
            )

        ctx_token = mcp_ctx.current_mcp_user_id.set(user.id)
        try:
            return await call_next(request)
        finally:
            mcp_ctx.current_mcp_user_id.reset(ctx_token)

    return await call_next(request)


# CORS added AFTER @app.middleware so CORS runs outermost (handles OPTIONS preflight before auth)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url.rstrip("/"),
        "http://localhost:3000",
        "http://localhost:6274",
        "http://127.0.0.1:6274",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)

app.include_router(auth_router)
app.include_router(commerce_router)
app.include_router(chat_router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "twiggy-genie", "mcp_endpoint": "/mcp"}


# Mount LAST at "/" so FastMCP's internal "/mcp" route serves exact /mcp with zero 307 redirects
app.mount("/", mcp_http_app)