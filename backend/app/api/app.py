from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers.cm import router as cm_router
from app.api.routers.fo import router as fo_router
from app.api.routers.indices import router as indices_router
from app.api.routers.pipeline import router as pipeline_router
from app.core.config import settings
from app.core.enums import FileKey
from app.ingestion.downloader.calendar_repository import TradingCalendarRepository
from app.ingestion.downloader.service import DownloadService
from app.ingestion.downloader.session import NSESession
from app.ingestion.loaders.cm_eod import CmEodLoader
from app.ingestion.loaders.fo_eod import FoEodLoader
from app.ingestion.loaders.index_snapshot import IndexSnapshotLoader
from app.ingestion.loaders.participant_oi import ParticipantOiLoader
from app.ingestion.parsers.cm_bhavcopy import CmBhavcopyParser
from app.ingestion.parsers.fo_bhavcopy import FoBhavcopyParser
from app.ingestion.parsers.index_snapshot import IndexSnapshotParser
from app.ingestion.parsers.participant_oi import ParticipantOiParser
from app.ingestion.pipeline import IngestionPipeline


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    async with NSESession() as nse_session:
        calendar = TradingCalendarRepository()
        download_service = DownloadService(session=nse_session, calendar=calendar)
        pipeline = IngestionPipeline(
            download_service=download_service,
            parsers={
                FileKey.CM_BHAVCOPY_UDIFF: CmBhavcopyParser(),
                FileKey.FO_BHAVCOPY_UDIFF: FoBhavcopyParser(),
                FileKey.FO_PARTICIPANT_OI: ParticipantOiParser(),
                FileKey.INDEX_SNAPSHOT: IndexSnapshotParser(),
            },
            loaders={
                FileKey.CM_BHAVCOPY_UDIFF: CmEodLoader(),
                FileKey.FO_BHAVCOPY_UDIFF: FoEodLoader(),
                FileKey.FO_PARTICIPANT_OI: ParticipantOiLoader(),
                FileKey.INDEX_SNAPSHOT: IndexSnapshotLoader(),
            },
        )
        _app.state.pipeline = pipeline
        _app.state.calendar = calendar
        yield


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

    return app
