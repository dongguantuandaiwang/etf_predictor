"""FastAPI 应用入口 V2.2 — 龙虎榜数据诚信版
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from core.config import get_config
from core.database import get_db
from routers import analysis

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info("ETF Predictor V2.2 starting up...")
        try:
            db = get_db()
            logger.info(f"Database ready: {db.config.url.split('://')[0]}")
        except Exception as e:
            logger.warning(f"Database not available: {e}")
        yield
        logger.info("Shutting down...")
        try:
            get_db().close()
        except Exception:
            pass

    app = FastAPI(
        title="ETF 赎回预警系统 V2.2",
        description="基于五维指标体系的股票型ETF赎回预警分析API — 龙虎榜数据诚信版",
        version="2.2.0",
        docs_url="/docs", redoc_url="/redoc",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"], allow_credentials=True,
        allow_methods=["*"], allow_headers=["*"],
    )
    app.include_router(analysis.router)
    static_dir = Path("./static")
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory="static"), name="static")

    @app.get("/", tags=["root"])
    async def root():
        return {
            "name": "ETF 赎回预警系统 V2.2",
            "version": "2.2.0",
            "principle": "数据诚信 — 龙虎榜机构席位数据 → 投资者结构维度",
            "docs": "/docs",
            "api_prefix": "/api/v2",
        }

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
