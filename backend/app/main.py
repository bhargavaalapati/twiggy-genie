import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.commerce import router as commerce_router
from app.config import settings
from app.db.session import init_db
from app.domain.simulator import run_order_simulator


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    stop_event = asyncio.Event()
    sim_task = asyncio.create_task(run_order_simulator(stop_event))
    yield
    stop_event.set()
    sim_task.cancel()


app = FastAPI(
    title="Twiggy Genie API",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(commerce_router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "twiggy-genie"}