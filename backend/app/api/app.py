import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from arq import create_pool
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from app.api.broadcaster import PipelineBroadcaster
from app.api.routers.cm import router as cm_router
from app.api.routers.fo import router as fo_router
from app.api.routers.indices import router as indices_router
from app.api.routers.pipeline import router as pipeline_router
from app.api.routers.pipeline_ws import router as pipeline_ws_router
from app.core.arq_config import REDIS_SETTINGS
from app.core.config import settings
from app.ingestion.downloader.calendar_repository import TradingCalendarRepository


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    redis = Redis.from_url(str(settings.REDIS_URL), decode_responses=True)
    arq_pool = await create_pool(REDIS_SETTINGS)
    broadcaster = PipelineBroadcaster(redis)

    _app.state.redis = redis
    _app.state.arq_pool = arq_pool
    _app.state.broadcaster = broadcaster
    _app.state.calendar = TradingCalendarRepository()

    broadcast_task = asyncio.create_task(broadcaster.run())

    yield

    broadcast_task.cancel()
    await broadcaster.cleanup()
    await redis.close()
    await arq_pool.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.API_V1_STR
    app.include_router(cm_router, prefix=f"{prefix}/cm", tags=["cm"])
    app.include_router(fo_router, prefix=f"{prefix}/fo", tags=["fo"])
    app.include_router(indices_router, prefix=f"{prefix}/indices", tags=["indices"])
    app.include_router(pipeline_router, prefix=f"{prefix}/pipeline", tags=["pipeline"])
    app.include_router(
        pipeline_ws_router, prefix=f"{prefix}/pipeline", tags=["pipeline"]
    )

    return app
